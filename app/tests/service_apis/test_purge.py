import os
import time
from pathlib import Path

from app.services import purge


def _touch(p: Path, age_hours: float) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")
    t = time.time() - age_hours * 3600
    os.utime(p, (t, t))


def test_delete_file_only_inside_root(tmp_path):
    root = tmp_path / "uploads"
    f = root / "1" / "a.jpg"
    outside = tmp_path / "other.jpg"
    _touch(f, 0)
    _touch(outside, 0)
    assert purge.delete_file(str(f), root) is True and not f.exists()
    assert purge.delete_file(str(outside), root) is False and outside.exists()


def test_delete_file_blocks_parent_traversal(tmp_path):
    root = tmp_path / "uploads"
    root.mkdir()
    outside = tmp_path / "other.jpg"
    _touch(outside, 0)
    assert purge.delete_file(str(root / ".." / "other.jpg"), root) is False
    assert outside.exists()


def test_find_orphans_returns_only_old_unknown_files(tmp_path):
    root = tmp_path / "uploads"
    old_orphan = root / "1" / "old.jpg"
    old_known = root / "1" / "known.jpg"
    new_orphan = root / "1" / "new.jpg"
    _touch(old_orphan, 30)
    _touch(old_known, 30)
    _touch(new_orphan, 1)
    assert purge.find_orphans(root, {str(old_known.resolve())}) == [old_orphan]


def test_find_orphans_missing_root(tmp_path):
    assert purge.find_orphans(tmp_path / "none", set()) == []
