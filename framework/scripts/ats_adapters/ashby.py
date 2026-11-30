"""The Ashby adapter: the public posting API's whole-board list, which also carries each posting's description, and how little else of that API is established.

One of the per-system modules of the ats_adapters package; registered in its __init__.py.
Where each fact comes from: framework/skills/ats/ashby.md. "The board is fully readable from
code" (verified 2026-10-23): `https://api.ashbyhq.com/posting-api/job-board/<org>?includeCompensation=true`
answers unauthenticated with every posting of a board; `<org>` is the slug of the board URL
`jobs.ashbyhq.com/<org>/<uuid>`, which is the row's `board_id`; per job `title`, `location`,
`jobUrl` and `descriptionHtml` (the FULL posting). The same skill, "Posting API fields"
(observed 2026-11-20 and 2026-11-23, every job of every posting-API response): the list is an
object whose `jobs` is a list; each job has an `id` that is a UUID, `location` as a
string, `jobUrl` of the form `https://jobs.ashbyhq.com/<org>/<id>` (the org in the employer's own
letter case, which can differ from the slug asked), `descriptionHtml` as plain
(not entity-escaped) HTML, and `workplaceType` (`Remote`, `Hybrid`, `OnSite`, or null);
`isRemote` is true on Hybrid postings too, so it is NOT read; `publishedAt` can be a republish
date, so it is not read as a posting date.

THERE IS NO SINGLE-POSTING CALL HERE. The skill records no JSON endpoint for one posting: the
description is in the board list itself. (It records the per-job PAGE
`jobs.ashbyhq.com/<org>/<uuid>`, whose description is embedded in its HTML; this adapter does not
parse pages.) So the posting fetch IS the board list, asked again, and the posting is the item
of it whose `id` is the id asked for:
  `fetch_url`       the board list's URL, whatever the key: every posting of a board has the same
                    `api_url`. An --only entry that is that api_url therefore selects every
                    record of the board; give URLs or job ids, as the fetcher's usage asks
  `fetch`           overridden: the list is read and the item with the asked-for id becomes the
                    Posting's `data`. A 200 whose list does not hold that id is not the posting
                    (`fetch_miss`): the posting is no longer listed. That is NOT claimed as
                    proof it closed, and the probe writes `partial` for it, never `yes`
  `board_fetch`     True, so the posting fetcher passes `memo`, its per-run dict: each board's
                    list is asked for AT MOST ONCE in a run (a 429 excepted, whose one re-ask is
                    the caller's), read once, and every other posting of that board is picked
                    from the answer held, with `asked=False`: no request is counted, no pause
                    taken, and no failure counted toward the host's stop rules for it. A held
                    refusal or failure is held too, so a board that failed is not asked again
                    in that run
  `remember`        the probe's half: its search answer IS the list, so it is held as such and
                    the probe's posting check picks the posting from it: ONE request per row
  `describe`        `descriptionHtml` as the API gave it (plain HTML, nothing to unescape),
                    `title`, `location`, and `remote` from `workplaceType`

`remote` CARRIES THE STRUCTURED WORKPLACE FIELD. `describe` puts `workplaceType` into the
posting's `remote` (`Remote`, `Hybrid` or `OnSite`; blank when null, which the skill says means
"unstated", so the fetcher keeps the harvest record's `unknown`). The posting fetcher writes it
into the cache record's `remote`. How a later step treats that field is the instance's to
decide; the skill's cautions about a `Remote` label still apply (a residency sentence in the
body, or a global label that names no country).

THE API HOST IS SHARED. Every employer's board is asked on `api.ashbyhq.com`, not on the row's
`host` (the public front end, `jobs.ashbyhq.com`), so `api_host` is declared and the per-host
stop rules act on that one host: one refusal, or its second 429, ends the run for every
remaining board. An answer counts only when it came from that host over https (`same_place`).
Every public posting URL is `jobs.ashbyhq.com/<org>/<id>`, the form the skill records for
`jobUrl`: the item's own `jobUrl` when it is exactly that form for this id (its org is in the
employer's own letter case, which can differ from the slug asked, and a tracker copies that
form, so exact-URL dedup needs it), else the same form built from the row's slug. For a row on
another front-end host that form is unproven.

A 404 IS NOT PROOF THE BOARD CLOSED. The skill (2026-11-17): the posting API can be dark for a
board that is publicly listed, and slug variants are real. So `not_found` is declared, the
harvester prints marks (not a probe command), and its words say to look at the board page
before retiring the row.

A BOARD TOO LARGE FOR ONE RESPONSE. The list carries every description, so a large board's list
can run to megabytes. One longer than base.READ_LIMIT is never read in part:
the harvester reports it as too large and the probe records the row `partial`.

IDENTITY (the skill: "a bare slug can be an unrelated company that returns a healthy count.
Confirm identity by titles"). `identity` is `by-eye`: the probe prints sample titles for a reader
(a person or the coordinating session) to compare, and no code can prove it.

KEYWORD SEARCH. None is recorded, so `keyword` is `local`: the board is pulled ONCE per run and
each term is matched against the titles by the harvester, by whole word.
"""
import re
import urllib.parse

from .base import BY_EYE, LOCAL, UNPROVEN, WHOLE_BOARD, Adapter, Cut, Posting, call, jload, seg, text

UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


class Ashby(Adapter):
    name, label = "ashby", "ashby posting-api"
    method = "ashby posting-api list + posting from the list"
    fetch_miss = "the board list answered but did not hold the posting asked for (no longer listed)"
    key_field, key_default, key_example = "id", None, "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
    api_host = "api.ashbyhq.com"
    front_end = "jobs.ashbyhq.com"       # the public posting host the skill names: EVERY posting URL is built on it
    not_found = ("on this system a 404 from the posting API is a wrong or variant slug, or an API that is dark for a board "
                 "that is still listed: it is not proof the board closed. Look at jobs.ashbyhq.com/<slug> before retiring "
                 "the row, and do not probe it again")
    notes_cover = ("keyword", "api_host")
    search_doc = ("GET", "https://api.ashbyhq.com/posting-api/job-board/{board_id}?includeCompensation=true", "",
                  "no paging and no search term: one request returns the whole board, descriptions included, and terms "
                  "are matched against the titles locally")
    fetch_doc = "https://api.ashbyhq.com/posting-api/job-board/{board_id}?includeCompensation=true"
    probe_request = ("https://api.ashbyhq.com/posting-api/job-board/{board_id}?includeCompensation=true", None)
    ids = ("board_id",)
    skill = "ashby.md"
    board_fetch = True                   # the posting fetch IS the board list: one answer serves every posting of a board
    capabilities = {"keyword": LOCAL, "location_filter": UNPROVEN, "page_size": None, "page_size_max": None,
                    "count_cap": None, "paging": WHOLE_BOARD, "max_offset": None, "min_delay": 1.0,
                    "min_delay_source": "default", "description": "descriptionHtml",
                    "identity": BY_EYE}
    notes = (
        "every employer's board is asked on ONE shared API host (api.ashbyhq.com), so a refusal (401/403) or a second "
        "429 from it stops the run for every remaining board of this system",
        "the API has no keyword search: the board is pulled once per run and each term is matched against the titles "
        "by WHOLE WORD (a title matches when every word of the term is in it as a word of its own, case ignored), so "
        "a term found only in a description, or only inside a longer word, finds nothing",
        "a 200 with a plausible count does not prove the slug belongs to the employer (a bare slug can be an unrelated "
        "company): compare the sample titles the probe prints with the employer, and record a match with ats_mark.py "
        "(confirmed), before trusting a row",
        "there is no single-posting call: a posting is taken by its id from the whole board list, which the posting "
        "fetcher asks for at most once per board per run and reuses for every other posting of that board (counted as "
        "no request); a posting missing from the list is reported as not listed, not as closed",
        "a 404 from the posting API is not proof the board closed (the API can be dark for a listed board, and slug "
        "variants are real): look at the board page before marking the row retired, and do not probe it again",
        "a board too large to read in one response is reported as too large and never read in part: the probe records "
        "such a row as partial, and it is left to the board page or a browser pass",
        "every public posting URL is jobs.ashbyhq.com/<org>/<id>, the form the skill records: the posting's own jobUrl "
        "when it is exactly that form for its id (the org then in the employer's own case), else built from the row's "
        "slug, whatever host the row carries; for a row on another front-end host that form is unproven",
    )

    def base(self, row):
        return f"https://{self.api_host}/posting-api/job-board/{seg(row['board_id'])}?includeCompensation=true"

    def request(self, row, query="", offset=0, limit=None):
        # no term, no offset and no limit are sent: none is recorded for this API, so every
        # search of a board is this one request (the one the skill verifies)
        return self.base(row), None

    def read(self, data):
        jobs = data.get("jobs") if isinstance(data, dict) else None           # key observed 2026-11-20 (the skill)
        if not isinstance(jobs, list):
            return False, None, []
        return True, len(jobs), jobs          # the total is what this response listed: the whole board

    def usable(self, key):
        return isinstance(key, str) and bool(UUID.fullmatch(key))              # UUID job ids (the skill)

    def first_key(self, page):
        key = super().first_key(page)
        return text(key) if key is not None else None

    def listing(self, row, item):
        jid = text(item.get("id"))                                            # key observed 2026-11-20 (the skill)
        jid = jid if self.usable(jid) else ""
        where = item.get("location")
        return {"title": text(item.get("title")),
                "job_id": jid,
                "url": self.posting_url(row, item, jid),
                "location": text(where) if isinstance(where, str) else "",    # a string, the employer's own label
                "posted": "",                 # `publishedAt` can be a republish date (the skill), so none is claimed
                "fetch_key": jid, "api_url": self.fetch_url(row, jid) if jid else ""}

    def posting_url(self, row, item, jid):
        """The public posting URL: the item's own `jobUrl` when it is
        `https://jobs.ashbyhq.com/<org>/<this id>` (the org in the employer's own letter case, as a
        tracker copies it, so exact-URL dedup matches), else the same form built from the row's slug;
        '' without a usable id."""
        if not jid:
            return ""
        given = item.get("jobUrl")
        if isinstance(given, str):
            try:
                got = urllib.parse.urlparse(given)
            except ValueError:
                got = None
            parts = got.path.split("/") if got else []
            if (got and got.scheme == "https" and (got.hostname or "").lower() == self.front_end and got.port is None
                    and not got.query and not got.fragment and not got.params and not got.username
                    and len(parts) == 3 and parts[0] == "" and parts[1] and parts[2] == jid):
                return f"https://{self.front_end}/{parts[1]}/{jid}"
        return f"https://{self.front_end}/{seg(row['board_id'])}/{jid}"

    def fetch_url(self, row, key):
        return self.base(row)                 # no single-posting call is recorded: the fetch is the board list

    def same_place(self, final):
        """True when an answer came from the shared API host over https: anything else (another
        host, plain http) is not this system's answer, whatever it holds."""
        try:
            got = urllib.parse.urlparse(str(final or ""))
        except ValueError:
            return False
        return got.scheme == "https" and (got.hostname or "").lower() == self.api_host

    def fetch(self, row, listing, call=call, memo=None):
        """The board list, from which the item whose `id` is the key is taken as the posting;
        `data` is that item, so `describe` reads one posting as on any other system. With `memo`
        (a dict the caller keeps for ONE run; `board_fetch` says this module takes it) each
        board's list is asked for ONCE: its answer is held, read once, under the list's URL, and
        every later posting of that board is picked from it with `asked=False` (no request). A
        429 is never held, so the caller's one re-ask reaches the network."""
        url = self.fetch_url(row, listing["fetch_key"])
        held = memo.get(url) if memo is not None else None
        if held is None:
            status, payload, final = call(url)
            held = self.board_answer(status, payload, final)
            if memo is not None and status != 429:
                memo[url] = held
            asked = True
        else:
            asked = False
        status, final, jobs, why = held
        key = str(listing["fetch_key"])
        if jobs is None:
            return Posting(status, False, final, None, why, asked=asked)
        for item in jobs:
            if isinstance(item, dict) and text(item.get("id")) == key and self.usable(key):
                return Posting(status, True, final, item, "", asked=asked)
        return Posting(status, False, final, None, self.fetch_miss, asked=asked)

    def remember(self, memo, row, page):
        """Hold a search Page as the board list's answer: the search request IS the list's URL (the
        probe's one request), so a posting is picked from `page.raw` with no second request. Only a
        readable list from the API host is held; anything else is left for `fetch` to ask."""
        url = self.request(row)[0]
        if (url == self.fetch_url(row, "") and page.status == 200 and page.shape_ok and not page.too_large
                and self.same_place(page.final_url) and isinstance(page.raw, list)):
            memo[url] = (page.status, page.final_url, page.raw, "")

    def board_answer(self, status, payload, final):
        """(status, final URL, the list's jobs or None, why a 200 is not a list): one answer of the
        board list, read ONCE however many postings are then picked from it."""
        if status != 200:
            return status, final, None, ""
        if isinstance(payload, Cut):
            return status, final, None, "the board list is too large to read in one response"
        if not self.same_place(final):
            return status, final, None, "the board list did not end on the API host over https, so it is not an answer"
        shape_ok, _, jobs = self.read(jload(payload))
        if not shape_ok:
            return status, final, None, "the board list did not parse as the posting API's list"
        return status, final, jobs, ""

    def posting_problem(self, row, key, status, data, final):
        """What was wrong with a 200 that `fetch` did not take as the posting; '' when `data` is
        the posting asked for (an object carrying that id, answered by the API host)."""
        if not self.same_place(final):
            return "the board list did not end on the API host over https, so it is not an answer"
        if not isinstance(data, dict) or text(data.get("id")) != str(key):
            return self.fetch_miss
        return ""

    def posting_ok(self, row, key, status, data, final):
        return status == 200 and not self.posting_problem(row, key, status, data, final)

    def describe(self, data):
        """`descriptionHtml` (the skill: the FULL posting, plain HTML, nothing to unescape), `title`,
        `location` (a string) and `remote` from `workplaceType` (`Remote`, `Hybrid`, `OnSite`;
        blank when null, which means unstated). `posted` is left blank: `publishedAt` can be a
        republish date. `isRemote` is not read: it is true on Hybrid postings too."""
        if not isinstance(data, dict):
            return None
        desc = data.get("descriptionHtml")
        where = data.get("location")
        workplace = data.get("workplaceType")
        return {"desc": desc if isinstance(desc, str) else "", "title": text(data.get("title")),
                "location": text(where) if isinstance(where, str) else "",
                "remote": text(workplace) if isinstance(workplace, str) else "", "posted": ""}

    def method_note(self, page):
        return (f"{len(self.sample(page))} sample title(s) shown to the run; "
                "a 200 does not prove the slug is this employer's")


ADAPTER = Ashby()
