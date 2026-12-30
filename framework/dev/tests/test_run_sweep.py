#!/usr/bin/env python3
"""Offline tests of the run/ sweep in daily_log.py. Run after changing it."""
import os
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import build_context_map
import daily_log


class Sweep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saved = daily_log.RUN_DIR, daily_log.OPEN_SWEEP
        daily_log.RUN_DIR, daily_log.OPEN_SWEEP = root / "run", root / "open.json"
        self.root = root
        self.run_dir = daily_log.RUN_DIR
        self.run_dir.mkdir()

    def tearDown(self):
        daily_log.RUN_DIR, daily_log.OPEN_SWEEP = self.saved
        self.tmp.cleanup()

    def make(self, name, days):
        folder = self.run_dir / name
        folder.mkdir()
        (folder / "f").write_text("x")
        then = time.time() - days * 86400
        for p in (folder / "f", folder):
            os.utime(p, (then, then))
        return folder

    def names(self):
        return [p.name for p, _ in daily_log.stale_runs()]

    def sweep(self, delete):
        with redirect_stdout(StringIO()):
            daily_log.cmd_sweep(delete)

    def test_only_old_entries_are_listed_and_listing_deletes_nothing(self):
        old, new = self.make("old", 90), self.make("new", 5)
        self.assertEqual(self.names(), ["old"])
        self.sweep(False)
        self.assertTrue(old.exists() and new.exists())
        self.sweep(True)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())

    def test_a_fresh_file_inside_keeps_an_old_folder(self):
        folder = self.make("old", 90)
        (folder / "f").write_text("y")
        self.assertEqual(self.names(), [])

    def test_the_open_sweeps_folder_is_kept(self):
        self.make("sweep-board-2026-01-01", 90)
        daily_log.OPEN_SWEEP.write_text('{"sweep_id": "board-2026-01-01"}')
        self.assertEqual(self.names(), [])

    def test_an_unreadable_open_marker_lists_nothing(self):
        self.make("old", 90)
        daily_log.OPEN_SWEEP.write_text("not json")
        self.assertEqual(self.names(), [])

    def test_the_open_sweeps_file_deeper_inside_keeps_the_folder(self):
        folder = self.make("harvest", 90)
        then = time.time() - 90 * 86400
        (folder / "x_board-2026-01-01_p1.json").write_text("x")
        os.utime(folder / "x_board-2026-01-01_p1.json", (then, then))
        os.utime(folder, (then, then))
        daily_log.OPEN_SWEEP.write_text('{"sweep_id": "board-2026-01-01"}')
        self.assertEqual(self.names(), [])

    def test_a_damaged_marker_lists_nothing(self):
        self.make("old", 90)
        for text in ('{"sweep_id": null}', '{"sweep_id": ""}', '{"sweep_id": []}', "{}", ""):
            daily_log.OPEN_SWEEP.write_text(text)
            self.assertEqual(self.names(), [], text)
        daily_log.OPEN_SWEEP.unlink()
        os.symlink(self.root / "gone", daily_log.OPEN_SWEEP)
        self.assertEqual(self.names(), [])

    def test_the_working_folders_ignore_themselves_and_survive_a_sweep(self):
        build_context_map.ignore_working_folders(self.root)
        marker = self.run_dir / ".gitignore"
        self.assertEqual(marker.read_text(), "*\n")
        os.utime(marker, (0, 0))
        self.sweep(True)
        self.assertTrue(marker.exists())

    def test_a_link_out_of_run_is_never_followed(self):
        outside = self.root / "keep"
        outside.mkdir()
        (outside / "f").write_text("x")
        os.symlink(outside, self.run_dir / "link")
        folder = self.make("old", 90)
        os.symlink(outside, folder / "inner")
        then = time.time() - 90 * 86400
        os.utime(folder / "inner", (then, then), follow_symlinks=False)
        os.utime(folder, (then, then))
        self.sweep(True)
        self.assertTrue((outside / "f").exists())
        self.assertTrue((self.run_dir / "link").is_symlink())


if __name__ == "__main__":
    unittest.main()
