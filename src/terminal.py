"""GTK terminal for the dedicated local SSH client."""
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, GLib, Gtk, Pango, Vte


def copy_selection(terminal):
    if terminal.get_has_selection():
        terminal.copy_clipboard_format(Vte.Format.TEXT)


def key_pressed(_window, event, terminal):
    key = Gdk.keyval_to_lower(event.keyval)
    modifiers = event.state & Gtk.accelerator_get_default_mod_mask()
    ctrl = Gdk.ModifierType.CONTROL_MASK
    ctrl_shift = ctrl | Gdk.ModifierType.SHIFT_MASK
    if ((modifiers == ctrl_shift and key == Gdk.KEY_c)
            or (modifiers == ctrl and key in (Gdk.KEY_Insert, Gdk.KEY_KP_Insert))):
        # Even with no selection, a copy shortcut must not reach the shell.
        copy_selection(terminal)
        return True
    if modifiers in (ctrl, ctrl_shift) and key == Gdk.KEY_v:
        terminal.paste_clipboard()
        return True
    # In particular Ctrl+C is an interrupt, never a clipboard operation.
    return False


def attach_menu(terminal):
    menu = Gtk.Menu()
    menu.attach_to_widget(terminal, None)
    copy = Gtk.MenuItem(label="复制")
    copy.connect("activate", lambda _: copy_selection(terminal))
    menu.append(copy)
    paste = Gtk.MenuItem(label="粘贴")
    paste.connect("activate", lambda _: terminal.paste_clipboard())
    menu.append(paste)
    menu.append(Gtk.SeparatorMenuItem())
    select_all = Gtk.MenuItem(label="全选")
    select_all.connect("activate", lambda _: terminal.select_all())
    menu.append(select_all)
    menu.show_all()

    def popup(_terminal, event):
        if event.button != Gdk.BUTTON_SECONDARY:
            return False
        # Intercept the press before VTE changes the selection or forwards it.
        copy.set_sensitive(terminal.get_has_selection())
        menu.popup_at_pointer(event)
        return True

    terminal.connect("button-press-event", popup)


def started(terminal, _pid, error, *_):
    if terminal is not None and error is not None:
        window = terminal.get_toplevel()
        dialog = Gtk.MessageDialog(transient_for=window, modal=True,
                                   message_type=Gtk.MessageType.ERROR,
                                   buttons=Gtk.ButtonsType.CLOSE,
                                   text="无法启动本机 SSH 客户端。")
        dialog.run()
        dialog.destroy()
        window.destroy()


def main():
    GLib.set_prgname("dchrome-terminal")
    Gdk.set_program_class("DChromeTerminal")
    window = Gtk.Window(title="SSH 终端")
    window.set_icon_name("utilities-terminal")
    window.set_position(Gtk.WindowPosition.CENTER)
    area = window.get_display().get_monitor(0).get_workarea()
    window.set_default_size(min(900, area.width - 24), min(560, area.height - 64))
    window.connect("destroy", lambda _: Gtk.main_quit())

    terminal = Vte.Terminal()
    terminal.set_font(Pango.FontDescription.from_string("DejaVu Sans Mono, Noto Sans Mono CJK SC 12"))
    terminal.set_scrollback_lines(5000)
    terminal.set_scroll_on_keystroke(True)
    terminal.set_color_background(Gdk.RGBA(0.067, 0.094, 0.153, 1))
    terminal.set_color_foreground(Gdk.RGBA(0.898, 0.906, 0.922, 1))
    terminal.set_color_cursor(Gdk.RGBA(0.404, 0.910, 0.976, 1))
    css = Gtk.CssProvider()
    css.load_from_data(b"vte-terminal { padding: 10px 12px; }")
    terminal.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    attach_menu(terminal)
    layout = Gtk.Box()
    layout.pack_start(terminal, True, True, 0)
    layout.pack_end(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL,
                                  adjustment=terminal.get_vadjustment()), False, False, 0)
    window.add(layout)
    window.connect("key-press-event", key_pressed, terminal)
    terminal.connect("child-exited", lambda *_: window.destroy())
    window.show_all()
    terminal.grab_focus()

    # VTE owns the resizable PTY. Keep the SSH process in the terminal service
    # so stopping the desktop also closes this connection.
    terminal.spawn_async(
        Vte.PtyFlags.DEFAULT, None,
        ["/bin/bash", "/usr/local/lib/debian-chrome/terminal.sh", "login"],
        None, GLib.SpawnFlags(Vte.SPAWN_NO_SYSTEMD_SCOPE),
        None, None, -1, None, started, None,
    )
    Gtk.main()


if __name__ == "__main__":
    main()
