#!/usr/bin/env python3
"""Tests of a stranger's first day: set up, open, build, close, in a fresh copy of the public half.

Copies the public files git tracks (or would add) to a temporary folder, so nothing
passes only because THIS machine has a developed private/ folder. That is how 41
lint errors and a missing-package crash stayed invisible here and met every new user.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
IDENTITY = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}


class NewUser(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "kit"
        names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                               cwd=REPO, check=True, capture_output=True, text=True).stdout.split("\0")
        for name in filter(None, names):
            if (REPO / name).is_file():
                (self.root / name).parent.mkdir(parents=True, exist_ok=True)
                (self.root / name).write_bytes((REPO / name).read_bytes())
        self.env = {**os.environ, **IDENTITY, "GIT_CONFIG_GLOBAL": os.devnull}
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "public change with no changelog entry"]):
            subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_py(self, script, *args, **env):
        r = subprocess.run([sys.executable, str(self.root / script), *args], cwd=self.root,
                           env={**self.env, **env}, capture_output=True, text=True)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout + r.stderr

    def without(self, *packages):
        """An environment in which these packages cannot be imported."""
        # One folder per set: Python reuses a cached module whose size and second match.
        d = Path(self.tmp.name) / ("blocked-" + "-".join(packages))
        d.mkdir(exist_ok=True)
        (d / "sitecustomize.py").write_text(
            "import sys\nclass B:\n    def find_spec(self, name, path=None, target=None):\n"
            f"        if name.split('.')[0] in {packages!r}:\n"
            "            raise ModuleNotFoundError(f'No module named {name!r}', name=name)\n"
            "sys.meta_path.insert(0, B())\n")
        return {"PYTHONPATH": str(d)}

    def test_the_first_day_runs_and_lint_is_clean(self):
        code, out = self.run_py("framework/scripts/bootstrap.py")
        self.assertEqual(code, 0, out)
        code, out = self.run_py("framework/dev/scripts/lint_skills.py")
        self.assertEqual(code, 0, out)
        for step in (["private/scripts/daily_log.py", "open"], ["private/resume/build_resume.py"],
                     ["private/scripts/daily_log.py", "close"]):
            code, out = self.run_py(*step)
            self.assertEqual(code, 0, out)
        self.assertNotIn("ERROR", out)
        self.assertNotIn("check_changelog", out)
        self.assertNotIn("leak_scan", out)
        self.assertNotIn("never run", out)
        code, out = self.run_py("framework/scripts/bootstrap.py", "--check")
        self.assertIn("base_salary_floor_usd is blank", out)
        self.assertIn("constraints.remote is blank", out)
        self.assertIn("authorized_to_work_us is blank", out)
        seeded = (self.root / "private/data/open_threads.md").read_text()
        self.assertLess(seeded.index("TERMS_AND_PRIVACY.md"), seeded.index("`profile.yml`"))
        profile = self.root / "private/profile.yml"
        profile.write_text(profile.read_text().replace("requires_sponsorship: ", "requires_sponsorship: false "))
        self.assertNotIn("requires_sponsorship", self.run_py("framework/scripts/bootstrap.py", "--check")[1])
        self.assertIn("experience_summary.md is still the blank template", out)

    def test_starting_a_sweep_says_what_to_tell_the_user(self):
        self.run_py("framework/scripts/bootstrap.py")
        for board, expected in (("Built-In", "builtin.com/community-terms-of-use"),
                                ("linkedin metro", "linkedin.com/legal/user-agreement"),
                                ("nowhere", "find the current terms page")):
            code, out = self.run_py("private/scripts/sweep.py", "start", board)
            self.assertEqual(code, 0, out)
            self.assertIn("TELL THE USER", out)
            self.assertIn(expected, out)
            self.run_py("private/scripts/sweep.py", "end")

    def test_only_an_admin_is_shown_the_changelog_check(self):
        self.run_py("framework/scripts/bootstrap.py")
        profile = self.root / "private/profile.yml"
        blank = profile.read_text()
        for role, shown in (("contributor", False), ("admin", True)):
            profile.write_text(blank.replace("role: user ", f"role: {role} "))
            _, out = self.run_py("private/scripts/daily_log.py", "close")
            self.assertEqual("check_changelog" in out, shown, (role, out))

    def test_the_first_day_works_without_the_upkeep_folder(self):
        shutil.rmtree(self.root / "framework/dev")
        for script, *args in (("framework/scripts/bootstrap.py",), ("private/scripts/daily_log.py", "open"),
                              ("private/scripts/sweep.py", "start", "linkedin"), ("private/scripts/sweep.py", "end"),
                              ("private/scripts/daily_log.py", "close"), ("framework/scripts/check_skills.py",)):
            code, out = self.run_py(script, *args)
            self.assertEqual(code, 0, (script, args, out))
            self.assertNotIn("framework/dev", out)
            self.assertNotIn("Traceback", out)

    def test_a_user_is_not_shown_upkeep_and_an_admin_is(self):
        self.run_py("framework/scripts/bootstrap.py")
        profile = self.root / "private/profile.yml"
        blank = profile.read_text()
        for role, shown in (("user", False), ("contributor", True), ("admin", True)):
            profile.write_text(blank.replace("role: user ", f"role: {role} "))
            self.run_py("private/scripts/daily_log.py", "open")
            index = (self.root / "private/.cache/context_map.md").read_text()
            self.assertEqual("framework/dev/CLAUDE.md" in index, shown, role)
            self.assertNotIn("ripple", index.lower())
            self.assertEqual((self.root / "private/.cache/dev_map.md").exists(), shown, role)

    def test_a_broken_skill_of_the_users_own_is_reported_at_close(self):
        self.run_py("framework/scripts/bootstrap.py")
        self.run_py("private/scripts/daily_log.py", "open")
        (self.root / "private/skills/mine.md").write_text("# Mine\n\nNo header.\n")
        _, out = self.run_py("private/scripts/daily_log.py", "close")
        self.assertIn("private/skills/mine.md", out)

    def test_update_refreshes_an_old_copy_and_leaves_an_edited_one(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True)
        kit, edited = self.root / "framework/scripts/sweep.py", self.root / "private/scripts/backlog.py"
        self.run_py("framework/scripts/bootstrap.py")
        kit.write_text(kit.read_text() + "# newer\n")
        git("commit", "-qam", "new")
        edited.write_text(edited.read_text() + "# mine\n")
        _, out = self.run_py("private/scripts/daily_log.py", "open")
        self.assertIn("1 installed script(s) are older", out)
        self.assertNotIn("backlog.py", out)     # edited on purpose: not nagged about daily
        code, out = self.run_py("framework/scripts/bootstrap.py", "--update")
        self.assertEqual(code, 1, out)
        self.assertEqual((self.root / "private/scripts/sweep.py").read_bytes(), kit.read_bytes())
        self.assertIn("LEFT ALONE: private/scripts/backlog.py", out)
        self.assertTrue(edited.read_text().endswith("# mine\n"))

    def test_update_knows_its_own_copy_when_the_commit_is_gone(self):
        self.run_py("framework/scripts/bootstrap.py")
        kit = self.root / "framework/scripts/sweep.py"
        for edit in ("# one\n", "# two\n"):        # neither is ever committed
            kit.write_text(kit.read_text() + edit)
            code, out = self.run_py("framework/scripts/bootstrap.py", "--update")
            self.assertEqual(code, 0, out)
            self.assertEqual((self.root / "private/scripts/sweep.py").read_bytes(), kit.read_bytes())

    def test_a_user_is_warned_of_personal_data_in_the_public_half(self):
        self.run_py("framework/scripts/bootstrap.py")
        self.run_py("private/scripts/daily_log.py", "open")
        skill = self.root / "framework/skills/term-review.md"
        skill.write_text(skill.read_text() + "\nCall " + "555-" + "867-" + "5309 about it.\n")
        _, out = self.run_py("private/scripts/daily_log.py", "close")
        self.assertIn("term-review.md", out)

    def test_nothing_is_skipped_for_an_admin_without_the_upkeep_folder(self):
        self.run_py("framework/scripts/bootstrap.py")
        shutil.rmtree(self.root / "framework/dev")
        profile = self.root / "private/profile.yml"
        profile.write_text(profile.read_text().replace("role: user ", "role: admin "))
        self.run_py("private/scripts/daily_log.py", "open")
        (self.root / "private/skills/mine.md").write_text("# Mine\n\nNo header.\n")
        _, out = self.run_py("private/scripts/daily_log.py", "close")
        self.assertIn("private/skills/mine.md", out)

    def test_a_missing_package_stops_setup_before_anything_is_made(self):
        code, out = self.run_py("framework/scripts/bootstrap.py", **self.without("yaml"))
        self.assertEqual(code, 1)
        self.assertIn("PyYAML is not installed", out)
        self.assertFalse((self.root / "private").exists())

    def test_tools_name_the_missing_package_instead_of_crashing(self):
        self.run_py("framework/scripts/bootstrap.py")
        code, out = self.run_py("private/scripts/daily_log.py", "open", **self.without("yaml"))
        self.assertEqual(code, 1)
        self.assertIn("bootstrap.py --check", out)
        self.assertFalse((self.root / "private/temp/today.md").exists())
        code, out = self.run_py("private/resume/build_resume.py", **self.without("docx"))
        self.assertEqual(code, 1)
        self.assertIn("docx is not installed", out)

    def test_close_without_a_git_identity_changes_nothing(self):
        self.run_py("framework/scripts/bootstrap.py")
        self.run_py("private/scripts/daily_log.py", "open")
        blank = {k: "" for k in IDENTITY}
        code, out = self.run_py("private/scripts/daily_log.py", "close", **blank, GIT_CONFIG_NOSYSTEM="1",
                                GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="user.useConfigOnly",
                                GIT_CONFIG_VALUE_0="true")
        self.assertEqual(code, 1, out)
        self.assertIn("git does not know who you are", out)
        self.assertTrue((self.root / "private/temp/today.md").exists())

    def test_a_reference_declared_nowhere_is_still_an_error(self):
        skill = self.root / "framework/skills/term-review.md"
        skill.write_text(skill.read_text() + "\nSee `private/data/no_such_file.md` and `skills/boards/nope.md`.\n")
        code, out = self.run_py("framework/dev/scripts/lint_skills.py")
        self.assertEqual(code, 1)
        self.assertIn("no_such_file.md", out)
        self.assertIn("nope.md", out)


if __name__ == "__main__":
    unittest.main()
