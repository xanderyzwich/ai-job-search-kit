# Skill: Framework Ripple Map

**Load when:** you have just changed a `framework/` or root-doc file and need to know what else to touch in the same batch, or you are editing this table itself. A verbatim copy is generated into `private/.cache/dev_map.md` at `open` for a contributor or an admin.

**Why it is its own file:** the table is consulted AFTER a change, and it is needed in full only when someone edits it, so it does not belong in the maintenance skill that every framework change loads. It was split out of `framework-maintenance.md` on 2026-11-17 (that file keeps the rules for where things belong; this one keeps the lookup).

---

## The ripple map: when X changes, also touch Y

**A CHANGELOG entry named in any row is the admin's to write.** A contributor describes the problem in the pull request instead (`CONTRIBUTING.md`).

- **A new file or folder at the root of `private/data/`** → a CONTRACT row (the generated `data/README.md` flags any file that has none), the skill that governs its use pointing at it by name (a file nothing reads is never opened), a CHANGELOG entry, and a regenerated data README.
- **The project site (`site/`): a root doc added, renamed or removed from the site, the CHANGELOG heading format changed, or a public top-level folder added** → `PAGES` in `site/eleventy.config.js` (the one list of pages; it refuses any path that is not a root-level file) · the `paths:` list in `.github/workflows/site.yml`, which repeats it so a push to one of those files redeploys · the "README, QUICKSTART, ARCHITECTURE, CHANGELOG and TERMS" wording of the `site/` line in the README and SESSION_INIT trees. The site parses CHANGELOG headings as `## YYYY-MM-DD — title` (`lastChange` and `foldChangelog` in the config): a change to that heading form is a change there too, and an entry's id comes from its heading, so editing a published heading breaks links to it. A new public top-level folder also goes into `PUBLIC_TRACKED` in `framework/dev/scripts/leak_scan.py` and the `PUBLIC` pattern of `framework/dev/scripts/check_changelog.py`, or neither guard sees it. `CHANGELOG.md` is published on the site but skipped by the leak scan (`SKIP`), so a figure or name typed into an entry is guarded only by the writer.
- **The site's sitemap: `site/scripts/sitemap.cjs` or `sitemap.test.cjs` changed, the sitemap's file name or place changed, or the site workflow's checkout changed** → the two files are copies of a utility shared with the owner's other sites, kept byte-identical: the source is `scripts/sitemap.cjs` and `scripts/sitemap.test.cjs` in the owner's main-site repository (its header names the sites that share it), so a change is made there and copied here, never made here first. The build writes `site/_site/sitemap.xml`, an address the main site's sitemap index names, so the file is never renamed or moved. Its `<lastmod>` dates come from git, so the build job's checkout keeps `fetch-depth: 0` (in a shallow clone the utility leaves the dates out with a warning). `writeSitemap` in `site/eleventy.config.js` maps each page back to its `PAGES` source; a page added there is in the sitemap with no other change.
- **Directory layout** (framework or the private contract) → CONTRACT's
  layout block · README tree · SESSION_INIT tree · **framework/README.md**
  (the public half's own index) · the private instance's session_init map
  and README tree · QUICKSTART steps 1–2 ·
  **bootstrap.py's DIRS/COPIES/SEEDS lists** — the one place layout is
  deliberately duplicated in code, and the easiest to forget.
- **The routing payload or its hooks** (`build_context_map.py --tier0`, `.claude/settings.json`) → `test_context_map.py` · the 9,500-character ceiling · a routing eval run, hooks off and on, before claiming an effect.
- **A file outside `dev/` that needs to name one inside it** → first ask whether it should: a search must work with `framework/dev/` deleted (`test_new_user.py` deletes it). If it only routes a reader there, add it to `POINTERS` in `lint_skills.py`.
- **The split between the two checks** → `check_skills.py` (everyone: can this instance's skills be found) is imported by `lint_skills.py` (the shared half's rules). A rule about public files goes in the second; `daily_log.py close` runs the first for a user and the second, through `framework/dev/scripts/daily.py`, for the rest.
- **An installed script** (`COPIES` in `bootstrap.py`) → `python3 framework/scripts/bootstrap.py --update`. It knows its own copies by `private/.cache/installed.json` and the kit's git history.
- **A harness tool a shared skill relies on** → name the capability in the skill, map it in `framework/adapters/`, and add the tool to `HARNESS_TOOLS` in `lint_skills.py`.
- **A skill renamed, moved or given a new `Load when:`** → the eval cases that name it (`route.yaml`, `case.yaml` and its grader, in `framework/dev/evals/` and `private/dev/evals/`) · a new case follows `framework/dev/evals/README.md` · `test_run_evals.py` after a runner change · the runner header docstring and `framework/dev/evals/README.md` ("Running") when turn handling, timeouts or the stop rule change.
- **An agent record added or changed** (`framework/agents/`, `framework/dev/agents/`, or an overlay in `private/agents/` or `private/dev/agents/`) → the schema in `framework/CONTRACT.md`'s "Agent records" (a new key or value is defined there first) · the contract it `returns` in `framework/skills/agent-contracts.md` · its overlay or public counterpart · a skill RENAMED or given a new `Depends on:` is a change to every record that lists it. The records are the only load lists: never restate one in a skill. · run `lint_skills.py`, which checks that every named file exists and no budget is exceeded
- **A board or ATS skill added or changed** → the **mechanics / overlay split**:
  `framework/skills/boards/<x>.md` (a job BOARD: a surface that lists many
  employers' jobs) or `framework/skills/ats/<x>.md` (ONE ATS vendor's API: every
  per-system skill lives in that one folder, one file per system, and a system
  with an adapter names its file in its module's `skill`) holds how the surface works
  (endpoints, data shapes, how listings lie, what is verifiable browserless) and
  nothing about one search; the instance's same-named file is the OVERLAY
  (its filters, results, decisions) and its header points at the framework file.
  Which private folder an overlay sits in (normally the like-named one; one written
  before its framework skill changed folder stays valid where it is) is stated once,
  in `framework/CONTRACT.md`'s layout block: a skill that MOVES between the two
  framework folders owes an `**Overlay:**` line naming both private places, and
  nothing else.
  A mechanics change goes to the framework file; a filter or verdict goes to the
  overlay; a dated measurement or sweep result goes to `data/probe_logs/<name>.md`. Run the leak scan: employer names and figures belong in the overlay. (An overlay is not the instance's `data/ats_boards/board_notes.csv`; what each holds is stated once, in `framework/skills/ats-board-sweep.md`. Keep it there.)
- **A row added to or changed in `framework/ats_boards/data/ats/`** → rows are written only by scripts: `framework/scripts/ats_identify.py` (a list), `framework/scripts/ats_mark.py` (anything a person, a browser pass or a sweep learns: filed, corrected, moved, retired, live, confirmed, recorded, removed) and `framework/scripts/ats_probe.py` (verdicts); a row typed into a CSV by hand fails `framework/scripts/validate_ats_boards.py`, which runs at close. Then `framework/scripts/build_ats_index.py` regenerates one overview per `source` (`framework/ats_boards/data/<source>.csv`). The rows come from published lists only (never the private tracker or registry); `framework/ats_boards/data/identify_validation.csv` is the dated accuracy record for the identifier; employer names are allowed only under the leak scan's `NAME_EXEMPT_DIRS` path, which covers the whole `framework/ats_boards/data/` folder including its log (`ats_identify.py` keeps a hand-copied test for that folder, refusing to write a personal list inside the public repository without `--public-list`; keep the two in step); the overview file names are also written in `framework/skills/sweep-pipeline.md` and in `build_ats_index.py`'s header; the writers lock `framework/ats_boards/data/ats/.lock`, which `.gitignore` covers along with a crashed write's `*.tmp`; `framework/dev/tests/test_ats_boards.py` holds the offline tests for all five scripts (`framework/dev/tests/test_ats_harvest.py` holds those of the adapters and the harvester, and `framework/dev/tests/test_ats_fetch_postings.py` those of the posting fetcher, which read the map's adapters and never write the map). A test of a boundary guard or of a merge runs against a temp folder standing in for the repository (`stand_in_repo` in each test file points `REPO_ROOT` of `framework/scripts/ats_common.py` at it), never the real tree: a new one must do the same. Run the leak scan; a figure or person name in that folder is still a finding.
- **A column added to the ATS board map, or a value added to one of its vocabularies** → `framework/scripts/ats_common.py` is the one definition (FIELDS, the vocabularies, the log's columns, and `ADAPTER_IDS`: which systems the probe has an adapter for and the ids each needs, read from `ats_common.py` by the probe, the identifier, the marker, the validator and the harvester, and DECLARED in the adapter package, where each system's module states its own `ids`; `ats_common.py` imports `framework/scripts/ats_adapters/__init__.py` for that and the package never imports it back); a new column also owes the README's columns table, a decision about which script may write it, a check in `framework/scripts/validate_ats_boards.py`, a migration of the existing rows, `build_ats_index.py`'s COLUMNS if the overview should show it, and tests. A board seen gone or moved is marked with `framework/scripts/ats_mark.py`, never deleted; every change of state adds a line to `framework/ats_boards/data/log/observations.csv`, which is append-only. A VALUE added to a vocabulary also owes prose: the README's file table (the log's events and its `by` values, the marker's actions), its columns table (`board_status`, `verdict_source`) and its `browserless` paragraph, `ats_mark.py`'s docstring, and the value table in `ats_probe.py`'s header. An ACTION added to `ats_mark.py` owes its `ACTIONS` and `USES` tables and docstring, the README's file table and the which-action-writes-which-event sentence, the action list in the row above, `framework/README.md`, and the sweep rule in `framework/skills/sweep-pipeline.md`. The log is COUNTED by the validator (per employer and system, `identified` lines minus `ENDS_A_ROW` lines equals the rows), so any writer that adds a row, takes one out or replaces its board owes the matching log line, and a new event needs a decision about whether it ends a row.
- **`framework/scripts/validate_ats_boards.py` renamed, moved, or its checks changed** → the close hook is `run_ats_boards_check` in `framework/scripts/daily_log.py`, which finds the validator BY PATH and returns silently when it is absent, so a rename switches the check off with no error; fix the path there and run `bootstrap.py --update` (the two must stay byte-identical). The validator imports `framework/scripts/build_ats_index.py` and calls its `build(<data dir>)` to compare the overviews, so a change to that function's signature or to `COLUMNS` is a change to the validator. A check added or removed owes its line in the validator's WHAT IT CHECKS docstring and one assertion ON THAT CHECK'S OWN MESSAGE in `framework/dev/tests/test_ats_boards.py` (an assertion that only asks for some problem passes on the stale-overview message alone).
- **The adapter package, `framework/scripts/ats_adapters/`, changed (a request, a parser, a `capabilities` value, the shared manners, or a system added), or `UA` in `framework/scripts/fetch_jds.py` changed** → it is the ONE definition of how a searchable system is asked, shared by `framework/scripts/ats_probe.py`, `framework/scripts/ats_harvest.py` and `framework/scripts/ats_fetch_postings.py`, so a change is a change to all three. It is a package: `framework/scripts/ats_adapters/base.py` holds what every system shares, one module per system (`framework/scripts/ats_adapters/workday.py` and its siblings) holds that system's adapter, its `ids`, its `capabilities` and the name of its skill, and `framework/scripts/ats_adapters/__init__.py` registers the modules (`SYSTEM_MODULES`) and assembles `ADAPTERS`, `CAPABILITIES`, `CAPS` and `ADAPTER_IDS`. The scripts say `import ats_adapters` and nothing imports a system's module directly. A change to `base.py` includes the manners: `call` (a 429 is never retried sooner than its `Retry-After` asks; `same_host` refuses a redirect to another host; a refusal comes back on the first answer and nothing is sent again), `ask_politely` (the one wait and the two-429 stop that the probe, the harvester and the fetcher share, counted PER HOST in all three: each passes the host it asked as the key), the read limit (`READ_LIMIT`: a longer body comes back as a `Cut`, `Adapter.search` reports the page as `too_large`, and the three scripts say "too large to read in one response" in those words: the harvester's board issue, the probe's `method` with a `partial` verdict, the skill's step 8 and its skipped-row table), local keyword matching (`Adapter.matches`, by WHOLE WORD: restated in the harvester's docstring and plan, the skill's will-list, the README's capability paragraph and the module notes of each `local` system), `min_delay`, which all three scripts hold a system to, and **the user agent**: ONE constant, `UA`, a browser's, read from `framework/scripts/fetch_jds.py` (the one definition; that script is installed into an instance, so the package reads it and never the other way round), sent by all three scripts for the whole of a run and never varied after a refusal. It is restated in the politeness section of `framework/skills/ats-board-sweep.md`, the "Rules that keep this public" section of `framework/ats_boards/README.md` and each script's docstring; `UA_CLASS` is the marker the probe writes into a verdict's `method`, so changing the user agent's kind means a new marker and a line in the README about the verdicts earned before it. `call` reads its opener and its limits from `base.py`, so a test replaces them there (`ats_adapters.base._SAME_HOST`), never on the package, where a replacement would do nothing and the real opener would go to the network. The three per-system tables in `framework/ats_boards/README.md` are rendered from the package (`readme_system_row`, `readme_request_row`, `readme_capability_row`): copy the new rows into the README, or `framework/dev/tests/test_ats_harvest.py` fails. A capability moves from `unproven` to `yes` only after it was seen to work on a real board AND written, with the date, in that system's skill under `framework/skills/ats/`; never from memory of a vendor's API. A `min_delay` is called recorded (`min_delay_source: skill`) only when that system's skill records the spacing; otherwise it is the tools' default floor and says so. A `description` (where the posting carries the job description, which `describe` reads for the fetcher) follows the same rule. **A NEW SYSTEM follows the nine steps under "When a system gets an adapter" in `framework/ats_boards/README.md`, which is the one full list (keep it there; this entry only says what couples to what):** its skill first; ONE module in the package ending in `ADAPTER = <its class>()`, whose class declares everything that list names (`name`, `ids`, `capabilities` with every key including `identity`, `skill`, the request and fetch methods, `search_doc`, `fetch_doc`, `key_field`, `key_default` and `key_example`, `probe_request`, and where they apply `api_host`, `same_place`, a public posting host of its own (`front_end`), `first_key`, `posting_problem`, `not_found`, `min_delay_evidence`, `notes`, `notes_cover`, `describe`); ONE line, its module name in `SYSTEM_MODULES`; its rows in the README's three tables, its `notes` word for word in the README's cautions list, and its name out of the README's list of systems without an adapter; the pointer to the module in its skill; a fixture test per call in `framework/dev/tests/test_ats_harvest.py` and its record shape (and its answer, when it claims a description) in `framework/dev/tests/test_ats_fetch_postings.py`; and, when the system was one that `framework/dev/tests/test_ats_boards.py` uses as its example of a system with NO adapter, those fixtures repointed at a system that still has none (the README's step 6 says how to pick one). Nothing else in code: `ADAPTER_IDS` in `framework/scripts/ats_common.py` is read from the package (the package must never import `ats_common.py`: that would be a cycle, and a test scans for it), the probe builds its table from the registered adapters, and no script names a system (a system whose API host is not the row's `host` declares `api_host`; a test scans the three scripts for a system named in a comparison). The tests take every per-system fact from the registry, and fail when a module in the package is not registered, or a registered system lacks a capability key, a README row or note, its module, the skill it names or that skill's pointer back. A capability VALUE no system had before (`local` keyword search, `whole-board` paging, `by-eye` identity) is a change to the script that must act on it as well (`framework/scripts/ats_harvest.py`, and for identity `framework/scripts/ats_probe.py`), with tests; its constant and a line in `base.py`'s docstring; its name in the re-export list of `framework/scripts/ats_adapters/__init__.py`; a branch in `readme_capability_row` there when the README's table should word it; the README's capability paragraph and the checklist. The package's own docstring points at the README checklist and carries no list of its own: keep it that way. The package is not a script: the context map indexes it as one entry, from the first docstring line of its `__init__.py` (`scan_scripts` in `framework/scripts/build_context_map.py`), the leak scan reads every module in it, and it is not installed into an instance (`lint_skills.py`'s installed-copy check looks only at single files). The probe's one-row empty-query request must stay byte-for-byte what it was: the map's verdicts were earned with it. Each module declares it (`probe_request`: the URL template and the body's bytes), and `test_the_probes_one_row_request_is_byte_for_byte_what_it_always_sent` runs the probe itself and compares the URL and the body's bytes for every registered system, so changing a declared request is a decision to re-probe that system's rows.
- **`framework/scripts/ats_harvest.py` changed** → `framework/skills/ats-board-sweep.md` (the method; its step list, its skipped-row table, its will / will-not lists and its politeness rules restate the script's), the "Sweeping from the map" section of `framework/ats_boards/README.md`, the pointer in `framework/skills/sweep-pipeline.md`, and `framework/dev/tests/test_ats_harvest.py`. Twelve things it must never start doing, each pinned by a test: write to the map or its log, make a request on `--dry-run` or `--list`, send the reader to the probe for a board that refused (a refusal is recorded with `ats_mark.py ... recorded --verdict blocked`, not re-asked) or for a row the probe has already judged (the skipped-row table of the skill must not lead in a circle: walk every row of it after any change to `next_step`, to the probe's verdicts or to `OUTCOMES`), end a stop without a board issue, state a request ceiling a run can exceed (a harvest's or a vocabulary pass's), grow an every-row option or a default for `--oldest` (choosing by rule is the owner's: N is required and bounded, and the plan prints the choice before any request), match a notes row on `company` alone (the key is the map's: an employer can have two boards on one system), accept a terms, vocabulary, notes, employers or output path inside the public repository (the guard is `in_public_repo` in `framework/scripts/ats_common.py`, shared with `framework/scripts/ats_identify.py` and `framework/scripts/ats_fetch_postings.py`, and the DEFAULT notes path goes through it too), choose again by rule a board that refused, was gone or was unusable before the probe has checked it on a later date, write a board's `terms` (the vocabulary pass writes a report; a person writes the terms), or hold a search term or vocabulary word of its own. Things prose restates, so a change owes each place: the default notes and vocabulary paths (`default_notes()`, `default_vocab()`: `framework/CONTRACT.md`, the skill, the README's sweep section, the instance's own README in that folder), the `--oldest` bound (`OLDEST_MAX`: the usage text, the skill, the README), the order rule (`last_turn`: CONTRACT's schema section, the skill, the README), the report's keys (`selection`, `screened_means`, each board's `outcome`, and the `kind` of a board issue: steps 7 and 8 of the skill, the README's sweep section, the docstring), and its exit codes (0, 1 when no board answered, 2: the docstring and the README). The probe is NOT a per-sweep step (the harvester's first search of a board is the check): that sentence is written in the skill, in `framework/skills/sweep-pipeline.md`, in the README's "Probe and rebuild" and in `framework/scripts/ats_probe.py`'s docstring, and the four must agree. The fields of a `harvest.json` record are `RECORD_FIELDS`: the first eight are the harvest row of `framework/skills/agent-contracts.md` (change the two together), and `board_id`, `site` and `fetch_key` are what `framework/scripts/ats_fetch_postings.py` fetches by, so a field renamed here breaks the fetcher. A profile key it reads (`role_criteria.level_avoid_words`, `constraints.excluded_employers`) is a CONTRACT schema key and a line of `framework/templates/profile.yml`. It is not in `bootstrap.py`'s COPIES: it runs from `framework/scripts/`, like the other map scripts.
- **`framework/scripts/ats_fetch_postings.py` changed** → step 10 and the politeness section of `framework/skills/ats-board-sweep.md`, the step-5a pointer in `framework/skills/sweep-pipeline.md`, the "Sweeping from the map" section and file table of `framework/ats_boards/README.md`, and `framework/dev/tests/test_ats_fetch_postings.py`. Its cache must stay readable by whatever reads `framework/scripts/fetch_jds.py`'s: the file name is `fetch_jds.cache_name` (imported, not copied) and the record keeps that script's six keys, so a change to either script's cache record is a change to both. That name is the END of a URL and can be shared by two postings: the fetcher compares the `url` inside a cached file on a hit and before a write, disambiguates with a short hash of the whole URL, and lists every file name in `private/run/<sweep_id>/fetch_index.json`; `fetch_jds.py` itself does none of that, so a change to `cache_name` is still a change to both. It reads a description only from the field `CAPABILITIES[<system>]["description"]` names and fetches nothing for a system marked `unproven`: it writes those postings' public URLs to `private/run/<sweep_id>/fallback_urls.json`, which must stay a plain JSON list because that is what `fetch_jds.py` reads. The values of `kind` in `fetch_failures.jsonl` are `KINDS` (`gone`, `unfetchable`, `refused`, `retryable`, `unmatched`); what each does to the rate, that a `refused` posting is never the subject of "run it again", and the PARTIAL ending of a `--limit` run are restated in the script's docstring, step 10 of the skill, the README's sweep section, `framework/skills/agent-contracts.md` and the instance's own README in `private/data/ats_boards/`: change them together (a test holds the four public places to all five values). It is not in `bootstrap.py`'s COPIES: it runs from `framework/scripts/`, beside the modules it imports. `framework/scripts/score_batches.py` reads its `private/run/<sweep_id>/fetch_index.json` (`company`, `file`, `url`).
- **`framework/scripts/fetch_jds.py` changed** → it is installed into an instance (`private/scripts/fetch_jds.py` must stay byte-identical: run `bootstrap.py --update`, and `lint_skills.py` reports drift), and three things outside it lean on it. Its `UA` is the ONE user agent of the ATS map tools (`framework/scripts/ats_adapters/base.py` reads it; the row above says what a change of its kind owes). Its `cache_name` and its six-key cache record are what `framework/scripts/ats_fetch_postings.py` names and shapes its own cache by. And it is the documented fallback for a system the posting fetcher cannot read (step 10 of `framework/skills/ats-board-sweep.md`), so its refusal rule (a 401/403 is returned on the first answer, stops that host for the rest of the run, and is never re-sent, not even from its own `--failures` file given back as the URL list) and its input forms are restated there and in the README's politeness bullet; `framework/dev/tests/test_fetch_jds.py` holds the offline tests of both.
- **The board-notes schema (`private/data/ats_boards/board_notes.csv`) changed** → `NOTES_FIELDS`, `NOTES_ADDED` and `NOTES_WRITES` in `framework/scripts/ats_harvest.py` (the header it writes, the columns an older file may lack and still be read, and the only columns it may write; `stamp_notes` is the one writer, under the folder lock, and it upgrades an older header there; a column added later goes into `NOTES_ADDED` so existing files keep working), the vocabulary of `last_outcome` (`OUTCOMES`: `answered`, `refused`, `gone`, `unusable`, `failed`; and `NEEDS_RECHECK`: which of them hold a board back from `--oldest`; restated in the script's docstring, CONTRACT's outcome table, steps 7 and 8 and the will-list of the skill, the README's sweep section and the instance's README), the file's hygiene rules (`read_notes` refuses a ragged row, two rows for one board key and a column named twice, before any request), the schema section and the `private/data/ats_boards/` row of `framework/CONTRACT.md`, `framework/skills/ats-board-sweep.md` (who writes which column), the write-back test and the last-sweep tests in `framework/dev/tests/test_ats_harvest.py` (`--list` and `--oldest N` READ `last_swept` and `listings_seen`, so a renamed column or a new date format changes which boards a rule chooses), a migration of every instance's existing file (the harvester upgrades a header that lacks only `NOTES_ADDED` columns and refuses one that lacks any other), and the instance's own README in that folder. The notes are keyed like a map row (`company, system, host, board_id, site`), so a change to `board_key` in `framework/scripts/ats_common.py` is a change here too.
- **`framework/templates/scoring_terms.md` (the shape of an instance's shared scoring vocabulary) changed, or the rule for how scorers use it** → `framework/skills/match-gap-scoring.md` (step 2a and the core-work step restate its use), `framework/CONTRACT.md` (the optional-file paragraph beside the item marks) and the instance's own scoring skill and terms file. The template is deliberately NOT in `bootstrap.py`'s `COPIES`: it is created on demand, like `framework/templates/skill_surface.md`. It carries no real term, so the leak scan is the check on it.
- **`framework/scripts/fit_score.py` changed (a constant, the item format, the core-work format, the rank rule)** → it is the ONE definition of how a scorer's judgements become numbers, so a change is a change to everything that restates or reads it: `framework/skills/match-gap-scoring.md` (the items, the labels, the core-work step and the entry-level gate; it states no CONSTANT of the formula, so a changed constant owes it nothing, but a changed FORMAT owes it everything; the entry marker's three-year limit is that skill's own rule, not a constant of the script), `framework/skills/stack-rank-presentation.md` (the ordering and the two scales), `framework/skills/agent-contracts.md` (what a score record and a rank record hold), `framework/skills/sweep-pipeline.md` (when the script runs), `framework/skills/search-apply-ritual.md` and `framework/skills/application-tracking.md` (which restate the columns and the scale), `framework/CONTRACT.md` (the `tech_fit`, `hard_reqs`, `nice_reqs` and `core_work` text and the column list), `framework/templates/tracker_schema.csv` and `framework/templates/company_brief.md`, `framework/scripts/backlog.py` (`row_scale` and `row_floor` decide a row's scale and bar from the labels, and `row_score` adds the core dimension) and `framework/scripts/daily_log.py` (the open-time count reads `backlog.row_floor`, never a number of its own), `framework/scripts/bootstrap.py` (`COPIES` installs it, because `backlog.py` imports it from its own folder), and `framework/dev/tests/test_fit_score.py`, whose hand-worked numbers fail loudly when a constant moves. **A row scored the older way is never rescored** by a change here: the labels in its `hard_reqs` are how every reader tells the two scales apart, so a new label format owes `fit_score.is_labelled` and a migration note, not a rewrite of old rows. The title-level words are the profile's, not this script's: `role_criteria.level_stretch_words` (scored and shown apart) and `level_avoid_words` (dropped at harvest) are CONTRACT schema keys and lines of `framework/templates/profile.yml`, and the presentation rule is in `framework/skills/stack-rank-presentation.md`. `framework/scripts/score_batches.py` uses its `score_row` and `BAR`.
- **`framework/scripts/score_batches.py` changed (the batches, the sample, a file it writes)** → "Dispatching" and the score contract in `framework/skills/agent-contracts.md` · steps 5d to 6b of `framework/skills/sweep-pipeline.md` · the core-work step of `framework/skills/match-gap-scoring.md` · step 11 of `framework/skills/ats-board-sweep.md` · `overlap_problem` in `framework/scripts/sweep.py`, which reads `private/run/<sweep_id>/score_plan.json` and `private/run/<sweep_id>/overlap_check.json` (then `bootstrap.py --update`) · `framework/dev/tests/test_score_batches.py`. It reads `private/run/<sweep_id>/fetch_index.json`, so a changed field there owes this script a look, and `batch_size` and `max_parallel` in the `score` agent record.
- **A script added or changed** → the task-time skill that governs its
  moment (a script referenced only from setup docs is invisible when it
  matters) · `bootstrap.py`'s COPIES if it installs into `private/` ·
  CONTRACT if it's contract-level. Framework copies are canonical; run
  `bootstrap.py --update` after a change.

  **Nothing else enumerates scripts, by design — the same rule that already
  held for skills.** A script's first docstring line is its routing header and
  the context map indexes it from there, so there is no list to update. A
  PACKAGE under `scripts/` (a folder with an `__init__.py`) is indexed as one
  entry from that file's first docstring line; its modules are not listed. This
  used to name five more mirrors: a Scripts block in the private session_init,
  a transcribed `cp` list in QUICKSTART, and script lines in three trees. They
  were removed 2026-10-01 after the session_init block went stale on the day
  two scripts were added and the QUICKSTART list still said "the three
  scripts" when there were five. **If you find yourself writing a list of
  scripts into a document, you are recreating a mirror that was deliberately
  deleted** — write the reference instead.
- **A FILE MOVED OR DISSOLVED** → every reference to it, in BOTH halves — and
  the reference check only finds those it is scoped to scan, so widen the scope
  before trusting a clean run. Live pointers get repointed individually, each to
  the successor **verified to hold the content it cites**: a dissolved file has
  several successors and one destination will be wrong for most of them.
  Chronological records (a session log, an archive) keep their text and get a
  link whose TEXT is the historical path and whose TARGET is current. Write-once
  records get a `<!-- moved-refs -->` annotation instead, since their claims are
  about a date. **Search the CONTENT's vocabulary, not the referring file's**,
  before concluding anything is missing — a pointer names things in its own
  words, and grepping those words finds nothing and looks exactly like loss.
- **A new GENERATED VIEW** → answer "who reads this" BEFORE choosing a path,
  and put the answer in the file's own header. The assistant's working
  references go in the gitignored `.cache/`; anything the candidate reads goes in
  `data/` and is committed, because the search is checked from a phone when the
  machine is off. **A view written to an ignored folder by default is a view its intended
  reader cannot open**, which is how a calendar built for phone-reading spent
  its first day where only one machine could see it. Committed views compute
  their internal links relative to their own directory — a wrong relative link
  renders as a dead link rather than failing, so it survives review.
- **Tracker schema** → CONTRACT schema text · the template CSV · migrate
  the live CSV (backup to `temp/` first) · confirm the readers still
  tolerate it. Standing compatibility rule: columns get **added, never
  renamed or removed**; scripts read by column name and treat absent or
  blank as empty.
- **A data-file SCHEMA** — a frontmatter key, or a structured body block, in
  `data/contacts/*.md`, `data/companies/*.md` or any other hand-written
  markdown record → CONTRACT's row for that file type · the template it is
  created from · whatever parses it · **every skill whose ownership or
  fan-out table names the fact the new structure now holds.**

  **That last one is the trap, and it is why this entry exists.** A block
  that holds a fact an existing table already assigns to another file creates
  a SECOND OWNER for it, silently — so the one-owner rule gets violated by
  the very change meant to strengthen it. Grep the ownership tables for THE
  FACT, not for the filename, before writing the schema; if a row already
  claims it, that row has to narrow in the same batch or the schema does not
  land.

  **Frontmatter stays FLAT key/value scalars by contract.** The hand-rolled
  parsers split on the first colon, so a nested list reads as a present-but-
  empty value — which several of them treat as MEANINGFUL — and a line
  carrying a timestamp becomes a garbage key from the `08:30`. Both fail
  silently, and the empty-value case fails in the worst direction: a fully
  booked schedule reads as nothing scheduled. Anything needing nesting goes
  in a body block with a line grammar, which can at least report the lines it
  could not read.
- **ANYTHING EXECUTABLE — a script, a template that gets COPIED, a schema a
  parser reads** → **exercise it BEFORE the first commit, not after.** (The review fixes amended into that commit do not change this.) Run the script
  against the real directory and against a throwaway one. Copy the template the
  way its own header says to, and look at what the copy produces. Feed the
  parser a malformed line and confirm it REPORTS rather than drops.

  **The evidence is one day's log: fourteen commits produced four features, and
  ten of the fourteen were repairs to the commit immediately before.** Every
  repair came from running the thing; not one came from re-reading it. A
  template shipped with a worked example still in it, so copying it wrote a
  fabricated meeting into a real calendar under a real person's name. A
  conformance check ran at every session close with its output captured and
  discarded, asserting nothing. A generator crashed the moment it was pointed
  outside the repository. **None of those are visible in a diff**, which is
  exactly why reading the change again is not the check.

  **A test that exercises a NEARBY path proves nothing.** One of those repairs
  was first "verified" by invoking a command that never calls the code under
  test, and it passed. Run the path that actually runs, and prove a check works
  by breaking it on purpose — if deleting the thing it guards produces no
  error, the check is decoration.

  This is not an argument for committing less often. **The commit is still the
  recovery point and the checkpoint should run constantly.** It is about which
  commit the dogfood pass lands in: before it, the history records what was
  built; after it, the history records what was nearly built and then fixed.
- **ANY public change — not just a new skill** → a CHANGELOG entry, in the
  same commit (or added by the admin when merging a contribution). **This is the ripple most often skipped**: an audit on
  2026-10-06 found nine of fourteen framework-touching commits had none, and
  the entries had to be reconstructed afterwards from the diffs. The CHANGELOG
  is the public record of WHY the framework looks like this, tied to the
  failure that forced each change — a commit message is not a substitute,
  because nobody reads a log to learn a system's reasoning. A new skill also
  owes the header contract above.

  **`framework/dev/scripts/check_changelog.py` verifies this and runs at `close`.**
  A commit counts as covered if it touched the CHANGELOG itself, or if a later
  entry cites its hash:
  `<!-- covers: abc1234 · backfilled YYYY-MM-DD -->` — invisible in rendered
  Markdown, greppable in source, and the hash is verified to resolve so a typo
  cannot read as covered forever. **The two are counted separately on purpose.**
  An entry written at the decision records why the alternative was rejected; one
  reconstructed from a diff records only what changed, and that difference does
  not survive the week. A rising backfill count means the rule is slipping even
  while every commit technically passes. A skill in a CONVENTIONED directory (one file per board, per
  ATS vendor, per any other named surface) still needs the header, but nothing
  routes to it — the parent derives the path from the surface name, and the
  directory listing is the inventory. `COLLAPSED_DIRS` (in `build_context_map.py`; `build_dev_map.py` sets its own)
  is what keeps a dozen near-identical entries from drowning the skills that
  ARE routed; add a new conventioned directory there or it will. Nothing enumerates skills by design (discovery is the header
  scan), so there's no index to update — keep it that way.
- **Anything an always-loaded instance file DESCRIBES** (the private
  `CLAUDE.md`, or whatever the harness auto-loads) → that file. It was
  missing from this map until 2026-10-01 and had gone stale twice over:
  it carried a hard-coded skill COUNT, and it told readers the generated
  map indexed skills when it had begun indexing scripts too. **Prefer
  deleting the mirror to adding an obligation** — a count or a list in an
  always-loaded file is drift waiting to happen, so describe what the
  generated view contains, never how many things are in it.
- **A file that states rules is added, or rules move from one file to another** (a `CLAUDE.md`, a skill the others defer to) → the three review skills in `framework/dev/skills/reviews/`, each of which lists where the rules live, and "always in scope" in `dogfood.md`. A repointed path is not enough: a review enforces only what it is told to read, and nothing errors when a new home is missing from its list.
- **A role's duties, or a check a contributor must pass** → `CONTRIBUTING.md` (the definition) · "Roles" in `framework-maintenance.md` · "Who owes what" in `framework/dev/CLAUDE.md` · the one-line rule in the root `CLAUDE.md` · the pointer in `build_context_map.py` · `framework/dev/scripts/daily.py` · `kit.role` in CONTRACT and the profile template · `kit_role` in `daily_log.py` · `run_checks.py` and `.github/workflows/checks.yml` · the pull-request form.
- **A job site's terms link** → the `**Site terms:**` line in its board skill (what `sweep.py start` prints) · the table in `TERMS_AND_PRIVACY.md`. Links only: the wording of a site's terms is never copied here.
- **A Python package a script imports, or the oldest Python it runs on** → `requirements.txt` · `check_environment` and `MIN_PYTHON` in `framework/scripts/bootstrap.py` · "What you need first" in QUICKSTART · a message instead of a traceback in the script that needs it (`test_new_user.py`).
- **What a new user meets on the first day** (bootstrap, the seeds, a template, `open` or `close`) → `test_new_user.py`, which runs that day in a fresh copy of the public half. A developed instance hides these faults.
- **A template** → bootstrap.py's COPIES list · QUICKSTART · its line in
  framework/README.md's templates entry — the README is how an
  always-loaded private map discovers new templates without being edited,
  so a template missing from it is undiscoverable at task time.
- **The private session_init** → refresh any persistent-context copy of it
  (a Claude Project or similar) **in the same session, before the session
  ends**. The whole point of loading it into static context is that it rarely
  changes; when it DOES change, the loaded copy is stale until it's replaced —
  a drift that produced eight stale states in one day of heavy maintenance
  before this entry existed.

  **If the persistent store is writable through a tool available in the
  session, the assistant does this itself rather than handing it back as a
  human step.** Read the current stored copy, write the updated file to the
  same path, and confirm the round-trip. Only when no such tool exists does
  this become a request to the human, and then it gets named explicitly as an
  outstanding step rather than assumed.

  Two traps, both seen in practice. First, the upload is not done until it's
  verified — treat it like any other write and read it back. Second, and less
  obvious: **a later change in the same session re-stales the copy you just
  uploaded.** Editing session_init, uploading it, and then making one more
  edit (even to an unrelated file, if it invalidates a line in the map) leaves
  the store wrong again. So this ripple fires at the END of the batch, after
  the last edit that could touch it, not the moment session_init is first
  saved. Anything that stamps a "copy refreshed" ritual stamps it only after
  that final upload.
- **A new resume version** → the `resume_version` tag on subsequent
  applications · a dated log note that starts the funnel's before/after clock
  · the instance's platform-copies inventory, which holds two kinds of mirror
  that are NOT walked the same way (see the release section of
  `search-apply-ritual.md`): **submission-system copies** get marked stale and
  refreshed at submit time for that one system, since that's the only moment a
  stale stored file can reach an employer; **content mirrors** — a
  professional-network profile's experience section, a personal site listed on
  applications — get refreshed at release, because nothing else will ever
  prompt it and they fail differently. A stored file is merely old. A content
  mirror is retyped prose, so it contradicts the resume on facts (titles,
  employment date ranges, present-vs-past tense) while looking current, and
  strangers read it unprompted. Check the field's character limit before
  drafting one: a capped field makes a release a selection problem, not an
  append.
- **The `resume_content.yml` schema** (the skills-ledger shape, any new
  content key the renderer reads, or a new lane `format` such as `copy_blocks`) → `build_resume.py` (edit the canonical
  framework copy, run `bootstrap.py --update`, and fidelity-gate the render
  byte-for-byte before trusting it) · the template `resume_content.yml` ·
  CONTRACT's `resume_content.yml` row · the resume-strategy skill (framework
  `resume-lane-strategy.md` and the instance's own, where it has one) · the
  match/gap step in `search-apply-ritual.md`, which reads the ledger. The
  ledger is a match/gap source of truth as well as a render input, so a shape
  change ripples into both the renderer and the vetting rule.
- **Anything public-visible** → a CHANGELOG entry, tied to the failure or
  need that motivated it.

- **A script only one instance has, tested** → its test goes in `private/dev/tests/test_<script>.py`, where `run_checks.py` finds it. No list to update. Say when to run it in `private/dev/CLAUDE.md`, never in a search skill: nothing outside `dev/` depends on what is inside.
- **A new check or annotation in `framework/scripts/check_skills.py` (everyone) or `framework/dev/scripts/lint_skills.py` (the shared half)** → its docstring
  list · the header-contract section of `framework-maintenance.md` (the annotations
  are part of the authoring contract) · `build_context_map.py` if it changes what a
  skill's routing line should show · a CHANGELOG entry.
- **`framework/scripts/build_contact_index.py`** → the installed copy in
  `private/scripts/` (the drift check errors until it is re-copied) · the calendar
  it renders · the hard-dates format in the instance's open-items file.
- **This file itself** → `framework/dev/scripts/build_dev_map.py` extracts the `## The ripple map` section of this file by that exact heading; renaming the heading empties the generated copy. Keep the heading, and keep the table here and nowhere else.
