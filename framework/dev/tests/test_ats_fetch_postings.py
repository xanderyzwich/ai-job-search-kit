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

HERE = Path(__file__).resolve().parents[2] / "scripts"      # what is tested lives there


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
           "eightfold": {"data": {"jobDescription": "<div>An example developer role.</div>"}},
           # the shape the skill records (observed 2026-11-30): `content` is HTML whose markup is entity-escaped
           "greenhouse": {"id": 4001, "title": "Example Platform Lead", "location": {"name": "Distributed"},
                          "updated_at": "2026-01-02T00:00:00-05:00", "absolute_url": "https://careers.example.com/jobs/4001",
                          "content": "&lt;p&gt;&lt;strong&gt;About Example&lt;/strong&gt; &amp;amp; its platform.&lt;/p&gt;"},
           # the shape the skill records (observed 2026-11-20): no single-posting call, so the answer is the board list,
           # and the posting is its item with the id asked for; `descriptionHtml` is plain HTML
           "ashby": {"apiVersion": "1", "jobs": [
               {"id": "1b2c3d4e-5f6a-4b7c-8d9e-0f1a2b3c4d5e", "title": "Example Other Role", "location": "Elsewhere",
                "workplaceType": "OnSite", "isRemote": False, "descriptionHtml": "<p>Not this one.</p>"},
               {"id": "0a1b2c3d-4e5f-4a6b-8c7d-000000000001", "title": "Example Data Lead", "location": "Remote - Exampleland",
                "workplaceType": "Remote", "isRemote": True, "publishedAt": "2026-01-02T00:00:00.000+00:00",
                "jobUrl": "https://jobs.ashbyhq.com/example-holdings/0a1b2c3d-4e5f-4a6b-8c7d-000000000001",
                "descriptionHtml": "<p>About Example &amp; its data.</p>"}]}}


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
    elif system == "greenhouse":
        host = host or "job-boards.example-vendor.test"
        rec = {"board_id": "exampleholdings", "site": "", "job_id": str(4000 + n), "fetch_key": str(4000 + n),
               "url": f"https://{host}/exampleholdings/jobs/{4000 + n}",
               "api_url": f"https://boards-api.greenhouse.io/v1/boards/exampleholdings/jobs/{4000 + n}"}
    elif system == "ashby":
        host = host or "jobs.ashbyhq.com"
        jid = f"0a1b2c3d-4e5f-4a6b-8c7d-{n:012d}"                # a UUID, as Ashby's job ids are (the skill)
        rec = {"board_id": "example-holdings", "site": "", "job_id": jid, "fetch_key": jid,
               "url": f"https://{host}/example-holdings/{jid}",
               "api_url": "https://api.ashbyhq.com/posting-api/job-board/example-holdings?includeCompensation=true"}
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

    def index(self):
        return json.loads((self.sweep / "fetch_index.json").read_text())

    def failed(self):
        return [json.loads(line) for line in self.failures.read_text().splitlines()]

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob("*")) if p.is_file()}


class WhatIsWritten(Fixture):
    def test_every_system_that_claims_a_description_has_an_answer_here_and_none_that_does_not(self):
        # derived from the registry: a system that gains a `description` and no fixture below fails here,
        # so its description field cannot go untested
        claims = {name for name, cap in adapters.CAPABILITIES.items() if cap["description"] != adapters.UNPROVEN}
        self.assertEqual(set(ANSWERS), claims)
        for name in adapters.ADAPTERS:
            self.assertEqual(record(name)["system"], name)                    # and every registered system has a record shape

    def test_each_systems_description_is_read_from_the_field_its_skill_establishes(self):
        recs = [record(name) for name in ANSWERS]
        self.assertEqual([r["system"] for r in recs], ["workday", "oracle", "eightfold", "greenhouse", "ashby"])  # leak-scan: allow
        self.write(*recs)

        def respond(url):
            system = ("workday" if "/wday/cxs/" in url else "eightfold" if "/api/pcsx/" in url
                      else "greenhouse" if "boards-api.greenhouse.io" in url
                      else "ashby" if "api.ashbyhq.com" in url else "oracle")  # leak-scan: allow
            return 200, json.dumps(ANSWERS[system]), url
        rc, out = self.go(respond=respond)
        self.assertEqual((rc, len(self.calls)), (0, 5))
        self.assertIn("COMPLETE -- safe to score.", out)
        self.assertEqual(self.calls[0], recs[0]["api_url"])                   # the adapter's own fetch address
        self.assertEqual(self.calls[2], "https://careers.example.com/api/pcsx/position_details?position_id=7001&domain=example.com")
        wd, second, third, gh, ab = (self.cached(r) for r in recs)
        self.assertEqual(wd, {"url": recs[0]["url"], "title": "Example Engineer (posting)", "org": "Example Holdings",
                              "desc": "<p>Build example things. Pay is in this text.</p>", "salary": None, "posted": "Posted Today",
                              "location": "Remote, Exampleland", "remote": "Fully Remote", "job_id": "R-1", "system": "workday",
                              "api_url": recs[0]["api_url"]})
        # where a skill establishes only the description, the rest is the harvest record's
        self.assertEqual((second["desc"], second["title"], second["posted"], second["remote"]),
                         ("<p>An example analyst role.</p>", "Example Engineer", "2026-01-02", "unknown"))
        self.assertEqual(third["desc"], "<div>An example developer role.</div>")
        # Greenhouse: asked on the shared API host, its escaped `content` unescaped once, title and location.name from
        # the posting, and no posted or remote claimed by it (the harvest record's stand); the public URL is the record's
        self.assertIn(recs[3]["api_url"], self.calls)
        self.assertEqual((gh["desc"], gh["title"], gh["location"], gh["posted"], gh["remote"], gh["url"]),
                         ("<p><strong>About Example</strong> &amp; its platform.</p>", "Example Platform Lead", "Distributed",
                          "2026-01-02", "unknown", recs[3]["url"]))
        # Ashby: the board list asked on the shared API host, the posting taken from it BY ID (not the first item),
        # `descriptionHtml` unchanged, and `workplaceType` carried into `remote`, where a remote gate reads it; no
        # posted is claimed by it (publishedAt can be a republish date), so the harvest record's stands
        self.assertEqual(self.calls[4], recs[4]["api_url"])
        self.assertEqual((ab["desc"], ab["title"], ab["location"], ab["posted"], ab["remote"], ab["url"]),
                         ("<p>About Example &amp; its data.</p>", "Example Data Lead", "Remote - Exampleland",
                          "2026-01-02", "Remote", recs[4]["url"]))
        self.assertEqual(self.failed(), [])
        self.assertEqual([p.name for p in self.sweep.rglob("*.tmp")], [])
        # the name actually used for every posting is in the run's output
        self.assertEqual(self.index(), [{"url": r["url"], "job_id": r["job_id"], "company": "Example Holdings",
                                         "file": jds.cache_name(r["url"]), "status": "new"} for r in recs])
        self.assertFalse((self.sweep / "fallback_urls.json").exists())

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

    def test_a_description_field_nobody_established_is_not_fetched_and_is_handed_on_by_name(self):
        unproven = [name for name, cap in adapters.CAPABILITIES.items() if cap["description"] == adapters.UNPROVEN]
        self.assertGreaterEqual(len(unproven), 1)
        for system in unproven:
            self.calls.clear()
            recs = [record(system, 1), record(system, 2)]
            self.write(*recs)
            dry = self.go("--dry-run")[1]
            self.assertIn("2 unfetchable (not counted against the rate)", dry)
            rc, out = self.go()
            # nothing is asked, nothing is cached, and the run does NOT say "safe to score": it says nothing was fetched
            self.assertEqual((rc, self.calls, list(self.cache.iterdir())), (0, [], []), system)
            self.assertIn("COMPLETE, WITH NOTHING FETCHED -- none of the selected postings can be fetched by this script.", out)
            self.assertIn("fetched 0/0 (nothing this script can fetch was selected)", out)     # not "0/0 (100.0%)"
            self.assertNotIn("100.0%", out)
            self.assertNotIn("safe to score", out)
            self.assertNotIn("un it again", out)                              # running again cannot change it
            self.assertIn(f"{system}: where its posting carries the description is unproven", out)
            self.assertIn("UNFETCHABLE, not counted against the rate.", out)
            for r in recs:                                                    # listed by name
                self.assertIn(f"    Example Holdings | Example Engineer | {r['url']}", out)
            self.assertEqual([(x["kind"], x["system"], "is unproven" in x["attempts"][0], "public page" in x["what_to_do"]) for x in self.failed()],
                             [("unfetchable", system, True, True)] * 2)
            # the hand-off: a plain JSON list of the public URLs, which fetch_jds.py takes as it is
            fallback = self.sweep / "fallback_urls.json"
            self.assertEqual(json.loads(fallback.read_text()), [r["url"] for r in recs])
            self.assertIn("python3 framework/scripts/fetch_jds.py private/temp/sweep/fallback_urls.json --cache private/temp/sweep/jd_cache "
                          "--failures private/temp/sweep/fallback_failures.jsonl", out)      # as typed from the repository root
            raw = json.load(open(fallback, encoding="utf-8"))                 # the two lines fetch_jds.py reads its input with
            self.assertEqual(list(raw) if isinstance(raw, (list, dict)) else [], [r["url"] for r in recs])
            self.assertIsNone(adapters.ADAPTERS[system].describe({"anything": 1}))
        # mixed with postings that CAN be fetched: those decide the gate, and the list is still written
        self.calls.clear()
        self.write(record("workday", 1), record("workday", 2), record(unproven[0], 3))
        rc, out = self.go()
        self.assertEqual((rc, len(self.calls)), (0, 2))
        self.assertIn("fetched 2/2 (100.0%)", out)
        self.assertIn("COMPLETE -- safe to score. 2 description(s) in the cache. Listed above and NOT in the cache; 1 unfetchable.", out)
        self.assertEqual(json.loads((self.sweep / "fallback_urls.json").read_text()), [record(unproven[0], 3)["url"]])
        # once fetch_jds.py has read one of them from its public page INTO THE SAME CACHE (named and shaped as it
        # writes: the url inside is the record's), the fetcher's next run counts it as cached and indexes its file
        later = record(unproven[0], 3)
        (self.cache / jds.cache_name(later["url"])).write_text(json.dumps(
            {"url": later["url"], "title": "Example", "org": "Example Holdings", "desc": "<p>from the public page</p>", "salary": None, "posted": None}))
        self.calls.clear()
        rc, out = self.go()
        self.assertEqual((rc, self.calls), (0, []))
        self.assertIn("fetched 3/3 (100.0%)", out)
        self.assertEqual([(i["file"], i["status"]) for i in self.index()][-1], (jds.cache_name(later["url"]), "cached"))
        self.assertFalse((self.sweep / "fallback_urls.json").exists())
        # and a later run with none of them removes the old list, so it cannot describe a newer run
        self.write(record("workday", 1))
        self.go()
        self.assertFalse((self.sweep / "fallback_urls.json").exists())
        # the list holds ONLY the unfetchable: a closed posting, a refused one and a failed one are never handed to fetch_jds.py
        self.calls.clear()
        self.write(record("workday", 5), record("workday", 6, host="second.wd1.myworkdayjobs.com"),
                   record("workday", 7, host="third.wd1.myworkdayjobs.com"), record(unproven[0], 8))
        self.go(respond=lambda url: (404, "", url) if "example.wd5" in url else ((403, "", url) if "second." in url else (503, "", url)))
        self.assertEqual(sorted(f["kind"] for f in self.failed()), ["gone", "refused", "retryable", "unfetchable"])
        self.assertEqual(json.loads((self.sweep / "fallback_urls.json").read_text()), [record(unproven[0], 8)["url"]])
        # after fetch_jds.py has FAILED on one of them, the command is not re-printed as if nothing had happened
        self.write(record("workday", 1), record(unproven[0], 8), record(unproven[0], 9))
        (self.sweep / "fallback_failures.jsonl").write_text(
            json.dumps({"url": record(unproven[0], 8)["url"], "attempts": ["HTTP200", "no-JobPosting"]}) + "\n"
            + json.dumps({"url": "https://elsewhere.example.com/jobs/1", "attempts": ["HTTP403"]}))
        rc, out = self.go()
        self.assertIn("1 of these ALREADY FAILED in fetch_jds.py (private/temp/sweep/fallback_failures.jsonl says why for each)", out)
        (self.sweep / "fallback_failures.jsonl").unlink()
        self.assertNotIn("ALREADY FAILED", self.go()[1])

    def test_a_posting_with_no_description_is_a_failure_never_an_empty_file(self):
        self.write(record(n=1), record(n=2), record(n=3), record(n=4))
        answers = iter([{"jobPostingInfo": {"title": "x"}}, {"jobPostingInfo": {"jobDescription": "   "}}, {"other": 1}, [1]])
        rc, out = self.go(respond=lambda url: (200, json.dumps(next(answers)), url))
        self.assertEqual((rc, len(self.calls), list(self.cache.iterdir())), (1, 4, []))
        modes = [" > ".join(f["attempts"]) for f in self.failed()]
        self.assertIn("HTTP200 > no-description (the field jobPostingInfo.jobDescription is absent or empty)", modes[0])
        # the adapter's reason travels with the mode, so the report says WHY the 200 was not the posting
        self.assertEqual(modes[2:], [f"HTTP200 > not-a-posting: {adapters.ADAPTERS['workday'].fetch_miss}"] * 2)
        # a 200 that could not be read does not heal by asking again: its own what-to-do says where it goes if it repeats
        self.assertEqual({(f["kind"], f["what_to_do"]) for f in self.failed()}, {("retryable", fetch.NOT_TRANSIENT)})
        self.assertIn("take it out of the survivors list", fetch.NOT_TRANSIENT)
        self.assertIn("One that repeats unchanged on a second run is not transient", out)
        self.write(record(n=1))
        self.go(respond=lambda url: (503, "", url))
        self.assertEqual(self.failed()[0]["what_to_do"], fetch.WHAT_TO_DO["retryable"])


class OnlyAndResume(Fixture):
    def test_only_fetches_the_survivors_the_coordinator_listed(self):
        recs = [record(n=n) for n in range(1, 6)]
        self.write(*recs)
        only = self.sweep / "survivors.txt"
        only.write_text(f"# after dedup against the tracker\n{recs[0]['url']}\nR-3\n\nnot-in-the-harvest\n")
        rc, out = self.go("--only", str(only))
        # the entry that matches nothing COUNTS AGAINST the gate: 2 of 3, not 2 of 2
        self.assertEqual((rc, self.calls), (1, [recs[0]["api_url"], recs[2]["api_url"]]))
        self.assertIn("2 posting(s) selected", out)
        self.assertIn("--only names 'not-in-the-harvest', which no record in the harvest has", out)
        self.assertIn("fetched 2/3 (66.7%)", out)
        self.assertIn("NOT COMPLETE: 66.7% is below the required 95%", out)
        self.assertIn("UNMATCHED, COUNTED against the rate.", out)
        self.assertIn("1 --only entry matched no record: running again will not change that; fix the list.", out)
        self.assertNotIn("run it again to resume", out)                       # nothing here is retryable
        self.assertEqual([(x["kind"], x["job_id"]) for x in self.failed()], [("unmatched", "not-in-the-harvest")])
        # a survivors list that matches almost nothing cannot pass as complete
        only.write_text("\n".join([recs[1]["url"]] + [f"https://example.wd5.myworkdayjobs.com/Careers/job/typo-{i}" for i in range(9)]))
        self.calls.clear()
        rc, out = self.go("--only", str(only))
        self.assertEqual((rc, len(self.calls)), (1, 1))
        self.assertIn("fetched 1/10 (10.0%)", out)
        self.assertEqual(len([x for x in self.failed() if x["kind"] == "unmatched" and x["url"].endswith("typo-8")]), 1)
        # and one that matches nothing at all is not "nothing to fetch": it is a failed gate, with the entries on file
        only.write_text("https://example.wd5.myworkdayjobs.com/Careers/job/typo\n")
        self.calls.clear()
        rc, out = self.go("--only", str(only))
        self.assertEqual((rc, self.calls, len(self.failed())), (1, [], 1))
        for r in recs[:3]:
            (self.cache / jds.cache_name(r["url"])).unlink()
        only.write_text(json.dumps([recs[3]["api_url"], {"job_id": "R-5"}]))
        self.calls.clear()
        self.go("--only", str(only))
        self.assertEqual(self.calls, [recs[3]["api_url"], recs[4]["api_url"]])
        only.write_text("# nothing\n")
        self.assertEqual(self.go("--only", str(only))[0], 2)
        self.assertEqual(self.go("--only", str(self.sweep / "absent.txt"))[0], 2)

    def test_a_complete_line_still_names_an_only_entry_that_matched_nothing(self):
        recs = [record(n=n) for n in range(1, 20)]
        self.write(*recs)
        only = self.sweep / "survivors.txt"
        only.write_text("\n".join([r["url"] for r in recs] + ["https://example.wd5.myworkdayjobs.com/Careers/job/typo"]))
        rc, out = self.go("--only", str(only))
        # 19 of 20 is at the required rate, so the run IS complete; its closing line must not hide the entry that matched nothing
        self.assertEqual((rc, len(self.calls)), (0, 19))
        self.assertIn("COMPLETE -- safe to score. 19 description(s) in the cache. Listed above and NOT in the cache; 1 --only entry that "
                      "matched no record.", out)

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

    def test_a_limited_run_ends_partial_never_complete(self):
        self.write(*[record(n=n) for n in range(1, 6)])
        dry = self.go("--limit", "2", "--dry-run")[1]
        self.assertIn("--limit 2: the first 2 of 5 selected; the other 3 are not attempted", dry)
        rc, out = self.go("--limit", "2")
        self.assertEqual((rc, len(self.calls)), (0, 2))
        self.assertIn("PARTIAL -- 2 description(s) in the cache for the first 2 of 5 selected; the other 3 were not attempted (--limit).", out)
        self.assertNotIn("COMPLETE", out)
        self.assertNotIn("safe to score", out)
        self.assertTrue(out.strip().splitlines()[-1].startswith("PARTIAL -- "))
        # a limit that cuts nothing is not partial, and a limited run that fails its own rate is NOT COMPLETE
        self.calls.clear()
        rc, out = self.go("--limit", "5")
        self.assertEqual((rc, len(self.calls)), (0, 3))
        self.assertIn("COMPLETE -- safe to score. 5 description(s) in the cache.", out)
        for p in self.cache.iterdir():
            p.unlink()
        rc, out = self.go("--limit", "2", respond=lambda url: (503, "", url))
        self.assertEqual(rc, 1)
        self.assertIn("NOT COMPLETE", out)
        self.assertNotIn("PARTIAL", out)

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
        self.write(record(n=11), {"company": "Example Holdings", "system": "lever", "url": "https://example.com/j/1"},
                   {**record(n=12), "fetch_key": ""}, {**record(n=13), "host": "10.0.0.1"}, {"company": "Example Holdings", "system": "workday"})
        rc, out = self.go()
        self.assertEqual((rc, len(self.calls)), (1, 1))           # only the one whole record is asked for
        self.assertEqual(len(self.failed()), 4)
        self.assertEqual({x["kind"] for x in self.failed()}, {"retryable"})
        # a value of the wrong TYPE in a hand-edited harvest is a counted failure too, never a traceback
        self.calls.clear()
        odd = [{**record(n=21), "system": ["workday"]}, {**record(n=22), "host": 7}, {**record(n=23), "board_id": None},
               {**record(n=24), "fetch_key": 5}, {**record(n=25), "url": {"a": 1}, "api_url": None}, {**record(n=26), "system": None}]
        self.write(record(n=20), *odd)
        rc, out = self.go()
        self.assertEqual((rc, len(self.calls)), (1, 1))
        self.assertEqual((len(self.failed()), {x["kind"] for x in self.failed()}), (6, {"retryable"}))
        self.assertFalse([u for u in self.calls if "None" in u])              # a null id is never sent as the text None

    def test_a_cache_name_shared_by_two_postings_never_loses_or_swaps_one(self):
        # two employers, one long posting path: the name is the END of the url, so the host is cut off and the names are equal
        tail = "/job/Example-City-Exampleland/Example-Engineer-in-a-long-named-team-at-a-long-named-place_R-0012345"
        a = {**record(n=1), "host": "first.wd1.myworkdayjobs.com", "company": "Example Holdings", "fetch_key": tail,
             "url": "https://first.wd1.myworkdayjobs.com/Careers" + tail, "api_url": "https://first.wd1.myworkdayjobs.com/wday/cxs/example/Careers" + tail}
        b = {**record(n=1), "host": "second.wd1.myworkdayjobs.com", "company": "Second Example", "fetch_key": tail,
             "url": "https://second.wd1.myworkdayjobs.com/Careers" + tail, "api_url": "https://second.wd1.myworkdayjobs.com/wday/cxs/example/Careers" + tail}
        self.assertEqual(jds.cache_name(a["url"]), jds.cache_name(b["url"]))
        self.write(a, b)

        def respond(url):
            who = "first" if "first.wd1" in url else "second"
            return 200, json.dumps({"jobPostingInfo": {"jobDescription": f"<p>the {who} employer's posting</p>"}}), url
        rc, out = self.go(respond=respond)
        self.assertEqual((rc, len(self.calls)), (0, 2))
        files = {p.name: json.loads(p.read_text()) for p in self.cache.iterdir()}
        self.assertEqual(len(files), 2)                                       # two postings, two files
        self.assertEqual({v["url"]: v["desc"] for v in files.values()},
                         {a["url"]: "<p>the first employer's posting</p>", b["url"]: "<p>the second employer's posting</p>"})
        plain = jds.cache_name(a["url"])
        other = next(n for n in files if n != plain)
        self.assertEqual((files[plain]["org"], files[other]["org"]), ("Example Holdings", "Second Example"))
        self.assertRegex(other, "^" + plain[:-5] + "_[0-9a-f]{10}[.]json$")   # the same name plus a short hash of the whole url
        self.assertIn(f"cache name taken by another posting: {b['url']} is written as {other}", out)
        self.assertEqual([(i["company"], i["file"], i["status"]) for i in self.index()],
                         [("Example Holdings", plain, "new"), ("Second Example", other, "new")])
        # a re-run: each is a hit on ITS OWN file (the url inside is compared), and nothing is asked
        self.calls.clear()
        rc, out = self.go(respond=respond)
        self.assertEqual((rc, self.calls), (0, []))
        self.assertIn("already-cached=2", out)
        self.assertEqual([(i["file"], i["status"]) for i in self.index()], [(plain, "cached"), (other, "cached")])
        # across runs: only the first employer's file is there; the second is NOT "already cached" under its name
        (self.cache / other).unlink()
        only = self.sweep / "only.txt"
        only.write_text(b["url"] + "\n")
        rc, out = self.go("--only", str(only), respond=respond)
        self.assertEqual((rc, self.calls), (0, [b["api_url"]]))
        self.assertEqual(json.loads((self.cache / plain).read_text())["url"], a["url"])            # never overwritten
        self.assertEqual(json.loads((self.cache / other).read_text())["url"], b["url"])
        # a file under the name that does not say whose it is (hand-made, or cut short) is nobody's hit and is not overwritten
        (self.cache / other).unlink()
        (self.cache / plain).write_text("not json")
        self.calls.clear()
        rc, out = self.go(respond=respond)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual((self.cache / plain).read_text(), "not json")
        self.assertEqual(len(list(self.cache.iterdir())), 3)

    def test_a_posting_stored_under_its_hashed_name_is_found_there_when_the_plain_name_is_free(self):
        tail = "/job/Example-City-Exampleland/Example-Engineer-in-a-long-named-team-at-a-long-named-place_R-0012345"
        a = {**record(n=1), "host": "first.wd1.myworkdayjobs.com", "company": "Example Holdings", "fetch_key": tail,
             "url": "https://first.wd1.myworkdayjobs.com/Careers" + tail, "api_url": "https://first.wd1.myworkdayjobs.com/wday/cxs/example/Careers" + tail}
        b = {**a, "host": "second.wd1.myworkdayjobs.com", "company": "Second Example",
             "url": "https://second.wd1.myworkdayjobs.com/Careers" + tail, "api_url": "https://second.wd1.myworkdayjobs.com/wday/cxs/example/Careers" + tail}
        plain = jds.cache_name(a["url"])
        # run 1: the first posting FAILS (so the plain name stays free on disk) and the second, met after it, is
        # stored under its hashed name
        self.write(a, b)
        self.go(respond=lambda url: (503, "", url) if "first.wd1" in url else (200, json.dumps(WD), url))
        hashed, = [p.name for p in self.cache.iterdir()]
        self.assertNotEqual(hashed, plain)
        # run 2, the records in the OTHER order: the second posting is a hit on its hashed file, not fetched again
        # into the free plain name (two files, one url)
        self.calls.clear()
        self.write(b, a)
        rc, out = self.go()
        self.assertEqual(self.calls, [a["api_url"]])
        files = {p.name: json.loads(p.read_text())["url"] for p in self.cache.iterdir()}
        self.assertEqual(sorted(files.values()), sorted([a["url"], b["url"]]))                # two postings, two files, no url twice
        self.assertEqual(files[hashed], b["url"])
        self.assertEqual([(i["company"], i["status"]) for i in self.index()], [("Second Example", "cached"), ("Example Holdings", "new")])

    def test_a_file_that_appears_under_the_name_during_the_run_is_not_overwritten(self):
        rec = record(n=1)
        self.write(rec)
        path = self.cache / jds.cache_name(rec["url"])

        def respond(url):                                         # while the posting is being asked, another one lands on its name
            path.write_text(json.dumps({"url": "https://elsewhere.example.com/Careers/another", "desc": "another posting"}))
            return 200, json.dumps(WD), url
        rc, out = self.go(respond=respond)
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(path.read_text())["desc"], "another posting")
        self.assertIn("came to hold another posting during the run", self.failed()[0]["attempts"][-1])
        self.assertEqual(self.index(), [])

    def test_a_record_that_appears_twice_is_fetched_once(self):
        self.write(record(n=1), record(n=2), record(n=1), {**record(n=2), "query": "second query"})
        dry = self.go("--dry-run")[1]
        self.assertIn("2 posting(s) selected: 2 to fetch", dry)
        self.assertIn("2 record(s) repeat a url already selected: each posting is fetched once", dry)
        rc, out = self.go()
        self.assertEqual((rc, len(self.calls)), (0, 2))
        self.assertIn("fetched 2/2 (100.0%)", out)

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

    def ab_board(self, *ns, other_board=False):
        """An Ashby board list holding the postings record("ashby", n) asks for, for each n."""
        return json.dumps({"apiVersion": "1", "jobs": [
            {"id": record("ashby", n)["fetch_key"], "title": f"Example Role {n}", "location": "Remote - Exampleland",
             "workplaceType": "Remote", "isRemote": True, "descriptionHtml": f"<p>Example role {n}.</p>"} for n in ns]})

    def test_a_board_list_is_asked_for_once_however_many_of_its_postings_are_fetched(self):
        # ONE board, N postings: one request, one pause, and the count the run reports is the requests made
        second = "https://api.ashbyhq.com/posting-api/job-board/second-example?includeCompensation=true"
        recs = [record("ashby", n) for n in range(1, 6)] + [
            {**record("ashby", n), "board_id": "second-example", "url": f"https://jobs.ashbyhq.com/second-example/{n}",
             "api_url": second} for n in (6, 7)]
        self.write(*recs)
        dry = self.go("--dry-run")[1]
        self.assertIn("at most 3 request(s) in all", dry)                   # two boards, plus one 429 re-ask for the host
        self.assertIn("would fetch 7 posting(s) from api.ashbyhq.com", dry)
        waits = self.sleeps()
        rc, out = self.go(respond=lambda url: (200, self.ab_board(*(range(6, 8) if "second" in url else range(1, 6))), url))
        self.assertEqual((rc, self.calls), (0, [recs[0]["api_url"], second]))
        self.assertIn("requests=2", out)                                     # what went to the network, not one per posting
        self.assertEqual(len(waits), 2)                                      # a posting read from a held list is not paced
        for n, r in enumerate(recs, 1):                                      # each posting picked BY ID from its board's list
            self.assertEqual(self.cached(r)["desc"], f"<p>Example role {n}.</p>")
        self.assertIn("COMPLETE -- safe to score.", out)
        # a posting missing from a list already held: not listed (never "closed"), and still no second request
        for p in self.cache.iterdir():
            p.unlink()
        self.calls.clear()
        self.write(*recs[:3])
        rc, out = self.go(respond=lambda url: (200, self.ab_board(1, 3), url))
        self.assertEqual((len(self.calls), "requests=1" in out), (1, True))
        missing = self.failed()
        self.assertEqual([(f["kind"], f["attempts"], f["what_to_do"]) for f in missing],
                         [("retryable", ["the board's list was already read in this run: not asked again", "HTTP200",
                                         f"not-listed: {adapters.ADAPTERS['ashby'].fetch_miss}"], fetch.NOT_LISTED)])
        self.assertIn("no longer listed", missing[0]["attempts"][-1])        # the adapter's reason is in the report
        self.assertNotIn("browser pass to", fetch.NOT_LISTED)
        self.assertIn("drop it from the survivors list", fetch.NOT_LISTED)
        self.assertNotIn("closed", json.dumps(missing))

    def test_a_held_board_answer_is_not_a_second_failure_and_a_429_is_never_held(self):
        recs = [record("ashby", n) for n in range(1, 4)]
        self.write(*recs)
        # a failure is held too: the board is asked once, the other postings fail without asking, and one real
        # failure does not count as "two in a row" against the host
        rc, out = self.go(respond=lambda url: (503, "", url))
        self.assertEqual((rc, len(self.calls)), (1, 1))
        self.assertIn("requests=1", out)
        self.assertNotIn("failed twice in a row", out)
        self.assertEqual([f["attempts"][0] for f in self.failed()],
                         ["HTTP503"] + ["the board's list was already read in this run: not asked again"] * 2)
        # a 429 is NOT held: the one re-ask reaches the network, and its answer is what the rest are read from
        self.calls.clear()
        answers = iter([(429, "", "u", 1)])
        rc, out = self.go(respond=lambda url: next(answers, None) or (200, self.ab_board(1, 2, 3), url))
        self.assertEqual((rc, len(self.calls)), (0, 2))
        self.assertIn("requests=2", out)
        # a refusal stops the host as always: the board is never asked again, and the rest are refused unasked
        for p in self.cache.iterdir():
            p.unlink()
        self.calls.clear()
        rc, out = self.go(respond=lambda url: (403, "", url))
        self.assertEqual((rc, len(self.calls)), (1, 1))
        self.assertEqual([f["kind"] for f in self.failed()], ["refused"] * 3)
        # the BOARD's list answering 404 is not a posting that closed: retryable, never gone, and asked once
        self.calls.clear()
        rc, out = self.go(respond=lambda url: (404, "", url))
        self.assertEqual((rc, len(self.calls)), (1, 1))
        self.assertEqual({f["kind"] for f in self.failed()}, {"retryable"})
        self.assertTrue(all("not proof the posting closed" in " ".join(f["attempts"]) for f in self.failed()))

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
            # A REFUSAL IS ITS OWN KIND, never `retryable`: the posting that was refused and the ones on that host
            # that were then not asked. Nothing in the run says to run it again; it says not to, today
            self.assertEqual([(f["kind"], "do NOT run this again against that host today" in f["what_to_do"]) for f in self.failed()],
                             [("refused", True)] * 3)
            self.assertNotIn("un it again", out)
            self.assertIn("REFUSED, COUNTED against the rate.", out)
            self.assertIn("3 posting(s) are on a host that REFUSED: do not run this again against that host today.", out)
            self.assertIn("fetched 1/4 (25.0%)", out)                      # counted against the rate
            (self.cache / jds.cache_name(recs[3]["url"])).unlink()
        # mixed with something that MAY pass later: "run it again" is said of that one only, and after the refused are out
        self.calls.clear()
        rc, out = self.go(respond=lambda url: (403, "", url) if "example.wd5" in url else (503, "", url))
        self.assertEqual([f["kind"] for f in self.failed()], ["refused"] * 3 + ["retryable"])
        self.assertIn("1 failure(s) may pass on another try: run it again to resume from the cache (only after the refused ones below "
                      "are out of the list).", out)
        self.assertIn("3 posting(s) are on a host that REFUSED", out)
        # a host stopped for 429s is NOT refused: its postings stay retryable
        self.calls.clear()
        rc, out = self.go(respond=lambda url: (429, "", url, 900))
        self.assertEqual({f["kind"] for f in self.failed()}, {"retryable"})
        self.assertNotIn("REFUSED", out)

    def test_every_list_of_the_kinds_of_failure_names_all_five(self):
        self.assertEqual(fetch.KINDS, ("gone", "unfetchable", "refused", "retryable", "unmatched"))
        self.assertEqual(set(fetch.WHAT_TO_DO), set(fetch.KINDS))
        docs = {"the fetcher's docstring": fetch.__doc__,
                "agent-contracts.md": (HERE.parent / "skills" / "agent-contracts.md").read_text(encoding="utf-8"),
                "ats-board-sweep.md": (HERE.parent / "skills" / "ats-board-sweep.md").read_text(encoding="utf-8"),
                "the map's README": (HERE.parent / "ats_boards" / "README.md").read_text(encoding="utf-8")}
        for where, text in docs.items():
            for kind in fetch.KINDS:
                self.assertRegex(text, rf"(`{kind}`|\n  {kind}  )", f"{where} does not name the kind {kind}")
        self.assertNotIn("three kinds of failure", " ".join(" ".join(docs.values()).lower().split()))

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
        # and so is ANY answer that is not transient: a closed posting between two bad minutes is not "two in a row"
        for p in self.cache.iterdir():
            p.unlink()
        self.calls.clear()
        answers = iter([(503, "", "u"), (404, "", "u"), (503, "", "u")])
        self.go(respond=lambda url: next(answers, None) or (200, json.dumps(WD), url))
        self.assertEqual(len(self.calls), 4)
        self.assertEqual([x["kind"] for x in self.failed()], ["retryable", "gone", "retryable"])

    def test_an_adapter_that_raises_costs_one_posting_not_the_run(self):
        self.write(record(n=1), record(n=2), record(n=3))
        a = adapters.ADAPTERS["workday"]
        real = type(a).fetch
        seen = []

        def fetch_that_raises_once(row, listing, call=None):
            seen.append(listing["fetch_key"])
            if len(seen) == 1:
                raise KeyError("an odd response")
            return real(a, row, listing, call=call)
        a.fetch = fetch_that_raises_once
        self.addCleanup(delattr, a, "fetch")
        rc, out = self.go("--require-rate", "0.5")
        self.assertEqual((rc, len(seen), len(self.calls)), (0, 3, 2))          # the run went on to the other two
        self.assertEqual([(x["attempts"], x["kind"]) for x in self.failed()], [(["adapter error KeyError"], "retryable")])
        self.assertEqual(len(list(self.cache.iterdir())), 2)

    def test_a_gone_posting_and_a_redirect_elsewhere_are_failures_and_cost_nothing_more(self):
        self.write(record(n=1), record(n=2), record(n=3), record(n=4))
        answers = iter([(404, "", "u"), (302, "", "https://other.vendor.example/x"), (200, json.dumps(WD), "https://other.vendor.example/y"),
                        (200, json.dumps(WD), "http://example.wd5.myworkdayjobs.com/y")])       # the last: https down to plain http
        rc, out = self.go(respond=lambda url: next(answers))
        self.assertEqual((rc, len(self.calls), list(self.cache.iterdir())), (1, 4, []))
        self.assertEqual([f["attempts"] for f in self.failed()],
                         [["HTTP404"]] + [["redirected to other.vendor.example; not followed"]] * 2
                         + [["redirected to plain http on the same host; not followed"]])
        self.assertEqual([f["kind"] for f in self.failed()], ["gone", "retryable", "retryable", "retryable"])
        # only a 404 or a 410 is a closed posting: a 400 (or any other status) is a failure that counts
        for status, kind in ((410, "gone"), (400, "retryable"), (418, "retryable"), (500, "retryable")):
            self.write(record(n=1))
            self.go(respond=lambda url: (status, "", url))
            self.assertEqual([f["kind"] for f in self.failed()], [kind], status)

    def test_the_request_is_one_try_with_the_one_user_agent_and_no_cross_host_redirect(self):
        self.assertFalse(hasattr(fetch, "UA"))                    # no user agent of its own: the package's one is sent
        self.assertEqual(adapters.UA, jds.UA)                     # which is the one fetch_jds.py sends, defined once
        seen = {}
        again = load("ats_fetch_postings")

        def fake(url, body, accept, tries, info, same_host, **more):
            seen.update(tries=tries, more=more, same_host=same_host, info=info is again.ASKED)
            return 200, "{}", url
        real, adapters.call = adapters.call, fake
        try:
            again.call("https://h.example.com/x")
        finally:
            adapters.call = real
        self.assertEqual(seen, {"tries": 1, "more": {}, "same_host": True, "info": True})

    def test_a_refused_fetch_is_asked_once_and_nothing_goes_back_to_that_host(self):
        self.write(record(n=1), record(n=2), record(n=3))
        self.go(respond=lambda url: (403, "", url))
        self.assertEqual(len(self.calls), 1)


class TheGateTheBoundaryAndTheCommandLine(Fixture):
    def test_below_the_required_rate_is_not_complete(self):
        self.write(*[record(n=n) for n in range(1, 11)])
        def respond(url):
            return (503, "", url) if url.endswith("R-4") else (200, json.dumps(WD), url)
        rc, out = self.go(respond=respond)
        self.assertEqual(rc, 1)
        self.assertIn("NOT COMPLETE: 90.0% is below the required 95%", out)
        self.assertIn("FAILURE MODES", out)
        self.assertIn("1 failure(s) may pass on another try: run it again to resume from the cache.", out)
        rc, out = self.go("--require-rate", "0.9", respond=respond)
        self.assertEqual(rc, 0)
        self.assertIn("COMPLETE -- safe to score.", out)

    def test_a_closed_posting_is_gone_listed_by_name_and_not_held_against_the_rate(self):
        recs = [record(n=n) for n in range(1, 11)]
        self.write(*recs)
        def respond(url):
            return (404 if url.endswith("R-4") else 410, "", url) if url.endswith(("R-4", "R-7")) else (200, json.dumps(WD), url)
        rc, out = self.go(respond=respond)
        # 8 of the 8 that are still there: the two closed ones can never be fetched, and running again changes nothing
        self.assertEqual((rc, len(self.calls)), (0, 10))
        self.assertIn("fetched 8/8 (100.0%)", out)
        self.assertIn("gone=2 unfetchable=0 (neither counted against the rate)", out)
        self.assertIn("GONE, not counted against the rate. The posting closed (HTTP 404 or 410): drop each from the survivors list and "
                      "count it as closed (2):", out)
        for r in (recs[3], recs[6]):
            self.assertIn(f"    Example Holdings | Example Engineer | {r['url']}", out)
        self.assertIn("COMPLETE -- safe to score. 8 description(s) in the cache. Listed above and NOT in the cache; 2 gone.", out)
        self.assertNotIn("un it again", out)
        self.assertNotIn("FAILURE MODES", out)                    # nothing counted against the rate failed
        self.assertEqual([(x["kind"], x["attempts"], "drop it from the survivors list" in x["what_to_do"]) for x in self.failed()],
                         [("gone", ["HTTP404"], True), ("gone", ["HTTP410"], True)])
        # a second run asks only for those two again and says the same thing: the gate is not stuck
        self.calls.clear()
        rc, out = self.go(respond=respond)
        self.assertEqual((rc, len(self.calls)), (0, 2))
        # gone postings do not rescue a run whose OTHER postings failed: 7 of 8 is below the rate
        (self.cache / jds.cache_name(recs[0]["url"])).unlink()
        rc, out = self.go(respond=lambda url: (503, "", url) if url.endswith("R-1") else respond(url))
        self.assertEqual(rc, 1)
        self.assertIn("NOT COMPLETE: 87.5% is below the required 95%", out)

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
        # the harvest file ITSELF, when every other path is private: a real file in the public half is not read
        inside.write_text(json.dumps([record()]))
        rc, out = self.go("--failures", str(self.failures), harvest=inside)
        self.assertEqual((rc, self.calls), (2, []))
        self.assertIn(f"refusing the harvest file {inside}", out)
        self.assertEqual((self.cache.exists(), self.failures.exists(), [p.name for p in (self.root / "framework").iterdir()]),
                         (False, False, ["harvest.json"]))
        inside.unlink()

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
