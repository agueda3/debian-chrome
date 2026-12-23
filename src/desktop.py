"""GTK desktop using the distribution's desktop-base artwork and application icons."""
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

BACKGROUNDS = Path("/usr/share/desktop-base/ceratopsian-theme/wallpaper/contents/images")
ICONS = Path("/usr/share/icons")
PANEL = 34


def background(width, height):
    # desktop-base supplies separate landscape, widescreen and portrait variants.
    def distance(image):
        w, h = image.stem.split("x")
        return abs(int(w) / int(h) - width / height)

    path = min(BACKGROUNDS.glob("*x*.svg"), key=distance,
               default=Path("/usr/share/images/desktop-base/desktop-background"))
    return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), width, height, False)


def warn(text):
    dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.WARNING,
                               buttons=Gtk.ButtonsType.CLOSE, text=text)
    dialog.connect("response", lambda widget, *args: widget.destroy())
    dialog.show_all()


def run(launch, ready, telegram=False):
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

    model = Gtk.ListStore(str, GdkPixbuf.Pixbuf, str)
    apps = [
        ("browser", "Chromium", ICONS / "hicolor/48x48/apps/chromium.png"),
        ("terminal", "终端", ICONS / "gnome/48x48/apps/utilities-terminal.png"),
    ]
    if telegram:
        apps.append(("telegram", "Telegram", ICONS / "hicolor/48x48/apps/telegram.png"))
    for key, name, icon in apps:
        if not icon.is_file():
            icon = Path("/usr/share/pixmaps/xterm_48x48.xpm")
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon), 48, 48, True)
        model.append((name, pixbuf, key))

    view = Gtk.IconView.new_with_model(model)
    view.set_text_column(0)
    view.set_pixbuf_column(1)
    view.set_activate_on_single_click(True)
    view.set_item_width(92)
    view.set_item_padding(5)
    view.set_margin(8)
    view.set_margin_top(PANEL)
    view.set_row_spacing(8)
    view.set_halign(Gtk.Align.START)
    view.set_valign(Gtk.Align.START)
    view.connect("item-activated", lambda _, path: launch(model[path][2]))
    css = Gtk.CssProvider()
    css.load_from_data(b"""
        iconview { background: transparent; color: white; font: 10pt 'Noto Sans CJK SC';
                   text-shadow: 0 1px 3px black; }
        iconview:hover { background-color: rgba(255,255,255,0.13); }
        iconview:selected { background-color: rgba(38,112,185,0.72); color: white; }
    """)
    view.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    layout.add_overlay(view)
    screen = window.get_screen()

    def resize(*_):
        width, height = screen.get_width(), screen.get_height()
        view.set_columns(1 if height > PANEL + 103 * len(apps) else len(apps))
        wallpaper.set_from_pixbuf(background(width, height))
        window.move(0, 0)
        window.resize(width, height)

    screen.connect("size-changed", resize)
    resize()
    window.show_all()
    GLib.idle_add(ready)
    Gtk.main()
