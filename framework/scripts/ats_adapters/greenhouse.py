"""The Greenhouse adapter: the boards API's whole-board list and single posting, and how little else of that API is established.

One of the per-system modules of the ats_adapters package; registered in its __init__.py.
Where each fact comes from: framework/skills/ats/greenhouse.md, "Boards API" (confirmed
2026-10-02): `https://boards-api.greenhouse.io/v1/boards/<token>/jobs` returns every
requisition of a board and `.../jobs/<id>` returns one posting; the token is the row's
`board_id`; job ids are numeric; `location.name` is the employer's own label; `updated_at` is
not a posting date (so `posted` is left blank). The public posting address
`job-boards.greenhouse.io/<token>/jobs/<id>` is the form that skill names.

WHAT IS NOT ESTABLISHED, AND IS THEREFORE NOT CLAIMED.
  the description   The skill says the single posting "returns the full JD" and that
                    `?content=true` lists a board with it, but it names no FIELD that carries
                    the text. So `description` is `unproven`, `describe` reads nothing, and
                    ats_fetch_postings.py fetches no posting of this system (it writes the
                    public URLs for fetch_jds.py instead). `?content=true` is not sent: the
                    harvest reads titles only, and it would multiply the response.
  the JSON keys     `jobs`, `id` and `title` are not named by the skill. They are read with
                    `.get`: a wrong key gives "unexpected shape", no fetchable id or a blank
                    title, never a wrong value.
  keyword search    The API has none. `keyword` is `local`: the board is pulled ONCE and each
                    term is matched against the titles by the harvester. (The skill records a
                    server-rendered keyword page on the front end, which matches on the
                    posting's content; it is HTML, and this adapter does not read it.)

THE API HOST IS SHARED. Every employer's board is asked on `boards-api.greenhouse.io`, not on
the row's `host` (the public front end), so `api_host` is declared and the per-host stop rules
act on that one host: one refusal ends the run for every remaining board. That is intended.

IDENTITY AND LIVENESS (the skill's two cautions). A 200 with a plausible count does not prove
the token belongs to the employer: the probe prints sample titles for a person to compare, and
no code can prove it. The single-posting API returns closed postings and carries no status, so
a posting that fetches is not proof it is open.
"""
import re

from .base import LOCAL, UNPROVEN, WHOLE_BOARD, Adapter, seg, text, valid_host


class Greenhouse(Adapter):
    name, label = "greenhouse", "greenhouse boards-api"
    method = "greenhouse boards-api list + posting"
    fetch_miss = "fetch did not parse as the posting asked for"
    key_field, key_default, key_example = "id", None, "77"
    api_host = "boards-api.greenhouse.io"
    front_end = "job-boards.greenhouse.io"       # the public posting host the skill names, when the row has none
    search_doc = ("GET", "https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs", "",
                  "no paging and no search term: one request returns the whole board, and terms are matched against "
                  "the titles locally")
    fetch_doc = "https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs/{id}"
    probe_request = ("https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs", None)
    ids = ("board_id",)
    skill = "greenhouse.md"
    capabilities = {"keyword": LOCAL, "location_filter": UNPROVEN, "page_size": None, "page_size_max": None,
                    "count_cap": None, "paging": WHOLE_BOARD, "max_offset": None, "min_delay": 1.0,
                    "min_delay_source": "default", "description": UNPROVEN}
    notes = (
        "every employer's board is asked on ONE shared API host, so a refusal (401/403) or a second 429 from it stops "
        "the run for every remaining board of this system",
        "the API has no keyword search: the board is pulled once per run and each term is matched against the titles "
        "(a title matches when it holds every word of the term), so a term found only in a description finds nothing",
        "a 200 with a plausible count does not prove the token belongs to the employer: compare the sample titles the "
        "probe prints with the employer before trusting a row",
        "the single-posting API returns closed postings and carries no status, so a posting that fetches is not proof "
        "it is open; only ids that came from a harvest listing are fetched",
        "a board too large to read in one response is reported as an unexpected shape, never read in part",
    )

    def base(self, row):
        return f"https://{self.api_host}/v1/boards/{seg(row['board_id'])}/jobs"

    def request(self, row, query="", offset=0, limit=None):
        # no term, no offset and no limit are sent: the API takes none of them (the skill records
        # a whole-board list only), so every search of a board is this one request
        return self.base(row), None

    def read(self, data):
        jobs = data.get("jobs") if isinstance(data, dict) else None          # unproven key name
        if not isinstance(jobs, list):
            return False, None, []
        return True, len(jobs), jobs          # the total is what this response listed: the whole board

    def usable(self, key):
        return isinstance(key, str) and bool(re.fullmatch(r"[0-9]{1,20}", key))    # numeric job ids (the skill)

    def first_key(self, page):
        key = super().first_key(page)
        return text(key) if key is not None else None

    def listing(self, row, item):
        jid = text(item.get("id"))                                           # unproven key name
        jid = jid if self.usable(jid) else ""
        where = item.get("location")
        where = text(where.get("name")) if isinstance(where, dict) else ""   # `location.name`: the employer's own label
        front = row.get("host") if valid_host(row.get("host")) else self.front_end
        return {"title": text(item.get("title")),                            # unproven key name
                "job_id": jid,
                "url": f"https://{front}/{seg(row['board_id'])}/jobs/{jid}" if jid else "",
                "location": where,
                "posted": "",                 # `updated_at` is not a posting date (the skill), so none is claimed
                "fetch_key": jid, "api_url": self.fetch_url(row, jid) if jid else ""}

    def fetch_url(self, row, key):
        return f"{self.base(row)}/{seg(key)}"

    def posting_ok(self, row, key, status, data, final):
        # a JSON object, and where it carries an id, the id that was asked for
        return isinstance(data, dict) and bool(data) and text(data.get("id", key)) == str(key)

    def method_note(self, page):
        return (f"{len(self.sample(page))} sample title(s) shown to the run; "
                "a 200 does not prove the token is this employer's")


ADAPTER = Greenhouse()
