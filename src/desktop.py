"""GTK desktop using the distribution's desktop-base artwork and application icons."""
import os
from pathlib import Path
import stat

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango

BACKGROUNDS = Path("/usr/share/desktop-base/ceratopsian-theme/wallpaper/contents/images")
ICONS = Path("/usr/share/icons")
DOCUMENTS = Path("/var/lib/debian-chrome-documents")
PANEL = 34


def document_name(name):
    if not name.isprintable() or "/" in name or "\\" in name:
        raise ValueError("文件名不能含路径分隔符或控制字符。")
    name = name.strip()
    if not name or name.startswith("."):
        raise ValueError("请输入文件名，开头不能是点。")
    if not name.lower().endswith(".txt"):
        name += ".txt"
    if len(name.encode("utf-8")) > 255:
        raise ValueError("文件名过长，请缩短后重试。")
    return name


def create_document(directory, name):
    path = directory / document_name(name)
    path.touch(mode=0o600, exist_ok=False)
    return path


def document_names(directory):
    with os.scandir(directory) as entries:
        return sorted((item.name for item in entries
                       if item.name.lower().endswith(".txt") and not item.name.startswith(".")
                       and item.name.isprintable() and item.is_file(follow_symlinks=False)),
                      key=str.casefold)


def document_revision(path):
    # An editor can replace a file while a confirmation dialog is open.
    try:
        info = path.lstat()
    except OSError:
        return None
    if stat.S_ISREG(info.st_mode):
        return info.st_dev, info.st_ino, info.st_ctime_ns
    return None


def edit_document(path):
    if document_revision(path) is None:
        warn("找不到这个文档，请重新选择。")
        return
    # Keep the desktop session bus and Chinese IME. Pass each path as a single
    # absolute argument, never as a shell command, even for unusual filenames.
    try:
        editor = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
        editor.set_cwd(str(path.parent))
        editor.unsetenv("NOTIFY_SOCKET")
        editor.setenv("GSETTINGS_BACKEND", "keyfile", True)
        locale_dir = Path(__file__).resolve().parent / "locale"
        if locale_dir.is_dir():
            editor.setenv("LOCPATH", str(locale_dir), True)
            editor.setenv("LC_MESSAGES", "zh_CN.UTF-8", True)
        editor.spawnv(["/usr/bin/mousepad", str(path)])
    except GLib.Error:
        warn("无法启动文本编辑器，请检查 Mousepad 是否已安装。")


def name_dialog(parent, existing=None):
    if existing:
        revision = document_revision(existing)
        if revision is None:
            warn("找不到这个文档，请重新选择。")
            return
    title = "重命名" if existing else "新建文本文档"
    dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True, resizable=False)
    dialog.add_button("取消", Gtk.ResponseType.CANCEL)
    dialog.add_button("确定" if existing else "创建", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.OK)
    box = dialog.get_content_area()
    box.set_border_width(14)
    box.set_spacing(8)
    if existing:
        box.add(Gtk.Label(label="请先保存并关闭编辑器中的这份文档。", xalign=0))
    box.add(Gtk.Label(label="文件名（自动补全 .txt）", xalign=0))
    entry = Gtk.Entry(activates_default=True, width_chars=26)
    stem = "新建文本文档"
    index = 1
    while not existing and os.path.lexists(DOCUMENTS / (stem + ".txt")):
        index += 1
        stem = f"新建文本文档 ({index})"
    entry.set_text(existing.name if existing else stem)
    box.add(entry)
    message = Gtk.Label(xalign=0, no_show_all=True)
    box.add(message)
    dialog.show_all()
    entry.grab_focus()
    entry.select_region(0, len(existing.stem) if existing else -1)
    created = None
    while dialog.run() == Gtk.ResponseType.OK:
        try:
            if existing:
                if document_revision(existing) != revision:
                    dialog.destroy()
                    warn("文档已发生变化，请重新选择后再重命名。")
                    return
                name = document_name(entry.get_text())
                if existing.name != name:
                    if os.path.lexists(existing.with_name(name)):
                        raise FileExistsError
                    Gio.File.new_for_path(str(existing)).set_display_name(name, None)
            else:
                created = create_document(DOCUMENTS, entry.get_text())
            break
        except ValueError as error:
            message.set_text(str(error))
        except FileExistsError:
            message.set_text("已有同名文档，请换一个文件名。")
        except (OSError, GLib.Error):
            message.set_text("操作失败，请检查名称、权限和可用空间。")
        message.show()
        entry.grab_focus()
    dialog.destroy()
    if created:
        edit_document(created)


def delete_document(parent, path):
    revision = document_revision(path)
    if revision is None:
        warn("找不到这个文档，请重新选择。")
        return
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.WARNING,
                               text=f"永久删除「{path.name}」？")
    dialog.format_secondary_text("删除后无法恢复。请先关闭编辑器中打开的这份文档。")
    dialog.add_button("取消", Gtk.ResponseType.CANCEL)
    dialog.add_button("删除", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    confirmed = dialog.run() == Gtk.ResponseType.OK
    dialog.destroy()
    if confirmed:
        if document_revision(path) != revision:
            warn("文档已发生变化，已取消删除。")
            return
        try:
            path.unlink()
        except OSError:
            warn("删除失败，请检查文档是否仍存在。")


def background(width, height):
    # desktop-base supplies separate landscape, widescreen and portrait variants.
    def distance(image):
        w, h = image.stem.split("x")
        return abs(int(w) / int(h) - width / height)

    path = min(BACKGROUNDS.glob("*x*.svg"), key=distance,
               default=Path("/usr/share/images/desktop-base/desktop-background"))
    # SVG viewBox scaling can add transparent bars when both dimensions are
    # forced. Scale along the limiting axis and crop the excess around center.
    # Leave one pixel of bleed on each edge for fractional SVG dimensions.
    _, source_w, source_h = GdkPixbuf.Pixbuf.get_file_info(str(path))
    if (width + 2) * source_h >= (height + 2) * source_w:
        target = (width + 2, -1)
    else:
        target = (-1, height + 2)
    image = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), *target, True)
    x = (image.get_width() - width) // 2
    y = (image.get_height() - height) // 2
    return image.new_subpixbuf(x, y, width, height)


def warn(text):
    dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.WARNING,
                               buttons=Gtk.ButtonsType.CLOSE, text=text)
    dialog.connect("response", lambda widget, *args: widget.destroy())
    dialog.show_all()


def run(launch, ready, telegram=False, browser="chromium"):
    import downloads
    import taskmenu

    window = Gtk.Window(title="Debian 13")
    window.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
    window.set_decorated(False)
    window.set_keep_below(True)
    window.set_skip_taskbar_hint(True)
    window.set_skip_pager_hint(True)
    window.connect("delete-event", lambda *_: True)

    layout = Gtk.Overlay()
    window.add(layout)
    wallpaper = Gtk.Image()
    layout.add(wallpaper)

    model = Gtk.ListStore(str, GdkPixbuf.Pixbuf, str, str)
    apps = []
    if browser in ("chrome", "both"):
        apps.append(("chrome", "Google Chrome", Path("/opt/google/chrome/product_logo_48.png")))
    if browser in ("chromium", "both"):
        apps.append(("chromium", "Chromium", ICONS / "hicolor/48x48/apps/chromium.png"))
    apps.append(("terminal", "SSH 终端", ICONS / "gnome/48x48/apps/utilities-terminal.png"))
    if telegram:
        apps.append(("telegram", "Telegram", ICONS / "hicolor/48x48/apps/telegram.png"))
    apps.append(("downloads", "下载文件", ICONS / "gnome/48x48/places/folder-download.png"))
    apps.append(("new", "新建文本文档", ICONS / "gnome/48x48/actions/document-new.png"))
    theme = Gtk.IconTheme.get_default()
    document_icon = theme.load_icon("text-x-generic", 48, Gtk.IconLookupFlags.FORCE_SIZE)
    for key, name, icon in apps:
        if icon.is_file():
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon), 48, 48, True)
        else:
            pixbuf = document_icon
        model.append((name, pixbuf, key, None))

    view = Gtk.IconView.new_with_model(model)
    view.set_text_column(0)
    view.set_pixbuf_column(1)
    view.set_tooltip_column(3)
    view.set_activate_on_single_click(False)
    view.set_item_width(92)
    for cell in view.get_cells():
        if isinstance(cell, Gtk.CellRendererText):
            cell.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
    view.set_item_padding(5)
    view.set_row_spacing(8)

    def activate(_, path):
        key = model[path][2]
        if key == "new":
            name_dialog(window)
        elif key == "downloads":
            downloads.show(window)
        elif key.lower().endswith(".txt"):
            edit_document(DOCUMENTS / key)
        else:
            launch(key)

    def context_menu(widget, event):
        if event.button != 3:
            return False
        path = view.get_path_at_pos(int(event.x), int(event.y)) if widget == view else None
        menu = Gtk.Menu()

        def item(label, callback):
            action = Gtk.MenuItem(label=label)
            action.connect("activate", lambda _: callback())
            menu.append(action)

        if path is not None and model[path][2].lower().endswith(".txt"):
            view.select_path(path)
            file = DOCUMENTS / model[path][2]
            item("打开", lambda: edit_document(file))
            item("重命名…", lambda: name_dialog(window, file))
            item("删除…", lambda: delete_document(window, file))
            menu.append(Gtk.SeparatorMenuItem())
        item("新建文本文档", lambda: name_dialog(window))
        item("下载文件", lambda: downloads.show(window))
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    view.connect("item-activated", activate)
    view.connect("button-press-event", context_menu)
    window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    window.connect("button-press-event", context_menu)
    css = Gtk.CssProvider()
    css.load_from_data(b"""
        iconview { background: transparent; color: white; font: 10pt 'Noto Sans CJK SC';
                   text-shadow: 0 1px 3px black; }
        iconview:hover { background-color: rgba(255,255,255,0.13); }
        iconview:selected { background-color: rgba(38,112,185,0.72); color: white; }
    """)
    view.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    scroller = Gtk.ScrolledWindow()
    scroller.set_margin_start(8)
    scroller.set_margin_end(8)
    scroller.set_margin_bottom(8)
    scroller.set_margin_top(PANEL)
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroller.add(view)
    layout.add_overlay(scroller)
    screen = window.get_screen()

    def arrange():
        rows = max(1, (screen.get_height() - PANEL - 16) // 96)
        columns = max(1, (screen.get_width() - 16) // 166)
        view.set_columns(min(columns, (len(model) + rows - 1) // rows))

    def refresh(*_):
        try:
            names = document_names(DOCUMENTS)
        except OSError:
            return True
        if names == [row[2] for row in model][len(apps):]:
            return True
        while len(model) > len(apps):
            model.remove(model[len(apps)].iter)
        for name in names:
            model.append((name, document_icon, name, GLib.markup_escape_text(name)))
        arrange()
        return True

    # Include documents created via Save As and handle the editor's atomic saves.
    try:
        monitor = Gio.File.new_for_path(str(DOCUMENTS)).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        monitor.connect("changed", refresh)
    except GLib.Error:
        # An exhausted inotify quota should not prevent the desktop from starting.
        GLib.timeout_add_seconds(4, refresh)
    refresh()

    def resize(*_):
        width, height = screen.get_width(), screen.get_height()
        arrange()
        wallpaper.set_from_pixbuf(background(width, height))
        window.move(0, 0)
        window.resize(width, height)

    screen.connect("size-changed", resize)
    resize()
    window.show_all()
    taskmenu.attach(window)
    GLib.idle_add(ready)
    Gtk.main()
