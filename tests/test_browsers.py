"""Exercise browser.sh with fake clients, filesystem commands and WARP."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "src" / "browser.sh"
BASH = shutil.which("bash")
CLIENTS = {
    "chromium": ("chromium", "browser", "131"),
    "chrome": ("google-chrome-stable", "chrome", "145"),
}


@unittest.skipUnless(BASH, "Requires Bash")
class BrowserTests(unittest.TestCase):
    def launch(self, *args, persist="no", ua="native", warp="no", verify=0, status=0):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def fake(name, body):
                path = root / name
                path.write_text("#!/bin/sh\nset -eu\n" + body + "\n", encoding="utf-8", newline="\n")
                path.chmod(0o700)

            # Only our fakes are on PATH. Even absolute profile names are just
            # logged arguments, never directories created or deleted on the host.
            fake("mkdir", 'echo "mkdir $*" >>events')
            fake("rm", 'echo "rm $*" >>events')
            fake("env", """
[ "$1" = -u ] && [ "$2" = NOTIFY_SOCKET ] || exit 1
shift 2
case "$1" in
    chromium|google-chrome-stable) exec "$@" ;;
    *) exit 1 ;;
esac
""")
            fake("bash", 'echo "bash $*" >>events; exit "$VERIFY_STATUS"')
            for program, _, major in CLIENTS.values():
                fake(program, f"""
if [ "$*" = --version ]; then
    echo "version {program}" >>events
    echo "{program} {major}.2.3.4"
    exit 0
fi
echo "start {program} $HOME" >>events
printf '%s\\n' "$@" >arguments
""")
            env = {"PATH": ".", "HOME": "/session", "UA": ua, "WARP": warp,
                   "VERIFY_STATUS": str(verify)}
            if persist is not None:
                env["CHROME_PERSIST"] = persist
            result = subprocess.run([BASH, SCRIPT, *args], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, status, result.stderr)

            def lines(name):
                path = root / name
                return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

            return lines("events"), lines("arguments")

    def test_original_no_argument_launcher_and_missing_settings(self):
        events, flags = self.launch(persist=None)
        self.assertIn("start chromium /session/temporary-browser", events)
        self.assertIn("--incognito", flags)

    def test_reject_unknown_browser_before_starting_any_client(self):
        for name in ("", "unknown", "--version"):
            with self.subTest(browser=name):
                events, flags = self.launch(name, status=1)
                self.assertFalse(events)
                self.assertFalse(flags)

    def test_isolated_profiles_privacy_and_extension(self):
        for name, (program, suffix, _) in CLIENTS.items():
            for persist in ("yes", "no", "private"):
                with self.subTest(browser=name, persist=persist):
                    events, flags = self.launch(name, persist=persist)
                    if persist == "yes":
                        home = "/var/lib/debian-chrome-" + ("google" if name == "chrome" else "browser")
                        self.assertIn(f"mkdir -p {home}/Downloads", events)
                        self.assertFalse(any(e.startswith("rm ") for e in events))
                    else:
                        home = f"/session/temporary-{suffix}"
                        self.assertIn(f"mkdir -p {home}", events)
                        self.assertEqual(events[-1], f"rm -rf -- {home}")
                    self.assertIn(f"start {program} {home}", events)
                    self.assertFalse(any(e.startswith("version ") for e in events))
                    self.assertIn(f"--user-data-dir={home}/profile", flags)
                    self.assertEqual("--incognito" in flags, persist == "private")
                    self.assertFalse(any(f.startswith("--user-agent=") for f in flags))
                    self.assertIn("--no-proxy-server", flags)
                    extensions = [f for f in flags if f.startswith("--load-extension")]
                    expected = ["--load-extension=/usr/local/lib/debian-chrome/extension"]
                    self.assertEqual(extensions, expected if name == "chromium" else [])

    def test_ua_uses_selected_client_version(self):
        for name, (program, _, major) in CLIENTS.items():
            for ua, platform in (("windows", "Windows NT 10.0"), ("macos", "Macintosh"),
                                 ("linux", "X11; Linux")):
                with self.subTest(browser=name, ua=ua):
                    events, flags = self.launch(name, ua=ua)
                    self.assertIn(f"version {program}", events)
                    agent, = [f for f in flags if f.startswith("--user-agent=")]
                    self.assertIn(platform, agent)
                    self.assertIn(f"Chrome/{major}.0.0.0", agent)

    def test_warp_requires_successful_verification_before_launch(self):
        check = "bash /usr/local/lib/debian-chrome/warp.sh verify"
        for name, (program, suffix, _) in CLIENTS.items():
            with self.subTest(browser=name):
                events, flags = self.launch(name, warp="yes", verify=1, status=42)
                self.assertIn(check, events)
                self.assertFalse(any(e.startswith("start ") for e in events))
                self.assertFalse(flags)
                self.assertEqual(events[-1], f"rm -rf -- /session/temporary-{suffix}")
                events, flags = self.launch(name, warp="yes")
                start = f"start {program} /session/temporary-{suffix}"
                self.assertLess(events.index(check), events.index(start))
                self.assertIn("--proxy-server=socks5://127.0.0.1:40000", flags)
                self.assertNotIn("--no-proxy-server", flags)
