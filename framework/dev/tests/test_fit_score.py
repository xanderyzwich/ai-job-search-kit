#!/usr/bin/env python3
"""Offline tests for fit_score.py (how scorer judgements become numbers); run with `python3 -m unittest`.

Every case is built from fictional items. The numbers are worked by hand in the comments so a change to a
constant fails loudly here, and the cases that matter most are the ones that motivated the method: a short
list that cannot reach the top, an empty preferred list that is neither rewarded nor punished, and a
requirement list that matches while the job's core work does not."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
import backlog  # noqa: E402
import fit_score as fs  # noqa: E402


class Items(unittest.TestCase):
    def test_labels_and_legacy(self):
        self.assertEqual(fs.items("+s:a|-s:b|+b:c|-b:d"), [(True, "s"), (False, "s"), (True, "b"), (False, "b")])
        self.assertEqual(fs.items("+plain|-other"), [(True, "s"), (False, "s")])  # legacy: all skills
        self.assertEqual(fs.items("5"), [])                                       # a bare count is not a list
        self.assertEqual(fs.items(""), [])

    def test_an_adjacent_mark_counts_a_fraction(self):
        self.assertEqual(fs.items("~s:a|~b:b"), [(fs.ITEM_ADJACENT, "s"), (fs.ITEM_ADJACENT, "b")])
        self.assertTrue(fs.is_labelled("~s:a"))

    def test_is_labelled(self):
        self.assertTrue(fs.is_labelled("+s:a|-b:b"))
        self.assertFalse(fs.is_labelled("+plain|-other"))
        self.assertFalse(fs.is_labelled("3"))

    def test_a_label_only_counts_at_the_front_of_an_item(self):
        # "+Java: 12 yrs" is a legacy item, and its text starting with a word and a colon is not a label.
        self.assertFalse(fs.is_labelled("+Java: twelve years"))


class Records(unittest.TestCase):
    def test_a_file_holds_one_record_or_a_list(self):
        with tempfile.TemporaryDirectory() as d:
            one, many = os.path.join(d, "one.json"), os.path.join(d, "many.json")
            for path, data in ((one, {"id": "1", "hard_reqs": "+s:a"}), (many, [{"id": "2", "hard_reqs": "-s:a"}])):
                with open(path, "w") as f:
                    json.dump(data, f)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(fs.main([one, many]), 0)
            self.assertIn("2 records", out.getvalue())


class Required(unittest.TestCase):
    def test_empty_list_scores_the_prior(self):
        self.assertAlmostEqual(fs.required_score(""), 70.0)

    def test_short_list_cannot_reach_the_top(self):
        # three skills, all met: (3 + 3*0.7) / (3 + 3) = 0.85
        self.assertAlmostEqual(fs.required_score("+s:a|+s:b|+s:c"), 85.0)

    def test_long_list_feels_the_prior_less(self):
        # twenty skills, all met: (20 + 2.1) / 23 = 0.9609
        self.assertAlmostEqual(fs.required_score("|".join(["+s:x"] * 20)), 96.087, places=2)

    def test_baseline_items_weigh_a_quarter(self):
        # three baselines met: (0.75 + 2.1) / (0.75 + 3) = 0.76, well under the same count of skills
        self.assertAlmostEqual(fs.required_score("+b:a|+b:b|+b:c"), 76.0)

    def test_adjacent_sits_between_met_and_missed(self):
        # one adjacent skill alone: (0.7 + 2.1) / (1 + 3); a met one scores higher, a missed one lower
        self.assertAlmostEqual(fs.required_score("~s:a"), 70.0)
        self.assertGreater(fs.required_score("+s:a"), fs.required_score("~s:a"))
        self.assertGreater(fs.required_score("~s:a"), fs.required_score("-s:a"))

    def test_an_adjacent_baseline_weighs_a_quarter_of_an_adjacent_skill(self):
        self.assertAlmostEqual(fs.required_score("~b:a"), 100 * (0.7 * 0.25 + 2.1) / (0.25 + 3))

    def test_misses_cost_their_weight(self):
        # one skill met, one missed: (1 + 2.1) / (2 + 3) = 0.62
        self.assertAlmostEqual(fs.required_score("+s:a|-s:b"), 62.0)


class Preferred(unittest.TestCase):
    def test_empty_list_adds_nothing(self):
        self.assertAlmostEqual(fs.preferred_adjustment(""), 0.0)
        self.assertAlmostEqual(fs.preferred_adjustment("0"), 0.0)   # a legacy count of zero

    def test_one_met_item_is_a_small_lift(self):
        # (1 + 3*0.4) / (1 + 3) = 0.55; 50 * (0.55 - 0.40) = 7.5
        self.assertAlmostEqual(fs.preferred_adjustment("+s:a"), 7.5)

    def test_one_missed_item_is_a_small_drop(self):
        # (0 + 1.2) / 4 = 0.30; 50 * (0.30 - 0.40) = -5
        self.assertAlmostEqual(fs.preferred_adjustment("-s:a"), -5.0)

    def test_a_lone_preferred_match_does_not_cover_many_misses(self):
        many_misses = "|".join(["-s:x"] * 7)
        covered = fs.tech_fit(many_misses + "|+s:ok", "+s:p")
        self.assertLess(covered, fs.tech_fit("|".join(["+s:x"] * 8), ""))
        self.assertLess(covered, 60)


class Sets(unittest.TestCase):
    def test_no_management_items_means_no_dimension(self):
        self.assertIsNone(fs.mgmt_fit(""))
        self.assertIsNone(fs.mgmt_fit("0"))

    def test_the_minimum_over_the_sets_present(self):
        row = {"hard_reqs": "+s:a|+s:b|+s:c|+s:d", "nice_reqs": "", "mgmt_reqs": "-s:x|-s:y|+s:z"}
        out = fs.score_row(row)
        self.assertLess(out["mgmt_fit"], out["tech_fit"])
        self.assertEqual(out["rank_score"], out["mgmt_fit"])


class Core(unittest.TestCase):
    def test_share_weighted_value(self):
        # 50 met + 30 adjacent + 20 missed = 50 + 21 + 0
        self.assertAlmostEqual(fs.core_score("50:met:build|30:adjacent:lead|20:missed:other"), 71.0)

    def test_a_work_description_may_contain_colons(self):
        self.assertAlmostEqual(fs.core_score("100:met:API work: payments, billing"), 100.0)

    def test_shares_that_do_not_sum_to_100_are_normalised(self):
        self.assertAlmostEqual(fs.core_score("1:met:a|1:missed:b"), 50.0)

    def test_nothing_parseable_is_none(self):
        self.assertIsNone(fs.core_score(""))
        self.assertIsNone(fs.core_score("not a core item"))
        self.assertIsNone(fs.core_score("50:maybe:x"))

    def test_a_matching_list_with_the_wrong_work_ranks_by_the_core(self):
        row = {"hard_reqs": "|".join(["+s:x"] * 10), "nice_reqs": "", "mgmt_reqs": "",
               "core_work": "70:missed:another trade|30:adjacent:shared craft"}
        out = fs.score_row(row)
        self.assertGreater(out["tech_fit"], 90)
        self.assertEqual(out["rank_score"], out["core_score"])
        self.assertLess(out["rank_score"], fs.BAR)


class Rows(unittest.TestCase):
    def test_a_row_with_nothing_has_no_score(self):
        out = fs.score_row({"hard_reqs": "", "core_work": ""})
        self.assertIsNone(out["tech_fit"])
        self.assertIsNone(out["rank_score"])

    def test_a_row_with_no_required_list_ranks_on_the_dimensions_it_has(self):
        out = fs.score_row({"hard_reqs": "", "mgmt_reqs": "", "core_work": "100:met:the work"})
        self.assertIsNone(out["tech_fit"])
        self.assertEqual(out["rank_score"], 100.0)

    def test_skipped_core_items_are_reported(self):
        skipped = []
        fs.core_items("50:met:ok|banana|50:maybe:x|40", skipped)
        self.assertEqual(skipped, ["banana", "50:maybe:x", "40"])

    def test_rank_score_with_only_a_core(self):
        self.assertEqual(fs.rank_score(None, None, 64.0), 64.0)
        self.assertIsNone(fs.rank_score(None, None, None))


class Command(unittest.TestCase):
    def test_the_command_scores_and_joins_a_core_file(self):
        with tempfile.TemporaryDirectory() as d:
            scores = os.path.join(d, "scores.json")
            core = os.path.join(d, "core.json")
            out = os.path.join(d, "rows.csv")
            json.dump([{"id": "1", "company": "Example Co", "title": "Engineer",
                        "hard_reqs": "+s:a|+s:b|+s:c", "nice_reqs": "", "mgmt_reqs": ""}], open(scores, "w"))
            json.dump([{"id": "1", "core_work": "100:met:the work"}], open(core, "w"))
            self.assertEqual(fs.main([scores, "--core", core, "--out", out]), 0)
            text = open(out).read()
            self.assertIn("85.0", text)      # tech_fit and rank_score of three skills met
            self.assertIn("100.0", text)     # core_score

    def test_no_input_prints_the_usage_and_fails(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(fs.main([]), 2)


class Backlog(unittest.TestCase):
    """backlog.py decides which bar a row is held to; daily_log.py reads the same function."""

    def test_a_labelled_row_is_held_to_the_new_bar_with_no_allowance(self):
        r = {"hard_reqs": "+s:a|+s:b", "nice_reqs": "0"}
        self.assertEqual(backlog.row_scale(r), "labelled")
        self.assertEqual(backlog.row_floor(r), (fs.BAR, False))

    def test_a_legacy_row_keeps_the_old_bar_and_the_no_preferred_allowance(self):
        self.assertEqual(backlog.row_scale({"hard_reqs": "+a|-b"}), "legacy")
        self.assertEqual(backlog.row_floor({"hard_reqs": "+a|-b", "nice_reqs": "0"}),
                         (backlog.DEFAULT_MIN - backlog.DEFAULT_MARGIN, True))
        self.assertEqual(backlog.row_floor({"hard_reqs": "4", "nice_reqs": "3"}), (backlog.DEFAULT_MIN, False))

    def test_a_labelled_row_ranks_on_its_core_score_too(self):
        r = {"hard_reqs": "|".join(["+s:x"] * 10), "tech_fit": "95", "core_work": "100:missed:other work"}
        score, dims = backlog.row_score(r)
        self.assertEqual(dims["C"], 0.0)
        self.assertEqual(score, 0.0)

    def test_a_legacy_row_has_no_core_dimension(self):
        score, dims = backlog.row_score({"hard_reqs": "+a|+b", "tech_fit": "110", "core_work": "100:missed:x"})
        self.assertEqual(dims, {"T": 110.0})


if __name__ == "__main__":
    unittest.main()
