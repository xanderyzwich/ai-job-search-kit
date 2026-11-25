#!/usr/bin/env python3
"""Offline tests for the posting fetcher (ats_fetch_postings.py); run with `python3 -m unittest`, no network.

Every test replaces the one HTTP function with a stub, so nothing here contacts a server, and
every test runs against a temp folder standing in for the repository, so a boundary guard that
regresses writes there and never into the real tree. The employers are fictional: this file is
public. The cases are the ways a fetch could go wrong: being impolite, reading a field nobody
established, writing a cache the scoring step cannot read, leaving one person's listings in a
public path, or calling a partial fetch complete.
"""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if hasattr(mod, "time"):
        mod.time.sleep = lambda s: None
    return mod


fetch = load("ats_fetch_postings")
jds = load("fetch_jds")
adapters = fetch.adapters
common = fetch.common

WD = {"jobPostingInfo": {"title": "Example Engineer (posting)", "location": "Remote, Exampleland", "remoteType": "Fully Remote",
                         "postedOn": "Posted Today", "jobDescription": "<p>Build example things. Pay is in this text.</p>"}}
ANSWERS = {"workday": WD,
           "oracle": {"items": [{"Id": "210001", "ExternalDescriptionStr": "<p>An example analyst role.</p>"}]},  # leak-scan: allow
           "eightfold": {"data": {"jobDescription": "<div>An example developer role.</div>"}}}


def record(system="workday", n=1, host=None, **more):
    """A harvest record as ats_harvest.py writes it, for a fictional employer."""
    if system == "workday":
        host = host or "example.wd5.myworkdayjobs.com"
        key = f"/job/Remote/Example-Engineer_R-{n}"
        rec = {"board_id": "example", "site": "Careers", "job_id": f"R-{n}", "fetch_key": key,
               "url": f"https://{host}/Careers{key}", "api_url": f"https://{host}/wday/cxs/example/Careers{key}"}
    elif system == "oracle":  # leak-scan: allow
        host = host or "example.fa.example.com"
        rec = {"board_id": "CX_1", "site": "", "job_id": str(210000 + n), "fetch_key": str(210000 + n),
               "url": f"https://{host}/hcmUI/CandidateExperience/en/sites/CX_1/job/{210000 + n}", "api_url": f"https://{host}/api/{n}"}
    elif system == "eightfold":
        host = host or "careers.example.com"
        rec = {"board_id": "example.com", "site": "", "job_id": f"EX-{n}", "fetch_key": str(7000 + n),
               "url": f"https://{host}/careers/job/{7000 + n}", "api_url": f"https://{host}/api/pcsx/position_details?position_id={7000 + n}"}
    else:
        host = host or "www.amazon.jobs"
        rec = {"board_id": "", "site": "", "job_id": str(n), "fetch_key": f"/en/jobs/{n}/x",
               "url": f"https://{host}/en/jobs/{n}/x", "api_url": f"https://{host}/en/jobs/{n}/x"}
    return {"company": "Example Holdings", "role": "Example Engineer", "comp": "", "location": "Remote", "remote": "unknown",
            "posted": "2026-01-02", "live": "unknown", "system": system, "host": host, "title": "Example Engineer",
            "query": "example query", **rec, **more}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()             # stands in for the repository
        self.priv = self.root / "private"
        (self.root / "framework").mkdir()
        self.sweep = self.priv / "temp" / "sweep"
        self.sweep.mkdir(parents=True)
        real = common.REPO_ROOT
        common.REPO_ROOT = self.root
        self.addCleanup(setattr, common, "REPO_ROOT", real)
        self.harvest = self.sweep / "harvest.json"
        self.cache = self.sweep / "jd_cache"
        self.failures = self.sweep / "fetch_failures.jsonl"
        self.calls = []
        fetch.ASKED.clear()

    def write(self, *records):
        self.harvest.write_text(json.dumps(list(records)))

    def go(self, *args, respond=None, harvest=None, cache=True):
        def stub(url, body=None, accept="application/json"):
            self.calls.append(url)
            answer = respond(url) if respond else (200, json.dumps(WD), url)
            fetch.ASKED["retry_after"] = answer[3] if len(answer) > 3 else None
            return answer[:3]
        fetch.call = stub
        argv = ["x", str(harvest or self.harvest)] + (["--cache", str(self.cache)] if cache else []) + list(args)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = fetch.main(argv)
        return rc, out.getvalue()

    def cached(self, rec):
        return json.loads((self.cache / jds.cache_name(rec["url"])).read_text())

    def failed(self):
        return [json.loads(line) for line in self.failures.read_text().splitlines()]

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob("*")) if p.is_file()}


class WhatIsWritten(Fixture):
    def test_each_systems_description_is_read_from_the_field_its_skill_establishes(self):
        recs = [record("workday"), record("oracle"), record("eightfold")]  # leak-scan: allow
        self.write(*recs)

        def respond(url):
            system = "workday" if "/wday/cxs/" in url else "eightfold" if "/api/pcsx/" in url else "oracle"  # leak-scan: allow
            return 200, json.dumps(ANSWERS[system]), url
        rc, out = self.go(respond=respond)
        self.assertEqual((rc, len(self.calls)), (0, 3))
        self.assertIn("COMPLETE -- safe to score.", out)
        self.assertEqual(self.calls[0], recs[0]["api_url"])                   # the adapter's own fetch address
        self.assertEqual(self.calls[2], "https://careers.example.com/api/pcsx/position_details?position_id=7001&domain=example.com")
        wd, second, third = (self.cached(r) for r in recs)
        self.assertEqual(wd, {"url": recs[0]["url"], "title": "Example Engineer (posting)", "org": "Example Holdings",
                              "desc": "<p>Build example things. Pay is in this text.</p>", "salary": None, "posted": "Posted Today",
                              "location": "Remote, Exampleland", "remote": "Fully Remote", "job_id": "R-1", "system": "workday",
                              "api_url": recs[0]["api_url"]})
        # where a skill establishes only the description, the rest is the harvest record's
        self.assertEqual((second["desc"], second["title"], second["posted"], second["remote"]),
                         ("<p>An example analyst role.</p>", "Example Engineer", "2026-01-02", "unknown"))
        self.assertEqual(third["desc"], "<div>An example developer role.</div>")
        self.assertEqual(self.failed(), [])
        self.assertEqual([p.name for p in self.sweep.rglob("*.tmp")], [])

    def test_the_cache_is_named_and_shaped_as_fetch_jds_writes_it(self):
        rec = record("workday")
        self.write(rec)
        self.go()
        names = [p.name for p in self.cache.iterdir()]
        self.assertEqual(names, [jds.cache_name(rec["url"])])
        self.assertEqual(fetch.fetch_jds.cache_name(rec["url"]), jds.cache_name(rec["url"]))
        # what fetch_jds.py writes for a posting, key for key (read from its source, so a change there fails here)
        source = (HERE / "fetch_jds.py").read_text(encoding="utf-8")
        for key in ("url", "title", "org", "desc", "salary", "posted"):
            self.assertIn(f'"{key}":', source, key)
        got = self.cached(rec)
        self.assertEqual(list(got)[:6], ["url", "title", "org", "desc", "salary", "posted"])
        self.assertIsInstance(got["desc"], str)

    def test_a_description_field_nobody_established_is_not_fetched_and_cannot_pass_the_gate(self):
        self.assertEqual(adapters.CAPABILITIES["amazon-jobs"]["description"], adapters.UNPROVEN)
        self.write(record("amazon-jobs", 1), record("amazon-jobs", 2))
        rc, out = self.go()
        self.assertEqual((rc, self.calls), (1, []))
        self.assertIn("NOT COMPLETE", out)
        self.assertIn("amazon-jobs: where its posting carries the description is unproven", out)
        self.assertEqual(list(self.cache.iterdir()), [])
        self.assertIn("is unproven", self.failed()[0]["attempts"][0])
        self.assertIsNone(adapters.ADAPTERS["amazon-jobs"].describe({"anything": 1}))

    def test_a_posting_with_no_description_is_a_failure_never_an_empty_file(self):
        self.write(record(n=1), record(n=2), record(n=3), record(n=4))
        answers = iter([{"jobPostingInfo": {"title": "x"}}, {"jobPostingInfo": {"jobDescription": "   "}}, {"other": 1}, [1]])
        rc, out = self.go(respond=lambda url: (200, json.dumps(next(answers)), url))
        self.assertEqual((rc, len(self.calls), list(self.cache.iterdir())), (1, 4, []))
        modes = [" > ".join(f["attempts"]) for f in self.failed()]
        self.assertIn("HTTP200 > no-description (the field jobPostingInfo.jobDescription is absent or empty)", modes[0])
        self.assertEqual(modes[2:], ["HTTP200 > not-a-posting"] * 2)


class OnlyAndResume(Fixture):
    def test_only_fetches_the_survivors_the_coordinator_listed(self):
        recs = [record(n=n) for n in range(1, 6)]
        self.write(*recs)
        only = self.sweep / "survivors.txt"
        only.write_text(f"# after dedup against the tracker\n{recs[0]['url']}\nR-3\n\nnot-in-the-harvest\n")
        rc, out = self.go("--only", str(only))
        self.assertEqual((rc, self.calls), (0, [recs[0]["api_url"], recs[2]["api_url"]]))
        self.assertIn("2 posting(s) selected", out)
        self.assertIn("--only names 'not-in-the-harvest', which no record in the harvest has", out)
        only.write_text(json.dumps([recs[3]["api_url"], {"job_id": "R-5"}]))
        self.calls.clear()
        self.go("--only", str(only))
        self.assertEqual(self.calls, [recs[3]["api_url"], recs[4]["api_url"]])
        only.write_text("# nothing\n")
        self.assertEqual(self.go("--only", str(only))[0], 2)
        self.assertEqual(self.go("--only", str(self.sweep / "absent.txt"))[0], 2)

    def test_a_rerun_resumes_from_the_cache_and_a_failures_file_works_as_only(self):
        recs = [record(n=n) for n in range(1, 4)]
        self.write(*recs)
        rc, out = self.go(respond=lambda url: (503, "", url) if url.endswith("R-2") else (200, json.dumps(WD), url))
        self.assertEqual((rc, len(self.calls)), (1, 3))
        self.assertIn("fetched 2/3 (66.7%)", out)
        self.assertEqual([(f["url"], f["attempts"]) for f in self.failed()], [(recs[1]["url"], ["HTTP503"])])
        self.calls.clear()
        again = self.sweep / "again.jsonl"
        again.write_text(self.failures.read_text())
        rc, out = self.go("--only", str(again))
        self.assertEqual((rc, self.calls), (0, [recs[1]["api_url"]]))
        self.calls.clear()
        rc, out = self.go()
        self.assertEqual((rc, self.calls), (0, []))
        self.assertIn("already-cached=3", out)
        self.assertEqual(self.failed(), [])                       # rewritten by every run: an old failure does not linger

    def test_limit_and_a_bad_harvest(self):
        self.write(*[record(n=n) for n in range(1, 6)])
        self.go("--limit", "2")
        self.assertEqual(len(self.calls), 2)
        self.calls.clear()
        for bad in ('{"https://example.com/a": 1}', '["https://example.com/a"]', "not json"):
            self.harvest.write_text(bad)
            self.assertEqual((self.go()[0], self.calls), (2, []), bad)
        self.assertEqual(self.go(harvest=self.sweep / "absent.json")[0], 2)
        self.write()
        rc, out = self.go()
        self.assertEqual(rc, 2)
        self.assertIn("nothing to fetch", out)
        self.write(record(n=11), {"company": "Example Holdings", "system": "greenhouse", "url": "https://example.com/j/1"},
                   {**record(n=12), "fetch_key": ""}, {**record(n=13), "host": "10.0.0.1"}, {"company": "Example Holdings", "system": "workday"})
        rc, out = self.go()
        self.assertEqual((rc, len(self.calls)), (1, 1))           # only the one whole record is asked for
        self.assertEqual(len(self.failed()), 4)

    def test_an_interrupted_harvest_is_named(self):
        self.write(record())
        (self.sweep / "harvest_report.json").write_text(json.dumps({"complete": False}))
        self.assertIn("NOTE: the harvest beside this file was interrupted", self.go("--dry-run")[1])
        (self.sweep / "harvest_report.json").write_text(json.dumps({"complete": True}))
        self.assertNotIn("interrupted", self.go("--dry-run")[1])


class Politeness(Fixture):
    def sleeps(self):
        waits = []
        fetch.time.sleep = waits.append
        self.addCleanup(setattr, fetch.time, "sleep", lambda s: None)
        return waits

    def test_a_refusal_stops_the_host_and_the_other_host_goes_on(self):
        recs = [record(n=1), record(n=2), record(n=3), record(n=4, host="second.wd1.myworkdayjobs.com")]
        self.write(*recs)
        for status in (403, 401):
            self.calls.clear()
            rc, out = self.go(respond=lambda url: (status, "", url) if "example.wd5" in url else (200, json.dumps(WD), url))
            self.assertEqual((rc, self.calls), (1, [recs[0]["api_url"], recs[3]["api_url"]]))
            modes = [" > ".join(f["attempts"]) for f in self.failed()]
            self.assertEqual(modes, [f"HTTP{status} > refused; not retried, not worked around"]
                             + [f"not asked: this host refused a posting fetch (HTTP {status}) earlier in this run"] * 2)
            self.assertIn(f"STOPPED example.wd5.myworkdayjobs.com: this host refused a posting fetch (HTTP {status})", out)
            (self.cache / jds.cache_name(recs[3]["url"])).unlink()

    def test_a_429_is_waited_out_once_and_a_second_stops_the_host(self):
        recs = [record(n=n) for n in range(1, 5)]
        self.write(*recs)
        waits = self.sleeps()
        turn = {"n": 0}

        def respond(url):                                         # 429, 200, 429, ...
            turn["n"] += 1
            return (429, "", url) if turn["n"] % 2 else (200, json.dumps(WD), url)
        rc, out = self.go("--delay", "2", respond=respond)
        # the first posting: 429, thirty seconds, asked again, read. The second: a second 429, and the host is left alone
        self.assertEqual(self.calls, [recs[0]["api_url"], recs[0]["api_url"], recs[1]["api_url"]])
        self.assertEqual(waits, [30, 2.0, 2.0])
        self.assertEqual((rc, len(list(self.cache.iterdir()))), (1, 1))
        modes = [" > ".join(f["attempts"]) for f in self.failed()]
        self.assertIn("HTTP429 > a second 429 in this run", modes[0])
        self.assertEqual(modes[1:], ["not asked: this host answered 429 and was left alone earlier in this run"] * 2)

    def test_a_429_is_waited_for_as_long_as_it_asks_and_not_at_all_past_two_minutes(self):
        for asked, waited in ((45, 45), (5, 30)):
            waits = self.sleeps()
            self.calls.clear()
            self.write(record(n=asked))
            answers = iter([(429, "", "u", asked)])
            rc, _ = self.go("--delay", "2", respond=lambda url: next(answers, None) or (200, json.dumps(WD), url))
            self.assertEqual((rc, waits, len(self.calls)), (0, [waited, 2.0], 2), asked)
        waits = self.sleeps()
        self.calls.clear()
        self.write(record(n=300), record(n=301))
        rc, out = self.go("--delay", "2", respond=lambda url: (429, "", url, 300))
        self.assertEqual((rc, len(self.calls), waits), (1, 1, [2.0]))
        self.assertIn("a 429 asked for a wait of 300s", self.failed()[0]["attempts"][-1])

    def test_the_stated_request_ceiling_is_a_true_upper_bound(self):
        recs = [record(n=n) for n in range(1, 4)] + [record(n=9, host="second.wd1.myworkdayjobs.com")]
        self.write(*recs)
        seen = set()

        def respond(url):                                         # each host: one 429, then 200 for ever
            host = url.split("/")[2]
            if host not in seen:
                seen.add(host)
                return 429, "", url
            return 200, json.dumps(WD), url
        dry = self.go("--dry-run")[1]
        self.assertIn("at most 6 request(s) in all", dry)         # 4 postings + one re-ask for each of 2 hosts
        self.assertEqual(self.calls, [])
        rc, out = self.go(respond=respond)
        self.assertEqual((rc, len(self.calls)), (0, 6))
        self.assertIn("requests=6", out)

    def test_each_request_is_followed_by_the_pause_and_a_system_keeps_its_own_floor(self):
        waits = self.sleeps()
        self.write(record("eightfold", 1), record("eightfold", 2), record("workday", 3))
        self.go(respond=lambda url: (200, json.dumps(ANSWERS["eightfold" if "pcsx" in url else "workday"]), url))
        self.assertEqual(waits, [2.5, 2.5, 1.5])
        for bad in (["--delay", "0.5"], ["--delay", "inf"], ["--delay", "nan"], ["--delay", "fast"], ["--require-rate", "2"],
                    ["--require-rate", "nan"], ["--limit", "0"], ["--limit", "x"]):
            self.calls.clear()
            self.assertEqual((self.go(*bad)[0], self.calls), (2, []), bad)

    def test_two_transient_failures_in_a_row_stop_the_host_and_nothing_is_retried(self):
        self.write(*[record(n=n) for n in range(1, 5)])
        for status, said in ((503, "HTTP503"), (0, "network error"), (-1, "TLS certificate did not verify (verification is never disabled)")):
            self.calls.clear()
            rc, out = self.go(respond=lambda url: (status, "", url))
            self.assertEqual((rc, len(self.calls)), (1, 2), status)
            modes = [" > ".join(f["attempts"]) for f in self.failed()]
            self.assertEqual(modes, [said, said] + ["not asked: this host failed twice in a row and was left alone earlier in this run"] * 2)
        self.calls.clear()
        answers = iter([(503, "", "u"), (200, json.dumps(WD), "u"), (503, "", "u")])
        self.go(respond=lambda url: next(answers, None) or (200, json.dumps(WD), url))
        self.assertEqual(len(self.calls), 4)                      # a good answer in between: not two in a row

    def test_a_gone_posting_and_a_redirect_elsewhere_are_failures_and_cost_nothing_more(self):
        self.write(record(n=1), record(n=2), record(n=3))
        answers = iter([(404, "", "u"), (302, "", "https://other.vendor.example/x"), (200, json.dumps(WD), "https://other.vendor.example/y")])
        rc, out = self.go(respond=lambda url: next(answers))
        self.assertEqual((rc, len(self.calls), list(self.cache.iterdir())), (1, 3, []))
        self.assertEqual([f["attempts"] for f in self.failed()],
                         [["HTTP404"]] + [["redirected to other.vendor.example; not followed"]] * 2)

    def test_the_request_carries_an_identifying_agent_one_try_and_no_cross_host_redirect(self):
        self.assertIn("ai-job-search-kit-ats-fetch", fetch.UA)
        self.assertNotIn("Mozilla", fetch.UA)
        seen = {}
        again = load("ats_fetch_postings")

        def fake(url, body, accept, tries, ua, info, same_host):
            seen.update(tries=tries, ua=ua, same_host=same_host, info=info is again.ASKED)
            return 200, "{}", url
        real, adapters.call = adapters.call, fake
        try:
            again.call("https://h.example.com/x")
        finally:
            adapters.call = real
        self.assertEqual(seen, {"tries": 1, "ua": fetch.UA, "same_host": True, "info": True})


class TheGateTheBoundaryAndTheCommandLine(Fixture):
    def test_below_the_required_rate_is_not_complete(self):
        self.write(*[record(n=n) for n in range(1, 11)])
        def respond(url):
            return (404, "", url) if url.endswith("R-4") else (200, json.dumps(WD), url)
        rc, out = self.go(respond=respond)
        self.assertEqual(rc, 1)
        self.assertIn("NOT COMPLETE: 90.0% is below the required 95%", out)
        self.assertIn("FAILURE MODES", out)
        rc, out = self.go("--require-rate", "0.9", respond=respond)
        self.assertEqual(rc, 0)
        self.assertIn("COMPLETE -- safe to score.", out)

    def test_paths_inside_the_public_repository_are_refused(self):
        self.write(record())
        public = self.root / "framework" / "should_not_exist"
        inside = self.root / "framework" / "harvest.json"
        cases = [(["--cache", str(public)], False, None), (["--failures", str(public)], True, None), (["--only", str(public)], True, None),
                 (["--cache", str(self.priv / ".." / "framework" / "should_not_exist")], False, None), ([], True, inside)]
        for args, cache, harvest in cases:
            rc, out = self.go(*args, cache=cache, harvest=harvest)
            self.assertEqual((rc, self.calls), (2, []), args)
            self.assertIn("PUBLIC", out, args)
        self.assertEqual(list((self.root / "framework").iterdir()), [])
        self.assertFalse(self.cache.exists())

    def test_a_dry_run_makes_no_request_and_writes_nothing(self):
        self.write(record(n=1), record(n=2), record("eightfold", 3))
        before = self.snapshot()
        rc, out = self.go("--dry-run")
        self.assertEqual((rc, self.calls, self.snapshot()), (0, [], before))
        self.assertIn("3 posting(s) selected: 3 to fetch, 0 already cached", out)
        self.assertIn("would fetch 2 posting(s) from example.wd5.myworkdayjobs.com", out)
        self.assertIn("at most 5 request(s) in all", out)
        self.assertIn("one request every 2.5s", out)
        self.assertIn("no request was made and nothing was written", out)

    def test_help_prints_the_usage_and_unknown_options_are_refused(self):
        self.write(record())
        for flag in ("-h", "--help"):
            rc, out = self.go(flag)
            self.assertEqual((rc, out.strip(), self.calls), (0, fetch.__doc__.strip(), []))
        for bad in (["--bogus"], ["--dry-runn"], ["-x"], ["--only"], ["--cache", "elsewhere"], ["extra"], ["--delay="]):
            rc, out = self.go(*bad)
            self.assertEqual((rc, self.calls), (2, []), bad)
        rc, out = self.go(cache=False)
        self.assertEqual(rc, 2)
        self.assertIn("--cache", out)
        self.assertFalse(self.cache.exists())

    def test_this_script_never_writes_the_map(self):
        source = (HERE / "ats_fetch_postings.py").read_text(encoding="utf-8")
        for writer in ("write_rows", "update_row", "append_log", "locked"):
            self.assertNotIn(writer, source, writer)


if __name__ == "__main__":
    unittest.main()
