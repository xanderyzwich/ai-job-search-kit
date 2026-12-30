# ats_boards/ — which job board does each employer run, and can a script search it?

A reference, not a search. It maps large US employers to the applicant-tracking
system behind their careers site and records, with a date, whether that board can
be searched and read **without a browser**. It exists so a sweep can start from
"pull every board of this system" instead of rediscovering each employer's site.

Nothing here is specific to one person's search. It holds facts about public
careers sites and nothing about who applied where, what was scored or what was
skipped.

## Start here: the overviews

There is one overview file per published list, each a single CSV of every company in it, the
system it runs, whether it is searchable without a browser, the job count the board reported,
the date last checked, and how: **[`data/fortune_500.csv`](data/fortune_500.csv)** (the
largest employers by revenue) and **[`data/sp500.csv`](data/sp500.csv)** (the S&P 500
constituents not already in the first). Open one in a spreadsheet and sort or filter any way you
like (`browserless = yes` is "a script can search it and read a posting"). They are
**generated**; do not edit them (see below).

**Coverage is partial and grows in steps.** A company that is missing has not been added yet,
which says nothing about whether it is a large employer or whether its board is searchable.
Every row needs a `source`; a row with a blank one is left out of every overview and
`build_ats_index.py --check` fails.

## The files that do the work

| File | What it is |
|---|---|
| `data/ats/<system>.csv` | One file per job-board system (`workday.csv`, `eightfold.csv`, …). **These are what a sweep reads and the scripts below write** (the identifier, the marker and the probe; never a person). Everything in one file is the same system, so pulling every board of that system is reading one file. The folder also holds `.lock`, an empty file the writers lock so two of them cannot overwrite each other; git ignores it. |
| `../scripts/ats_identify.py` | Step one: identifies which system each employer in a list runs, in parallel, and files new rows with no verdict (`browserless` is seeded `untested` where a probe adapter exists, else `unknown`). |
| `data/log/observations.csv` | The append-only history: one dated line each time a board was identified, confirmed, probed, recorded, corrected, moved, retired, revived, superseded or removed. The working files say what is true now; this says how it came to be. Never edited, only added to. Seven columns: `date` (when it was seen), `company`, `system` (the working file the line is about), `host` (the board's host at that moment; for a move or a correction, the one it had before), `event` (one of the ten words above), `by` (what kind of observer saw it: `script`, `probe`, `browser`, `observed`; never who was looking or why) and `detail` (one fact about the public site; where a line ends or changes a board it begins with what the board was, `was <system> <host> <board_id> <site>`, and a retirement begins with `last verdict <value>`, so a long detail cannot push those off the end). Which action writes which event: `filed` writes `identified` (and `superseded` for the row it takes out of `unidentified.csv`), `live` writes `revived`, `moved` writes `moved` for the old board and `identified` for the new one, the identifier writes `identified` for a board and `recorded` for an employer it could not place, and the other actions write their own name. The log is counted: per employer and system, `identified` lines minus the lines that end a row (`moved`, `superseded`, `removed`) is the number of rows the working file must hold, which is how a row deleted by hand is noticed. The 1,015 lines the log started with on 2026-11-25 were reconstructed from the rows and from version history (a few describe a board that was seen gone before it was ever a row); every line after them was written as things happened, including later ones of that date. |
| `../scripts/ats_mark.py` | Everything a person, a browser pass or a sweep learns about one board goes through this: `filed`, `corrected`, `moved`, `retired`, `live`, `confirmed`, `recorded`, `removed`. It takes the `data/ats` folder itself (the validator and the index builder take `data`, one level up). It checks everything first (the company name, hosts, ids, the URL, the detail, one source per employer, one employer per board) and refuses bad input without changing anything; then it updates the row and adds a log line, all or nothing. Its check for personal text (an address, a phone number, a currency amount, first-person wording) is a net for the obvious shapes, not the rule: the rule is one fact about the public site, and a log line cannot be taken back. Quoted text is checked like any other: putting a sentence in quotation marks does not make it the site's, so a label that reads as first person (`'My applications'`) is refused and is described in other words ("the applications tab"). |
| `../scripts/validate_ats_boards.py` | Reads every working file and the log and reports anything malformed (columns, values, duplicates, a `yes` that is not earned, a stale overview). Runs at every close; run it yourself after any change. `validate_ats_boards.py <data dir>` checks a copy or a private folder of the same shape. |
| `../scripts/ats_common.py` | The one definition of the columns and vocabularies, shared by the scripts. |
| `../scripts/ats_adapters/` | The one definition of how each searchable system is asked and read, as a package: **one module per system** (its search and posting-fetch requests, the response parsing, where a posting carries its description, the ids its requests need, and its `capabilities`: what that API is known to do), a shared `base.py` (the one HTTP function, the one user agent, how a 429 is waited out, the redirect and refusal handling) and an `__init__.py` that registers the modules and assembles `ADAPTERS`, `CAPABILITIES`, `CAPS` and `ADAPTER_IDS`. A module may declare its own API host (`api_host`) where that is not the row's `host`. The probe, the harvester and the posting fetcher all `import ats_adapters`; the three per-system tables below are rendered from it. |
| `../scripts/ats_harvest.py` | Sweeps the map: searches the boards an owner picked (by name, or by rule with `--oldest N`: the N whose turn was longest ago) for that owner's terms and writes the listings to a private folder. `--list` prints the rows a script can search today, the one whose turn was longest ago first. `--vocab` is the vocabulary pass: one page per word of a private word list, to see what a board calls its jobs before its first sweep. It reads these files and never writes them (see "Sweeping from the map"). |
| `../scripts/ats_fetch_postings.py` | The step after a harvest: fetches the postings a harvest kept (or the ones the coordinator lists after dedup) through the same adapters and writes each job description to a private cache, with a completion gate that tells a closed posting and a system it cannot read from a failure worth another try. It never reads or writes these files. |
| `../dev/tests/test_ats_boards.py`, `../dev/tests/test_ats_harvest.py`, `../dev/tests/test_ats_fetch_postings.py` | Offline tests: the first covers the identifier, the probe, the marker, the index and the validator, the second the adapter package (every module registered, every registered system with its rows below), the harvester and the probe's shared-host rules, the third the posting fetcher (`python3 -m unittest test_ats_boards test_ats_harvest test_ats_fetch_postings test_fetch_jds` from `framework/scripts/`; no network, and every boundary-guard test runs against a temp folder standing in for the repository). Run them after changing any of these scripts. `../dev/tests/test_fetch_jds.py` holds the offline tests of the fallback script's refusal rule and input forms. |
| `../scripts/ats_probe.py` | Step two: the writer of a VERDICT (the hand-recorded exception is under "Rules" below) (`yes`, `partial`, `blocked`, `needs-browser`) and of the count, fetch result, date and method that go with it. It is run to prove a board the first time, to re-check a board a sweep reported gone or unusable (never one that refused: a refusal is recorded, not re-asked), and to refresh rows whose check is old; it is not a step of every sweep (see "Probe and rebuild"). A 401/403 from a host, or its second 429, stops that host for the rest of the run; a real run ends by printing the `build_ats_index.py` command, because the overviews are stale until it is run. |
| `data/identify_validation.csv` | A dated check of the identifier against fifty employers whose answers were known on that date: what it found, and a verdict per company. It is a record of that run; a later browser pass corrected a few of the reference answers, and the file is not rewritten. |
| `../scripts/build_ats_index.py` | Regenerates one overview per `source` (`data/<source>.csv`) from the per-system files. `--check` reports whether they are current. An optional `<data dir>` first argument rebuilds a copy or a private folder of the same shape; anything else on the command line is refused and nothing is written. |

Mechanics of searching each system (endpoints, data shapes, how listings lie) live
in the skills: **one file per ATS vendor in `../skills/ats/`**, linked per system in the table
under "Reading a system's file". (`../skills/boards/` is for job boards, surfaces that list many
employers' jobs, not for a vendor's API.) Those files say how; this folder says where.

## Columns of a working file

| Column | Meaning |
|---|---|
| `company` | Employer name as the list gives it. |
| `source` | The published list the row came from: `fortune_500` (the largest employers by revenue) or `sp500` (the S&P 500 constituents). Each source has its own overview file. |
| `careers_url` | The public careers page. |
| `host` | The host the board was identified on. For most systems that is also the host the API answers on; a system whose adapter declares its own API host (see "Reading a system's file") is asked there instead, and its rows keep the public front-end host here. |
| `board_id` | The system's own id: Workday tenant, Oracle site code (a number such as `CX_1001`, or the site's own name such as `careers`), Eightfold domain, Greenhouse board token, Ashby board slug (the `<slug>` of `jobs.ashbyhq.com/<slug>`), Taleo portal, BrassRing partner id, Paradox account, Phenom tenant. Blank where the system needs none. <!-- leak-scan: allow --> |
| `site` | Workday site name (the path segment after the tenant); BrassRing site id. Blank where the system has no second id. |
| `front_end` | Host of the employer's marketing careers site when it differs from `host`. Many large employers put a front end (Radancy, Jibe, Phenom, a search widget) over a vendor's applicant system; `host` is always the applicant system's own host (the one an API is probed against, or, for a system with one shared API host, that vendor's hosted board), never the employer's marketing front end. Phenom can be either: when the applicant system behind a Phenom site is known (even if Apply appears to stay on the Phenom site), that system is `host` and Phenom is `front_end`, because the system behind is what a script can search; when it is not known, the Phenom board itself goes in `host`. |
| `board_status` | Is the board still there? `live` (a search last answered on `status_on`, or someone saw a retired board working again on that date), `unverified` (never seen answering, or the probe's last search got a real non-answer: the probe sets this, with no date, when a `live` board answers `blocked`, `needs-browser` or `unknown`; a timeout, a 5xx or a certificate that would not verify changes nothing), or `retired` (someone saw it gone; the row is kept, marked, with its verdict cleared, never deleted). |
| `status_on` | The date of that status. |
| `identified_on`, `identified_by` | When and how the board was matched to the employer (`script: careers page`, `a posting's Apply link read in a browser`, `vendor-scoped web search`, …). The probe never touches them. Only a move rewrites them (the new board was identified anew). A correction keeps them, because how the employer's board was found is still how it was found; it changes the ids and the log keeps what they were. |
| `confirmed_on`, `confirmed_by` | When and how someone checked the board really is this employer's. Blank when nobody has. A correction and a move both clear them: the confirmation was of the ids the row had before. |
| `browserless` | Can a script search it? See below. |
| `verdict_source` | Who wrote that verdict: `probe`, or `recorded` (a person or a browser pass saw the board refuse a script, or chose not to probe it). The probe leaves `recorded` rows alone. Blank when there is no verdict yet. |
| `open_jobs` | Total postings the board reported to an EMPTY query on the check date. Never a keyword count. Some APIs stop counting at a round number (the probe notes it in `method`), so a total equal to that number is a floor. |
| `job_fetch_ok` | `yes` / `no`: whether one real posting from the search result could be fetched. |
| `last_checked` | Date of the verdict. A value with an old date is a claim, not a fact. |
| `method` | What the probe did, or who recorded the verdict and why. |
| `notes` | Quirks worth knowing. |

A row has three parts with different writers: its **identity** (who the board belongs to and how
that is known), its **board status** (is it still there) and its **verdict** (can a script search
it). Keeping them apart is what lets a verdict be re-checked, or a board be marked gone, without
losing how it was found.

An overview carries `ats` (taken from the file name) and a subset of these columns (status,
verdict, how the board was identified and confirmed, the careers page and the notes); the ids a
request needs (`host`, `board_id`, `site`) are in the working file.
`data/ats/unidentified.csv` is where an employer goes while its system is not known yet: it
holds the list for the browser pass (each row's `notes` say what the script tried), and a row
leaves it when a later run or a person places the employer.

`browserless` is one of: **`yes`** (search AND single-posting fetch both worked on
`last_checked`), **`partial`** (the search answered and a posting could not be fetched, or was not the posting asked for, or
the board is too large to read in one response; `method` says which), **`blocked`** (the server
refused the search to a script, recorded and never worked around; this says nothing about
whether the board can be IDENTIFIED, since a site that refuses a script usually serves a
browser normally), **`needs-browser`** (browser-issued
tokens, a login redirect, or JS-only rendering), **`untested`** (identified, adapter
exists, not yet probed), **`unknown`** (system not identified; or no adapter yet; or a row filed before its system had an adapter and not probed since, which has a blank `last_checked` and is probed like an `untested` one; or the probe could not place the board, for example a 404, a response in another shape, or a TLS certificate that would not verify, which is recorded and never bypassed: such a row has a `last_checked` and a `method` that says what was seen),
**`n/a`** (no central board).

## Rules that keep this public

- **ATS facts only.** No application status, no scores, no row added because someone
  was looking at that employer. Rows come from systematic public sources: the Fortune
  list, and later other published company lists, never from a private tracker or
  registry. An instance may keep its own smaller boards in a private folder of
  the same shape (one file per system, the same columns); nothing reads such a folder
  automatically (`ats_harvest.py --data <that folder>` sweeps it when asked).
- **Names only from the list, and where they came from.** Company names, no rank numbers, no
  list text. Both lists are Wikipedia pages by Wikipedia contributors, licensed CC BY-SA 4.0
  (<https://creativecommons.org/licenses/by-sa/4.0/>), fetched 2026-11-24:
  - [List of largest companies in the United States by revenue](https://en.wikipedia.org/wiki/List_of_largest_companies_in_the_United_States_by_revenue)
    for `fortune_500` (the first hundred only: no openly licensed Fortune list beyond that was found);
  - [List of S&P 500 companies](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies)
    for `sp500`, which holds only the constituents NOT already in `fortune_500` (so a company
    in both lists appears once, under `fortune_500`).

  The names are filtered and extended here with the project's own identifiers, probe results
  and notes. The company-name column stays under CC BY-SA 4.0 and keeps this attribution; the
  rest of each row is the project's work under the repository's MIT licence. To add a source,
  give it a short `source` name, file its rows with `ats_identify.py --source <name>`, run
  `build_ats_index.py`, and add its page and licence to this list.
- **Be a polite client.** The probe, the harvester and the posting fetcher send ONE user
  agent, a browser's (the string `fetch_jds.py` sends, defined once and read by
  `../scripts/ats_adapters/base.py`). They wait between requests, back off on 429, and record
  a 403 as `blocked`. What does not bend: it is one user agent for the whole run, never
  switched, rotated or varied after a 401/403, a CAPTCHA, a login wall or a robots rule; a
  refused request is never sent again, with those headers or any other; nothing signs in and
  nothing is retried around a refusal. A refusal stops that host for the rest of the run in
  all three, and is then RECORDED, not re-asked (see "Sweeping from the map"). The identifier
  is not one of the three: it sends its own identifying user agent (see "Identifying a board").
- **Which user agent earned a verdict is written in the row.** Every verdict the probe writes
  ends its `method` with `browser UA`. A verdict whose `method` has no such marker was earned
  with the earlier script user agent, before 2026-11-25. Those verdicts stand until the row
  is probed again, with one thing worth doing: a row that is `blocked` and probe-written may
  have been refused for the user agent alone, so it is worth ONE re-probe (`--only "Company
  Name"`); a row `recorded` by hand stays skipped unless forced by name.
- **A name in this folder is exempt from the employer-name leak scan, and only that**
  (`../dev/scripts/leak_scan.py`, `NAME_EXEMPT_DIRS`). Figures, addresses, phone numbers and
  person names are still checked here.
- **Verdicts are the probe's.** Do not hand-edit `browserless`, `verdict_source`, `open_jobs`,
  `job_fetch_ok`, `last_checked` or `method` (or any other column: every column has a script
  that writes it); fix the adapter or the identifiers and re-run the probe. The
  identifier seeds `untested` or `unknown` and the way a row was identified, never a
  verdict. The overview is regenerated, never edited. One exception is written into the
  row itself: where a person or a browser pass saw a board refuse or mis-answer a script, or its
  `robots.txt` disallows scripts, the row carries `blocked`, `needs-browser` or `unknown` with
  `verdict_source = recorded`, the date, and a `method` saying who recorded it and why
  (`ats_mark.py ... recorded` writes these). The probe skips every such row; only
  `--only "<company>" --force` probes one.

## When a board changes or disappears

Boards move: an employer changes vendor, a tenant is renamed, a site is switched off. A sweep is
usually what notices. Record it, do not delete the row:

```bash
# the board is gone (search answers 404, or the site redirects to the vendor's own page)
python3 framework/scripts/ats_mark.py framework/ats_boards/data/ats workday "Company Name" retired \
        --detail "search answers 404; the careers site no longer links this board"
# the employer now uses another board (same system, or --to-system for another vendor)
python3 framework/scripts/ats_mark.py framework/ats_boards/data/ats workday "Company Name" moved \
        --detail "careers site now links a different tenant" --to-host new.wd5.myworkdayjobs.com --to-board-id new --to-site Careers
python3 framework/scripts/build_ats_index.py
```

A `retired` row stays in its file, marked, and is skipped by the probe and by anything that
sweeps `board_status = live`. A moved row carries the new board, `unverified`, with its verdict
cleared (the old verdict was about the old board), and the log line keeps the old host and ids.
Before retiring a board, make sure it is gone and not just having a bad minute: a 404 or a
redirect to the vendor's own site is gone; a timeout or a 5xx is not. An employer with several
boards on one system needs `--host`, `--board-id` or `--site` to say which. `--detail` is
a fact about the public site: never a search term, and nothing about who was searching or why.
`ats_mark.py ... live` undoes a retirement when the board is seen working again, and only
that: it is refused on a board that is not `retired`. The revived row's verdict starts over
(`untested` where the probe has an adapter), so re-run the probe with `--only "Company Name"`
to earn its `yes` back. A verdict cannot be `recorded` on a retired board; bring it back with
`live` first. `ats_probe.py ... --only "Company Name" --force` also probes a retired board: if
a search answers, the board is revived and the log says so; if not, nothing is written and the
row stays retired.

A board that merely stops answering is not retired by anything automatic. When the probe gets a
real non-answer from a `live` board (a refusal, a 404, a response that needs a browser) it
writes that verdict and sets `board_status` back to `unverified`; whether the board is gone is
for a person or a sweep to see and mark. And a mark made while a probe run is in flight wins:
the probe re-reads each row before writing and leaves alone one that was retired, recorded by
hand or given other ids in the meantime.

## Identifying a board: follow the Apply link

The careers page is a poor witness and a posting's Apply link is a good one. Large
employers often put a marketing front end over a vendor's applicant system, so the
page names no system at all, and a static fingerprint misses them. In order, cheapest
first, stopping at the first that names a system:

1. **Links on the careers page** to a known vendor host.
2. **The sitemap, then one real posting:** read `robots.txt` for a sitemap, open one
   job URL, and read where its Apply link goes. The host names the system.
3. **A browser:** run a generic search, open a posting, click Apply (no sign-in, no
   submission) and read the host. Cheaper evidence that also held up on a few hundred
   employers: a web search scoped to a vendor's domain for the employer's name, then one
   request to that vendor's own public API to see the board is live and names the employer;
   and the DNS alias of the careers hostname, which often names the vendor outright. A
   row's `notes` say which kind of evidence it rests on. This is the only route for script-rendered sites and
   for the ones that refuse a script. It took under thirty minutes in total for nine employers (a few minutes each),
   cheap enough to run on whatever the first two leave, though a script is still the
   better first pass over a long list.

`framework/scripts/ats_identify.py` automates steps 1 and 2 of this ladder for a whole list,
in parallel, from a homepage: it takes a vendor link straight off the homepage when there is
one, else finds the careers link (on the employer's own domain, or a domain whose name IS the
employer's); scans the careers page; hops once to the real jobs site when the careers page
is only marketing; reads a Phenom front end's search-results page; and finally opens one
posting from the sitemap and reads where Apply goes. What it places is filed with no verdict;
what it cannot place is recorded as `unidentified` with what it tried, so the browser pass
has a list. It is polite by construction: it sends its own identifying user agent (not the
browser one the probe, the harvester and the posting fetcher share) and honours `robots.txt`
for it; one request per host per interval, `robots.txt`
read first and honoured for every path including a redirect's target, a host that refuses
twice left alone, a vendor's own pages never visited, and a certificate that will not verify
recorded and never bypassed. A row whose note says "link only; the tenant name does not match
the employer" is a candidate to confirm, not a fact. Its accuracy is recorded in
`data/identify_validation.csv`; employers with in-house systems, and ones that refuse a
script, are counted apart as not scriptable and are for the browser or stay unknown.

```bash
# the list has columns: company, website   (an optional careers_url column skips the homepage step)
# keep your own list and results under private/ (the script refuses to write inside the public repo)
python3 framework/scripts/ats_identify.py private/temp/list.csv --out private/temp/results.csv           # identify only
python3 framework/scripts/ats_identify.py private/temp/list.csv --out private/temp/results.csv \
        --merge private/ats_boards --source "<list name>"                                                # and file the rows
```

`--out` is required. `--workers` is 1 to 16 (default 8) and `--delay`, seconds between
requests to one host, is at least 1.0 (default 1.5). A company already placed is never
overwritten; one that was only `unidentified` is promoted when a later run places it; a
company that could not be tried at all is skipped, not filed.

**Your own employers do not go in `framework/ats_boards/`.** That folder is exempt from the
employer-name leak scan because it holds only employers from a published list, so the script
refuses to merge into it, or to write results anywhere in the public repository outside
`private/`, without `--public-list`. Merge a personal list into a private folder of the same
shape (one file per system, the same columns; its log is kept in a `log/` folder inside it); the script creates the folder if it is missing,
refuses an existing file whose header differs, and nothing else reads that folder automatically yet.
A separate careers domain with an unrelated name (an acronym, a brand) is not followed from a
homepage; give such an employer's careers page in a `careers_url` column.

Identification is step one; `ats_probe.py` proving a board is searchable is a separate, later step.

A Workday host does not always carry a pod number (`<tenant>.myworkdayjobs.com` exists), so
use a row's `host` as written and never rebuild it from the tenant; and a Workday board that
redirects to the vendor's community site is no longer served, whatever a search engine lists.

Two traps. A **requisition-id prefix can reveal a split** that one posting hides (one
employer sends US roles to one system and international roles to another, told apart
by the id), so open a US posting specifically and record one row per system. And a
**board can filter an empty query by location**, so an empty-query total is not always
the whole inventory; the probe's `open_jobs` is a lower bound there as it is at an API's
reporting cap.

**Filing by hand goes through `ats_mark.py`**, so the row gets its identity columns and its log
line (a row typed straight into a CSV fails the validator):

```bash
# a board found in a browser (an employer waiting in unidentified.csv is taken out of it)
python3 framework/scripts/ats_mark.py framework/ats_boards/data/ats icims "Company Name" filed --source sp500 \
        --by browser --detail "a posting's Apply link leads to this portal" --to-host careers-company.icims.com --to-board-id careers-company
# the ids on a row were wrong
python3 framework/scripts/ats_mark.py framework/ats_boards/data/ats icims "Company Name" corrected \
        --detail "the portal name in the link was misread" --to-host jobs-company.icims.com --to-board-id jobs-company
# the row was never this employer's board at all (the only action that deletes a row; it is logged)
python3 framework/scripts/ats_mark.py framework/ats_boards/data/ats icims "Company Name" removed \
        --detail "the portal belongs to a different company of a similar name"
python3 framework/scripts/build_ats_index.py
python3 framework/scripts/validate_ats_boards.py
```

A new system's file is created on first use (the folder itself must already exist and hold
only working files; `ats_mark.py` takes `data/ats`, the other two take `data`). Identification
that failed after the three steps is filed under `unidentified` with what was tried in
`--detail`; when the employer is later placed, by `filed` or by the identifier, that waiting
row is taken out and the log gets a `superseded` line for it. An employer with no central
board goes under `none`. **One row per board:** an employer with two systems, or two sites on
one system, has a row for each. A filing is refused, with nothing written, when the company
name is not one clean line, a host is not a bare host name, `--careers-url` is not an http(s)
URL, the employer is already listed under another `--source`, or the board is already filed
under another employer. A correction clears the row's verdict and its confirmation (both were
about the wrong ids) and keeps how the board was identified.

**When a system gets an adapter.** One module and one line in code; everything else here follows
from them, and nothing that is needed is left unwritten. In this order:

1. **Its skill first:** `../skills/ats/<system>.md`, recording what was seen to work on a real
   board, with the date. A capability, a field name or a pace is never written from memory of
   a vendor's API: what the skill does not record is `unproven` in the module.
2. **One module, `../scripts/ats_adapters/<system>.py`,** an `Adapter` subclass ending in
   `ADAPTER = <the class>()`. It declares, all of them:
   - `name` (the working file's name), `label`, `method` and `fetch_miss` (the words the probe
     writes into a verdict's `method`);
   - `ids`: the columns of a row its requests need. `host` is among them only when the API
     answers on the row's `host`;
   - `api_host`, when the API answers on a host that is NOT the row's `host` (one shared API
     host for every employer, or one fixed site). The scripts then do not require the row's
     `host`, existing rows keep the front-end host they were identified on, and the per-host
     stop rules act on the shared host: one refusal, or a second 429, ends the run for every
     remaining board of the system. That is intended; say it in `notes`;
   - `capabilities`, every key (the list is in `base.py`'s docstring; `identity` is `by-eye`
     where the skill records that a board id can answer for another company, else
     `not-flagged`): only what the skill
     records, anything else `unproven`. `keyword` is `yes`, `unproven`, or `local` when the API
     has no keyword search at all (the harvester then pulls the board ONCE per run and matches
     every term against the titles itself, never one request per term). `paging` is the
     parameter, `unproven`, or `whole-board` when one request returns every listing (then
     `page_size` is `None`). `min_delay_source` is `skill` only when the skill records a spacing,
     and `min_delay_evidence` then quotes the skill's words; `description` names the field that
     carries the job description only when the skill names it;
   - the search: `request`, `read`, `listing` (and `usable` where a fetch key has a shape,
     `query_problem` where a term can hold something the request cannot carry);
   - `key_field` and `key_default`, beside `key_example` on one line: the field of a search
     result that a fetch needs, and what stands in when it is absent. A module without
     `key_field` probes as "no fetchable id" (`partial`) and no test fails by name. `first_key`
     is overridden where the key needs normalising (a number that must become text);
   - where the row's `host` may not be the public posting host: a public posting host of its
     own (Greenhouse's `front_end`), used for EVERY posting URL the module builds, with a line
     in `notes` saying that form is unproven for rows on another front end;
   - `same_place`, where the API is one fixed host: an answer counts only when it came from
     that host over https; and `not_found`, where the skill records what a 404 of a board's
     search means (the harvester then prints marks, not a probe command);
   - the fetch: `fetch_url`, `posting_ok` (or `posting_problem`, which says in words what was
     wrong with a 200 that was not the posting; the probe writes those words into `method`
     and never `yes`); and `describe`, ONLY when `description` names a
     field. Without `describe` the posting fetcher fetches nothing for the system and hands its
     public URLs to `fetch_jds.py` instead, which is the right result for an unproven field;
   - `board_fetch = True`, where no single-posting call is recorded and the posting fetch IS the
     board's whole list (Ashby): `fetch` then takes the fetcher's per-run `memo`, asks for each
     list once, and returns `asked=False` for a posting read from an answer already held;
     and `remember`, which holds the probe's search answer as that list, so a probe costs one request;
   - `search_doc`, `fetch_doc` and `key_example` (the README rows below are rendered from them,
     and a test checks the documented request is the one sent), and `probe_request`: the URL
     template and body bytes of the probe's one-row request, which the map's verdicts for the
     system will be earned with;
   - `skill` (the skill's file name), and `notes`: one line per caution a person running a
     sweep must know (a shared host, a board token that can belong to another company, a
     posting API that answers for closed postings). `method_note` adds to the probe's `method`
     where a 200 does not prove identity, and the probe then prints sample titles (declare
     `identity` as `by-eye` with it: a test holds the two together). `notes_cover` names the
     generated plan cautions (`keyword`, `api_host`) that the module's own notes already
     state, so a plan prints each once.
3. **One line:** its module name in `SYSTEM_MODULES` in `../scripts/ats_adapters/__init__.py`.
   Nothing else in the scripts changes: `ADAPTER_IDS` in `ats_common.py` is read from the
   package (the package never imports `ats_common.py`, so there is no cycle), and the probe,
   the harvester and the posting fetcher take every registered system as it is. A capability
   VALUE no system has had before is the exception (as `local`, `whole-board` and `by-eye`
   were): the script that must act on it is taught it, with a test; the value gets a constant
   and a docstring line in `base.py`, its name in the re-export list of `__init__.py`, a
   branch in `readme_capability_row` when the table below should word it, and a sentence in
   the capability paragraph below the tables.
4. **This README:** its row in each of the three tables under "Reading a system's file",
   copied from what the package renders (`readme_system_row`, `readme_request_row`,
   `readme_capability_row`); every line of its `notes`, word for word, in the list under those
   tables; and its name taken OUT of the list of systems with no adapter. No other prose lists
   the systems that have one.
5. **Its skill, again:** a pointer to the module (`framework/scripts/ats_adapters/<system>.py`)
   and a "Known boards" line that no longer says the rows are unprobed.
6. **Tests.** In `../dev/tests/test_ats_harvest.py`: a fixture test per call (search, fetch) in
   the shape the skill documents, with a fictional employer. In
   `../dev/tests/test_ats_fetch_postings.py`: the system's shape in `record()`, and, when it
   claims a `description`, its answer in `ANSWERS`. Nothing else is per system: the probe's
   one-row request, the documented request, the capability keys, the README rows and notes,
   the ids, the pace evidence and the skill pointer are all checked for every registered
   system from the registry, and the tests already fail when a module is not registered or a
   registered system lacks any of them. **One more file may need a hand:**
   `../dev/tests/test_ats_boards.py` uses named systems as its examples of a system with NO
   adapter (its fixture rows, the planted `yes` "in a system the probe has no adapter for",
   and the move test, which asserts its target is not in `ADAPTER_IDS`). When one of those
   systems gets an adapter those tests fail: repoint them at a system that still has none.
   Pick it from the list of systems with no adapter under "Reading a system's file" (any name
   there that `ats_common.ADAPTER_IDS` does not hold), and replace the old name throughout
   that file.
7. **The rows that already exist are not edited.** A row filed before the adapter existed
   says `browserless = unknown`, not `untested` (the identifier seeds `untested` only for a
   system that has an adapter at the time). The probe takes both alike.
8. **Probe that system's file, then rebuild:**

   ```bash
   python3 framework/scripts/ats_probe.py framework/ats_boards/data/ats/<system>.csv --only-unchecked --dry-run
   python3 framework/scripts/ats_probe.py framework/ats_boards/data/ats/<system>.csv --only-unchecked
   python3 framework/scripts/build_ats_index.py
   python3 framework/scripts/validate_ats_boards.py
   ```

   `--only-unchecked` picks up every row never checked (a blank `last_checked`, whatever its
   `browserless`), and nothing about how each row was identified or confirmed is touched. A row
   carrying a `recorded` verdict (a board that refused a script) is skipped unless forced by
   name. Where the adapter's `notes` say a 200 is not identity (`identity` is `by-eye`), read
   the sample titles the first real run prints under each row and compare them with the
   employer; a row whose titles are another company's is `removed` or `corrected` with
   `ats_mark.py`, and a row whose titles ARE the employer's is recorded as such, with the line
   the probe prints: `ats_mark.py ... confirmed --detail "sample titles match the employer"`.
   Until then the harvester's `--list` marks the row `identity not confirmed`. A host that
   refuses (401/403) or answers 429 twice is not asked again in that run: the rows left are
   listed as not asked, and are probed on a later day.
9. **Then the checks every framework change owes:** the test files (`python3 -m unittest
   test_ats_boards test_ats_harvest test_ats_fetch_postings test_fetch_jds` from `framework/scripts/`),
   `leak_scan.py` (a vendor's name that is also an employer in the map needs the line marker
   the existing modules carry), `lint_skills.py`, a `CHANGELOG.md` entry, and the review
   agents. The context map picks the module up by itself at the next session start.

**Recipe: every board of one system from one list that a script can search.** Open the system's
working file (for example `data/ats/workday.csv`), keep the rows with `source = sp500` (or
`fortune_500`), `browserless = yes` and `board_status = live`; each row carries the `host`, `board_id` and `site` the
request needs (the overview files do not, so go to the working file). A row whose `open_jobs`
equals a round cap (2,000 for Workday) is a floor.

## Reading a system's file: how to search it

To sweep a system, read its file and keep the rows with `browserless = yes` (every such row
is also `board_status = live`; the validator holds the two together). One row
is one board; a company with several sites (a second Workday site, for example)
has one row per site. Each searchable system has one adapter module and, where one is written,
one skill:

| System | Adapter module | Skill (how the API behaves) |
|---|---|---|
| `workday` | [`ats_adapters/workday.py`](../scripts/ats_adapters/workday.py) | [`workday-cross-tenant.md`](../skills/ats/workday-cross-tenant.md) |
| `oracle` | [`ats_adapters/oracle.py`](../scripts/ats_adapters/oracle.py) | [`oracle-recruiting-cloud.md`](../skills/ats/oracle-recruiting-cloud.md) | <!-- leak-scan: allow -->
| `eightfold` | [`ats_adapters/eightfold.py`](../scripts/ats_adapters/eightfold.py) | [`eightfold.md`](../skills/ats/eightfold.md) |
| `amazon-jobs` | [`ats_adapters/amazon_jobs.py`](../scripts/ats_adapters/amazon_jobs.py) | none written yet |
| `greenhouse` | [`ats_adapters/greenhouse.py`](../scripts/ats_adapters/greenhouse.py) | [`greenhouse.md`](../skills/ats/greenhouse.md) |
| `ashby` | [`ats_adapters/ashby.py`](../scripts/ats_adapters/ashby.py) | [`ashby.md`](../skills/ats/ashby.md) |

Other vendors' skills (systems with no adapter yet) are in the same folder, `../skills/ats/`.
The requests below are the ones the adapter modules build for a paged
search, which is what the harvester sends. The probe sends the one-row form of the same
request: no search term (so its total is the whole inventory), a limit of 1 where the request
has one, and, for the one system whose request is sorted, no `offset` and no `sortBy`. `{query}`
is the search term and `{offset}` the number of rows to skip:

| System | Search | Fetch one posting |
|---|---|---|
| `workday` | `POST https://{host}/wday/cxs/{board_id}/{site}/jobs` with `{"appliedFacets":{},"limit":20,"offset":{offset},"searchText":"{query}"}`; page with `offset` | `GET https://{host}/wday/cxs/{board_id}/{site}{externalPath}` |
| `oracle` | `GET https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={board_id},limit=25,offset={offset},keyword={query},sortBy=POSTING_DATES_DESC`; page with `offset`; leave `keyword` out for the whole board | `GET https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id="{Id}",siteNumber={board_id}` | <!-- leak-scan: allow -->
| `eightfold` | `GET https://{host}/api/pcsx/search?domain={board_id}&query={query}&start={offset}`; page with `start` | `GET https://{host}/api/pcsx/position_details?position_id={id}&domain={board_id}` |
| `amazon-jobs` | `GET https://{host}/en/search.json?base_query={query}&result_limit=25`; first page only: no paging parameter is proven | `GET https://{host}{job_path}` |
| `greenhouse` | `GET https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs`; no paging and no search term: one request returns the whole board, and terms are matched against the titles locally | `GET https://boards-api.greenhouse.io/v1/boards/{board_id}/jobs/{id}` |
| `ashby` | `GET https://api.ashbyhq.com/posting-api/job-board/{board_id}?includeCompensation=true`; no paging and no search term: one request returns the whole board, descriptions included, and terms are matched against the titles locally | `GET https://api.ashbyhq.com/posting-api/job-board/{board_id}?includeCompensation=true` |

What each API is known to do. **`unproven` means nothing in this repository has seen it work,
not that the API cannot do it**; check it on a real board and record what was seen in the
system's skill before changing the value in that system's adapter module:

| System | Keyword search | Location filter (server side) | Page size | Count cap | Paging | Pace floor | Posting description |
|---|---|---|---|---|---|---|---|
| `workday` | yes | unproven | 20 | 2,000 | `offset` | 1.0s, the tools' default floor | `jobPostingInfo.jobDescription` |
| `oracle` | yes | unproven | 25 (up to 200) | none recorded | `offset` (rows stop at 10,000) | 1.0s, the tools' default floor | `items[0].ExternalDescriptionStr` | <!-- leak-scan: allow -->
| `eightfold` | yes | unproven | 10 | none recorded | `start` | 2.5s, the spacing its skill records | `data.jobDescription` |
| `amazon-jobs` | unproven | unproven | 25 | 10,000 | unproven | 1.0s, the tools' default floor | unproven |
| `greenhouse` | local: none on the server, terms are matched against titles by whole word after one pull | unproven | the whole board | none recorded | none: one request returns every listing | 1.0s, the tools' default floor | `content` |
| `ashby` | local: none on the server, terms are matched against titles by whole word after one pull | unproven | the whole board | none recorded | none: one request returns every listing | 1.0s, the tools' default floor | `descriptionHtml` |

All three tables are rendered from the `ats_adapters` package and `test_ats_harvest.py` fails
when they differ from it, so change the system's module and copy its rows here, never the other
way round. **Keyword search** is `yes`, `unproven`, or `local`: the API has no keyword search,
so the harvester pulls the board once per run and matches every term against the titles
itself, by WHOLE WORD (a title matches when every word of the term is in it as a word of its
own, case ignored, with Unicode-aware word boundaries: a term is never found inside a longer
word), never one request per term.
**Paging** names the parameter, or says there is none because one request returns the whole
board.
No system has a proven server-side location parameter, so the harvester filters on the
location text of each listing after the search. **Pace floor** is the fewest seconds between
requests that the probe, the harvester and the posting fetcher hold a system to. Only one
figure is a recorded one (the spacing that system's skill says ran clean after 429s on
bursts); "the tools' default floor" is the tools' own minimum, not an observation, because
nothing here has measured a pace for those systems. **Posting description** is where the
posting fetch carries the job description, as the system's skill records it; the posting
fetcher reads that field and fetches nothing for a system marked `unproven` (it writes those
postings' public URLs to a list for `fetch_jds.py` instead). One capability is not in the
table: **`identity`**, which is `by-eye` for a system whose board id can answer 200 for
another company (the cautions below say which) and `not-flagged` for the rest. Where it is
`by-eye` the probe prints sample titles, a reader (a person or the coordinating session,
never code) compares them and records a match with
`ats_mark.py ... confirmed`, and the harvester marks the rows nobody has confirmed. It warns;
it never holds a sweep back.

**Where the API host is not the row's `host`.** `host` is where the board was identified.
For most systems that is also where the API answers. A module may declare its own API host
instead (where the row's `host` is never asked, the request table shows the fixed host in
place of `{host}`): the row's `host` is then the public front end and is not required to be a
host name. Every board of such a system is asked on that
one host, so the per-host stop rules stop every remaining board after one refusal or a second
429 (counted per host, whichever boards drew them, in the probe, the harvester and the
fetcher alike). That is kept, because it is the cautious reading of a refusal.

**Cautions, per system** (each module's `notes`, word for word; a plan prints them):

- `greenhouse`: every employer's board is asked on ONE shared API host, so a refusal (401/403) or a second 429 from it stops the run for every remaining board of this system
- `greenhouse`: the API has no keyword search: the board is pulled once per run and each term is matched against the titles by WHOLE WORD (a title matches when every word of the term is in it as a word of its own, case ignored), so a term found only in a description, or only inside a longer word, finds nothing
- `greenhouse`: a 200 with a plausible count does not prove the token belongs to the employer: compare the sample titles the probe prints with the employer, and record a match with ats_mark.py (confirmed), before trusting a row
- `greenhouse`: the single-posting API returns closed postings and carries no status, so a posting that fetches is not proof it is open; only ids that came from a harvest listing are fetched
- `greenhouse`: a board too large to read in one response is reported as too large and never read in part: the probe records such a row as partial, and it is left to a keyword front end or a browser pass
- `greenhouse`: a 404 from a board's list means the token is wrong or the employer moved to another system: it is corrected, moved or retired with ats_mark.py, not probed again
- `greenhouse`: every public posting URL is built as job-boards.greenhouse.io/<token>/jobs/<id>, the one form the skill establishes, whatever host the row carries; for a row on another front-end host that form is unproven
- `ashby`: every employer's board is asked on ONE shared API host (api.ashbyhq.com), so a refusal (401/403) or a second 429 from it stops the run for every remaining board of this system
- `ashby`: the API has no keyword search: the board is pulled once per run and each term is matched against the titles by WHOLE WORD (a title matches when every word of the term is in it as a word of its own, case ignored), so a term found only in a description, or only inside a longer word, finds nothing
- `ashby`: a 200 with a plausible count does not prove the slug belongs to the employer (a bare slug can be an unrelated company): compare the sample titles the probe prints with the employer, and record a match with ats_mark.py (confirmed), before trusting a row
- `ashby`: there is no single-posting call: a posting is taken by its id from the whole board list, which the posting fetcher asks for at most once per board per run and reuses for every other posting of that board (counted as no request); a posting missing from the list is reported as not listed, not as closed
- `ashby`: a 404 from the posting API is not proof the board closed (the API can be dark for a listed board, and slug variants are real): look at the board page before marking the row retired, and do not probe it again
- `ashby`: a board too large to read in one response is reported as too large and never read in part: the probe records such a row as partial, and it is left to the board page or a browser pass
- `ashby`: every public posting URL is jobs.ashbyhq.com/<org>/<id>, the form the skill records: the posting's own jobUrl when it is exactly that form for its id (the org then in the employer's own case), else built from the row's slug, whatever host the row carries; for a row on another front-end host that form is unproven

Be a polite client when you do: never faster than the system's pace floor above, wait out a
429 for as long as it asks, and stop on a refusal. Some APIs stop counting at a round number
(Workday at 2,000, Amazon at 10,000), so a total equal to that is a floor, and the rest of the
board needs narrower search terms to see.

Every system that is not in the tables above has no adapter yet (`successfactors`, `icims`,
`avature`, `taleo`, `smartrecruiters`, `brassring`, `paradox`, `dayforce`, `ukg`, `adp`, `lever`,
`phenom`, `jobvite`, `cornerstone`, `jazzhr`, `ttcportals`, `custom`). Their rows say
which system and board an employer uses and stay `unknown` until an adapter exists (a few
carry a hand-recorded verdict, as described above). A system that has just got its adapter
has rows that still say `unknown`, with a blank `last_checked`, until the probe has been run
on its file; the harvester's `--list`, and an `--oldest` plan, say so and print the probe
command. Treat those
as claims, not checks. Two things about SuccessFactors and front ends: a SuccessFactors
`career?company=X` URL answers for any value, so the employer's own career-site host is the
checkable surface; and `ttcportals` rows name a hosted front end whose applicant system is not
identified.

## Sweeping from the map

Two scripts do a sweep, one step each: `../scripts/ats_harvest.py` pulls the listings and
`../scripts/ats_fetch_postings.py` fetches the postings that survive dedup. The probe is not a
step of every sweep: the harvester's first search of a board is the check that the board still
answers (see "Probe and rebuild" for when the probe is run). The public files here say where
each board is, private files say what to search for and whose boards, and everything found
lands in a private folder. The method, end to end, is in `../skills/ats-board-sweep.md`; the
short form, for one system, every command run from the repository root:

```bash
# the candidates to show the owner, the board whose turn was longest ago first (reads the map
# and the instance's notes; no request). --source keeps one published list
python3 framework/scripts/ats_harvest.py workday --list
python3 framework/scripts/ats_harvest.py workday --list --source sp500
# the plan: which rows, which terms, how many requests at most (no request is made)
python3 framework/scripts/ats_harvest.py workday --out private/run/<sweep_id> --terms private/data/ats_boards/terms.txt \
        --employers private/run/<sweep_id>/employers.txt --sweep-id <sweep_id> --dry-run
# or, in place of --employers, the owner's RULE: the 5 boards whose turn was longest ago (never-swept first)
python3 framework/scripts/ats_harvest.py workday --out private/run/<sweep_id> --terms private/data/ats_boards/terms.txt \
        --oldest 5 --source sp500 --sweep-id <sweep_id> --dry-run
# a board's FIRST sweep only: what it calls its jobs, one page per word of the instance's word list
python3 framework/scripts/ats_harvest.py workday --vocab --out private/run/<sweep_id> --company "Company Name" \
        --sweep-id <sweep_id> --dry-run
# then the harvest line without --dry-run; then, after dedup against the tracker, the postings
python3 framework/scripts/ats_fetch_postings.py private/run/<sweep_id>/harvest.json --cache private/run/<sweep_id>/jd_cache \
        --only private/run/<sweep_id>/survivors.txt --dry-run
```

- **The harvester searches only rows with `browserless = yes` and `board_status = live`** whose
  `last_checked` is no more than `--max-age-days` old (default 30). Any other row that was named
  is listed as skipped with the reason and what to do next: the exact probe command where a
  re-check is the answer, "leave it" where the board refused a script. A name this system's
  file does not hold is reported, never guessed at, and a run with nothing left to search exits
  2 and writes nothing. A row checked within the limit is searched without a probe first.
- **Neither script writes here, and no stop is silent.** Every board that stopped is in the
  report's `board_issues` with a `kind`, what was seen in one plain sentence, and what to do
  next; a probe command is given only where a probe is the right next step. A board that
  answers 404 or 410, or whose search is redirected to another host (the redirect is not
  followed), gets the probe re-check and the `ats_mark.py ... retired` line to run if the
  re-check agrees, plus a note for the case where the employer moved to another board; where
  a system's module records what a 404 means (on Greenhouse: the token is wrong or the
  employer moved systems; on Ashby: the slug is wrong or a variant, or the posting API is dark
  for a board that is still listed, so look at the board page before retiring it) it gets the
  marks to choose from and no probe. A response in
  another shape, a status that is not an answer, or a response too large to read in one
  response (said in those words, and never read in part) gets the probe re-check. A timeout,
  a 5xx or a 429 stop is reported, with nothing to mark, and changes nothing.
- **A refusal is recorded, not re-asked.** A board that answers 401 or 403 gets the exact
  `ats_mark.py <data/ats> <system> "<Company>" recorded --verdict blocked --detail "..."`
  line (with `--host`, `--board-id` or `--site` when the employer has several boards) and no
  probe command: a probe would send the refused search again. The probe asks a refused board
  again only when the owner deliberately chooses to, on a later day (`ats_probe.py ... --only
  "<Company>" --force`, since a recorded verdict is otherwise left alone).
- **Exit codes of the harvester:** 0 when at least one board answered, 1 when the run was made
  and none did (the reports are written; there is nothing to dedup), 2 for refused input or
  nothing to search.
- **The employers are picked by the owner**, by name or by rule; there is no option that sweeps
  every row. Terms come from a private file, and an empty one is refused: pulling a whole board
  is the separate, explicit `--all`, still limited to `--max-pages` pages.
- **The instance's notes are read and stamped by every run**, named or by rule:
  `private/data/ats_boards/board_notes.csv` unless `--notes` gives another path, and not at all
  with `--no-notes`. A board's own `terms` and `location_filter` there are applied; every board
  the run tried is stamped with `last_attempted` and `last_outcome` (`answered`, `refused`,
  `gone`, `unusable` or `failed`), and with `last_swept` too when it answered. A dry run says
  where a real run will stamp. A date there that cannot be read counts as never, and the plan
  warns. A notes file with two rows for one board, or a header that names a column twice, is
  refused before any request, with the lines or the column named, and nothing is rewritten.
- **`--list` shows what could be swept, and in what order a rule would take it.** Every row a
  script can search, with the instance's own `last_swept`, `listings_seen`, `last_attempted`
  and `last_outcome` for that board, sorted the board whose turn was longest ago first and the
  never-swept ones (no notes row, a blank `last_swept`, or one that is not a date) first of
  all. No notes file yet means every board is never-swept. A row not checked within
  `--max-age-days` is listed and marked, and so is a board waiting on a re-check (with the
  date from which a check counts) and, on a system whose identity is `by-eye`, a row nobody
  has confirmed. For a system with one shared API host the board id is shown too. The top of
  the list is not always what a rule takes: excluded employers, rows with incomplete ids,
  stale rows and waiting boards are left out, and the dry run prints the real choice. For a
  system none of whose rows is searchable yet it says so, with the counts and the probe
  command.
- **`--oldest N` is the owner choosing by rule.** It takes the first N boards of that order
  that were checked within `--max-age-days`, ties broken by company name and then by the
  board's own ids, so the same files always choose the same boards. N is required, has no
  default, stops at 50 and is written in plain digits; it is not combined with `--company` or
  `--employers`. Excluded employers are left out before the N are counted. A searchable board
  whose check is too old is not chosen: the plan counts those, prints the probe command that
  refreshes them, and names the ones that would have been chosen first; a row with incomplete
  ids is counted on a line of its own. **The dry-run plan is the confirmation step:** it lists
  exactly which boards the rule chose and each one's last sweep date, and the real run prints
  the same list before its first request.
- **How the rule moves on, and when it does not.** A board's turn is the later of its
  `last_swept` and its `last_attempted` (an answered attempt later than the last sweep is a
  vocabulary pass and takes no turn). A board that answered goes to the back of the order.
  One that only `failed` (transient: a timeout, a 5xx, a certificate, a 429 stop) is eligible
  again when its turn comes round. One that `refused` (401/403), was `gone` (404 or 410, or
  redirected away) or was `unusable` (a response that is not the system's, a status that is
  not an answer such as a 400, or a response too large to read in one response) is HELD: not
  chosen again by `--oldest` until the row's `last_checked` is a later date than that attempt,
  or the row has left the searchable set. Dates are whole days, so a check made on the day of
  the attempt does not count, and the plan says so in dates on each held board's line ("a
  check made on or before <date> does not count; eligible after a probe dated <the next day>
  or later, or name it with --company"), with what to do: the mark that records a refusal,
  or the probe command. Naming such an employer with `--company` is the owner's explicit
  choice and is not held back, but the plan, dry and real, prints a WARNING with the earlier
  outcome and its date.
- **`--vocab` is the vocabulary pass**, run once per board, on that board's first sweep. For
  each chosen board it asks one page per word of the instance's own word list
  (`private/data/ats_boards/vocab.txt`, or `--vocab-terms`; the script holds no words) and
  writes, per word, the total the board reported and the titles on that page to
  `vocab_report.json`, with a printed table. For a system that returns the whole board in one
  request it makes one request per board and counts the words in the titles itself, by whole
  word, and also lists the titles that matched NO word (the ones that show vocabulary the
  list lacks). Its request ceiling is one per word per board (or one per board), plus the one
  re-ask a 429 can cost. It stamps `vocab_on` and the attempt, never `last_swept`; a pass that
  only failed stamps nothing, so it does not take the board's turn. It never writes a board's
  `terms`: a person or the coordinating session reads the report and writes them.
- **`--source <name>`** narrows `--list` and `--oldest` to the rows of one published list (the
  `source` column). A name no row of the system carries is refused, with the sources present.
- **The notes are keyed like the map** (`company`, `system`, `host`, `board_id`, `site`), so an
  employer with two boards on one system has two sweep dates, and the one never swept is not
  hidden by the other. A plan line and a probe command name the one board (`--host`,
  `--board-id`, `--site`) when the employer has several.
- **One politeness for the probe, the harvester and the fetcher**: one user agent for the whole
  run, never varied (see "Rules that keep this public"), a pause after every request (never
  under a second, and never under a system's `Pace floor` above, whatever `--delay` says), a
  stop on a refusal (in all three, for that host for the rest of the run; the probe lists the
  rows it therefore did not ask),
  no sign-in, no bypass, and no refused request sent again. A 429 is never retried sooner than
  its `Retry-After` asks; all three wait it out once (at least 30 seconds),
  and stop asking a HOST at its second 429 of the run, whichever boards drew them, or when one
  asks for more than two minutes. `fetch_jds.py`, the fallback for a system the fetcher cannot
  read, shares the user agent and the refusal rule (a 401/403 is not retried and stops that
  host for its run) and none of the rest: it follows redirects to other hosts and does not
  read `Retry-After`. The "at most N request(s)" each prints counts those re-asks. Where a
  system's posting fetch is the board's whole list (Ashby), the fetcher asks for each board's
  list at most once per run and reads every other posting of that board from that answer: those
  cost no request, no pause and no count toward a host's stop rules. A total equal to a
  count cap is reported as a floor.
- **The end of a term's results is an empty or a short page**, not the reported total; when the
  rows read fall short of the total, or the page limit ends the pull, the report's `truncated`
  says so.
- **The fetcher's gate gives every failure a `kind`, one of five.** `gone` (the posting
  answered 404 or 410: it closed; where the posting fetch is the board's list, Ashby, a 404 is
  the board's and is `retryable`, never `gone`) and `unfetchable` (a system whose posting description is
  `unproven` above) are not counted against the completion rate; each is listed by name with
  what to do (drop it from the survivors list; score it from the public page or skip it).
  `refused` (the host answered 401 or 403, to this posting or to an earlier one of the run)
  is counted, is never `retryable`, and is never the subject of "run it again": the run says
  not to ask that host again today. `retryable` is everything else that was asked or could
  not be, and is counted; `unmatched` is an `--only` entry that matches no record of the
  harvest, and is counted too. A `--limit` run ends PARTIAL, never COMPLETE. "Run it again"
  is printed only when something is retryable, and a failure that repeats unchanged on a
  second run is to be taken out of the list, not asked a third time. For the unfetchable
  ones it writes `fallback_urls.json`, a plain list of their public URLs that `fetch_jds.py`
  takes as it is.
- **A cache file is named by the end of the posting's URL**, so two employers' postings can
  share a name. The fetcher compares the `url` inside a cached file with the record's on a hit
  and before a write, gives a posting whose name is taken by another the same name plus a
  short hash of its whole URL (looking under both names for a hit first, so one posting is
  never stored twice), and lists the file name of every posting in `fetch_index.json`. A file
  the fallback wrote there has `fetch_jds.py`'s six keys only.
- **A report says how the boards were chosen.** `selection` in `harvest_report.json` is
  `named`, or `oldest` with the count, the source, each board chosen with its last sweep date,
  and how many were left out as excluded, stale, unusable or waiting on a re-check.
- **Results are written after every board** (and every posting), so an interrupt keeps what
  finished; the harvest report says `complete: false` until the run ends. Do not pipe a real
  run through `head`: it dies after the board in flight. Send its output to a file.
- **Nothing private lands in a public path.** `--out`, `--terms`, `--vocab-terms`, `--notes`
  (typed or the default), `--employers`, and the fetcher's harvest file, `--cache`, `--only`
  and `--failures`, are refused when they point inside this repository outside `private/`.

## Probe and rebuild

The probe is run for three things, and a sweep is not one of them:

1. **To prove a board the first time:** a row that is `untested` or `unknown` and has never
   been checked gets its verdict.
2. **To re-check a board where the harvester's board issue names a probe command,** before
   anything is marked with `ats_mark.py`. One 404 can be a bad minute. Never for a board that
   refused: a refusal is recorded with `ats_mark.py ... recorded --verdict blocked`, and the
   probe asks such a board again only when the owner deliberately chooses to, on a later day
   (`--only "Company Name" --force`).
3. **To refresh rows whose `last_checked` is older than the harvester's `--max-age-days`**
   (30 by default); the harvester's plan prints the command.

```bash
python3 framework/scripts/ats_probe.py framework/ats_boards/data/ats/*.csv
python3 framework/scripts/ats_probe.py framework/ats_boards/data/ats/workday.csv --only "Company Name"
# an employer with several boards on one system: every one of them is probed unless one is picked
python3 framework/scripts/ats_probe.py framework/ats_boards/data/ats/workday.csv --only "Company Name" --site Careers
python3 framework/scripts/ats_probe.py framework/ats_boards/data/ats/*.csv --only-unchecked     # just the rows never checked
# --only-unchecked skips ANY row that has a check date, including one the probe marked `unknown`;
# to retry such a row, run it with --only "Company Name" (never by editing its last_checked)
# an option the probe does not know is refused, --only=Name works as well as --only "Name", and
# a name no row carries is an error, never a silent nothing
python3 framework/scripts/build_ats_index.py
python3 framework/scripts/validate_ats_boards.py        # after any change, and at every close
```

Adapters exist for the systems in the tables under "Reading a system's file" (one module each in
`../scripts/ats_adapters/`); the system is the file name. A file of any other system is left
exactly as it is. A probe cannot prove that a board belongs to the employer: where a module's
cautions say a 200 is not identity, the run prints a few sample titles under the row for a
reader to compare (a person or the coordinating session, never code), the `method` records how many were shown, and the run prints the
`ats_mark.py ... confirmed` line that records a match.

**After a real probe run, rebuild.** The run's closing line is the `build_ats_index.py`
command: the overviews are generated from the working files and are stale, and the validator
fails, until it is run.

**What the probe will not write.** `yes` is written only when the posting it fetched is the
posting it asked for; on Greenhouse that is a JSON object whose `id` is the id asked for,
answered by the API host over https; on Ashby, which has no single-posting call, the probe's one
request is the board's list and the posting is the item of that same answer whose `id` is the
first result's, and anything else is `partial` with a `method` that says
what was wrong. A list or a fetch that landed on another host, or on plain http, is not an
answer. A board too large to read in one response is `partial` (its search answers but cannot
be read whole), never `unknown`. **A host that refuses (401/403), or answers 429 twice, is
not asked again in that run:** the rows on it that were not yet asked keep everything they
had and are listed as not asked.
