#!/usr/bin/env python3
"""Offline tests for ats_identify.py and ats_probe.py; run with `python3 -m unittest`, no network.

Every test feeds the code a stub in place of the network, so nothing here contacts
a server. The cases are the ways each script could go wrong in public: filing a
wrong system (a vendor's marketing host, a partner's board, a stranger's domain, a
script URL), being impolite (a vendor's pages, an unchecked redirect, a robots.txt
rule that names this agent), or claiming a board is searchable when it is not.
"""
import csv
import importlib.util
import io
import os
import contextlib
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


ident = load("ats_identify")
probe = load("ats_probe")
indexer = load("build_ats_index")


def rows(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def run(name, site, pages):
    """Identify `name` against `pages` {url: (status, body)}; returns (result, urls requested)."""
    pages = dict(pages)
    for host in {ident.urllib.parse.urlparse(u).netloc for u in list(pages)}:
        pages.setdefault(f"https://{host}/robots.txt", (404, ""))
    calls = []

    def getter(url, **kw):
        calls.append(url)
        st, body = pages.get(url, (404, ""))
        return st, body, url
    return ident.Identifier(1.0, getter).identify(name, site), calls


HOME = {"https://acme.example.com": (200, '<a href="/careers">Careers</a>')}


class FalseIdentifications(unittest.TestCase):
    def test_vendor_marketing_host_is_not_a_tenant(self):
        r, _ = run("Acme", "https://acme.example.com",
                   {**HOME, "https://acme.example.com/careers": (200, '<a href="https://www.icims.com/">Powered by iCIMS</a>')})
        self.assertEqual(r["status"], "unidentified")

    def test_vendors_own_careers_page_is_not_a_board(self):
        r, _ = run("Acme", "https://acme.example.com",
                   {**HOME, "https://acme.example.com/careers": (200, '<a href="https://www.eightfold.ai/careers/">x</a>')})
        self.assertEqual(r["status"], "unidentified")

    def test_partner_board_is_filed_with_a_confirm_flag(self):
        r, _ = run("Acme Widgets", "https://acme.example.com",
                   {**HOME, "https://acme.example.com/careers": (200, '<a href="https://jobs.lever.co/othercorp">partner jobs</a>')})
        self.assertEqual(r["status"], "identified")
        self.assertIn("does not match", r["found"][0]["flag"])

    def test_posting_script_url_does_not_add_a_second_system(self):
        pages = {**HOME, "https://acme.example.com/careers": (200, '<a href="/job/1">job</a>'),
                 "https://acme.example.com/job/1": (200, '<script src="https://static.icims.com/w.js"></script>'
                                                    '<a href="https://acme.wd5.myworkdayjobs.com/AcmeCareers/job/1/apply">Apply</a>')}
        r, _ = run("Acme", "https://acme.example.com", pages)
        self.assertEqual([f["ats"] for f in r["found"]], ["workday"])

    def test_analytics_only_posting_is_not_an_identification(self):
        pages = {**HOME, "https://acme.example.com/careers": (200, '<a href="/job/1">job</a>'),
                 "https://acme.example.com/job/1": (200, '<script src="https://static.icims.com/w.js"></script>')}
        r, _ = run("Acme", "https://acme.example.com", pages)
        self.assertEqual(r["status"], "unidentified")

    def test_sandbox_and_internal_tenants_are_ignored(self):
        hits = ident.Identifier.scan('<a href="https://x-sandbox.eightfold.ai/careers">a</a>'
                                     '<a href="https://internal-x.icims.com/jobs">b</a>', "https://x")
        self.assertEqual(hits, [])


class DomainMatching(unittest.TestCase):
    def check(self, domain, company, expected):
        reg = ident.Identifier.registrable(domain)
        self.assertEqual(ident.Identifier.domain_matches(reg, ident.Identifier.tokens(company)), expected, (domain, company))

    def test_a_fragment_of_the_name_is_not_the_name(self):
        self.check("motorcorp.example", "Zenith Motor", False)
        self.check("groups.example", "UPS", False)
        self.check("careers.com", "AT&T", False)

    def test_the_name_with_careers_or_corporate_words_is_the_name(self):
        self.check("blueharborjobs.com", "Blue Harbor", True)
        self.check("northwindcorporation.com", "Northwind", True)
        self.check("att.jobs", "AT&T", True)
        self.check("joinnorthwind.com", "Northwind", True)

    def test_tokens_are_built_from_the_whole_name(self):
        self.assertIn("northharbor", ident.Identifier.tokens("North Harbor Financial"))


class Politeness(unittest.TestCase):
    def test_a_vendor_host_is_never_fetched(self):
        _, calls = run("Acme", "https://acme.example.com",
                       {**HOME, "https://acme.example.com/careers": (200, '<a href="https://acme.wd5.myworkdayjobs.com/Site">Jobs</a>')})
        self.assertFalse(any("myworkdayjobs" in c for c in calls))

    def test_a_rule_naming_this_agent_beats_the_generic_allow(self):
        pages = {"https://c.example.com/robots.txt": (200, "User-agent: ai-job-search-kit-ats-identify\nDisallow: /\n\nUser-agent: *\nAllow: /"),
                 "https://c.example.com": (200, "x")}
        _, calls = run("C", "https://c.example.com", pages)
        self.assertNotIn("https://c.example.com", calls)

    def test_an_unreachable_or_refused_robots_means_closed(self):
        for status in (403, 429, 503):
            pages = {"https://d.example.com/robots.txt": (status, ""), "https://d.example.com": (200, "x")}
            _, calls = run("D", "https://d.example.com", pages)
            self.assertNotIn("https://d.example.com", calls, status)

    def test_a_redirect_target_gets_its_own_robots_check(self):
        pages = {"https://b.example.com": (301, "https://careers.other.example/start"),
                 "https://careers.other.example/robots.txt": (200, "User-agent: *\nDisallow: /"),
                 "https://careers.other.example/start": (200, '<a href="https://b.wd1.myworkdayjobs.com/B">x</a>')}
        r, calls = run("B", "https://b.example.com", pages)
        self.assertNotIn("https://careers.other.example/start", calls)
        self.assertIn("https://careers.other.example/robots.txt", calls)

    def test_a_host_that_refuses_twice_is_left_alone(self):
        pol = ident.Politeness(1.0)
        pol.refused("h.example", 403)
        pol.refused("h.example", 429)
        self.assertTrue(pol.dead("h.example"))

    def test_a_vendor_link_on_the_homepage_names_the_system_without_a_fetch(self):
        r, calls = run("Albion", "https://albion.example.com", {
            "https://albion.example.com": (200, '<a href="https://eofd.fa.us6.oraclecloud.com/hcmUI/CandidateExperience/en/">Careers</a>')})  # leak-scan: allow
        self.assertEqual((r["ats"], r["rung"]), ("oracle", "homepage link"))  # leak-scan: allow
        self.assertFalse(any("oraclecloud" in c for c in calls))  # leak-scan: allow

    def test_an_employer_host_redirecting_to_a_vendor_is_evidence(self):
        pages = {"https://coke.example.com": (200, '<a href="/x">x</a>'),
                 "https://jobs.example.com/robots.txt": (302, "https://k.wd1.myworkdayjobs.com/en-US/k-careers")}
        r, calls = run("Kola", "https://coke.example.com", pages)
        self.assertEqual((r["ats"], r["rung"]), ("workday", "redirect to vendor"))
        self.assertFalse(any("myworkdayjobs" in c for c in calls))


class InputsAndMerge(unittest.TestCase):
    def test_a_website_without_a_scheme_is_usable_and_none_is_an_error(self):
        r, _ = run("Acme", "acme.example.com", {"https://acme.example.com": (200, '<a href="https://acme.wd5.myworkdayjobs.com/AcmeCareers">Careers</a>')})
        self.assertEqual(r["ats"], "workday")
        r, _ = run("Nobody", "", {})
        self.assertEqual(r["status"], "error")

    def test_merge_promotes_dedupes_and_skips_errors(self):
        d = tempfile.mkdtemp()
        base = {k: "" for k in ident.FIELDS}
        with open(d + "/unidentified.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=ident.FIELDS, lineterminator="\r\n")
            w.writeheader()
            w.writerow({**base, "company": "Promote Me", "source": "s"})
        with open(d + "/workday.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=ident.FIELDS, lineterminator="\r\n")
            w.writeheader()
            w.writerow({**base, "company": "Zed Co", "source": "s", "host": "z.wd1.myworkdayjobs.com"})
        found = [{"ats": "lever", "host": "jobs.lever.co", "board_id": "q", "site": "", "rung": "careers page", "url": "u", "flag": ""}]
        mk = lambda c, st: {"company": c, "status": st, "found": found if st == "identified" else [], "careers_url": "",
                            "front_end": "", "ats": "lever", "evidence": "", "tried": ""}
        before = os.path.getmtime(d + "/workday.csv")
        added = ident.merge([mk("Promote Me", "identified"), mk("zed co", "identified"), mk("Dup", "identified"),
                             mk("dup", "identified"), mk("Broken", "error")], d, "s")
        self.assertEqual(added, 2)
        self.assertEqual(sorted(r["company"] for r in rows(d + "/lever.csv")), ["Dup", "Promote Me"])
        self.assertEqual(rows(d + "/unidentified.csv"), [])
        self.assertEqual(os.path.getmtime(d + "/workday.csv"), before)

    def test_the_identification_evidence_is_kept_in_notes(self):
        d = tempfile.mkdtemp()
        found = [{"ats": "lever", "host": "jobs.lever.co", "board_id": "q", "site": "", "rung": "careers page",
                  "url": "https://jobs.lever.co/q", "flag": ""}]
        ident.merge([{"company": "Qco", "status": "identified", "found": found, "careers_url": "", "front_end": "",
                      "ats": "lever", "evidence": "", "tried": ""}], d, "s")
        self.assertIn("Identified by script (careers page): https://jobs.lever.co/q", rows(d + "/lever.csv")[0]["notes"])

    def test_a_source_name_must_be_a_safe_file_name(self):
        lst = tempfile.mkdtemp() + "/l.csv"
        with open(lst, "w") as fh:
            fh.write("company,website\n")
        for bad in ("../x", "Has Space", "identify_validation", "UPPER"):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = ident.main(["x", lst, "--out", lst + ".o", "--merge", tempfile.mkdtemp(), "--source", bad])
            self.assertEqual(rc, 2, bad)

    def test_merging_into_the_public_framework_folder_is_refused(self):
        lst = tempfile.mkdtemp() + "/l.csv"
        with open(lst, "w") as fh:
            fh.write("company,website\nAcme,acme.example.com\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", lst, "--out", lst + ".out", "--merge", str(HERE.parent / "ats_boards" / "data" / "ats"), "--source", "s"])
        self.assertEqual(rc, 2)
        self.assertIn("refusing", buf.getvalue())


class ProbeNeverOverstates(unittest.TestCase):
    row = {"host": "a.example.com", "board_id": "t", "site": "s", "company": "X"}

    def stub(self, *answers):
        it = iter(answers)
        probe.call = lambda *a, **k: next(it)

    def test_no_fetchable_id_is_partial_not_yes(self):
        self.stub((200, '{"total": 5, "jobPostings": [{"title": "a"}]}', "u"))
        r = probe.probe_workday(self.row, 0)
        self.assertEqual((r.verdict, r.fetched), ("partial", "no"))

    def test_a_login_page_is_not_a_posting(self):
        self.stub((200, '{"total": 5, "jobPostings": [{"externalPath": "/job/x"}]}', "u"), (200, "<html>login</html>", "u"))
        self.assertEqual(probe.probe_workday(self.row, 0).verdict, "partial")

    def test_search_plus_parsed_posting_is_yes(self):
        self.stub((200, '{"total": 5, "jobPostings": [{"externalPath": "/job/x"}]}', "u"), (200, '{"jobPostingInfo": {"id": 1}}', "u"))
        self.assertEqual(probe.probe_workday(self.row, 0).verdict, "yes")

    def test_a_redirect_to_a_home_page_is_not_a_posting(self):
        self.stub((200, '{"hits": 3, "jobs": [{"job_path": "/en/jobs/1/x"}]}', "u"), (200, "<html>", "https://www.amazon.jobs/"))
        self.assertEqual(probe.probe_amazon({"host": "www.amazon.jobs"}, 0).verdict, "partial")

    def test_an_odd_response_shape_does_not_crash(self):
        for fn in (probe.probe_workday, probe.probe_eightfold, probe.probe_amazon):
            self.stub((200, "[]", "u"))
            self.assertEqual(fn(self.row, 0).verdict, "unknown")

    def test_a_failure_to_connect_changes_nothing_but_a_refusal_is_recorded(self):
        self.stub((503, "", "u"))
        self.assertTrue(probe.probe_workday(self.row, 0).transient)
        self.stub((403, "", "u"))
        self.assertEqual(probe.probe_workday(self.row, 0).verdict, "blocked")

    def test_a_certificate_failure_never_overwrites_a_verdict(self):
        d = tempfile.mkdtemp()
        fields = ["company", "source", "careers_url", "host", "board_id", "site", "front_end", "browserless",
                  "open_jobs", "job_fetch_ok", "last_checked", "method", "notes"]
        path = Path(d) / "workday.csv"
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\r\n")
            w.writeheader()
            w.writerow(dict(zip(fields, ["Good", "s", "", "a.example.com", "t", "s", "", "yes", "99", "yes", "2026-11-01", "old", ""])))
            w.writerow(dict(zip(fields, ["Fresh", "s", "", "b.example.com", "t", "s", "", "untested", "", "", "", "", ""])))
        probe.call = lambda *a, **k: (-1, "certificate verify failed", "u")
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(path, None, False, 1.0)
        got = {r["company"]: r for r in rows(path)}
        self.assertEqual((got["Good"]["browserless"], got["Good"]["last_checked"]), ("yes", "2026-11-01"))
        self.assertEqual(got["Fresh"]["browserless"], "unknown")


class RoundFourRegressions(unittest.TestCase):
    def test_a_vendors_non_www_hosts_are_not_tenants(self):
        for host in ("careers.icims.com", "talent.icims.com", "cdn1.icims.com", "developer.icims.com"):
            self.assertEqual(ident.Identifier.scan(f'<a href="https://{host}/jobs">x</a>', "https://x"), [], host)
        self.assertEqual(ident.Identifier.scan('<a href="https://boards.greenhouse.io/embed/job_app?for=acme">Apply</a>', "https://x"), [])

    def test_a_workday_locale_is_never_the_site(self):
        for url in ("https://acme.wd5.myworkdayjobs.com/en-US", "https://acme.wd5.myworkdayjobs.com/en-US/",
                    "https://acme.wd5.myworkdayjobs.com/en-US/login"):
            hit = ident.Identifier.scan(f'<a href="{url}">Apply</a>', "https://x")[0]
            self.assertEqual(ident.Identifier.shape(hit[1], hit[2])[2], "", url)
        hit = ident.Identifier.scan('<a href="https://acme.wd5.myworkdayjobs.com/en-US/AcmeCareers">x</a>', "https://x")[0]
        self.assertEqual(ident.Identifier.shape(hit[1], hit[2])[2], "AcmeCareers")

    def test_a_redirect_or_apply_link_to_a_stranger_tenant_is_flagged(self):
        pages = {"https://zeta.example.com": (200, '<a href="/careers">Careers</a>'),
                 "https://zeta.example.com/careers": (200, '<a href="https://jobs.lever.co/staffingfirm">Apply</a>')}
        r, _ = run("Zeta Works", "https://zeta.example.com", pages)
        self.assertIn("does not match", r["found"][0]["flag"])
        r, _ = run("Zeta Works", "https://zeta.example.com", {"https://zeta.example.com": (200, "x"),
                   "https://jobs.example.com/robots.txt": (302, "https://jobs.lever.co/staffingfirm")})
        self.assertIn("does not match", r["found"][0]["flag"])

    def test_a_tenant_mentioned_in_a_posting_must_carry_the_company_name(self):
        pages = {**HOME, "https://acme.example.com/careers": (200, '<a href="/job/1">job</a>'),
                 "https://acme.example.com/job/1": (200, '{"u": "https://othername.wd5.myworkdayjobs.com/Site/job/1"}')}
        r, _ = run("Acme", "https://acme.example.com", pages)
        self.assertEqual(r["status"], "unidentified")

    def test_a_sitemap_job_url_on_a_stranger_host_is_not_fetched(self):
        pages = {**HOME, "https://acme.example.com/careers": (200, "<p>no links</p>"),
                 "https://acme.example.com/robots.txt": (200, "Sitemap: https://acme.example.com/sm.xml"),
                 "https://acme.example.com/sm.xml": (200, "<urlset><url><loc>https://evil.example.org/job/5</loc></url></urlset>")}
        _, calls = run("Acme", "https://acme.example.com", pages)
        self.assertFalse(any("evil.example.org" in c and "robots" not in c for c in calls))

    def test_an_employer_on_a_vendor_domain_is_an_error_not_a_silent_miss(self):
        r, calls = run("Vendorco", "https://www.adp.com", {})
        self.assertEqual(r["status"], "error")
        self.assertEqual(calls, [])

    def test_missing_ids_seed_unknown_with_a_note(self):
        d = tempfile.mkdtemp()
        found = [{"ats": "oracle", "host": "x.fa.us6.oraclecloud.com", "board_id": "", "site": "", "rung": "homepage link",  # leak-scan: allow
                  "url": "u", "flag": ""}]
        res = [{"company": "Albion", "status": "identified", "found": found, "careers_url": "", "front_end": "", "ats": "oracle",  # leak-scan: allow
                "evidence": "", "tried": ""}]
        ident.merge(res, d, "s")
        row = rows(d + "/oracle.csv")[0]  # leak-scan: allow
        self.assertEqual(row["browserless"], "unknown")
        self.assertIn("open the board once", row["notes"])

    def test_list_gotchas_spaces_and_capitalised_headers(self):
        r, _ = run("Acme", "  https://acme.example.com  ",
                   {"https://acme.example.com": (200, '<a href="https://acme.wd5.myworkdayjobs.com/AcmeCareers">Careers</a>')})
        self.assertEqual(r["ats"], "workday")
        d = tempfile.mkdtemp()
        with open(d + "/bad.csv", "w") as fh:
            fh.write("name,url\nAcme,x\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", d + "/bad.csv", "--out", d + "/o.csv"])
        self.assertEqual(rc, 2)
        self.assertIn("company", buf.getvalue())

    def test_results_inside_the_public_repo_are_refused_and_not_written(self):
        root = HERE.parent.parent
        target = root / "results_should_not_exist.csv"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", "does-not-matter.csv", "--out", str(target)])
        self.assertEqual(rc, 2)
        self.assertFalse(target.exists())
        self.assertIn("PUBLIC", buf.getvalue())

    def test_a_missing_merge_folder_is_created_and_a_mismatched_header_refused(self):
        d = tempfile.mkdtemp()
        with open(d + "/l.csv", "w") as fh:
            fh.write("company,website\n")
        out = d + "/priv/out/o.csv"
        os.makedirs(d + "/priv/out")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = ident.main(["x", d + "/l.csv", "--out", out, "--merge", d + "/priv/new", "--source", "s"])
        self.assertEqual((rc, os.path.isdir(d + "/priv/new")), (0, True))
        os.makedirs(d + "/odd")
        with open(d + "/odd/workday.csv", "w") as fh:
            fh.write("company,extra\nA,b\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = ident.main(["x", d + "/l.csv", "--out", out, "--merge", d + "/odd", "--source", "s"])
        self.assertEqual(rc, 2)


class SourcesAndUncheckedRows(unittest.TestCase):
    FIELDS = ["company", "source", "careers_url", "host", "board_id", "site", "front_end", "browserless",
              "open_jobs", "job_fetch_ok", "last_checked", "method", "notes"]

    def write(self, path, rows):
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=self.FIELDS, lineterminator="\r\n")
            w.writeheader()
            for r in rows:
                w.writerow({**{k: "" for k in self.FIELDS}, **r})

    def test_probe_only_unchecked_leaves_checked_rows_alone(self):
        d = tempfile.mkdtemp()
        path = Path(d) / "workday.csv"
        base = {"source": "s", "board_id": "t", "site": "s"}
        self.write(path, [{**base, "company": "Done", "host": "a.example.com", "browserless": "yes", "last_checked": "2026-11-01"},
                          {**base, "company": "New", "host": "b.example.com", "browserless": "untested"}])
        seen = []
        probe.call = lambda url, *a, **k: (seen.append(url) or (503, "", url))
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(path, None, False, 1.0, True)
        self.assertTrue(seen and all("b.example.com" in u for u in seen), seen)

    def test_a_hand_recorded_row_is_not_probed_unless_forced(self):
        d = tempfile.mkdtemp()
        path = Path(d) / "workday.csv"
        row = {"source": "s", "board_id": "t", "site": "s", "company": "Said No", "host": "a.example.com",
               "browserless": "blocked", "last_checked": "2026-11-24", "method": "recorded 2026-11-24 from the browser pass, not by the probe"}
        self.write(path, [row])
        seen = []
        probe.call = lambda url, *a, **k: (seen.append(url) or (503, "", url))
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(path, None, False, 1.0)
            probe.probe_file(path, "said no", False, 1.0)
        self.assertEqual(seen, [])
        with contextlib.redirect_stdout(io.StringIO()):
            probe.probe_file(path, "said no", False, 1.0, False, True)
        self.assertTrue(seen)

    def test_one_overview_is_written_per_source(self):
        d = Path(tempfile.mkdtemp())
        (d / "ats").mkdir()
        self.write(d / "ats" / "workday.csv", [{"company": "A", "source": "list_one"}, {"company": "B", "source": "list_two"}])
        self.write(d / "ats" / "lever.csv", [{"company": "C", "source": "list_two"}])
        old = indexer.DATA
        indexer.DATA = d
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(indexer.main(["x"]), 0)
                self.assertEqual(indexer.main(["x", "--check"]), 0)
            self.assertEqual(sorted(p.name for p in d.glob("*.csv")), ["list_one.csv", "list_two.csv"])
            self.assertEqual([r["company"] for r in rows(d / "list_two.csv")], ["B", "C"])
            self.write(d / "ats" / "avature.csv", [{"company": "NoSource", "source": ""}])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(indexer.main(["x", "--check"]), 1)
            (d / "ats" / "avature.csv").unlink()
            self.write(d / "ats" / "avature.csv", [{"company": "BadName", "source": "../evil"}])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(indexer.main(["x"]), 2)
            self.assertFalse((d.parent / "evil.csv").exists())
            (d / "ats" / "avature.csv").unlink()
            (d / "list_one.csv").write_text("tampered")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(indexer.main(["x", "--check"]), 1)
        finally:
            indexer.DATA = old


if __name__ == "__main__":
    unittest.main()
