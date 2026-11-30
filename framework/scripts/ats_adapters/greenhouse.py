"""The Greenhouse adapter: the boards API's whole-board list and single posting (with its description), and how little else of that API is established.

One of the per-system modules of the ats_adapters package; registered in its __init__.py.
Where each fact comes from: framework/skills/ats/greenhouse.md, "Boards API" (confirmed
2026-10-02): `https://boards-api.greenhouse.io/v1/boards/<token>/jobs` returns every
requisition of a board and `.../jobs/<id>` returns one posting; the token is the row's
`board_id`; job ids are numeric; `location.name` is the employer's own label; `updated_at` is
not a posting date (so `posted` is left blank). The same skill, "Single-posting fields"
(observed 2026-11-30 on 20 boards): the list is an object whose `jobs` is a list, each item
with a numeric `id`, a `title` and a `location` object with `name`; the single posting has
the same keys, its `id` equal to the id asked for, plus `content`, the full description as
HTML whose markup is entity-escaped, so `describe` unescapes it once. The public posting address
`job-boards.greenhouse.io/<token>/jobs/<id>` is the form that skill names, and it is the ONLY
form this adapter builds: a row whose `host` is another front end (an older vendor host, an
employer's own careers domain) gets the same address, which is unproven for such a row. A
URL is never invented on a host the skill does not name.

WHAT IS ESTABLISHED SINCE 2026-11-30, AND WHAT IS STILL NOT CLAIMED.
  the description   `content` on the single posting (the skill's "Single-posting fields"), so
                    `description` is `content` and ats_fetch_postings.py fetches the posting
                    itself. `describe` returns it passed through `html.unescape` ONCE (the API
                    escapes the markup), plus `title` and `location.name`; `remote` and
                    `posted` are left blank (`updated_at` is not a posting date).
                    `?content=true` is still not sent: the harvest reads titles only, and it
                    would multiply the response.
  the JSON keys     `jobs`, `id`, `title` and `location.name` were observed on 2026-11-30. They
                    are still read with `.get`: a missing key gives "unexpected shape", no
                    fetchable id or a blank title, never a wrong value. A single posting counts
                    as THE posting only when it is a JSON object whose `id` is the id that was
                    asked for: anything else makes the probe write `partial` and say why, never
                    `yes`. `absolute_url` (the employer's own posting page, possibly on its
                    careers domain) was seen too, and is not read: posting URLs are built as below.
  keyword search    The API has none. `keyword` is `local`: the board is pulled ONCE and each
                    term is matched against the titles by the harvester, by whole word. (The skill records a
                    server-rendered keyword page on the front end, which matches on the
                    posting's content; it is HTML, and this adapter does not read it.)

THE API HOST IS SHARED. Every employer's board is asked on `boards-api.greenhouse.io`, not on
the row's `host` (the public front end), so `api_host` is declared and the per-host stop rules
act on that one host: one refusal, or its second 429, ends the run for every remaining board.
That is intended. An answer counts only when it came from that host over https: a list or a
posting that landed anywhere else is not an answer (`same_place`).

A 404 IS NOT A BAD MINUTE HERE. The skill: "a 404 means a different token or a different ATS".
So `not_found` is declared, and the harvester prints the marks to choose from (corrected,
moved, retired) for a board whose list answers 404, and no probe command.

A BOARD TOO LARGE FOR ONE RESPONSE. The skill records that the whole-board list of a large
employer can exceed a fetch size limit. A response longer than base.READ_LIMIT is never read
in part: the harvester reports it as too large, the probe records the row `partial` (its
search answers but cannot be read whole), and the board is left to the keyword front end the
skill describes, by hand or by browser.

IDENTITY AND LIVENESS (the skill's two cautions). A 200 with a plausible count does not prove
the token belongs to the employer: the probe prints sample titles for a reader (a person or the
coordinating session) to compare, and no code can prove it. The single-posting API returns closed postings and carries no status, so
a posting that fetches is not proof it is open. `identity` is `by-eye` in the capabilities.
"""
import html
import re
import urllib.parse

from .base import BY_EYE, LOCAL, UNPROVEN, WHOLE_BOARD, Adapter, seg, text


class Greenhouse(Adapter):
    name, label = "greenhouse", "greenhouse boards-api"
    method = "greenhouse boards-api list + posting"
    fetch_miss = "fetch did not parse as the posting asked for"
    key_field, key_default, key_example = "id", None, "77"
    api_host = "boards-api.greenhouse.io"
    front_end = "job-boards.greenhouse.io"       # the public posting host the skill names: EVERY posting URL is built on it
    not_found = ("on this system a 404 is a wrong board token or an employer that moved to another system, not a bad "
                 "minute and not proof the board closed: do not probe it again")
    notes_cover = ("keyword", "api_host")
    search_doc = ("GET", "https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs", "",
                  "no paging and no search term: one request returns the whole board, and terms are matched against "
                  "the titles locally")
    fetch_doc = "https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs/{id}"
    probe_request = ("https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs", None)
    ids = ("board_id",)
    skill = "greenhouse.md"
    capabilities = {"keyword": LOCAL, "location_filter": UNPROVEN, "page_size": None, "page_size_max": None,
                    "count_cap": None, "paging": WHOLE_BOARD, "max_offset": None, "min_delay": 1.0,
                    "min_delay_source": "default", "description": "content",
                    "identity": BY_EYE}
    notes = (
        "every employer's board is asked on ONE shared API host, so a refusal (401/403) or a second 429 from it stops "
        "the run for every remaining board of this system",
        "the API has no keyword search: the board is pulled once per run and each term is matched against the titles "
        "by WHOLE WORD (a title matches when every word of the term is in it as a word of its own, case ignored), so "
        "a term found only in a description, or only inside a longer word, finds nothing",
        "a 200 with a plausible count does not prove the token belongs to the employer: compare the sample titles the "
        "probe prints with the employer, and record a match with ats_mark.py (confirmed), before trusting a row",
        "the single-posting API returns closed postings and carries no status, so a posting that fetches is not proof "
        "it is open; only ids that came from a harvest listing are fetched",
        "a board too large to read in one response is reported as too large and never read in part: the probe records "
        "such a row as partial, and it is left to a keyword front end or a browser pass",
        "a 404 from a board's list means the token is wrong or the employer moved to another system: it is corrected, "
        "moved or retired with ats_mark.py, not probed again",
        "every public posting URL is built as job-boards.greenhouse.io/<token>/jobs/<id>, the one form the skill "
        "establishes, whatever host the row carries; for a row on another front-end host that form is unproven",
    )

    def base(self, row):
        return f"https://{self.api_host}/v1/boards/{seg(row['board_id'])}/jobs"

    def request(self, row, query="", offset=0, limit=None):
        # no term, no offset and no limit are sent: the API takes none of them (the skill records
        # a whole-board list only), so every search of a board is this one request
        return self.base(row), None

    def read(self, data):
        jobs = data.get("jobs") if isinstance(data, dict) else None          # key observed 2026-11-30 (the skill)
        if not isinstance(jobs, list):
            return False, None, []
        return True, len(jobs), jobs          # the total is what this response listed: the whole board

    def usable(self, key):
        return isinstance(key, str) and bool(re.fullmatch(r"[0-9]{1,20}", key))    # numeric job ids (the skill)

    def first_key(self, page):
        key = super().first_key(page)
        return text(key) if key is not None else None

    def listing(self, row, item):
        jid = text(item.get("id"))                                           # key observed 2026-11-30 (the skill)
        jid = jid if self.usable(jid) else ""
        where = item.get("location")
        where = text(where.get("name")) if isinstance(where, dict) else ""   # `location.name`: the employer's own label
        return {"title": text(item.get("title")),                            # key observed 2026-11-30 (the skill)
                "job_id": jid,
                "url": f"https://{self.front_end}/{seg(row['board_id'])}/jobs/{jid}" if jid else "",
                "location": where,
                "posted": "",                 # `updated_at` is not a posting date (the skill), so none is claimed
                "fetch_key": jid, "api_url": self.fetch_url(row, jid) if jid else ""}

    def fetch_url(self, row, key):
        return f"{self.base(row)}/{seg(key)}"

    def same_place(self, final):
        """True when an answer came from the shared API host over https: anything else (another
        host, plain http) is not this system's answer, whatever it holds."""
        try:
            got = urllib.parse.urlparse(str(final or ""))
        except ValueError:
            return False
        return got.scheme == "https" and (got.hostname or "").lower() == self.api_host

    def posting_problem(self, row, key, status, data, final):
        """THE posting is a JSON object whose `id` is the id asked for, answered by the API host
        over https. Anything else says what was wrong, and the probe writes `partial`."""
        if not self.same_place(final):
            return "the posting fetch did not end on the API host over https, so it is not an answer"
        if not isinstance(data, dict):
            return "the posting fetch did not return a JSON object"
        if "id" not in data or data["id"] is None:
            return "the posting carried no id, so it cannot be told from an error object"
        if text(data["id"]) != str(key):
            return "the posting carried another id than the one asked for"
        return ""

    def posting_ok(self, row, key, status, data, final):
        return status == 200 and not self.posting_problem(row, key, status, data, final)

    def describe(self, data):
        """`content` (the skill's "Single-posting fields", observed 2026-11-30): the description as
        HTML whose markup the API entity-escapes, so it is unescaped ONCE here. `updated_at` is
        not a posting date and nothing says remote, so `posted` and `remote` are left blank."""
        if not isinstance(data, dict):
            return None
        desc = data.get("content")
        where = data.get("location")
        return {"desc": html.unescape(desc) if isinstance(desc, str) else "", "title": text(data.get("title")),
                "location": text(where.get("name")) if isinstance(where, dict) else "",
                "remote": "", "posted": ""}

    def method_note(self, page):
        return (f"{len(self.sample(page))} sample title(s) shown to the run; "
                "a 200 does not prove the token is this employer's")


ADAPTER = Greenhouse()
