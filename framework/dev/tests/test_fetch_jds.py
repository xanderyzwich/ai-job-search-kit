#!/usr/bin/env python3
"""Offline tests for fetch_jds.py's refusal rule and its input forms; run with `python3 -m unittest`, no network.

Every test replaces `urllib.request.urlopen` in the module under test with a stub and its
clock with a no-op, so nothing here contacts a server or waits. The hosts are example hosts
and the postings are fictional: this file is public. The cases are the ways the script could
break the one rule it shares with the ATS map tools (a refused request is never sent again)
or print a next step that is not true.
"""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "scripts"      # what is tested lives there
PAGE = ('<html><script type="application/ld+json">{"@type": "JobPosting", "title": "Example Clerk", "description": "<p>An example '
        'role.</p>", "hiringOrganization": {"name": "Example Holdings"}, "datePosted": "2026-01-05"}</script></html>')


def load():
    spec = importlib.util.spec_from_file_location("fetch_jds", HERE / "fetch_jds.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.time.sleep = lambda s: None
    return mod


class Answer:
    status = 200

    def __init__(self, body=PAGE):
        self.body = body

    def read(self):
        return self.body.encode()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.jds = load()
        self.dir = Path(tempfile.mkdtemp())
        self.cache = self.dir / "jd_cache"
        self.failures = self.dir / "failures.jsonl"
        self.asked = []

    def go(self, urls, respond, *args, failures=True):
        """Run main() on a list (or on a file path as it is); returns (exit code, printed text)."""
        def urlopen(req, timeout=None):
            self.asked.append(req.full_url)
            got = respond(req.full_url)
            if isinstance(got, int):
                raise urllib.error.HTTPError(req.full_url, got, "refused" if got in (401, 403) else "error", {}, None)
            if isinstance(got, Exception):
                raise got
            return got
        real = self.jds.urllib.request.urlopen
        self.jds.urllib.request.urlopen = urlopen
        self.addCleanup(setattr, self.jds.urllib.request, "urlopen", real)
        if isinstance(urls, (list, dict)):
            src = self.dir / "urls.json"
            src.write_text(json.dumps(urls))
        else:
            src = urls
        argv = ["fetch_jds.py", str(src), "--cache", str(self.cache)] + (["--failures", str(self.failures)] if failures else []) + list(args)
        real_argv, sys.argv = sys.argv, argv
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                rc = self.jds.main()
        finally:
            sys.argv = real_argv
        return rc, out.getvalue()

    def failed(self):
        return [json.loads(line) for line in self.failures.read_text().splitlines()]


class ARefusalIsNeverSentAgain(Fixture):
    def test_a_refused_url_is_asked_once_and_the_rest_of_its_host_is_not_asked(self):
        urls = [f"https://jobs.example.com/a/jobs/{n}" for n in (1, 2, 3)] + ["https://other.example.com/b/jobs/9"]
        for status in (403, 401):
            self.asked.clear()
            rc, out = self.go(urls, lambda url: status if "jobs.example.com" in url else Answer())
            # ONE request to the host that refused, whatever --retries says; the other host is fetched as usual
            self.assertEqual((rc, self.asked), (1, [urls[0], urls[3]]), status)
            self.assertEqual([f["attempts"] for f in self.failed()],
                             [[f"HTTP{status}"]] + [[f"not asked: jobs.example.com refused (HTTP{status}) earlier in this run"]] * 2)
            self.assertIn("REFUSED: jobs.example.com. 3 url(s) were refused or not asked because of it. Do NOT re-run against a host "
                          "that refused today", out)
            self.assertIn("Re-run to resume from the cache -- but not against a host that refused (above).", out)
            for p in self.cache.iterdir():
                p.unlink()
        # a 404 is final too, and anything else is still retried as it always was (the retry is for a blip)
        self.asked.clear()
        self.go(["https://jobs.example.com/a/jobs/1"], lambda url: 404, "--retries", "3")
        self.assertEqual(len(self.asked), 1)
        self.asked.clear()
        rc, out = self.go(["https://jobs.example.com/a/jobs/1"], lambda url: 503, "--retries", "3")
        self.assertEqual((len(self.asked), self.failed()[0]["attempts"]), (3, ["HTTP503"] * 3))
        self.assertNotIn("REFUSED", out)
        self.assertIn("Re-run to resume from the cache.", out)

    def test_its_own_failures_file_works_as_the_url_list_and_a_refused_entry_is_not_asked_again(self):
        urls = ["https://jobs.example.com/a/jobs/1", "https://jobs.example.com/a/jobs/2", "https://slow.example.com/c/jobs/5",
                "https://other.example.com/b/jobs/9"]

        def first(url):
            return 403 if "jobs.example.com" in url else (TimeoutError("slow") if "slow." in url else Answer())
        rc, out = self.go(urls, first, "--retries", "1")
        self.assertEqual(rc, 1)
        self.assertIn(f"written to {self.failures} -- re-run with that as the url list (it is read line by line; an entry a host "
                      "refused is not asked again)", out)
        self.assertEqual(len(self.failed()), 3)                                  # JSON Lines: more than one document
        # the hint, followed to the letter: the file is read, the refused two are NOT asked, the transient one is
        self.asked.clear()
        again = self.dir / "again.jsonl"
        again.write_text(self.failures.read_text())
        rc, out = self.go(again, lambda url: Answer(), "--retries", "1")
        self.assertEqual(self.asked, [urls[2]])
        self.assertEqual([(f["url"], f["attempts"][-1]) for f in self.failed()],
                         [(urls[0], "not asked: refused in an earlier run"), (urls[1], "not asked: refused in an earlier run")])
        self.assertIn("fetched 1/3", out)
        self.assertIn("REFUSED: a host refused in the earlier run this list came from. 2 url(s)", out)
        # a third pass over the newest file asks nobody and does not pile the mark up
        self.asked.clear()
        again.write_text(self.failures.read_text())
        self.go(again, lambda url: Answer(), "--retries", "1")
        self.assertEqual((self.asked, [f["attempts"].count("not asked: refused in an earlier run") for f in self.failed()]), ([], [1, 1]))
        # ONE failure is one line, and is read as a failure, not as an object whose keys are urls
        one = self.dir / "one.jsonl"
        one.write_text(json.dumps({"url": urls[2], "attempts": ["TimeoutError"]}))
        self.assertEqual(self.jds.read_urls(one), ([urls[2]], {}))

    def test_the_two_documented_list_forms_are_read_as_before(self):
        urls = ["https://other.example.com/b/jobs/1", "https://other.example.com/b/jobs/2"]
        as_list, as_keys = self.dir / "list.json", self.dir / "keys.json"
        as_list.write_text(json.dumps(urls))
        as_keys.write_text(json.dumps({u: {"title": "x"} for u in urls}))
        self.assertEqual((self.jds.read_urls(as_list), self.jds.read_urls(as_keys)), ((urls, {}), (urls, {})))
        rc, out = self.go(urls, lambda url: Answer())
        self.assertEqual((rc, len(self.asked), len(list(self.cache.iterdir()))), (0, 2, 2))
        self.assertIn("COMPLETE -- safe to score.", out)
        rec = json.loads((self.cache / self.jds.cache_name(urls[0])).read_text())
        self.assertEqual(set(rec), {"url", "title", "org", "desc", "salary", "posted"})       # the six keys the map fetcher's cache keeps

    def test_the_user_agent_says_who_else_sends_it_and_the_map_tools_read_this_one(self):
        source = (HERE / "fetch_jds.py").read_text(encoding="utf-8")
        above = source[:source.index("\nUA = (")].splitlines()[-6:]
        self.assertIn("ats_adapters/base.py", " ".join(above))
        self.assertIn("UA_CLASS", " ".join(above))
        sys.path.insert(0, str(HERE))
        import ats_adapters
        self.assertEqual(ats_adapters.UA, self.jds.UA)
        self.assertIn("Mozilla/5.0", self.jds.UA)


if __name__ == "__main__":
    unittest.main()
