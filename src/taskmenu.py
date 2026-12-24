"""A close menu for tint2 tasks. The foreground window is never a fallback."""

from Xlib import X, Xatom, display, error, protocol


class TaskMenu:
    def __init__(self, connection, popup):
        self.connection = connection
        self.root = connection.screen().root
        self.popup = popup
        self.clients = connection.intern_atom("_NET_CLIENT_LIST")
        self.geometry = connection.intern_atom("_NET_WM_ICON_GEOMETRY")
        self.activate_window = connection.intern_atom("_NET_ACTIVE_WINDOW")
        self.close_window = connection.intern_atom("_NET_CLOSE_WINDOW")
        self.name = connection.intern_atom("_NET_WM_NAME")
        self.utf8 = connection.intern_atom("UTF8_STRING")
        self.panel = self.pressed = None
        self.root.change_attributes(event_mask=X.PropertyChangeMask)
        self.find_panel()

    def windows(self):
        prop = self.root.get_full_property(self.clients, Xatom.WINDOW)
        if prop is not None:
            for xid in prop.value:
                yield self.connection.create_resource_object("window", xid)

    def find_panel(self):
        # A resize can restart tint2 with the same XID but without its previous
        # button grab. Rebind on client list changes even when the ID matches.
        self.panel = self.pressed = None
        for window in self.windows():
            try:
                if window.get_wm_class() != ("tint2", "Tint2"):
                    continue
            except (error.BadWindow, UnicodeError):
                continue
            # Only grab the panel's right button, never clicks inside applications.
            window.grab_button(3, X.AnyModifier, False, X.ButtonPressMask | X.ButtonReleaseMask,
                               X.GrabModeAsync, X.GrabModeAsync, X.NONE, X.NONE)
            self.connection.flush()
            self.panel = window
            return

    def task_at(self, x, y):
        # tint2 publishes each visible task's screen rectangle on its client.
        # This includes minimized windows and reflects dragging/reordering tabs.
        match = None
        for window in self.windows():
            try:
                prop = window.get_property(self.geometry, Xatom.CARDINAL, 0, 4)
            except error.BadWindow:
                continue
            if not prop or prop.format != 32 or len(prop.value) != 4:
                continue
            left, top, width, height = prop.value
            if left <= x < left + width and top <= y < top + height:
                if match is not None:
                    return None  # An ambiguous layout during a resize is unsafe.
                match = window
        return match

    def close(self, window, x, y, timestamp):
        # A task may have closed or moved while its menu was visible.
        if window != self.task_at(x, y):
            return
        # Raise this client first so a save prompt cannot hide behind other apps.
        # Both requests address the original window, even if focus changes.
        for atom, data in ((self.activate_window, [2, timestamp, 0, 0, 0]),
                           (self.close_window, [timestamp, 2, 0, 0, 0])):
            event = protocol.event.ClientMessage(window=window, client_type=atom, data=(32, data))
            self.root.send_event(event, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        self.connection.flush()

    def handle(self, event):
        if event.type == X.PropertyNotify and event.atom == self.clients:
            self.find_panel()
        elif (event.type in (X.ButtonPress, X.ButtonRelease)
              and event.detail == 3 and event.window == self.panel):
            x, y = event.root_x, event.root_y
            if event.type == X.ButtonPress:
                self.pressed = self.task_at(x, y)
                return
            target, self.pressed = self.pressed, None
            if target is None or target != self.task_at(x, y):
                return
            try:
                name = target.get_property(self.name, self.utf8, 0, 128)
            except error.BadWindow:
                return
            title = name.value.decode("utf-8", "replace") if name and name.format == 8 else ""
            self.popup(event, title, lambda time: self.close(target, x, y, time))

    def dispatch(self, _fd, _condition):
        while self.connection.pending_events():
            self.handle(self.connection.next_event())
        return True


def attach(desktop):
    from gi.repository import Gdk, GLib, Gtk, Pango

    def popup(release, title, close):
        menu = Gtk.Menu()
        heading = Gtk.MenuItem(label=title or "窗口", sensitive=False)
        label = heading.get_child()
        label.set_single_line_mode(True)
        label.set_max_width_chars(24)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        menu.append(heading)
        menu.append(Gtk.SeparatorMenuItem())
        action = Gtk.MenuItem(label="关闭窗口")
        action.set_size_request(156, 38)
        action.connect("activate", lambda _: close(Gtk.get_current_event_time()))
        menu.append(action)
        menu.show_all()
        # The release arrived through Xlib, so GTK has no current input event.
        trigger = Gdk.Event.new(Gdk.EventType.BUTTON_RELEASE)
        trigger.button.window = desktop.get_window()
        trigger.button.button = release.detail
        trigger.button.time = release.time
        trigger.set_device(desktop.get_display().get_default_seat().get_pointer())
        point = Gdk.Rectangle()
        point.x, point.y, point.width, point.height = release.root_x, release.root_y, 1, 1
        menu.popup_at_rect(desktop.get_window(), point, Gdk.Gravity.SOUTH_WEST,
                           Gdk.Gravity.NORTH_WEST, trigger)

    connection = display.Display()
    tasks = TaskMenu(connection, popup)
    GLib.io_add_watch(connection.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, tasks.dispatch)
