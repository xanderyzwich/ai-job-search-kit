#!/usr/bin/env python3
"""Offline tests of the agent-record and run/ checks. Run after changing lint_skills.py."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lint_skills as lint


class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_a_missing_skill_is_an_error_and_no_skills_is_not(self):
        self.write("framework/agents/a.yml", "skills: [framework/skills/gone.md]\n")
        self.write("framework/agents/b.yml", "skills: []\n")
        errors = lint.check_agents(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("gone.md", errors[0])

    def test_an_overlay_adds_to_lists_and_the_budget_counts_both(self):
        self.write("framework/skills/s.md", "x" * 400)
        self.write("private/data.md", "x" * 400)
        self.write("framework/agents/a.yml", "skills: [framework/skills/s.md]  # note\nbudget_tokens: 150\n")
        self.assertEqual(lint.check_agents(self.root), [])
        self.write("private/agents/a.yml", "reads: [private/data.md]\n")
        self.assertIn("over its budget_tokens", lint.check_agents(self.root)[0])

    def test_a_list_that_is_not_inline_and_a_missing_read_are_errors(self):
        self.write("framework/agents/a.yml", "skills: framework/skills/s.md\n")
        self.write("framework/agents/b.yml", "reads: [private/gone.md]\nbudget_tokens: 5\n")
        errors = lint.check_agents(self.root)
        self.assertEqual(len(errors), 2, errors)

    def test_a_misspelled_key_is_an_error(self):
        self.write("framework/agents/a.yml", "skill: [x.md]\n")
        self.assertIn("unknown key `skill`", lint.check_agents(self.root)[0])

    def test_what_is_and_is_not_a_run_pointer(self):
        page = self.root / "p.md"
        page.write_text("https://ci/actions/run/1234 build/run/test run/SWEEP_ID run/s-YYYY-MM-DD run/*.json\n"
                        "[`run/old/x.md`](../data/x.md)\n")
        self.assertEqual(lint.run_refs(page), [])
        page.write_text("**run/board-2026-01-01** and ../../run/other/x.md\n")
        self.assertEqual([n for _, n in lint.run_refs(page)], ["board-2026-01-01", "other"])

    def test_nothing_resolves_only_because_it_sits_in_run(self):
        self.write("private/run/a/harvest.json", "{}")
        self.assertNotIn("harvest.json", lint._index(self.root)[1])

    def test_run_pointers_error_in_skills_and_only_warn_in_data(self):
        self.write("framework/skills/s.md", "output goes to private/run/<sweep_id>/x.json and run/review-<date>/y.md\n")
        self.assertEqual(lint.check_run_refs(self.root, lint.RUN_DOCS, lint.RUN_FOLDERS), ([], []))
        self.write("framework/skills/s.md", "read `private/run/board-2026-01-01/x.md`\n")
        self.write("private/data/n.md", "from ../run/old-2026-01-01/\n")
        errors, warns = lint.check_run_refs(self.root, lint.RUN_DOCS, lint.RUN_FOLDERS)
        self.assertEqual((len(errors), len(warns)), (1, 1))

    def test_a_shared_skill_names_capabilities_not_tools(self):
        self.write("framework/skills/s.md", "Run `javascript_tool`, then mcp__x__read.\n")
        self.write("framework/adapters/h.md", "`javascript_tool`\n")
        self.write("private/skills/p.md", "`get_page_text`\n")
        errors = lint.check_tool_names(self.root)
        self.assertEqual(len(errors), 2, errors)


if __name__ == "__main__":
    unittest.main()
