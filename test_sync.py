"""Tests for the synchronization logic. Run: python3 -m unittest test_sync"""

import tempfile
import unittest
from pathlib import Path

from thecode import synchronize, validate_paths


def tree(root: Path) -> dict[str, str | None]:
    """Map relative path -> file content (None for directories)."""
    return {
        str(p.relative_to(root)): (None if p.is_dir() else p.read_text())
        for p in sorted(root.rglob("*"))
    }


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.src, self.rep = base / "src", base / "rep"
        self.src.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_copies_new_files_and_dirs(self):
        (self.src / "a.txt").write_text("A")
        (self.src / "sub" / "deep").mkdir(parents=True)
        (self.src / "sub" / "deep" / "b.txt").write_text("B")
        synchronize(self.src, self.rep)
        self.assertEqual(tree(self.src), tree(self.rep))

    def test_updates_changed_file_same_size(self):
        (self.src / "a.txt").write_text("AAAA")
        synchronize(self.src, self.rep)
        (self.src / "a.txt").write_text("BBBB")
        synchronize(self.src, self.rep)
        self.assertEqual((self.rep / "a.txt").read_text(), "BBBB")

    def test_removes_extra_items(self):
        self.rep.mkdir()
        (self.rep / "old.txt").write_text("x")
        (self.rep / "olddir" / "inner").mkdir(parents=True)
        (self.rep / "olddir" / "inner" / "f").write_text("y")
        synchronize(self.src, self.rep)
        self.assertEqual(tree(self.rep), {})

    def test_type_change_file_to_dir(self):
        (self.src / "x").write_text("file")
        synchronize(self.src, self.rep)
        (self.src / "x").unlink()
        (self.src / "x").mkdir()
        (self.src / "x" / "y.txt").write_text("Y")
        synchronize(self.src, self.rep)
        self.assertEqual(tree(self.src), tree(self.rep))

    def test_validate_paths(self):
        self.assertIsNone(validate_paths(self.src, self.rep))
        self.assertIsNotNone(validate_paths(self.src, self.src))
        self.assertIsNotNone(validate_paths(self.src, self.src / "inside"))
        self.assertIsNotNone(validate_paths(self.src / "missing", self.rep))


if __name__ == "__main__":
    unittest.main()
