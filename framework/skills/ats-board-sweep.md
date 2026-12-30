# Skill: ATS Board Sweep

**Load when:** sweeping large employers' own job boards from the public ATS board map (`framework/scripts/ats_harvest.py`, then `framework/scripts/ats_fetch_postings.py`), reading a board's vocabulary before its first sweep (`--vocab`), or acting on the `board_issues` such a sweep reports.

**Pairs with:** `sweep-pipeline.md` (the whole flow; the scripts here are its steps 2, 3 and 5a for map-listed boards), `agent-contracts.md` (the harvest row `harvest.json` carries), the per-system mechanics in `framework/skills/ats/` (one file per ATS vendor; the map's README links each system to its skill and its adapter module), and `framework/ats_boards/README.md` (the map itself).

---

## What this is

The map (`framework/ats_boards/data/ats/<system>.csv`) says where a large employer's board is and whether a script can search it. Two scripts turn that into job descriptions on disk, one pipeline step each, and a third keeps the map true:

| pipeline step | script | what it does |
|---|---|---|
| 2 and 3, the harvest | `framework/scripts/ats_harvest.py` | searches the picked boards for the instance's terms, drops by level and excluded employer, writes `harvest.json`. Its first search of a board is also the check that the board still answers |
| 5a, the fetch | `framework/scripts/ats_fetch_postings.py` | fetches the postings that survived dedup and writes each job description to a cache |
| not a sweep step | `framework/scripts/ats_probe.py` | proves a board the first time, re-checks a board the harvester reported gone or unusable (never one that refused), refreshes rows whose check is old |

**The probe is not run before every sweep.** It is run for three things: (a) to prove a board the first time, taking a row that has never been checked from `untested` or `unknown` to a verdict; (b) to re-check a board where the harvester's board issue names a probe command (a board that was gone or unusable; **never one that refused**: a refusal is recorded, not re-asked, see the two rules below); (c) to refresh rows whose `last_checked` is older than `--max-age-days` (30 by default), which the harvester refuses to search and prints the probe command for. A row checked within that limit is searched as it stands.

**Wherever this skill says to probe, the probe is followed by `python3 framework/scripts/build_ats_index.py`.** The overviews are generated from the working files, so they are stale, and `validate_ats_boards.py` fails, until that runs. A real probe run prints the command as its closing line.

**The two rules about a refusal, which every part of this skill keeps:**

1. **A refused request is never sent again by a script in that run, and a refusal is never worked around.** A 401 or 403 stops that host for the rest of the run in all three scripts (the probe included: rows on that host not yet asked are left unchanged and listed as not asked), and the user agent and headers are never varied.
2. **A refusal is recorded, not re-asked.** When a board refuses the harvester, its board issue gives the exact `ats_mark.py <data/ats> <system> "<Company>" recorded --verdict blocked --detail "..."` line that writes the refusal into the map. No probe is run to "confirm" it: that would be the same request again. The probe asks a refused board again only when the owner deliberately chooses to, on a later day: `ats_probe.py <file> --only "<Company>" --force` (`--force` because a recorded verdict is otherwise left alone).

**Identity, after the FIRST probe of a row.** On a system whose capabilities say `identity` is `by-eye` (the README's cautions say which: a board id there can answer 200 for another company) no code can prove a row belongs to its employer. The probe prints a few sample titles under each such row. Compare them with the employer, then record what was seen: `python3 framework/scripts/ats_mark.py framework/ats_boards/data/ats <system> "<Company>" confirmed --detail "sample titles match the employer"` (the probe prints the line); a row whose titles are another company's is `removed` or `corrected` instead. `--list` marks the rows nobody has confirmed and a plan that includes one prints a NOTE. That warns; it does not hold a sweep back.

**The harvester does not fetch.** Dedup against the tracker (step 4), scoring, tracker rows and the ledger are the coordinator's, as in `sweep-pipeline.md`.

Three kinds of file, and they never mix:

| | where | holds |
|---|---|---|
| the map | `framework/ats_boards/data/` | where each board is; public facts only |
| the instance's notes | `private/data/ats_boards/` | the terms, the vocabulary words, per-board overrides, pick lists, sweep stamps (schema in `framework/CONTRACT.md`) |
| one sweep's output | `private/run/<sweep_id>/` | `harvest.json` (listings kept), `harvest_dropped.json` (listings dropped, with the reason), `harvest_report.json`, `vocab_report.json` when a vocabulary pass was run, then the fetched descriptions, `fetch_index.json`, `fetch_failures.jsonl` and, when a system cannot be fetched, `fallback_urls.json` |

**The notes file and a board overlay are different things.** An instance's overlay (`private/skills/boards/<name>.md` or `private/skills/ats/<name>.md`) says how to drive ONE board or system by hand or by agent: its filters, its verdicts, what went wrong. `board_notes.csv` holds, per employer, the terms, the location filter and the counts that the map harvester reads and stamps. The harvester reads only the notes; a "do not sweep" written in an overlay is not seen by it, so read the system's overlay before showing candidates.

## The run, end to end

**Run every command here from the repository root** (a session that started in `private/` goes up one level first). The paths in the commands, and in every command the scripts print, are written from there. `sweep.py` is `framework/scripts/sweep.py`.

One run of each script is ONE system. A sitting that covers two systems is two sweeps: two ledger entries, two folders.

1. **Choose a system.** Only systems with an adapter can be swept; each system's `capabilities` in its own module under `framework/scripts/ats_adapters/` and the capability table in the map's README say what each API is known to do, and `unproven` there means "not seen to work in this repository", not "cannot". The README's "Cautions, per system" list, which the plan also prints, says what else a person must know (a shared API host, a board token that may be another company's, a posting API that answers for closed postings).
2. **The OWNER picks the employers, by name or by rule.** `python3 framework/scripts/ats_harvest.py <system> --list` prints the candidates: the system's rows with `browserless = yes` and `board_status = live`, when each was last checked, and this instance's own `last_swept`, `listings_seen`, `last_attempted` and `last_outcome` for each (from `board_notes.csv`), sorted the board whose turn was longest ago first with the never-swept ones first of all (with the board's `board_id` too, where every board of the system shares one API host and the row's host tells nothing apart; and marked `identity not confirmed` where that applies). `--source <name>` keeps one published list. A system whose rows have not been probed yet lists nothing and says why, with the probe command. Show the list and let the owner choose one of two ways. **By name:** write the names, spelled as the map spells them, one per line, to a file under `private/`, or pass each with `--company`. **By rule:** the owner says how many, and `--oldest N` takes the first N boards of that order that it may choose (checked within `--max-age-days`; excluded employers, rows with incomplete ids and boards waiting on a re-check are left out before counting; ties go by company name). Where the rule can choose nothing because no row of the system is searchable yet, the plan says why and prints the probe command, as `--list` does. `--oldest N` is the owner choosing by rule, not the session choosing: N is required, has no default and stops at 50, and the dry-run plan in step 4 is the confirmation step. The harvester has no "every row" option on purpose, and **a session never chooses the list or the number**.
3. **Open the ledger, one entry per system:** `python3 framework/scripts/sweep.py start <system>-map` (for example `workday-map`). The sweep id it prints is `<system>-map-<date>`; create `private/run/<sweep_id>/` and use it as the harvester's `--out`. The tracker rows this sweep produces carry `found_via` naming `<system>-map`, which is how `sweep.py end` finds and stamps them.
4. **Dry run.** The harvest command you intend to run, with `--dry-run`: it prints which rows will be searched (naming the board by its ids where an employer has more than one), with which terms, the most requests it can make (every re-ask after a 429 included), every row it will skip, why, and what to do about it, and every name the map does not hold. It prints the notes file it will read, and that a real run will stamp every board it tries there. With `--oldest N` it also prints exactly which boards the rule chose and each one's last sweep date, how many excluded employers were left out before counting, how many searchable boards were not considered because their check is past `--max-age-days` (with the probe command that refreshes them and the ones that would have been chosen first), how many have incomplete ids, and which are waiting on a re-check. Each waiting board's line states the date rule in dates ("a check made on or before <date> does not count; eligible after a probe dated <the next day> or later, or name it with --company") and what to do about it. A run that NAMES a board whose last attempt was refused, gone or unusable is allowed, and its plan, dry and real, prints a WARNING with that outcome and its date. **Show that plan to the owner before the real run: it is the confirmation of a choice made by rule.** The real run prints its own list before its first request either way. For a system whose paging or keyword search is `unproven` it says so and plans one page per term; for one with no keyword search it plans one request per board. No request is made. Read it. If it lists a row as stale, run the probe command printed beside it, then `build_ats_index.py`, and the dry run again; do not raise `--max-age-days` to get past it.
5. **A board's FIRST sweep only: the vocabulary pass.** What a board calls its jobs decides which terms find them. Once per board, on its first sweep and not every sweep, run the same selection with `--vocab` in place of `--terms`: it asks ONE page per word of the instance's own word list (`private/data/ats_boards/vocab.txt`, or `--vocab-terms <file>`; the script holds no words) and writes, per word, the total the board reported and the titles on that page to `vocab_report.json`, with a printed table. For a system that returns the whole board in one request it makes one request per board and counts the words in the titles itself, by whole word, and the report also lists the titles that matched NO word (`unmatched_total`, `unmatched_titles`): read those first, because they are the ones that show vocabulary the word list lacks. The ceiling it prints is true: one request per word per board (or one per board), plus the one re-ask a 429 can cost. It stamps `vocab_on` in the notes and never `last_swept`, so the harvest that follows still finds the board in its place; **a pass that only failed (a timeout, a 5xx) stamps nothing at all, so it does not take the board's turn either.** In the word list a line that repeats an earlier word in another case is left out, and a line of several words counts a title only when the title holds every one of them; the plan says so. **It never writes a board's `terms`.** A person or the coordinating session reads the report and, where the default terms would miss the board's titles, writes that board's own `terms` (`|`-separated) in its notes row. The harvest dry run says "no vocabulary pass on record" beside a board that has never been swept and has none.
6. **Harvest (pipeline steps 2 and 3).** The step-4 command without `--dry-run`, with `--sweep-id`. Every run reads and stamps the instance's notes, `private/data/ats_boards/board_notes.csv` unless `--notes` gives another path (`--no-notes` reads and stamps none): a board's own `terms` and `location_filter` are applied, and every board the run tried is stamped. The three output files are rewritten after every board, so an interrupt keeps the boards that finished; the report says `complete: false` until the last one is done. Do not pipe a real run through `head`: the run dies after the board in flight and leaves a folder marked incomplete. Send its output to a file.
7. **Read the report,** `harvest_report.json` in the output folder. Per board: terms run, requests, pages, listings seen, duplicates, drops, kept, its `outcome` (`answered`, `refused`, `gone`, `unusable` or `failed`), and anything that stopped it. **A run in which no board answered exits 1** and says there is nothing to dedup: go to step 8, not step 9. `selection` records how the boards were chosen: `named`, or `oldest` with the count, the source, each board chosen and its last sweep date, and what was left out (excluded, stale, unusable, waiting on a re-check). The run prints the totals, the stops, the board issues and each board's `floors`, `truncated` and `notes` lines; the per-board drop and duplicate counts are in the file only. Check three things before trusting a count: `floors` (a total at the API's reporting cap is a floor, not an inventory), `truncated` (the run stopped at `--max-pages`, the results ended short of the total the board reported, or the system has no proven paging), and `notes` (a transient failure cost a term, or a 429 was waited out).
8. **Act on `board_issues`, before the next `--oldest` run.** The harvester marks nothing, and no stop is silent: every board that stopped has an issue with a `kind`, what was seen (`seen`, one plain sentence) and what to do, in order: `recheck` (a probe command, present ONLY where a probe is the right next step), `then`, and sometimes `or`. The run prints the same steps, numbered. By kind:

    | `kind` | what happened | do |
    |---|---|---|
    | `refused` | a 401 or 403 | run the `then` line as printed: `ats_mark.py ... recorded --verdict blocked`. **No probe.** The board is not asked again (rule 2 above) |
    | `gone` | a 404 or 410 | run `recheck` (the probe; one 404 can be a bad minute), then `build_ats_index.py`; if the probe agrees, run `then` (`ats_mark.py ... retired`, one plain command, safe to paste), or mark it `moved` as the `or` line says. **Where the issue has no `recheck`** (a system whose module records what a 404 means: on Greenhouse the token is wrong or the employer moved systems; on Ashby the slug is wrong or a variant, or the posting API is dark for a board that is still listed), do not probe: `ats_mark.py ... corrected` with the right board id, or `moved` / `retired` (on Ashby, only after the board page shows no jobs) |
    | `redirected` | the search points at another host, or at plain http; it was not followed | the same as `gone` with a `recheck` |
    | `unexpected` | a 200 in a shape that is not the system's, or a status that is not an answer (a 400, say) | run `recheck`, then `build_ats_index.py`. Nothing to mark by hand: the probe writes what it finds, and a verdict that is not `yes` takes the row out of the searchable set (its row in the table below then says what to do, and it is never "probe it again") |
    | `too-large` | the response is too large to read in one response; none of it was read | run `recheck`, then `build_ats_index.py`: the probe records the row as `partial` (its search answers but cannot be read whole). The board is then left to a keyword front end or a browser pass |
    | `throttled` | the host's second 429, or one that asked for more than two minutes | nothing to mark, no probe, and **do not run against that host again today** |
    | `failed` | timeouts, 5xx or a certificate that would not verify, twice in a row or on every term | nothing to mark, no probe: the board is eligible again when its turn comes round |

    After any mark: `python3 framework/scripts/build_ats_index.py` and `python3 framework/scripts/validate_ats_boards.py`. The `--detail` is one fact about the public site, never a search term, and text in quotation marks is checked like any other. **A board whose outcome was `refused`, `gone` or `unusable` is not chosen again by `--oldest` until the probe has checked it on a LATER DATE than the attempt, or its row has left the searchable set.** Dates are whole days, so a probe run on the day of the attempt does not release a board the probe finds answering: the plan says from which date a check counts. A board that only `failed` is eligible again when its turn comes round.
9. **Dedup against the tracker (pipeline step 4). This is the coordinator's step and no script does it.** The tracker has a `job_url` column and no job-id column. Match each `harvest.json` record three ways, in this order, as `sweep-pipeline.md` says: by job URL (the record's `url` against the tracker's `job_url`); where that misses, by the record's `job_id` appearing inside a `job_url` on the same host (a tracker URL can carry a locale path segment, such as `/en-US/`, that a harvest `url` never has, so an exact URL match misses it); then by normalized company + title. The title key is not unique: read every hit before inheriting a prior decision. Count the matches as `already_known`, and write the survivors' `url` values, one per line, to `private/run/<sweep_id>/survivors.txt`.
10. **Fetch the survivors' postings (pipeline step 5a):**

    ```bash
    python3 framework/scripts/ats_fetch_postings.py private/run/<sweep_id>/harvest.json \
            --cache private/run/<sweep_id>/jd_cache --only private/run/<sweep_id>/survivors.txt --dry-run
    ```

    Then the same line without `--dry-run`. It asks each posting's JSON address through the same adapter the probe uses, at the system's pace floor (where a system's posting fetch IS the board's whole list, as on Ashby, each board's list is asked for at most once per run and every other posting of it is read from that answer, at no request: the `requests=` it prints counts only what was sent), and writes one file per posting, shaped as `fetch_jds.py` writes its cache, so scoring reads either. **The gate, exactly:** every failure has a `kind`, one of five.
    - `gone`: the posting answered 404 or 410. It closed. (On Ashby the fetch is the board's list, so a 404 is the board's and is `retryable`, never `gone`.) A posting missing from its board's list is `retryable` with `not-listed` in its attempts: drop it from `survivors.txt`; neither a re-run nor the browser pass adds anything. It is NOT counted against the completion rate. It is listed by name. **Drop it from `survivors.txt`** and count it as closed; running again will not bring it back.
    - `unfetchable`: the record's system is one whose posting description is `unproven` in its `capabilities`, so the script asks nothing. NOT counted against the rate. Listed by name. **Score it from the public page, or skip it** (the fallback below).
    - `refused`: the host answered 401 or 403 to this posting, or had already refused another in this run (the host is stopped at its first refusal, so the rest on it are not asked). Counted against the rate. **Never run it again for these: not against that host today, and never with other headers.** Take them out of `survivors.txt`, or leave them to the browser pass.
    - `retryable`: everything else (a 429 stop, a timeout, a 5xx, a redirect, a posting with no description). Counted against the rate.
    - `unmatched`: an `--only` entry that matches no record of the harvest. Counted against the rate, and listed: fix the entry (use the record's `url`) or take it out.

    The rate is postings in the cache over the selected records minus the `gone` and the `unfetchable`, plus the `unmatched` entries. Below `--require-rate` the run prints NOT COMPLETE and exits 1: do not score a partial set as the whole harvest. It prints "run it again" only when something is `retryable`, and never of a `refused` posting; then, once any refused postings are out of the list, run it again (it resumes from the cache) and read `fetch_failures.jsonl`, where each failure carries its `kind` and what to do. **A failure that repeats unchanged on a second run is not transient** (a posting that answers 200 with no description, say): take it out of `survivors.txt`, note it, and send its URL to the browser pass, or the gate never closes. A run with `--limit` ends PARTIAL, never COMPLETE: the rest were not attempted. Score once the run prints COMPLETE on what is left; its closing line names everything that is not in the cache.

    **The fallback for a system the fetcher cannot read.** The fetcher writes those postings' public URLs to `private/run/<sweep_id>/fallback_urls.json`, a plain JSON list that `fetch_jds.py` accepts as it is, and prints this command:

    ```bash
    python3 framework/scripts/fetch_jds.py private/run/<sweep_id>/fallback_urls.json \
            --cache private/run/<sweep_id>/jd_cache --failures private/run/<sweep_id>/fallback_failures.jsonl
    ```

    `fetch_jds.py` reads a public posting page, not a vendor's API, and has its own completion gate; what it cannot read goes to the browser pass (pipeline step 5b) or is skipped. It keeps the refusal rule (a 401 or 403 is not retried and stops that host for the rest of its run; the rest are recorded as not asked) and shares the user agent, but it is NOT held to the map tools' other manners: it follows a redirect to another host and does not read a 429's `Retry-After`. If it fails on some, its `--failures` file can be given back to it as the URL list (entries a host refused are not asked again); a page with no `JobPosting` block will not change by asking again. It writes into the same cache folder, so running the fetcher's own line once more afterwards counts those postings as already cached and lists their files in `fetch_index.json` with the rest. That is the ONLY case in which a map board's postings go to `fetch_jds.py`: a system the fetcher can read is always fetched by the fetcher.

    **Cache file names.** A file is named by the end of the posting's URL, so two employers' postings can share a name; the fetcher checks the `url` inside a cached file, gives the second posting the name plus a short hash, and lists the file name of every posting in `fetch_index.json`. A fetched description is not proof the posting is open.
11. **Score, rank, write the tracker rows:** `sweep-pipeline.md`, steps 6 to 8. **The scoring input, stated:** the files to name to the score agents are the ones listed in `private/run/<sweep_id>/fetch_index.json` (each a JSON file in `private/run/<sweep_id>/jd_cache/`; name files, never the folder). In a file the fetcher wrote, the description is `desc`, as the board's API gave it (usually HTML), and `salary` is always null: pay, where a posting states any, is inside `desc`. A file that came through the fallback is in `fetch_jds.py`'s shape instead: `url`, `title`, `org`, `desc`, `salary`, `posted` only, its `desc` is the public page's and its `salary` may hold something. `fetch_index.json` lists both kinds as `cached`. A record's `comp` in `harvest.json` is blank and its `remote` and `live` are `unknown` until the description is read. **On a system matched locally, check the matches before scoring:** a cache file holds the title but not the term that found it, so the coordinator compares each kept record's `title` in `harvest.json` with its `query` as a phrase (the term's words adjacent and in order) and tells the score agents which titles matched only out of order, so each is judged as the job it names and not as the term it was found by.
12. **Close the ledger:** `python3 framework/scripts/sweep.py end --screened <totals.screened> --known <already_known> --minutes <n>`. `screened` is in the report's totals (listings seen, before any drop); the drops are counted there too. On a system with no keyword search of its own, `screened` is the listings whose TITLE MATCHED A TERM, not the boards' size (that is `board_total`); the report's `screened_means` says which reading applies.
13. **Update the instance's notes.** The harvester already stamped each board it tried: `last_attempted`, `last_outcome` and `updated_on`, and for a board that answered `last_swept`, `sweep_id`, `listings_seen` and a blank `listings_kept` (the old figure described the sweep before). A vocabulary pass stamped `vocab_on` (and nothing at all where it only failed). A notes file with two rows for one board, or a header that names a column twice, is refused before any request with the lines or the column named: merge them by hand. A person or the coordinating session writes `listings_kept` once scoring is done, and `quirks`, `terms` or `location_filter` when the sweep or the vocabulary report taught something about that board. A fact that would help anyone (an endpoint, a paging quirk) goes in the system's framework skill instead.

```bash
python3 framework/scripts/ats_harvest.py <system> --out private/run/<sweep_id> \
        --terms private/data/ats_boards/terms.txt --employers private/run/<sweep_id>/employers.txt \
        --sweep-id <sweep_id> --dry-run
```

By rule instead of by name, the same line with `--oldest N` (and `--source <name>` when one published list is wanted) in place of `--employers`:

```bash
python3 framework/scripts/ats_harvest.py <system> --out private/run/<sweep_id> \
        --terms private/data/ats_boards/terms.txt --oldest <N> --sweep-id <sweep_id> --dry-run
```

The vocabulary pass, for boards on their first sweep (the same selection; `--vocab` in place of `--terms`):

```bash
python3 framework/scripts/ats_harvest.py <system> --vocab --out private/run/<sweep_id> \
        --employers private/run/<sweep_id>/employers.txt --sweep-id <sweep_id> --dry-run
```

`terms.txt` and `vocab.txt` are the instance's own files: one search term, or one vocabulary word, per line, written by hand from the instance's query-construction skill (there is no template, because the words are one person's search). The harvester creates `board_notes.csv` on its first real run, and adds the newer columns to a notes file whose header predates them; it creates neither word file.

## A row the harvester skipped: what to do

The plan prints the reason and the next step beside each skipped row.

| the row is | do |
|---|---|
| stale (`last_checked` older than `--max-age-days`, missing, or in the future) | run the probe command printed with it, then `build_ats_index.py` and the dry run again; do not raise `--max-age-days` to get past it |
| `board_status = unverified`, `browserless` `untested` or `unknown`, and NEVER CHECKED (a blank `last_checked`) | probe it (the command is printed), then `build_ats_index.py` and the dry run again. On a system whose identity is `by-eye`, compare the sample titles and record a match (`ats_mark.py ... confirmed`) |
| `browserless = unknown` and ALREADY CHECKED (the plan prints the date and the row's `method`) | **do not probe it again as it stands: the probe has been there.** Read the `method`. A Greenhouse `search HTTP 404`: the token is wrong or the employer moved systems, so `ats_mark.py ... corrected` (the right board id), or `moved` / `retired`. An Ashby `search HTTP 404`: the slug is wrong or a variant, or the posting API is dark for a listed board, so `corrected`, `moved`, or `retired` only after the board page shows no jobs. A 404 or 410 elsewhere, or a redirect: the board is gone or moved, so `retired` or `moved`. An unexpected shape: the address no longer answers as this system's board, so `corrected`, `moved`, or `ats_mark.py ... recorded --verdict needs-browser`; if the vendor's API itself changed, that is a capability change to report (last section). A certificate that would not verify: fix this machine's trust store, and probe again only then |
| `browserless = partial` | not swept by script: the search answers but a posting could not be fetched, or the board is too large to read in one response (its `method` says which). Leave it to a keyword front end or a browser pass. Re-probe only if that may have changed |
| `browserless = blocked` | leave it. The board refused a script; a refusal is never retried or worked around. The probe asks it again only when the owner deliberately chooses to, on a later day (`ats_probe.py ... --only "<Company>" --force`) |
| `browserless = needs-browser` | leave it to a browser pass |
| `board_status = retired` | leave it. Someone saw the board gone; `ats_mark.py ... live` revives it only when it is seen working again |
| ids missing or a host that is not a host name | correct the row with `ats_mark.py ... corrected`, then probe it (it is then a never-checked row: the second line of this table) |
| an excluded employer | nothing: the instance's own rule skipped it |
| waiting on a re-check (`--oldest` only): its last outcome was `refused` | run the `ats_mark.py ... recorded --verdict blocked` line printed with it. No probe. Its row is then `blocked`: the `blocked` line above |
| waiting on a re-check: its last outcome was `gone` or `unusable` | do what is printed with it: the probe command (then `build_ats_index.py`), or, where a 404 is not a bad minute on that system, the mark. If the probe writes a verdict that is not `yes`, the row is no longer waiting and its own line of this table applies. If it writes `yes`, the board is chosen again once that check is dated AFTER the attempt (the plan gives the date), or when the owner names it with `--company` |

Every line of this table ends in a mark, in "leave it", or in a probe of a row that has never been checked or has since changed. None sends a row the probe has already judged back to the probe.

## What the harvester will and will not do

**Will:**

- Search only rows that are `browserless = yes`, `board_status = live`, and checked within `--max-age-days`; list everything else that was named, with the reason and the next step.
- Choose by the owner's rule when asked to (`--oldest N`): the N searchable boards whose turn was longest ago, never-swept first, ties by company name and then by the board's own ids, excluded employers left out before counting, and the choice printed with each board's last sweep date before any request. The notes are matched on the map's own key (`company`, `system`, `host`, `board_id`, `site`), so an employer's two boards on one system keep separate sweep dates.
- Read the instance's notes on every run, and stamp every board it tried with the date and the outcome (`answered`, `refused`, `gone`, `unusable`, `failed`), unless `--no-notes` says not to. Warn when a date in the notes cannot be read, and treat it as never. Refuse, before any request, a notes file with two rows for one board or a column named twice.
- Put every stop in `board_issues`, with its kind, what was seen and the right next command; a probe is named only where a probe is the right next step.
- Use the instance's default terms, or a board's own `terms` from the notes file when it has them.
- Pull a board ONCE, whatever the number of terms, where the system's API has no keyword search, and match each term against the titles itself, BY WHOLE WORD: a title matches when every word of the term is in it as a word of its own (case ignored, Unicode-aware word boundaries). A term is never found inside a longer word, and one found only in a description finds nothing.
  **KNOWN WEAKNESS: the words of a term may sit in ANY ORDER and ANYWHERE in the title**, so `engineering manager` also matches a title like "Manager, Field Engineering Programs" and `software architect` one like "Solutions Architect, Software Rollouts". A site's own search engine judges the title as a whole, which is why a whole-board pull returns visibly more off-target roles than a keyword board does. Until the matching changes, the coordinator catches these before scoring (step 11). A domain word that real developer titles carry (security, data, platform) is never a reason to drop a title on its own. A change to the matching is a change to `Adapter.matches`, shared by all the ATS map tools: it changes the kit for everyone (`CONTRIBUTING.md`).
- Drop by title level word and skip excluded employers before any posting is fetched, and count both. The rules are the instance's (`role_criteria.level_avoid_words`, `constraints.excluded_employers` in `profile.yml`); if the default profile is absent or has neither key, the report says no drop was applied. A `--profile` path that does not exist is refused.
- Apply a board's `location_filter` to the location text of each listing, after the search (no system has a proven server-side location parameter) and before the listing is taken as seen, so two positions under one requisition number are each judged by their own place. A listing with no location text is kept and counted.
- Keep one record per job id per board however many terms found it, and write the dropped listings to `harvest_dropped.json` so a drop can be audited.
- End a term at an empty or a short page, never at the reported total alone, and say so in `truncated` when the rows read fall short of that total.

**Will not:**

- Write to the map or its log, ever. It reports; `ats_mark.py` records.
- Pick employers, choose N, or sweep a row that neither a name nor the owner's rule selected. There is no every-row option, and `--oldest` has no default.
- Choose again, by rule, a board that refused, was gone or was unusable, before the probe has checked it on a later date (or its row has left the searchable set).
- Send the reader to the probe for a board that refused: it prints the mark that records the refusal.
- Read part of a response that is too large to read in one response: it says so in those words and reads none of it.
- Write a board's `terms`, in a harvest or in a vocabulary pass. Hold any search term or vocabulary word of its own.
- Run with no terms. A whole-board pull is `--all`, explicit, with the same page limit.
- Write anything when there is nothing to search: it exits 2 and the output folder stays usable.
- Fetch descriptions, dedup against the tracker, score, write tracker rows or touch the ledger.
- Read or write terms, vocabulary words, notes (the default path included), pick lists or results at a path inside the public repository outside `private/`. It refuses.
- Guess at an employer the map does not hold, or at a capability marked `unproven`: an unproven paging parameter is not sent (first page only; the plan and the report say so), and an unproven keyword search is sent with a note to check that results change with the term.

## Politeness: one set of rules for the probe, the harvester and the fetcher

- **One user agent for the whole run, and it is never varied.** It is a browser's: the string `fetch_jds.py` sends, defined once and read by `framework/scripts/ats_adapters/base.py`. It is not switched, rotated or changed after a 401 or 403, a CAPTCHA, a login wall or a robots rule, and no script sends a refused request again, with those headers or any other. (The identifier, `ats_identify.py`, is not one of these three: it sends its own identifying user agent and honours `robots.txt` for it.) The probe writes `browser UA` into the `method` of every verdict it records, so a verdict earned with the earlier script user agent can be told apart (the map's README says what to do about those).
- A pause after every request: `--delay`, at least one second, and never under the system's floor (`min_delay` in `CAPABILITIES`), whatever `--delay` says and when it is left out. Only one of those floors is a recorded spacing; the rest are the tools' default, not observations.
- A refusal (401 or 403) is reported, not retried and not worked around. In all three scripts it stops that HOST for the rest of the run; the probe leaves the rows on that host it had not yet asked unchanged and lists them as not asked. Where a system's API is one shared host for every employer, that ends the run for every remaining board of the system; that is intended. A refusal is then recorded with `ats_mark.py`, not re-asked (the two rules at the top).
- A 429 is never retried sooner than its `Retry-After` asks. All three scripts wait a first 429 out once (as long as it asks, at least 30 seconds) and ask again; a 429 that asks for more than two minutes, or a HOST's second 429 in the run, in a row or not and whichever boards drew them, stops that host and everything still to be asked on it. Every re-ask counts against the printed request ceiling.
- `fetch_jds.py`, the fallback of step 10, shares the user agent and the refusal rule and nothing else of this list: it follows redirects to other hosts and does not read `Retry-After`.
- A redirect to another host, or from https down to http, is not followed by the harvester or the fetcher; it is reported as the board issue. On a system with one shared API host the probe counts an answer only when it came from that host over https.
- A response longer than the read limit is never read in part: the harvester reports the board as too large, and the probe records it as `partial`.
- A timeout, a 5xx or a certificate that will not verify is reported and changes nothing; two in a row stop the board. TLS verification is never disabled.
- No sign-in, no form submission, no token borrowed from a browser.
- Being polite is not being permitted. An employer's site or its vendor may restrict automated reading, and none of their terms are on record here. Say so to the owner once before the first run of a session, and let them choose.
- `--max-pages` is small by default. Raise it for one board with a reason, not for a whole run.

## When a run teaches something about a system

A capability that turned out to work (a paging parameter, a location parameter, a pace), a field name that was wrong, or where a posting carries its description is a framework change: record what was seen, with the date, in that system's skill, change that system's `capabilities` or its adapter in its own module, `framework/scripts/ats_adapters/<system>.py`, copy the rendered rows into the map's README, and add a fixture test. A system that gets its first adapter is one new module and one line in the package's registry; every step, in order, is under "When a system gets an adapter" in the map's README. An agent reports it as `capability_delta`; it does not write it.

<!-- absent-refs
  harvest.json (one sweep's output, written under private/run/<sweep_id>/; not in the repository at rest)
  harvest_dropped.json (the same)
  harvest_report.json (the same)
  vocab_report.json (the same, from a vocabulary pass)
  fetch_index.json (the same, from the posting fetcher)
  fallback_urls.json (the same, only when a system cannot be fetched)
-->
