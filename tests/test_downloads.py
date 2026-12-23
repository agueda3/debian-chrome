"""Download manager filesystem tests, independent of GTK and the display."""
from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src import downloads


class ScopeTests(unittest.TestCase):
    def test_only_browser_homes(self):
        self.assertEqual(set(downloads.HOMES), {
            Path("/var/lib/debian-chrome-google"), Path("/var/lib/debian-chrome-browser"),
            Path.home() / "temporary-chrome", Path.home() / "temporary-browser",
        })

    def test_invalid_paths_rejected_before_access(self):
        item = downloads.Download(next(iter(downloads.HOMES)), (), "images.jpeg", (), (), 0, 0)
        invalid = [replace(item, home=Path("/etc"))]
        for name in ("", ".", "..", ".private", "profile", "/etc/passwd", "a/b", "a\nb", "a\x00b"):
            invalid.append(replace(item, name=name))
            invalid.append(replace(item, folders=("Downloads", name)))
        invalid.append(replace(item, folders=("unrelated",)))
        with patch.object(downloads.os, "open") as opened:
            for entry in invalid:
                with self.subTest(entry=entry), self.assertRaises(ValueError):
                    downloads.delete(entry)
            opened.assert_not_called()


@unittest.skipUnless(os.open in os.supports_dir_fd and os.scandir in os.supports_fd,
                     "Requires Linux directory descriptors")
class DownloadTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.homes = {self.root / home.name: label for home, label in downloads.HOMES.items()}
        self.home = self.root / "debian-chrome-google"
        roots = patch.dict(downloads.HOMES, self.homes, clear=True)
        roots.start()
        self.addCleanup(roots.stop)

    def write(self, name, data=b"content"):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def files(self):
        files, incomplete = downloads.scan()
        self.assertFalse(incomplete)
        return files

    def test_delete_one_of_identically_named_files(self):
        for home in self.homes:
            home.mkdir()
            (home / "images.jpeg").write_bytes(b"pic")
        files = self.files()
        self.assertEqual({item.home for item in files}, set(self.homes))
        selected = next(item for item in files if item.home == self.home)
        self.assertEqual(selected.size, 3)
        self.assertEqual(selected.location, self.home)
        downloads.delete(selected)
        self.assertFalse((self.home / "images.jpeg").exists())
        self.assertEqual({item.home for item in self.files()}, set(self.homes) - {self.home})

    def test_only_visible_regular_files_and_download_subdirectories(self):
        target = self.write("Downloads/子目录/笔记 1.txt")
        for name in (".hidden", "profile/Default/Cookies", "other/image.png", "Downloads/.hidden",
                     "Downloads/.cache/data", "Downloads/profile/prefs", "Downloads/a\nb"):
            self.write(name)
        outside = self.root / "other"
        outside.write_bytes(b"private")
        (self.home / "link").symlink_to(outside)
        (self.home / "missing").symlink_to(self.root / "absent")
        (self.home / "Downloads/link").symlink_to(self.home / "profile", target_is_directory=True)
        os.link(outside, self.home / "hardlink")
        os.mkfifo(self.home / "fifo")
        item, = self.files()
        self.assertEqual(item.location / item.name, target)
        downloads.delete(item)
        self.assertFalse(target.exists())
        self.assertTrue(target.parent.is_dir())
        self.assertEqual(outside.read_bytes(), b"private")
        self.assertTrue((self.home / "profile/Default/Cookies").exists())

    def test_reject_replaced_file_and_symlink_after_selection(self):
        path = self.write("images.jpeg")
        item, = self.files()
        self.write("replacement", b"changed").replace(path)
        with self.assertRaises(OSError):
            downloads.delete(item)
        self.assertEqual(path.read_bytes(), b"changed")
        item, = self.files()
        target = path.rename(self.root / "outside")
        path.symlink_to(target)
        with self.assertRaises(OSError):
            downloads.delete(item)
        self.assertTrue(path.is_symlink())
        self.assertEqual(target.read_bytes(), b"changed")

    def test_reject_replaced_ancestor_even_with_same_file_inode(self):
        path = self.write("Downloads/sub/file")
        item, = self.files()
        old = (self.home / "Downloads").rename(self.home / "old")
        (self.home / "Downloads").mkdir()
        (old / "sub").rename(path.parent)
        self.assertEqual(path.stat().st_ino, item.revision[1])
        with self.assertRaises(OSError):
            downloads.delete(item)
        self.assertTrue(path.exists())

    def test_never_follow_replaced_directory_or_home(self):
        path = self.write("Downloads/sub/file")
        item, = self.files()
        for directory in (path.parent, self.home / "Downloads", self.home):
            with self.subTest(directory=directory):
                original = directory.rename(self.root / "moved")
                directory.symlink_to(original, target_is_directory=True)
                self.assertEqual(downloads.scan()[0], [])
                with self.assertRaises(OSError):
                    downloads.delete(item)
                directory.unlink()
                original.rename(directory)
                self.assertTrue(path.exists())
