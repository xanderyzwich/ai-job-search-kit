#!/usr/bin/env python3
"""Offline tests of score_batches.py (scoring batches and the overlap sample) and of what sweep.py end records."""
import argparse
import json
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import score_batches as sb
import sweep

SID = "board-2026-01-01"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.saved = sb.ROOT, sweep.TRACKER, sweep.SWEEPS, sweep.OPEN_FILE, sweep.RUN_DIR
        priv = self.root / "private"
        sb.ROOT = self.root
        sweep.TRACKER, sweep.SWEEPS = priv / "job_tracker.csv", priv / "sweeps.csv"
        sweep.OPEN_FILE, sweep.RUN_DIR = priv / "open.json", priv / "run"
        self.dir = priv / "run" / SID
        (self.dir / "jd_cache").mkdir(parents=True)

    def tearDown(self):
        sb.ROOT, sweep.TRACKER, sweep.SWEEPS, sweep.OPEN_FILE, sweep.RUN_DIR = self.saved
        self.tmp.cleanup()

    def postings(self, companies, start=0):
        rows = []
        for n, c in enumerate(companies, start):
            (self.dir / "jd_cache" / f"p{n}.json").write_text("{}")
            rows.append({"company": c, "file": f"p{n}.json", "url": f"u{n}"})
        (self.dir / "fetch_index.json").write_text(json.dumps(rows))
        return rows

    def call(self, *argv):
        out = StringIO()
        with redirect_stdout(out):
            code = sb.main(list(argv))
        return code, out.getvalue()

    def plan(self, *more):
        return self.call("plan", SID, *more)

    def batches(self, target):
        got = [json.loads(p.read_text()) for p in sorted((self.dir / "batches").glob("*.json"))]
        return [b["postings"] for b in got if b["write_to"].endswith("/" + target)]

    def sample(self):
        return [i for c in json.loads((self.dir / "score_plan.json").read_text())["chunks"] for i in c["sample"]]

    def score(self, folder, pid, met, of=10):
        cell = "|".join(["+s:x"] * met + ["-s:x"] * (of - met))
        (self.dir / folder).mkdir(exist_ok=True)
        (self.dir / folder / f"{pid}.json").write_text(json.dumps({"id": pid, "company": "C", "title": pid, "hard_reqs": cell}))


class Plan(Base):
    def test_an_employer_is_spread_evenly_and_nothing_is_lost(self):
        self.postings(["Big"] * 20 + ["Mid"] * 7 + [f"One{i}" for i in range(13)])
        self.assertEqual(self.plan("--size", "10")[0], 0)
        first = self.batches("scores")
        self.assertEqual([len(b) for b in first], [10] * 4)
        self.assertEqual([Counter(p["company"] for p in b)["Big"] for b in first], [5] * 4)
        self.assertLessEqual(max(Counter(p["company"] for p in b)["Mid"] for b in first), 2)
        self.assertEqual(sorted(p["id"] for b in first for p in b), sorted(f"p{n}" for n in range(40)))

    def test_one_in_ten_goes_to_a_second_scorer(self):
        self.postings(["A", "B"] * 20)
        self.plan()
        second = [p["id"] for b in self.batches("scores_overlap") for p in b]
        self.assertEqual(len(second), 4)
        self.assertEqual(sorted(second), sorted(self.sample()))

    def test_a_later_chunk_adds_only_new_postings_and_keeps_the_rate(self):
        self.postings([f"C{n}" for n in range(6)])
        self.plan()
        self.assertEqual(len(self.sample()), 1)
        self.postings([f"C{n}" for n in range(10)])
        self.plan()
        self.assertEqual(len(self.sample()), 1)                      # ten planned, one sampled
        self.postings([f"C{n}" for n in range(11)])
        self.plan()
        self.assertEqual(self.sample()[1:], ["p10"])                 # the eleventh is the only new one
        self.assertEqual(sum(len(b) for b in self.batches("scores")), 11)
        self.assertIn("Nothing new", self.plan()[1])

    def test_a_gated_posting_is_left_out(self):
        self.postings(["A", "B", "C"])
        gate = self.dir / "gate.json"
        gate.write_text(json.dumps([{"url": "u1", "result": "fail"}, {"url": "u0", "result": "pass:body"}]))
        self.plan("--gate", str(gate))
        self.assertEqual({p["id"] for b in self.batches("scores") for p in b}, {"p0", "p2"})

    def test_a_bad_list_plans_nothing(self):
        rows = self.postings(["A", "", "C"])
        (self.dir / "jd_cache" / "p2.json").unlink()
        with self.assertRaises(SystemExit) as e:
            self.plan()
        self.assertIn("entry 2: no company", str(e.exception))
        self.assertIn("entry 3: no file", str(e.exception))
        self.assertFalse((self.dir / "score_plan.json").exists())
        (self.dir / "fetch_index.json").write_text(json.dumps([rows[0], rows[0]]))
        with self.assertRaises(SystemExit) as e:
            self.plan()
        self.assertIn("used twice", str(e.exception))

    def test_the_size_comes_from_the_agent_record_and_the_overlay_wins(self):
        for folder, n in (("framework", 5), ("private", 3)):
            (self.root / folder / "agents").mkdir(parents=True)
            (self.root / folder / "agents" / "score.yml").write_text(f"name: score\nbatch_size: {n}\n")
        self.postings(["A"] * 6)
        self.plan()
        self.assertEqual([len(b) for b in self.batches("scores")], [3, 3])

    def test_a_csv_with_its_own_ids(self):
        (self.dir / "jd_cache" / "a.txt").write_text("x")
        (self.dir / "list.csv").write_text("id,company,file\n77,A,a.txt\n")
        self.plan("--postings", str(self.dir / "list.csv"))
        self.assertEqual(self.batches("scores")[0][0]["id"], "77")


class Check(Base):
    def ready(self, n=20):
        self.postings([f"C{i}" for i in range(n)])
        self.plan()
        for i in range(n):
            self.score("scores", f"p{i}", i, of=n)

    def test_a_missing_sample_is_said_and_fails(self):
        self.ready()
        code, out = self.call("check", SID)
        self.assertEqual(code, 1)
        self.assertIn("OVERLAP SAMPLE INCOMPLETE: 2 of 2", out)
        self.assertFalse(json.loads((self.dir / "overlap_check.json").read_text())["complete"])

    def test_no_plan_is_said_and_fails(self):
        with self.assertRaises(SystemExit) as e:
            self.call("check", SID)
        self.assertIn("NOT DRAWN", str(e.exception))

    def test_agreement_passes_and_a_large_move_is_reported(self):
        self.ready()
        a, b = self.sample()
        for i in (a, b):
            self.score("scores_overlap", i, int(i[1:]), of=20)
        code, out = self.call("check", SID)
        self.assertEqual((code, "LARGE" in out), (0, False))
        self.score("scores_overlap", a, 20 if int(a[1:]) < 10 else 0, of=20)
        code, out = self.call("check", SID)
        self.assertEqual(code, 0)
        self.assertEqual(out.count("LARGE  place"), 1)

    def test_places_are_compared_and_not_raw_scores(self):
        # Everything else is far away, so a ten-point difference moves the posting nowhere.
        self.postings(["A", "B", "C"])
        self.plan()
        only = self.sample()[0]
        rest = [i for i in ("p0", "p1", "p2") if i != only]
        self.score("scores", rest[0], 20, of=20)
        self.score("scores", rest[1], 0, of=20)
        self.score("scores", only, 10, of=20)
        self.score("scores_overlap", only, 12, of=20)
        row = (self.call("check", SID), json.loads((self.dir / "overlap_check.json").read_text())["compared"][0])[1]
        self.assertNotEqual(row["first"], row["second"])
        self.assertEqual((row["first_place"], row["second_place"], row["large"]), (2, 2, False))

    def test_one_scorer_giving_no_score_is_reported(self):
        self.ready(5)
        only = self.sample()[0]
        (self.dir / "scores_overlap" / f"{only}.json").write_text(json.dumps({"id": only, "gate": "level"}))
        self.assertIn("the other none", self.call("check", SID)[1])

    def test_an_unreadable_score_counts_as_missing(self):
        self.ready(5)
        (self.dir / "scores_overlap" / f"{self.sample()[0]}.json").write_text("{")
        self.assertEqual(self.call("check", SID)[0], 1)


class End(Base):
    def end(self, open_for, minutes=None, stopped=None):
        ago = lambda m: (datetime.now() - timedelta(minutes=m)).isoformat(timespec="seconds")
        cur = {"sweep_id": SID, "board": "board", "date": "2026-01-01", "started": ago(open_for), "rows_at_start": []}
        if stopped is not None:
            cur["stopped"] = ago(stopped)
        sweep.OPEN_FILE.write_text(json.dumps(cur))
        out = StringIO()
        with redirect_stdout(out):
            sweep.cmd_end(argparse.Namespace(screened=1, known=0, minutes=minutes, signal=None, query=None, note=None))
        return sweep.load_sweeps()[-1]["minutes"], out.getvalue()

    def test_minutes_are_measured_when_left_out(self):
        self.assertEqual(self.end(25)[0], "25")

    def test_a_timed_figure_is_kept_and_an_impossible_one_refused(self):
        self.assertEqual(self.end(60, 40)[0], "40")
        with self.assertRaises(SystemExit):
            self.end(10, 40)
        self.assertTrue(sweep.OPEN_FILE.exists())                    # refused before anything was written

    def test_time_after_stop_does_not_count(self):
        self.assertEqual(self.end(600, stopped=560)[0], "40")        # open ten hours, worked forty minutes
        self.assertEqual(self.end(600)[0], "")

    def test_stop_stamps_the_open_sweep_and_can_be_moved(self):
        self.end(5)
        with redirect_stdout(StringIO()):
            sweep.cmd_start(argparse.Namespace(board="board", query=None, lane=None, note=None))
            sweep.cmd_stop(None)
        cur = json.loads(sweep.OPEN_FILE.read_text())
        self.assertIn("stopped", cur)
        self.assertIn("rows_at_start", cur)

    def test_a_sweep_left_open_overnight_is_blank(self):
        minutes, out = self.end(sweep.MAX_SITTING + 60)
        self.assertEqual(minutes, "")
        self.assertIn("too long to be one sitting", out)

    def test_end_says_when_the_sample_is_missing(self):
        self.assertNotIn("OVERLAP", self.end(5)[1])                  # nothing scored, nothing owed
        self.postings(["A", "B"])
        for i in ("p0", "p1"):
            self.score("scores", i, 5)
        self.assertIn("scored without", self.end(5)[1])
        self.plan()
        self.assertIn("not compared", self.end(5)[1])
        self.score("scores_overlap", self.sample()[0], 5)
        self.call("check", SID)
        self.assertNotIn("OVERLAP", self.end(5)[1])


if __name__ == "__main__":
    unittest.main()
