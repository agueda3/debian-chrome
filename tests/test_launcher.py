"""Exercise concurrent browser launch, relaunch and profile selection without X11."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

# Avoid GTK and system accounts, and do not leave launcher.py's import path behind.
with (patch.object(sys, "path", sys.path.copy()),
      patch.dict(sys.modules, desktop=Mock(), profiles=Mock(BROWSER_STATE=Path("/var/lib/debian-chrome-browser")))):
    from src import launcher


class LauncherTests(unittest.TestCase):
    def setUp(self):
        launcher.browsers.clear()
        self.addCleanup(launcher.browsers.clear)
        launcher.desktop.reset_mock()
        launcher.profiles.reset_mock()

    def test_launch_both_and_reopen_only_the_browser_that_closed(self):
        google, chromium, reopened = Mock(), Mock(), Mock()
        google.poll.return_value = chromium.poll.return_value = None
        with (patch.object(launcher, "activate", return_value=False),
              patch.object(launcher.subprocess, "Popen", side_effect=[google, chromium, reopened]) as spawn):
            launcher.launch("chrome")
            launcher.launch("chromium")
            launcher.launch("chrome")
            self.assertEqual(launcher.browsers, {"chrome": google, "chromium": chromium})
            google.poll.return_value = google.returncode = 0
            self.assertTrue(launcher.check_browser())
            launcher.desktop.warn.assert_not_called()
            self.assertEqual(launcher.browsers, {"chromium": chromium})
            launcher.launch("chrome")
            self.assertEqual(launcher.browsers, {"chrome": reopened, "chromium": chromium})
            self.assertEqual(spawn.call_args_list, [
                call(["/bin/bash", launcher.LIB / "browser.sh", app], start_new_session=True)
                for app in ("chrome", "chromium", "chrome")])

    def test_clear_one_preserves_the_other_process_and_profile(self):
        for target, other, state, temp in [
                ("chrome", "chromium", "google", "chrome"),
                ("chromium", "chrome", "browser", "browser")]:
            with self.subTest(target=target):
                launcher.profiles.reset_mock()
                selected, preserved = Mock(), Mock()
                launcher.browsers.update({target: selected, other: preserved})
                launcher.clear_browser(target)
                self.assertEqual(launcher.browsers, {other: preserved})
                launcher.profiles.stop_group.assert_called_once_with(selected)
                self.assertEqual(launcher.profiles.clear_contents.call_args_list, [
                    call(Path("/var/lib/debian-chrome-" + state)),
                    call(Path.home() / ("temporary-" + temp))])

    def test_activate_uses_the_requested_window_class(self):
        def window_info(args, **kwargs):
            name = b"Google-chrome" if args[2] == b"0x1" else b"Chromium"
            return Mock(stdout=b'WM_CLASS = "' + name +
                        b'"\n_NET_WM_WINDOW_TYPE_NORMAL\n_NET_WM_PID = 12')

        with (patch.object(launcher.subprocess, "check_output", return_value=b"0x1, 0x2"),
              patch.object(launcher.subprocess, "run", side_effect=window_info),
              patch.object(launcher.subprocess, "call", return_value=0) as focus,
              patch.object(launcher.os, "getuid", return_value=100, create=True),
              patch.object(Path, "stat", return_value=Mock(st_uid=100))):
            self.assertTrue(launcher.activate("chrome"))
            self.assertTrue(launcher.activate("chromium"))
            self.assertEqual(focus.call_args_list, [
                call(["xdotool", "windowactivate", xid]) for xid in (b"0x1", b"0x2")])
