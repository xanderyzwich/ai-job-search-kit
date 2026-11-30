"""Per-system adapters for the ATS board map: how a search and a posting fetch are built and read, and what each API can do.

A PACKAGE, imported as `import ats_adapters` by ats_probe.py (which asks one question of a
board: does a search and a fetch answer today?), by ats_harvest.py (which pages a search for
listings), by ats_fetch_postings.py (which fetches the postings a harvest kept) and by
ats_common.py (which reads `ADAPTER_IDS` from here). Not run on its own.
The requests, the response parsing, the capability facts and the 429 manners exist HERE and
nowhere else, so the three scripts cannot disagree about how a system is asked.

  base.py            what every adapter shares: `call`, the 429 manners (`ask_politely`), the
                     redirect and refusal handling, and the Page, Posting and Adapter shapes
  <system>.py        ONE module per system: its adapter class (the search and the fetch), the
                     ids its requests need, its `capabilities`, and the name of its skill
  __init__.py        this file: the registry, and the tables assembled from the modules

ADDING A SYSTEM IS ONE MODULE AND ONE LINE IN CODE. (1) One module here, shaped like the
others, ending in `ADAPTER = <its class>()`; its class declares everything the checklist
names (only what was seen to work; everything else `unproven`). (2) Its module name in
`SYSTEM_MODULES` below: the one line that registers it. ats_common.ADAPTER_IDS, the probe's
table and the README rows are all read from the registered modules. EVERY STEP, IN ORDER
(the skill, each attribute the class declares, the README rows, the tests, the first probe),
is under "When a system gets an adapter" in framework/ats_boards/README.md, which is the one
full list; do not work from this paragraph alone.

A CAPABILITY VALUE NO SYSTEM HAS HAD BEFORE is more than a module: its constant and docstring
line in base.py, its name in the re-export list below, a branch in `readme_capability_row`
when the README's table should word it, and the script that must act on it (with a test).

PER SYSTEM (`ADAPTERS[<system>]`, the system being the working file's name):
  search(row, query="", offset=0)   -> Page: status, total, listings (title, job_id, url,
                                       location, posted, where the response has them)
  fetch(row, listing)               -> Posting: status, ok (the body parsed as the posting)
  describe(posting data)            -> the job description and the other fields a skill
                                       establishes the posting carries, or None
`row` is a row of the system's working file (host, board_id, site). Neither call sleeps,
retries around a refusal, signs in or submits anything; pacing belongs to the caller.

CAPABILITIES SAYS ONLY WHAT THIS REPOSITORY HAS SEEN WORK (the keys and the rule are in
base.py's docstring). The README's request table, capability table and code-and-skill table
are rendered from this package (`readme_request_row`, `readme_capability_row`,
`readme_system_row`) and a test compares them, so they cannot drift.

WHAT IS RE-EXPORTED. Every name the scripts and the tests reach as `ats_adapters.<name>`,
with one deliberate exception: `_SAME_HOST`, the opener `call` reads from base.py. Replace it
where it lives (`ats_adapters.base._SAME_HOST`); a copy here could be replaced to no effect,
and the real opener would then go to the network.
"""
import importlib
import time                      # noqa: F401  (re-exported: the scripts' tests still the clock through here)
import urllib.request            # noqa: F401  (re-exported for the same reason)

from . import base
from .base import (BY_EYE, HOST_RE, IP_RE, LOCAL, MAX_429, NOT_FLAGGED, READ_LIMIT, RETRY_AFTER_MAX, UA,  # noqa: F401
                   UA_CLASS, UNPROVEN, WAIT_429, WHOLE_BOARD, Adapter, Cut, Page, Posting, _SameHost, ask_politely,
                   call, fill, is_transient, jload, retry_after, seg, text, valid_host)

# THE REGISTRY. One module per system, in the order the README's tables list them; a new
# system adds its module's name here and nowhere else in code.
SYSTEM_MODULES = ("workday", "oracle", "eightfold", "amazon_jobs", "greenhouse", "ashby")  # leak-scan: allow

ADAPTERS = {}
for _module in SYSTEM_MODULES:
    _adapter = importlib.import_module(f".{_module}", __name__).ADAPTER
    assert _adapter.name and _adapter.name not in ADAPTERS, f"{_module}: a system is registered once, under its own name"
    assert isinstance(_adapter.capabilities, dict), f"{_module}: an adapter and its capabilities are declared together"
    ADAPTERS[_adapter.name] = _adapter
# What each system's search API can do, as far as this repository has seen: each module's own entry.
CAPABILITIES = {name: a.capabilities for name, a in ADAPTERS.items()}
# The probe's name for the same fact: the totals that are a floor, per system.
CAPS = {name: (cap["count_cap"],) for name, cap in CAPABILITIES.items() if cap["count_cap"]}
# The columns of a map row each system's requests need. ats_common.ADAPTER_IDS is this object.
ADAPTER_IDS = {name: tuple(a.ids) for name, a in ADAPTERS.items()}


def readme_request_row(system):
    """The README's request-table row for one system, rendered from the adapter."""
    a = ADAPTERS[system]
    verb, url, body, paging = a.search_doc
    limit = a.cap["page_size"]
    search = f"`{verb} {fill(url, limit=limit)}`"
    if body:
        search += f" with `{fill(body, limit=limit)}`"
    return f"| `{system}` | {search}; {paging} | `GET {a.fetch_doc}` |"


def readme_capability_row(system):
    """The README's capability-table row for one system, rendered from CAPABILITIES."""
    c = CAPABILITIES[system]
    size = str(c["page_size"]) + (f" (up to {c['page_size_max']})" if c["page_size_max"] != c["page_size"] else "")
    cap = f"{c['count_cap']:,}" if c["count_cap"] else "none recorded"
    paging = f"`{c['paging']}`" if c["paging"] != UNPROVEN else UNPROVEN
    if c["paging"] == WHOLE_BOARD:
        size, paging = "the whole board", "none: one request returns every listing"
    if c["max_offset"]:
        paging += f" (rows stop at {c['max_offset']:,})"
    pace = f"{c['min_delay']}s, " + ("the spacing its skill records" if c["min_delay_source"] == "skill" else "the tools' default floor")
    desc = f"`{c['description']}`" if c["description"] != UNPROVEN else UNPROVEN
    keyword = "local: none on the server, terms are matched against titles by whole word after one pull" if c["keyword"] == LOCAL else c["keyword"]
    return f"| `{system}` | {keyword} | {c['location_filter']} | {size} | {cap} | {paging} | {pace} | {desc} |"


def readme_system_row(system):
    """The README's code-and-skill row for one system: its adapter module and its skill, as links."""
    a = ADAPTERS[system]
    module = type(a).__module__.rsplit(".", 1)[-1] + ".py"
    skill = f"[`{a.skill}`](../skills/ats/{a.skill})" if a.skill else "none written yet"
    return f"| `{system}` | [`ats_adapters/{module}`](../scripts/ats_adapters/{module}) | {skill} |"
