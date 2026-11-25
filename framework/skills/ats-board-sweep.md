# Skill: ATS Board Sweep

**Load when:** sweeping large employers' own job boards from the public ATS board map (`framework/scripts/ats_harvest.py`, then `framework/scripts/ats_fetch_postings.py`), or acting on the `board_issues` such a sweep reports.

**Pairs with:** `sweep-pipeline.md` (the whole flow; the scripts here are its steps 2, 3 and 5a for map-listed boards), `agent-contracts.md` (the harvest row `harvest.json` carries), the per-system mechanics in `framework/skills/ats/` (one file per ATS vendor; the map's README links each system to its skill and its adapter module), and `framework/ats_boards/README.md` (the map itself).

---

## What this is

The map (`framework/ats_boards/data/ats/<system>.csv`) says where a large employer's board is and whether a script can search it. Three scripts turn that into job descriptions on disk, one pipeline step each:

| pipeline step | script | what it does |
|---|---|---|
| 2, the probe | `framework/scripts/ats_probe.py --only` | re-checks each picked board on the day of the sweep |
| 3, the harvest | `framework/scripts/ats_harvest.py` | searches the picked boards for the instance's terms, drops by level and excluded employer, writes `harvest.json` |
| 5a, the fetch | `framework/scripts/ats_fetch_postings.py` | fetches the postings that survived dedup and writes each job description to a cache |

**The harvester is step 3 only.** It does not probe and does not fetch. Dedup against the tracker (step 4), scoring, tracker rows and the ledger are the coordinator's, as in `sweep-pipeline.md`.

Three kinds of file, and they never mix:

| | where | holds |
|---|---|---|
| the map | `framework/ats_boards/data/` | where each board is; public facts only |
| the instance's notes | `private/data/ats_boards/` | the terms, per-board overrides, pick lists, sweep stamps (schema in `framework/CONTRACT.md`) |
| one sweep's output | `private/temp/<sweep_id>/` | `harvest.json` (listings kept), `harvest_dropped.json` (listings dropped, with the reason), `harvest_report.json`, then the fetched descriptions and `fetch_failures.jsonl` |

**The notes file and a board overlay are different things.** An instance's overlay (`private/skills/boards/<name>.md` or `private/skills/ats/<name>.md`) says how to drive ONE board or system by hand or by agent: its filters, its verdicts, what went wrong. `board_notes.csv` holds, per employer, the terms, the location filter and the counts that the map harvester reads and stamps. The harvester reads only the notes; a "do not sweep" written in an overlay is not seen by it, so read the system's overlay before showing candidates.

## The run, end to end

One run of each script is ONE system. A sitting that covers two systems is two sweeps: two ledger entries, two folders.

1. **Choose a system.** Only systems with an adapter can be swept; each system's `capabilities` in its own module under `framework/scripts/ats_adapters/` and the capability table in the map's README say what each API is known to do, and `unproven` there means "not seen to work in this repository", not "cannot".
2. **The OWNER picks the employers, by name or by rule.** `ats_harvest.py <system> --list` prints the candidates: the system's rows with `browserless = yes` and `board_status = live`, when each was last checked, and this instance's own `last_swept` and `listings_seen` for each (from `board_notes.csv`), sorted the board swept longest ago first with the never-swept ones first of all. `--source <name>` keeps one published list. Show them and let the owner choose one of two ways. **By name:** write the names, spelled as the map spells them, one per line, to a file under `private/`, or pass each with `--company`. **By rule:** the owner says how many, and `--oldest N` takes the N boards at the top of that order that were checked within `--max-age-days` (never-swept first, then the oldest sweep, ties by company name; excluded employers are left out before counting). `--oldest N` is the owner choosing by rule, not the session choosing: N is required, has no default and stops at 50, and the dry-run plan in step 5 is the confirmation step. The harvester has no "every row" option on purpose, and a session never chooses the list or the number.
3. **Open the ledger, one entry per system:** `sweep.py start <system>-map` (for example `workday-map`). The sweep id it prints is `<system>-map-<date>`; create `private/temp/<sweep_id>/` and use it as the harvester's `--out`. The tracker rows this sweep produces carry `found_via` naming `<system>-map`, which is how `sweep.py end` finds and stamps them.
4. **Probe the picks, today (pipeline step 2).** With `--oldest`, run the dry run of step 5 first: its plan is what names the picks. For each picked employer: `ats_probe.py framework/ats_boards/data/ats/<system>.csv --only "<Company>"`, one board, one check. Capability is stable within a sweep and not across weeks, so the map's `last_checked` from an earlier day is not this sweep's probe. The harvester's `--max-age-days` (30 by default) is only a backstop behind this step: it refuses rows nobody has checked in a long time, it does not make a 29-day-old check current. The plan prints the probe command for every pick not checked today.
5. **Dry run.** The harvest command you intend to run, with `--dry-run`: it prints which rows will be searched, with which terms, the most requests it can make (every re-ask after a 429 included), every row it will skip, why, and what to do about it, and every name the map does not hold. With `--oldest N` it also prints exactly which boards the rule chose and each one's last sweep date, how many excluded employers were left out before counting, and how many searchable boards were not considered because their check is past `--max-age-days`, with the probe command that refreshes them and the ones that would have been chosen first. **Show that plan to the owner before the real run: it is the confirmation of a choice made by rule.** If a probe in step 4 changes a verdict, the choice changes with it, so run the dry run again; the real run prints its own list before its first request either way. For a system whose paging or keyword search is `unproven` it says so and plans one page per term. No request is made. Read it.
6. **Harvest (pipeline step 3).** Drop `--dry-run`. Pass `--notes` and `--sweep-id` so the instance's notes are stamped with this sweep. (A run that names its employers reads and stamps notes only when `--notes` is given. An `--oldest` run always has a notes file, `private/data/ats_boards/board_notes.csv` unless `--notes` says otherwise, because the stamp is what moves a swept board to the back of the order.) The three output files are rewritten after every board, so an interrupt keeps the boards that finished; the report says `complete: false` until the last one is done.
7. **Read the report,** `harvest_report.json` in the output folder. Per board: terms run, requests, pages, listings seen, duplicates, drops, kept, and anything that stopped it. The run prints the totals, the stops, the board issues and each board's `floors`, `truncated` and `notes` lines; the per-board drop and duplicate counts are in the file only. Check three things before trusting a count: `floors` (a total at the API's reporting cap is a floor, not an inventory), `truncated` (the run stopped at `--max-pages`, the results ended short of the total the board reported, or the system has no proven paging), and `notes` (a transient failure cost a term, or a 429 was waited out).
8. **Act on `board_issues`, through the probe, then the marker.** The harvester marks nothing. For each issue run its `recheck` command (the probe, `--only` that employer) first: one 404 can be a bad minute. If the probe agrees the board is gone, run the `then` command as printed (`ats_mark.py ... retired`; it is one plain command, safe to paste); if the employer moved to another board, mark it `moved` with the new ids instead, as the issue's `or` line says. Then `build_ats_index.py` and `validate_ats_boards.py`. A refusal needs no mark: the probe records it. The `--detail` is one fact about the public site, never a search term.
9. **Dedup against the tracker (pipeline step 4). This is the coordinator's step and no script does it.** The tracker has a `job_url` column and no job-id column, so match each `harvest.json` record by job URL first (the record's `url` against the tracker's `job_url`), then by normalized company + title. The title key is not unique: read every hit before inheriting a prior decision. Count the matches as `already_known`, and write the survivors' `url` values, one per line, to `private/temp/<sweep_id>/survivors.txt`.
10. **Fetch the survivors' postings (pipeline step 5a):**

    ```bash
    python3 framework/scripts/ats_fetch_postings.py private/temp/<sweep_id>/harvest.json \
            --cache private/temp/<sweep_id>/jd_cache --only private/temp/<sweep_id>/survivors.txt --dry-run
    ```

    Then the same line without `--dry-run`. It asks each posting's JSON address through the same adapter the probe uses, at the system's pace floor, and writes one file per posting, named and shaped as `fetch_jds.py` writes its cache, so scoring reads either. Below `--require-rate` it prints NOT COMPLETE and exits 1: do not score a partial set as the whole harvest; run it again (it resumes from the cache) and read `fetch_failures.jsonl`. A system whose posting description is `unproven` in `CAPABILITIES` is not fetched by this script; its records are listed as failures, and those postings go to `fetch_jds.py` on their `url`, or to the browser pass (pipeline step 5b).
11. **Score, rank, write the tracker rows:** `sweep-pipeline.md`, steps 6 to 8, unchanged. A record's `comp` is blank and its `remote` and `live` are `unknown` until the description is read.
12. **Close the ledger:** `sweep.py end --screened <totals.screened> --known <already_known> --minutes <n>`. `screened` is in the report's totals (listings seen, before any drop); the drops are counted there too.
13. **Update the instance's notes.** The harvester already stamped each board that answered: `last_swept`, `sweep_id`, `listings_seen`, `updated_on`, and a blank `listings_kept` (the old figure described the sweep before). A person or the coordinating session writes `listings_kept` once scoring is done, and `quirks`, `terms` or `location_filter` when the sweep taught something about that board. A fact that would help anyone (an endpoint, a paging quirk) goes in the system's framework skill instead.

```bash
python3 framework/scripts/ats_harvest.py <system> --out private/temp/<sweep_id> \
        --terms private/data/ats_boards/terms.txt --employers private/temp/<sweep_id>/employers.txt \
        --notes private/data/ats_boards/board_notes.csv --sweep-id <sweep_id> --dry-run
```

By rule instead of by name, the same line with `--oldest N` (and `--source <name>` when one published list is wanted) in place of `--employers`:

```bash
python3 framework/scripts/ats_harvest.py <system> --out private/temp/<sweep_id> \
        --terms private/data/ats_boards/terms.txt --oldest <N> \
        --notes private/data/ats_boards/board_notes.csv --sweep-id <sweep_id> --dry-run
```

`terms.txt` is the instance's own file: one search term per line, written by hand from the instance's query-construction skill (there is no template, because the terms are one person's search). The harvester creates `board_notes.csv` on its first real run; it does not create the terms file.

## A row the harvester skipped: what to do

The plan prints the reason and the next step beside each skipped row.

| the row is | do |
|---|---|
| stale (`last_checked` older than `--max-age-days`, missing, or in the future) | run the probe command printed with it, then the dry run again; do not raise `--max-age-days` to get past it |
| `board_status = unverified` with `browserless` `untested` or `unknown` | probe it (the command is printed), then the dry run again |
| `browserless = partial` | not swept by script: the search answers but a posting could not be fetched. Re-probe only if that may have changed |
| `browserless = blocked` | leave it. The board refused a script; a refusal is never retried or worked around |
| `browserless = needs-browser` | leave it to a browser pass |
| `board_status = retired` | leave it. Someone saw the board gone; `ats_mark.py ... live` revives it only when it is seen working again |
| ids missing or a host that is not a host name | correct the row with `ats_mark.py ... corrected`, then probe it |
| an excluded employer | nothing: the instance's own rule skipped it |

## What the harvester will and will not do

**Will:**

- Search only rows that are `browserless = yes`, `board_status = live`, and checked within `--max-age-days`; list everything else that was named, with the reason and the next step.
- Choose by the owner's rule when asked to (`--oldest N`): the N searchable boards swept longest ago, never-swept first, ties by company name, excluded employers left out before counting, and the choice printed with each board's last sweep date before any request. The notes are matched on the map's own key (`company`, `system`, `host`, `board_id`, `site`), so an employer's two boards on one system keep separate sweep dates.
- Use the instance's default terms, or a board's own `terms` from the notes file when it has them.
- Drop by title level word and skip excluded employers before any posting is fetched, and count both. The rules are the instance's (`role_criteria.level_avoid_words`, `constraints.excluded_employers` in `profile.yml`); if the default profile is absent or has neither key, the report says no drop was applied. A `--profile` path that does not exist is refused.
- Apply a board's `location_filter` to the location text of each listing, after the search (no system has a proven server-side location parameter) and before the listing is taken as seen, so two positions under one requisition number are each judged by their own place. A listing with no location text is kept and counted.
- Keep one record per job id per board however many terms found it, and write the dropped listings to `harvest_dropped.json` so a drop can be audited.
- End a term at an empty or a short page, never at the reported total alone, and say so in `truncated` when the rows read fall short of that total.

**Will not:**

- Write to the map or its log, ever. It reports; `ats_mark.py` records.
- Pick employers, choose N, or sweep a row that neither a name nor the owner's rule selected. There is no every-row option, and `--oldest` has no default.
- Run with no terms. A whole-board pull is `--all`, explicit, with the same page limit.
- Write anything when there is nothing to search: it exits 2 and the output folder stays usable.
- Probe, fetch descriptions, dedup against the tracker, score, write tracker rows or touch the ledger.
- Read or write terms, notes, pick lists or results at a path inside the public repository outside `private/`. It refuses.
- Guess at an employer the map does not hold, or at a capability marked `unproven`: an unproven paging parameter is not sent (first page only; the plan and the report say so), and an unproven keyword search is sent with a note to check that results change with the term.

## Politeness: one set of rules for the probe, the harvester and the fetcher

- An identifying user agent; never a browser's.
- A pause after every request: `--delay`, at least one second, and never under the system's floor (`min_delay` in `CAPABILITIES`), whatever `--delay` says and when it is left out. Only one of those floors is a recorded spacing; the rest are the tools' default, not observations.
- A refusal (401 or 403) is reported, not retried and not worked around. In the harvester and the fetcher it stops that host for the rest of the run.
- A 429 is never retried sooner than its `Retry-After` asks. The harvester and the fetcher wait a first 429 out once (as long as it asks, at least 30 seconds) and ask again; a 429 that asks for more than two minutes, or a board's second 429 in the run, in a row or not, stops the board and its host. Every re-ask counts against the printed request ceiling.
- A redirect to another host is not followed by the harvester or the fetcher; it is reported as the board issue.
- A timeout, a 5xx or a certificate that will not verify is reported and changes nothing; two in a row stop the board. TLS verification is never disabled.
- No sign-in, no form submission, no token borrowed from a browser.
- `--max-pages` is small by default. Raise it for one board with a reason, not for a whole run.

## When a run teaches something about a system

A capability that turned out to work (a paging parameter, a location parameter, a pace), a field name that was wrong, or where a posting carries its description is a framework change: record what was seen, with the date, in that system's skill, change that system's `capabilities` or its adapter in its own module, `framework/scripts/ats_adapters/<system>.py`, copy the rendered rows into the map's README, and add a fixture test. A system that gets its first adapter is one new module and one line in the package's registry; the steps are under "When a system gets an adapter" in the map's README. An agent reports it as `capability_delta`; it does not write it.
