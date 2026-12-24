"""Test task targeting and the actual X11 close message without a display."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

try:
    from Xlib import X
    from Xlib.xobject.drawable import Window
except ImportError:
    X = None
else:
    from src.taskmenu import TaskMenu


@unittest.skipIf(X is None, "Requires python3-xlib")
class TaskMenuTests(unittest.TestCase):
    def setUp(self):
        connection = Mock()
        atoms = {}
        connection.intern_atom.side_effect = lambda name: atoms.setdefault(name, len(atoms) + 100)
        self.root = connection.screen().root
        self.panel = Mock()
        self.panel.get_wm_class.return_value = ("tint2", "Tint2")
        self.panel.get_property.return_value = None
        self.clients = {1: self.panel}
        self.root.get_full_property.side_effect = lambda atom, kind: SimpleNamespace(
            value=list(self.clients) if atom == atoms["_NET_CLIENT_LIST"] else [2])
        connection.create_resource_object.side_effect = lambda kind, xid: self.clients[xid]
        self.popup = Mock()
        self.menu = TaskMenu(connection, self.popup)
        self.foreground = self.task(2, "下载文件", 80)
        self.background = self.task(3, "终端", 200)
        self.minimized = self.task(4, "文档", 320, minimized=True)

    def task(self, xid, title, left, minimized=False):
        window = Window(None, xid)
        window.get_attributes = Mock(return_value=SimpleNamespace(
            map_state=X.IsUnmapped if minimized else X.IsViewable))
        properties = {
            self.menu.geometry: SimpleNamespace(format=32, value=[left, 3, 115, 28]),
            self.menu.name: SimpleNamespace(format=8, value=title.encode()),
        }
        window.get_property = lambda atom, *_: properties.get(atom)
        self.clients[xid] = window
        return window

    def click(self, x, release=None, y=12, button=3):
        for kind, px in [(X.ButtonPress, x), (X.ButtonRelease, x if release is None else release)]:
            self.menu.handle(SimpleNamespace(type=kind, window=self.panel, detail=button, root_x=px, root_y=y))

    def test_only_explicit_menu_action_closes_the_clicked_task(self):
        for x, target, title in [(90, self.foreground, "下载文件"), (210, self.background, "终端"),
                                 (330, self.minimized, "文档")]:
            with self.subTest(title=title):
                self.popup.reset_mock()
                self.root.send_event.reset_mock()
                self.click(x)
                self.popup.assert_called_once()
                release, label, close = self.popup.call_args.args
                self.assertEqual((release.root_x, release.root_y, label), (x, 12, title))
                self.root.send_event.assert_not_called()
                close(6789)
                calls = self.root.send_event.call_args_list
                self.assertEqual(len(calls), 2)
                for call, atom, data in [(calls[0], "_NET_ACTIVE_WINDOW", [2, 6789, 0, 0, 0]),
                                         (calls[1], "_NET_CLOSE_WINDOW", [6789, 2, 0, 0, 0])]:
                    event, = call.args
                    self.assertEqual(event.type, X.ClientMessage)
                    self.assertEqual(event.window, target)
                    self.assertEqual(event.client_type, self.menu.connection.intern_atom(atom))
                    self.assertEqual(event.data, (32, data))
                    self.assertEqual(call.kwargs["event_mask"], X.SubstructureRedirectMask | X.SubstructureNotifyMask)

    def test_gap_overlap_and_drag_do_not_open_menu(self):
        self.click(90, button=1)
        self.click(90, button=2)
        self.click(195)  # Exact right edge, in the gap between tasks.
        self.click(200, y=31)
        self.click(90, release=220)
        self.click(196, release=90)
        self.task(5, "重叠", 280)
        self.click(290)
        self.popup.assert_not_called()
        self.root.send_event.assert_not_called()

    def test_target_moves_or_disappears_before_confirmation(self):
        self.click(220)
        close = self.popup.call_args.args[-1]
        self.task(3, "终端", 500)
        self.task(5, "替代窗口", 200)
        close(6789)
        self.click(520)
        del self.clients[3]
        self.popup.call_args.args[-1](6790)
        self.root.send_event.assert_not_called()

    def test_panel_recreated_with_same_window_id_on_resize(self):
        self.panel.grab_button.assert_called_once()
        self.panel.grab_button.reset_mock()
        self.menu.handle(SimpleNamespace(type=X.PropertyNotify, atom=self.menu.clients))
        self.panel.grab_button.assert_called_once()
        self.click(210)
        self.popup.assert_called_once()
