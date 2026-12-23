"""Offline tests of the unprivileged profile cleanup services."""
import io
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, call, patch

if os.name == "nt":
    # Socket tests use a simulated Linux peer, including its user database.
    with patch.dict(sys.modules, pwd=Mock()):
        from src import profiles
else:
    from src import profiles


class ProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = self.root / "state"
        self.state.mkdir()
        self.other = self.root / "other"
        self.other.mkdir()
        self.keep = self.other / "keep"
        self.keep.write_bytes(b"private")

    def test_refuse_unsafe_rmtree(self):
        with patch.object(shutil.rmtree, "avoids_symlink_attacks", False):
            with self.assertRaises(OSError):
                profiles.clear_contents(self.other)
        self.assertEqual(self.keep.read_bytes(), b"private")

    @unittest.skipUnless(shutil.rmtree.avoids_symlink_attacks, "Requires safe rmtree")
    def test_clear_preserves_root_and_never_follows_links(self):
        nested = self.state / "profile" / "cache"
        nested.mkdir(parents=True)
        (nested / "data").write_bytes(b"cache")
        (self.state / ".hidden").touch()
        (self.state / "directory").symlink_to(self.other)
        (self.state / "file").symlink_to(self.keep)
        (self.state / "dangling").symlink_to(self.root / "missing")
        (nested / "outside").symlink_to(self.other)
        profiles.clear_contents(self.state)
        self.assertEqual(list(self.state.iterdir()), [])
        self.assertEqual(self.keep.read_bytes(), b"private")

    @unittest.skipUnless(shutil.rmtree.avoids_symlink_attacks, "Requires safe rmtree")
    def test_reject_link_as_profile_root(self):
        link = self.root / "profile"
        link.symlink_to(self.other)
        with self.assertRaises(OSError):
            profiles.clear_contents(link)
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.keep.read_bytes(), b"private")

    @unittest.skipUnless(shutil.rmtree.avoids_symlink_attacks, "Requires safe rmtree")
    def test_telegram_only_clears_its_profile_and_known_runtime_entries(self):
        run = self.root / "run"
        run.mkdir()
        (run / "open").touch()
        (run / "keep").touch()
        (run / "runtime").mkdir()
        (run / "data").symlink_to(self.other)
        (run / "temporary").mkdir()
        (self.state / "tdata").mkdir()
        with (patch.multiple(profiles, TELEGRAM_RUN=run, TELEGRAM_STATE=self.state,
                             BROWSER_STATE=self.other),
              patch.dict(os.environ, TELEGRAM="no"),
              patch.object(profiles.signal, "signal"),
              patch.object(profiles.subprocess, "Popen") as spawn,
              patch.object(profiles, "serve", side_effect=lambda directory, clear: clear())):
            profiles.telegram()
        spawn.assert_not_called()
        self.assertEqual(list(run.iterdir()), [run / "keep"])
        self.assertEqual(list(self.state.iterdir()), [])
        self.assertEqual(self.keep.read_bytes(), b"private")


class ProfileSocketTests(unittest.TestCase):
    def request(self, command, uid=1234, *, dual=False, allow_reset=True, failure=None):
        events = Mock()
        events.clear.side_effect = events.chrome.side_effect = events.both.side_effect = failure
        options = {"chrome": events.chrome, "both": events.both} if dual else {}
        client = MagicMock()
        client.getsockopt.return_value = struct.pack("3i", 42, uid, 5678)
        client.makefile.return_value = io.BytesIO(command)
        client.sendall = events.reply
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(profiles, "pwd") as users,
              patch.object(profiles, "socket") as sockets):
            users.getpwnam.return_value.pw_uid = 1234
            path = Path(tmp) / "clear.sock"
            server = sockets.socket.return_value.__enter__.return_value
            server.bind.side_effect = lambda address: path.touch()
            server.accept.side_effect = [(client, None), StopIteration]
            with self.assertRaises(StopIteration):
                profiles.serve(Path(tmp), events.clear, events.reset if allow_reset else None, **options)
            users.getpwnam.assert_called_once_with("dchrome-web")
            sockets.socket.assert_called_once_with(sockets.AF_UNIX, sockets.SOCK_STREAM)
            server.bind.assert_called_once_with(str(path))
            client.getsockopt.assert_called_once_with(
                sockets.SOL_SOCKET, sockets.SO_PEERCRED, struct.calcsize("3i"))
        return events.mock_calls

    def test_clear_and_reset_order(self):
        self.assertEqual(self.request(b"clear\n"), [call.clear(), call.reply(b"ok\n")])
        self.assertEqual(self.request(b"reset\n"), [call.clear(), call.reply(b"ok\n"), call.reset()])

    def test_dual_browser_commands_are_independent(self):
        for command, expected in ((b"clear\n", call.clear()), (b"chrome\n", call.chrome()),
                                  (b"both\n", call.both())):
            with self.subTest(command=command):
                self.assertEqual(self.request(command, dual=True), [expected, call.reply(b"ok\n")])
        self.assertEqual(self.request(b"reset\n", dual=True), [call.both(), call.reply(b"ok\n"), call.reset()])

    def test_telegram_rejects_browser_only_commands(self):
        for command in (b"chrome\n", b"both\n", b"reset\n"):
            with self.subTest(command=command):
                self.assertEqual(self.request(command, allow_reset=False), [])
        self.assertEqual(self.request(b"clear\n", allow_reset=False), [call.clear(), call.reply(b"ok\n")])

    def test_reject_other_users_and_unrecognized_requests(self):
        for uid in (0, 1235):
            for command in (b"clear\n", b"chrome\n", b"both\n", b"reset\n"):
                with self.subTest(uid=uid, command=command):
                    self.assertEqual(self.request(command, uid, dual=True), [])
        for command in (b"", b"clear", b"CLEAR\n", b"clear /tmp\n", b"reset!\n", b"all\n",
                        b"chrome", b"chrome!\n", b"both \n"):
            with self.subTest(command=command):
                self.assertEqual(self.request(command, dual=True), [])

    def test_failed_clear_neither_acknowledges_nor_restarts(self):
        self.assertEqual(self.request(b"reset\n", failure=OSError()), [call.clear()])
        self.assertEqual(self.request(b"reset\n", dual=True, failure=OSError()), [call.both()])
        self.assertEqual(self.request(b"chrome\n", dual=True, failure=OSError()), [call.chrome()])
