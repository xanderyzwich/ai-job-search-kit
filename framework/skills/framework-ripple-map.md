# Skill: Framework Ripple Map

**Load when:** you have just changed a `framework/` or root-doc file and need to know what else to touch in the same batch, or you are editing this table itself. Most sessions never open this file: a verbatim copy is generated into `private/temp/context_map.md` at every session start.

**Why it is its own file:** the table is consulted AFTER a change, and it is needed in full only when someone edits it, so it does not belong in the maintenance skill that every framework change loads. It was split out of `framework-maintenance.md` on 2026-11-17 (that file keeps the rules for where things belong; this one keeps the lookup).

---

## The ripple map: when X changes, also touch Y

- **A new file or folder at the root of `private/data/`** → a CONTRACT row (the generated `data/README.md` flags any file that has none), the skill that governs its use pointing at it by name (a file nothing reads is never opened), a CHANGELOG entry, and a regenerated data README.
- **Directory layout** (framework or the private contract) → CONTRACT's
  layout block · README tree · SESSION_INIT tree · **framework/README.md**
  (the public half's own index) · the private instance's session_init map
  and README tree · QUICKSTART steps 1–2 ·
  **bootstrap.py's DIRS/COPIES/SEEDS lists** — the one place layout is
  deliberately duplicated in code, and the easiest to forget.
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
- **A row added to or changed in `framework/ats_boards/data/ats/`** → rows are written only by scripts: `framework/scripts/ats_identify.py` (a list), `framework/scripts/ats_mark.py` (anything a person, a browser pass or a sweep learns: filed, corrected, moved, retired, live, confirmed, recorded, removed) and `framework/scripts/ats_probe.py` (verdicts); a row typed into a CSV by hand fails `framework/scripts/validate_ats_boards.py`, which runs at close. Then `framework/scripts/build_ats_index.py` regenerates one overview per `source` (`framework/ats_boards/data/<source>.csv`). The rows come from published lists only (never the private tracker or registry); `framework/ats_boards/data/identify_validation.csv` is the dated accuracy record for the identifier; employer names are allowed only under the leak scan's `NAME_EXEMPT_DIRS` path, which covers the whole `framework/ats_boards/data/` folder including its log (`ats_identify.py` keeps a hand-copied test for that folder, refusing to write a personal list inside the public repository without `--public-list`; keep the two in step); the overview file names are also written in `framework/skills/sweep-pipeline.md` and in `build_ats_index.py`'s header; the writers lock `framework/ats_boards/data/ats/.lock`, which `.gitignore` covers along with a crashed write's `*.tmp`; `framework/scripts/test_ats_boards.py` holds the offline tests for all five scripts (`framework/scripts/test_ats_harvest.py` holds those of the adapters and the harvester, and `framework/scripts/test_ats_fetch_postings.py` those of the posting fetcher, which read the map's adapters and never write the map). A test of a boundary guard or of a merge runs against a temp folder standing in for the repository (`stand_in_repo` in each test file points `REPO_ROOT` of `framework/scripts/ats_common.py` at it), never the real tree: a new one must do the same. Run the leak scan; a figure or person name in that folder is still a finding.
- **A column added to the ATS board map, or a value added to one of its vocabularies** → `framework/scripts/ats_common.py` is the one definition (FIELDS, the vocabularies, the log's columns, and `ADAPTER_IDS`: which systems the probe has an adapter for and the ids each needs, read from `ats_common.py` by the probe, the identifier, the marker, the validator and the harvester, and DECLARED in the adapter package, where each system's module states its own `ids`; `ats_common.py` imports `framework/scripts/ats_adapters/__init__.py` for that and the package never imports it back); a new column also owes the README's columns table, a decision about which script may write it, a check in `framework/scripts/validate_ats_boards.py`, a migration of the existing rows, `build_ats_index.py`'s COLUMNS if the overview should show it, and tests. A board seen gone or moved is marked with `framework/scripts/ats_mark.py`, never deleted; every change of state adds a line to `framework/ats_boards/data/log/observations.csv`, which is append-only. A VALUE added to a vocabulary also owes prose: the README's file table (the log's events and its `by` values, the marker's actions), its columns table (`board_status`, `verdict_source`) and its `browserless` paragraph, `ats_mark.py`'s docstring, and the value table in `ats_probe.py`'s header. An ACTION added to `ats_mark.py` owes its `ACTIONS` and `USES` tables and docstring, the README's file table and the which-action-writes-which-event sentence, the action list in the row above, `framework/README.md`, and the sweep rule in `framework/skills/sweep-pipeline.md`. The log is COUNTED by the validator (per employer and system, `identified` lines minus `ENDS_A_ROW` lines equals the rows), so any writer that adds a row, takes one out or replaces its board owes the matching log line, and a new event needs a decision about whether it ends a row.
- **`framework/scripts/validate_ats_boards.py` renamed, moved, or its checks changed** → the close hook is `run_ats_boards_check` in `framework/scripts/daily_log.py`, which finds the validator BY PATH and returns silently when it is absent, so a rename switches the check off with no error; fix the path there and re-copy `daily_log.py` to the instance's `scripts/` (the two must stay byte-identical). The validator imports `framework/scripts/build_ats_index.py` and calls its `build(<data dir>)` to compare the overviews, so a change to that function's signature or to `COLUMNS` is a change to the validator. A check added or removed owes its line in the validator's WHAT IT CHECKS docstring and one assertion ON THAT CHECK'S OWN MESSAGE in `framework/scripts/test_ats_boards.py` (an assertion that only asks for some problem passes on the stale-overview message alone).
- **The adapter package, `framework/scripts/ats_adapters/`, changed (a request, a parser, a `capabilities` value, the shared manners, or a system added)** → it is the ONE definition of how a searchable system is asked, shared by `framework/scripts/ats_probe.py`, `framework/scripts/ats_harvest.py` and `framework/scripts/ats_fetch_postings.py`, so a change is a change to all three. It is a package: `framework/scripts/ats_adapters/base.py` holds what every system shares, one module per system (`framework/scripts/ats_adapters/workday.py` and its siblings) holds that system's adapter, its `ids`, its `capabilities` and the name of its skill, and `framework/scripts/ats_adapters/__init__.py` registers the modules (`SYSTEM_MODULES`) and assembles `ADAPTERS`, `CAPABILITIES`, `CAPS` and `ADAPTER_IDS`. The scripts say `import ats_adapters` and nothing imports a system's module directly. A change to `base.py` includes the manners: `call` (a 429 is never retried sooner than its `Retry-After` asks; `same_host` refuses a redirect to another host; a refusal comes back on the first answer and nothing is sent again), `ask_politely` (the one wait and the two-429 stop the harvester and the fetcher share), `min_delay`, which all three scripts hold a system to, and **the user agent**: ONE constant, `UA`, a browser's, read from `framework/scripts/fetch_jds.py` (the one definition; that script is installed into an instance, so the package reads it and never the other way round), sent by all three scripts for the whole of a run and never varied after a refusal. It is restated in the politeness section of `framework/skills/ats-board-sweep.md`, the "Rules that keep this public" section of `framework/ats_boards/README.md` and each script's docstring; `UA_CLASS` is the marker the probe writes into a verdict's `method`, so changing the user agent's kind means a new marker and a line in the README about the verdicts earned before it. `call` reads its opener and its limits from `base.py`, so a test replaces them there (`ats_adapters.base._SAME_HOST`), never on the package, where a replacement would do nothing and the real opener would go to the network. The three per-system tables in `framework/ats_boards/README.md` are rendered from the package (`readme_system_row`, `readme_request_row`, `readme_capability_row`): copy the new rows into the README, or `framework/scripts/test_ats_harvest.py` fails. A capability moves from `unproven` to `yes` only after it was seen to work on a real board AND written, with the date, in that system's skill under `framework/skills/ats/`; never from memory of a vendor's API. A `min_delay` is called recorded (`min_delay_source: skill`) only when that system's skill records the spacing; otherwise it is the tools' default floor and says so. A `description` (where the posting carries the job description, which `describe` reads for the fetcher) follows the same rule. **A NEW SYSTEM follows the nine steps under "When a system gets an adapter" in `framework/ats_boards/README.md`, which is the one full list (keep it there; this entry only says what couples to what):** its skill first; ONE module in the package ending in `ADAPTER = <its class>()`, whose class declares everything that list names (`name`, `ids`, `capabilities`, `skill`, the request and fetch methods, `search_doc`, `fetch_doc`, `key_example`, `probe_request`, and where they apply `api_host`, `min_delay_evidence`, `notes`, `describe`); ONE line, its module name in `SYSTEM_MODULES`; its rows in the README's three tables, its `notes` word for word in the README's cautions list, and its name out of the README's list of systems without an adapter; the pointer to the module in its skill; a fixture test per call in `framework/scripts/test_ats_harvest.py` and its record shape (and its answer, when it claims a description) in `framework/scripts/test_ats_fetch_postings.py`. Nothing else in code: `ADAPTER_IDS` in `framework/scripts/ats_common.py` is read from the package (the package must never import `ats_common.py`: that would be a cycle, and a test scans for it), the probe builds its table from the registered adapters, and no script names a system (a system whose API host is not the row's `host` declares `api_host`; a test scans the three scripts for a system named in a comparison). The tests take every per-system fact from the registry, and fail when a module in the package is not registered, or a registered system lacks a capability key, a README row or note, its module, the skill it names or that skill's pointer back. A capability VALUE no system had before (`local` keyword search, `whole-board` paging) is a change to `framework/scripts/ats_harvest.py` as well, with tests, and a line in `base.py`'s docstring, the README's capability paragraph and the checklist. The package is not a script: the context map indexes it as one entry, from the first docstring line of its `__init__.py` (`scan_scripts` in `framework/scripts/build_context_map.py`), the leak scan reads every module in it, and it is not installed into an instance (`lint_skills.py`'s installed-copy check looks only at single files). The probe's one-row empty-query request must stay byte-for-byte what it was: the map's verdicts were earned with it. Each module declares it (`probe_request`: the URL template and the body's bytes), and `test_the_probes_one_row_request_is_byte_for_byte_what_it_always_sent` runs the probe itself and compares the URL and the body's bytes for every registered system, so changing a declared request is a decision to re-probe that system's rows.
- **`framework/scripts/ats_harvest.py` changed** → `framework/skills/ats-board-sweep.md` (the method; its step list, its skipped-row table, its will / will-not lists and its politeness rules restate the script's), the "Sweeping from the map" section of `framework/ats_boards/README.md`, the pointer in `framework/skills/sweep-pipeline.md`, and `framework/scripts/test_ats_harvest.py`. Nine things it must never start doing, each pinned by a test: write to the map or its log, make a request on `--dry-run` or `--list`, state a request ceiling a run can exceed (a harvest's or a vocabulary pass's), grow an every-row option or a default for `--oldest` (choosing by rule is the owner's: N is required and bounded, and the plan prints the choice before any request), match a notes row on `company` alone (the key is the map's: an employer can have two boards on one system), accept a terms, vocabulary, notes, employers or output path inside the public repository (the guard is `in_public_repo` in `framework/scripts/ats_common.py`, shared with `framework/scripts/ats_identify.py` and `framework/scripts/ats_fetch_postings.py`, and the DEFAULT notes path goes through it too), choose again by rule a board that refused or was gone before the probe has re-checked it, write a board's `terms` (the vocabulary pass writes a report; a person writes the terms), or hold a search term or vocabulary word of its own. Things prose restates, so a change owes each place: the default notes and vocabulary paths (`default_notes()`, `default_vocab()`: `framework/CONTRACT.md`, the skill, the README's sweep section, the instance's own README in that folder), the `--oldest` bound (`OLDEST_MAX`: the usage text, the skill, the README), the order rule (`last_turn`: CONTRACT's schema section, the skill, the README), and the report's keys (`selection` and each board's `outcome`: step 7 of the skill, the README's sweep section, the docstring). The probe is NOT a per-sweep step (the harvester's first search of a board is the check): that sentence is written in the skill, in `framework/skills/sweep-pipeline.md`, in the README's "Probe and rebuild" and in `framework/scripts/ats_probe.py`'s docstring, and the four must agree. The fields of a `harvest.json` record are `RECORD_FIELDS`: the first eight are the harvest row of `framework/skills/agent-contracts.md` (change the two together), and `board_id`, `site` and `fetch_key` are what `framework/scripts/ats_fetch_postings.py` fetches by, so a field renamed here breaks the fetcher. A profile key it reads (`role_criteria.level_avoid_words`, `constraints.excluded_employers`) is a CONTRACT schema key and a line of `framework/templates/profile.yml`. It is not in `bootstrap.py`'s COPIES: it runs from `framework/scripts/`, like the other map scripts.
- **`framework/scripts/ats_fetch_postings.py` changed** → step 10 and the politeness section of `framework/skills/ats-board-sweep.md`, the step-5a pointer in `framework/skills/sweep-pipeline.md`, the "Sweeping from the map" section and file table of `framework/ats_boards/README.md`, and `framework/scripts/test_ats_fetch_postings.py`. Its cache must stay readable by whatever reads `framework/scripts/fetch_jds.py`'s: the file name is `fetch_jds.cache_name` (imported, not copied) and the record keeps that script's six keys, so a change to either script's cache record is a change to both. That name is the END of a URL and can be shared by two postings: the fetcher compares the `url` inside a cached file on a hit and before a write, disambiguates with a short hash of the whole URL, and lists every file name in `private/temp/<sweep_id>/fetch_index.json`; `fetch_jds.py` itself does none of that, so a change to `cache_name` is still a change to both. It reads a description only from the field `CAPABILITIES[<system>]["description"]` names and fetches nothing for a system marked `unproven`: it writes those postings' public URLs to `private/temp/<sweep_id>/fallback_urls.json`, which must stay a plain JSON list because that is what `fetch_jds.py` reads. Its gate's three kinds of failure (`gone`, `unfetchable`, `retryable`), what each does to the rate, the counting of unmatched `--only` entries and the PARTIAL ending of a `--limit` run are restated word for word in step 10 of the skill and in the README's sweep section: change the three together. It is not in `bootstrap.py`'s COPIES: it runs from `framework/scripts/`, beside the modules it imports.
- **The board-notes schema (`private/data/ats_boards/board_notes.csv`) changed** → `NOTES_FIELDS`, `NOTES_ADDED` and `NOTES_WRITES` in `framework/scripts/ats_harvest.py` (the header it writes, the columns an older file may lack and still be read, and the only columns it may write; `stamp_notes` is the one writer, under the folder lock, and it upgrades an older header there; a column added later goes into `NOTES_ADDED` so existing files keep working), the vocabulary of `last_outcome` (`OUTCOMES`, and `NEEDS_RECHECK`: which outcomes hold a board back from `--oldest`), the schema section and the `private/data/ats_boards/` row of `framework/CONTRACT.md`, `framework/skills/ats-board-sweep.md` (who writes which column), the write-back test and the last-sweep tests in `framework/scripts/test_ats_harvest.py` (`--list` and `--oldest N` READ `last_swept` and `listings_seen`, so a renamed column or a new date format changes which boards a rule chooses), a migration of every instance's existing file (the harvester upgrades a header that lacks only `NOTES_ADDED` columns and refuses one that lacks any other), and the instance's own README in that folder. The notes are keyed like a map row (`company, system, host, board_id, site`), so a change to `board_key` in `framework/scripts/ats_common.py` is a change here too.
- **A script added or changed** → the task-time skill that governs its
  moment (a script referenced only from setup docs is invisible when it
  matters) · `bootstrap.py`'s COPIES if it installs into `private/` ·
  CONTRACT if it's contract-level. Framework copies are canonical; re-copy
  installed private copies after upstream changes.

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
  references go in the gitignored `temp/`; anything the candidate reads goes in
  `data/` and is committed, because the search is checked from a phone when the
  machine is off. **A view written to `temp/` by default is a view its intended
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
  parser reads** → **exercise it BEFORE the commit, not after.** Run the script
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
  same commit. **This is the ripple most often skipped**: an audit on
  2026-10-06 found nine of fourteen framework-touching commits had none, and
  the entries had to be reconstructed afterwards from the diffs. The CHANGELOG
  is the public record of WHY the framework looks like this, tied to the
  failure that forced each change — a commit message is not a substitute,
  because nobody reads a log to learn a system's reasoning. A new skill also
  owes the header contract above.

  **`framework/scripts/check_changelog.py` verifies this and runs at `close`.**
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
  directory listing is the inventory. `build_context_map.py`'s `COLLAPSED_DIRS`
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
  framework copy, re-copy the private one, and fidelity-gate the render
  byte-for-byte before trusting it) · the template `resume_content.yml` ·
  CONTRACT's `resume_content.yml` row · the resume-strategy skill (framework
  `resume-lane-strategy.md` and the private `resume_strategy.md`) · the
  match/gap step in `search-apply-ritual.md`, which reads the ledger. The
  ledger is a match/gap source of truth as well as a render input, so a shape
  change ripples into both the renderer and the vetting rule.
- **Anything public-visible** → a CHANGELOG entry, tied to the failure or
  need that motivated it.

- **A new check or annotation in `framework/scripts/lint_skills.py`** → its docstring
  list · the header-contract section of `framework-maintenance.md` (the annotations
  are part of the authoring contract) · `build_context_map.py` if it changes what a
  skill's routing line should show · a CHANGELOG entry.
- **`framework/scripts/build_contact_index.py`** → the installed copy in
  `private/scripts/` (the drift check errors until it is re-copied) · the calendar
  it renders · the hard-dates format in the instance's open-items file.
- **This file itself** → `framework/scripts/build_context_map.py` extracts the `## The ripple map` section of this file by that exact heading; renaming the heading empties the generated copy. Keep the heading, and keep the table here and nowhere else.
