#!/usr/bin/env python3
"""Tests that run_checks.py finds the shared tests, and an instance's own when it has some."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_checks  # noqa: E402


class ToRun(unittest.TestCase):
    def found(self, *files):
        with tempfile.TemporaryDirectory() as d:
            for f in files:
                (Path(d) / f).parent.mkdir(parents=True, exist_ok=True)
                (Path(d) / f).touch()
            return [p.relative_to(d).as_posix() for p in run_checks.to_run(Path(d))]

    def test_without_private_only_the_shared_checks(self):
        self.assertEqual(self.found("framework/dev/tests/test_a.py"),
                         ["framework/dev/tests/test_a.py", "framework/dev/scripts/lint_skills.py",
                          "framework/dev/scripts/leak_scan.py"])

    def test_an_instances_own_tests_are_found_and_helpers_are_not(self):
        found = self.found("framework/dev/tests/test_a.py", "private/dev/tests/test_b.py", "private/dev/tests/helper.py")
        self.assertIn("private/dev/tests/test_b.py", found)
        self.assertNotIn("private/dev/tests/helper.py", found)


if __name__ == "__main__":
    unittest.main()
