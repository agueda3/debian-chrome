"""Bundle only tracked application sources, never local credentials, into install.sh."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
FILES = (
    "src/session.sh", "src/desktop.py", "src/launcher.py", "src/browser.sh", "src/tint2rc",
    "src/openbox-3/themerc", "src/openbox-3/iconify.xbm", "src/openbox-3/max.xbm",
    "src/openbox-3/max_toggled.xbm", "src/openbox-3/close.xbm",
    "src/taskmenu.py", "src/downloads.py", "src/terminal.service", "src/terminal.sh", "src/terminal.py",
    "src/telegram.service", "src/telegram.sh",
    "src/ssh.sh", "src/ssh.socket", "src/ssh@.service",
    "src/guard.py", "src/gateway.py", "src/check.py", "src/profiles.py", "src/pinyin.sh",
    "extension/manifest.json", "extension/translate.js",
    "src/update.sh", "src/fetch.py", "src/browsers.sh",
    "src/manage.sh", "src/settings.sh", "src/session.service", "src/gateway.service", "src/warp.sh",
    "web/index.html", "web/style.css", "web/client.js",
)


def build():
    bundle = []
    for name in FILES:
        body = (ROOT / name).read_text(encoding="utf-8").rstrip("\n")
        target = name.removeprefix("src/")
        marker = "DCHROME_" + target.upper().replace(".", "_").replace("/", "_").replace("@", "_AT")
        if marker in body.splitlines():
            raise ValueError(f"Duplicate marker in {name}")
        bundle.append(f"""    cat > "$stage/{target}" <<'{marker}'
{body}
{marker}""")
    template = (ROOT / "src/installer.sh").read_text(encoding="utf-8")
    return template.replace("    # BUNDLE_FILES", "\n".join(bundle)).encode("utf-8")


if __name__ == "__main__":
    artifact = ROOT / "install.sh"
    data = build()
    if sys.argv[1:] == ["--check"]:
        if not artifact.exists() or artifact.read_bytes() != data:
            sys.exit("install.sh is out of date. Run python3 build.py.")
    else:
        artifact.write_bytes(data)
        artifact.chmod(0o755)
