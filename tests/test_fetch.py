"""Offline tests for the GitHub updater. No downloaded script is executed."""
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src import fetch


SCRIPT = """#!/bin/bash
# debian-chrome · https://github.com/agueda3/debian-chrome
# debian-chrome-update: 1
cat <<'HELP'
  sudo bash install.sh --update    更新程序
HELP
""".encode("utf-8")


def payload(script=SCRIPT, **changes):
    item = {
        "type": "file", "path": "install.sh", "name": "install.sh",
        "encoding": "base64", "size": len(script),
        "content": base64.encodebytes(script).decode("ascii"),
        "sha": hashlib.sha1(b"blob %d\0%s" % (len(script), script), usedforsecurity=False).hexdigest(),
        "download_url": "https://invalid.example/ignored",
    }
    item.update(changes)
    return json.dumps(item).encode("utf-8")


class FetchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.target = Path(directory.name) / "install.sh"
        self.args = [str(self.target)]
        self.https = self.enterContext(patch.object(fetch, "HTTPSConnection"))
        self.client = self.https.return_value
        self.response = self.client.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.response.read.return_value = payload()

    def rejected(self):
        with self.assertRaises(SystemExit) as error:
            fetch.main(self.args)
        self.assertTrue(str(error.exception))
        self.assertNotIn("UNTRUSTED", str(error.exception))
        self.assertEqual(list(self.target.parent.iterdir()), [])

    def test_fixed_endpoint_and_complete_file(self):
        fetch.main(self.args)
        self.https.assert_called_once_with("api.github.com", timeout=15)
        self.client.request.assert_called_once()
        call = self.client.request.call_args
        self.assertEqual(call.args, ("GET", "/repos/agueda3/debian-chrome/contents/install.sh?ref=main"))
        self.assertNotIn("authorization", {key.lower() for key in call.kwargs["headers"]})
        self.response.read.assert_called_once_with(fetch.MAX_RESPONSE + 1)
        self.assertEqual(self.target.read_bytes(), SCRIPT)
        if os.name == "posix":
            self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)

    def test_reject_redirects_and_http_errors_without_reading(self):
        for status in (206, 301, 302, 307, 308, 403, 404, 429, 500):
            with self.subTest(status=status):
                self.response.status = status
                self.rejected()
        self.response.read.assert_not_called()

    def test_no_external_error_details(self):
        for error in (TimeoutError, OSError, fetch.HTTPException):
            with self.subTest(error=error):
                self.response.read.side_effect = error("UNTRUSTED")
                self.rejected()

    def test_reject_invalid_and_oversize_response(self):
        for raw in (b"not JSON", b"[]", b"{}", b"\xff", payload() + b" " * fetch.MAX_RESPONSE):
            with self.subTest(size=len(raw)):
                self.response.read.return_value = raw
                self.rejected()

    def test_reject_bad_metadata_encoding_or_integrity(self):
        encoded = base64.b64encode(SCRIPT).decode("ascii")
        for change in (
            {"type": "symlink"}, {"path": "other/install.sh"}, {"encoding": "none"},
            {"size": True}, {"size": float(len(SCRIPT))}, {"size": len(SCRIPT) + 1},
            {"size": fetch.MAX_FILE + 1}, {"content": None}, {"content": " " + encoded},
            {"content": encoded + "!"}, {"content": encoded[:-1]}, {"sha": None},
            {"sha": hashlib.sha1(SCRIPT, usedforsecurity=False).hexdigest()},
        ):
            with self.subTest(change=change):
                self.response.read.return_value = payload(**change)
                self.rejected()

    def test_reject_wrong_project_or_unsupported_update(self):
        for script in (
            SCRIPT.replace(b"#!/bin/bash", b"#!/bin/sh"),
            SCRIPT.replace(b"agueda3", b"UNTRUSTED"),
            SCRIPT.replace(b"update: 1", b"update: 10"),
            SCRIPT.replace(b"--update ", b"--update-menu "),
            SCRIPT + b"\0",
        ):
            with self.subTest(script=script):
                self.response.read.return_value = payload(script)
                self.rejected()

    def test_require_one_absolute_output(self):
        for args in ([], ["relative.sh"], self.args * 2):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                fetch.main(args)
        self.https.assert_not_called()

    def test_do_not_replace_an_existing_file(self):
        self.target.write_bytes(b"original")
        with self.assertRaises(SystemExit):
            fetch.main(self.args)
        self.assertEqual(self.target.read_bytes(), b"original")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
