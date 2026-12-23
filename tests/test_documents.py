"""Check desktop text documents without launching a graphical session."""
from pathlib import Path
from stat import S_IMODE
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    from src import desktop
except (ImportError, ValueError):
    desktop = None


@unittest.skipIf(desktop is None, "Requires GTK 3 and PyGObject")
class DocumentTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.directory = self.root / "documents"
        self.directory.mkdir()

    def test_create_empty_private_text_files(self):
        for name, stem in (("工作 记录", "工作 记录"), ("notes.txt", "notes"), ("TODO.TXT", "TODO")):
            with self.subTest(name=name):
                path = desktop.create_document(self.directory, name)
                self.assertEqual(path.parent, self.directory)
                self.assertEqual(path.stem, stem)
                self.assertEqual(path.suffix.lower(), ".txt")
                self.assertFalse(path.is_symlink())
                self.assertEqual(path.read_bytes(), b"")
                self.assertEqual(S_IMODE(path.stat().st_mode), 0o600)
        self.assertTrue((self.directory / "工作 记录.txt").is_file())

    def test_reject_invalid_names_without_writing_anywhere(self):
        subdir = self.directory / "subdir"
        subdir.mkdir()
        for name in ("", "   ", ".", "..", ".hidden", ".secret.txt", "../outside.txt",
                     "subdir/file", "subdir/../file", str(self.root / "absolute.txt"),
                     "a\nb", "a\tb", "a\x00b", "a\x1fb", "a\x7fb"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                desktop.create_document(self.directory, name)
        self.assertCountEqual(self.root.rglob("*"), [self.directory, subdir])

    def test_existing_document_is_never_truncated(self):
        existing = self.directory / "notes.txt"
        existing.write_bytes(b"original")
        for name in ("notes", "notes.txt"):
            with self.subTest(name=name), self.assertRaises(FileExistsError):
                desktop.create_document(self.directory, name)
        self.assertEqual(existing.read_bytes(), b"original")

    def test_confirmation_cannot_delete_a_replacement(self):
        path = desktop.create_document(self.directory, "notes")
        replacement = self.directory / "new"
        replacement.write_text("updated", encoding="utf-8")

        def replace_before_confirming():
            replacement.replace(path)
            return desktop.Gtk.ResponseType.OK

        with patch.object(desktop.Gtk, "MessageDialog") as dialog, patch.object(desktop, "warn") as warn:
            dialog.return_value.run.side_effect = replace_before_confirming
            desktop.delete_document(None, path)
            warn.assert_called_once()
        self.assertEqual(path.read_text(encoding="utf-8"), "updated")

    def test_refuse_existing_and_dangling_symlinks(self):
        target = self.root / "outside.txt"
        target.write_bytes(b"private")
        missing = self.root / "missing.txt"
        for name, destination in (("link.txt", target), ("dangling.txt", missing)):
            link = self.directory / name
            link.symlink_to(destination)
            with self.subTest(name=name), self.assertRaises(FileExistsError):
                desktop.create_document(self.directory, name)
            self.assertTrue(link.is_symlink())
        self.assertEqual(target.read_bytes(), b"private")
        self.assertFalse(missing.exists())

    def test_list_only_visible_regular_text_files_in_this_directory(self):
        expected = ["工作 记录.txt", "TODO.TXT", "notes.v2.txt"]
        for name in [*expected, ".hidden.txt", "notes.txt~", "draft.txt.tmp", "other.md", "txt"]:
            (self.directory / name).touch()
        subdir = self.directory / "folder.txt"
        subdir.mkdir()
        (subdir / "nested.txt").touch()
        (self.directory / "link.txt").symlink_to(self.directory / expected[0])
        (self.directory / "missing.txt").symlink_to(self.root / "absent")
        self.assertCountEqual(desktop.document_names(self.directory), expected)
