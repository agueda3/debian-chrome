"""Manage downloaded files from the desktop, without opening browser profiles."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import stat


HOMES = {
    Path("/var/lib/debian-chrome-google"): "Google Chrome",
    Path("/var/lib/debian-chrome-browser"): "Chromium",
    Path.home() / "temporary-chrome": "Google Chrome（临时）",
    Path.home() / "temporary-browser": "Chromium（临时）",
}


@dataclass(frozen=True)
class Download:
    home: Path
    folders: tuple
    name: str
    parents: tuple
    revision: tuple
    size: int
    modified: int

    @property
    def location(self):
        return self.home.joinpath(*self.folders)


def _visible(name):
    return (bool(name) and name.isprintable() and "/" not in name
            and not name.startswith(".") and name.casefold() != "profile")


@contextmanager
def _directory(home, folders):
    if home not in HOMES or (folders and folders[0] != "Downloads") or not all(map(_visible, folders)):
        raise ValueError("无效的下载目录")
    # Resolve each component separately. O_NOFOLLOW alone only protects the last one.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    parents = []
    try:
        for part in home.parts[1:] + folders:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            parents.append((info.st_dev, info.st_ino))
        yield fd, tuple(parents)
    finally:
        os.close(fd)


def _file(home, folders, name, parents, info):
    if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
        revision = info.st_dev, info.st_ino, info.st_ctime_ns
        return Download(home, folders, name, parents, revision, info.st_size, info.st_mtime_ns)


def scan():
    files = []
    incomplete = False
    pending = [(home, ()) for home in HOMES]
    while pending:
        home, folders = pending.pop()
        try:
            with _directory(home, folders) as (fd, parents), os.scandir(fd) as entries:
                for entry in entries:
                    if not _visible(entry.name):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    if info.st_dev != parents[-1][0]:
                        continue
                    if stat.S_ISDIR(info.st_mode) and (folders or entry.name == "Downloads"):
                        pending.append((home, folders + (entry.name,)))
                    elif item := _file(home, folders, entry.name, parents, info):
                        files.append(item)
        except FileNotFoundError:
            # Temporary homes only exist while the corresponding browser runs.
            continue
        except OSError:
            incomplete = True
    return sorted(files, key=lambda item: item.modified, reverse=True), incomplete


def delete(item):
    if not _visible(item.name):
        raise ValueError("无效的文件名")
    with _directory(item.home, item.folders) as (fd, parents):
        # The selected file or one of its parents may have changed during confirmation.
        info = os.stat(item.name, dir_fd=fd, follow_symlinks=False)
        if _file(item.home, item.folders, item.name, parents, info) != item:
            raise FileNotFoundError("文件已更改")
        os.unlink(item.name, dir_fd=fd)


def show(parent):
    from gi.repository import Gdk, GLib, Gtk, Pango

    if getattr(parent, "downloads_window", None):
        window, refresh = parent.downloads_window
        refresh()
        window.present()
        return

    # Transients of the always-below desktop can open behind other applications.
    window = Gtk.Window(title="下载文件")
    window.set_position(Gtk.WindowPosition.CENTER)
    area = window.get_display().get_monitor(0).get_workarea()
    window.set_default_size(min(820, area.width - 32), min(420, area.height - 72))
    window.set_icon_name("folder-download")
    window.set_border_width(12)
    layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    window.add(layout)
    model = Gtk.ListStore(str, str, str, str, object, str)
    view = Gtk.TreeView(model=model, tooltip_column=5)
    for index, (title, width) in enumerate((("文件名", 205), ("浏览器", 165), ("所在位置", 268), ("大小", 88))):
        cell = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.MIDDLE)
        column = Gtk.TreeViewColumn(title, cell, text=index)
        column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        column.set_fixed_width(width)
        column.set_resizable(True)
        column.set_expand(index in (0, 2))
        view.append_column(column)
    scroll = Gtk.ScrolledWindow()
    scroll.add(view)
    layout.pack_start(scroll, True, True, 0)
    bar = Gtk.Box(spacing=8)
    status = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
    reload_button = Gtk.Button(label="刷新")
    remove = Gtk.Button(label="删除…", sensitive=False)
    bar.pack_start(status, True, True, 0)
    bar.add(reload_button)
    bar.add(remove)
    layout.add(bar)
    selection = view.get_selection()

    def refresh(*_):
        files, incomplete = scan()
        model.clear()
        for item in files:
            tooltip = GLib.markup_escape_text(str(item.location / item.name))
            model.append((item.name, HOMES[item.home], str(item.location), GLib.format_size(item.size), item, tooltip))
        message = f"共 {len(files)} 个文件" if files else "暂无下载文件"
        status.set_text(message + ("。部分目录无法读取，请检查权限后刷新。" if incomplete else ""))
        status.set_tooltip_text(status.get_text() if incomplete else None)

    def remove_selected(*_):
        _, row = selection.get_selected()
        if row is None:
            return
        item = model[row][4]
        dialog = Gtk.MessageDialog(transient_for=window, modal=True, message_type=Gtk.MessageType.WARNING,
                                   text=f"永久删除「{item.name}」？")
        dialog.format_secondary_text(f"{HOMES[item.home]}\n{item.location}\n\n删除后无法恢复。")
        dialog.add_button("取消", Gtk.ResponseType.CANCEL)
        dialog.add_button("删除", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        confirmed = dialog.run() == Gtk.ResponseType.OK
        dialog.destroy()
        if not confirmed:
            return
        try:
            delete(item)
        except (OSError, ValueError):
            warning = Gtk.MessageDialog(transient_for=window, modal=True, message_type=Gtk.MessageType.WARNING,
                                        buttons=Gtk.ButtonsType.CLOSE,
                                        text="未删除文件。文件可能已更改、移走或没有删除权限。")
            warning.run()
            warning.destroy()
        refresh()

    def context_menu(_, event):
        if event.button != 3:
            return False
        hit = view.get_path_at_pos(int(event.x), int(event.y))
        menu = Gtk.Menu()
        if hit:
            view.set_cursor(hit[0], None, False)
            action = Gtk.MenuItem(label="删除…")
            action.connect("activate", remove_selected)
            menu.append(action)
        action = Gtk.MenuItem(label="刷新")
        action.connect("activate", refresh)
        menu.append(action)
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    def key_press(_, event):
        if event.keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete):
            remove_selected()
        elif event.keyval == Gdk.KEY_F5:
            refresh()
        else:
            return False
        return True

    parent.downloads_window = window, refresh
    window.connect("destroy", lambda *_: setattr(parent, "downloads_window", None))
    selection.connect("changed", lambda s: remove.set_sensitive(s.count_selected_rows() > 0))
    view.connect("button-press-event", context_menu)
    view.connect("key-press-event", key_press)
    reload_button.connect("clicked", refresh)
    remove.connect("clicked", remove_selected)
    refresh()
    window.show_all()
    window.present()
