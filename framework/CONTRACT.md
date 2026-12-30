# Private Data Contract

This is the interface `framework/` expects. Nothing in this repo requires knowing
whose job search it is, only that a `private/` directory exists alongside it, is
gitignored, and provides the files listed below in the expected shape. This document
describes the shape without containing anyone's actual data, and every filename here
is generic on purpose — using someone's real name in these paths would defeat the
point of this contract by leaking identity into the one document that's supposed to
describe the system in the abstract.

If you're setting this up for yourself: copy each template out of `framework/templates/`
into `private/` under the name listed here, then fill it in.

---

## Required layout

`private/` is organized into subdirectories, plus a small set of root files
that are pure structured or verified data rather than methodology. The organizing
principle: root files are canonical facts, `skills/` is methodology, `data/` is
working state, `feedback/` is external input, `resume/` and `scripts/` are
artifacts and tooling. If a file mixes methodology with dated state, it's in the
wrong place — split it.

```
private/
├── profile.yml              structured facts (see schema below)
├── experience_summary.md    verified source of truth
├── job_tracker.csv          application log — the ONLY hand-edited application
│                            record; every other view of it is generated
│
├── CLAUDE.md                scope and git rules, for a session opened in here
│
├── skills/                  filled-in methodology, one file per concern, plus
│                            CONVENTIONED SUBDIRECTORIES whose files are
│                            addressed by name rather than by routing (one per
│                            job board, one per ATS vendor). The MECHANICS of
│                            each surface ship in framework/skills/boards and
│                            /ats; a private file of the same name is an
│                            OVERLAY holding only this search's filters,
│                            results and decisions, and its header points at
│                            the framework file. WHERE AN OVERLAY SITS (the
│                            one statement of this rule): normally the
│                            like-named subfolder (skills/boards or
│                            skills/ats), but an overlay written before its
│                            framework skill changed folder stays valid where
│                            it is, in EITHER of the two, and the framework
│                            file's "Overlay:" line names both places. The
│                            pair is matched on the file NAME —
│                            resume/lane strategy, search criteria, outreach and
│                            screen-call patterns (a communications/ subdirectory
│                            is a reasonable grouping), any domain-specific
│                            positioning notes. Methodology only: nothing in
│                            skills/ carries dated state or snapshots. Mirrors
│                            framework/skills/ in concern (small, focused, loaded
│                            on demand) but contains this search's real content, not the
│                            generic pattern (for boards and ATS vendors,
│                            only the overlay). One exception to on-demand loading:
│                            session_init.md always loads first, unconditionally —
│                            see framework/skills/session-continuity.md for why.
│
├── data/                    working state, separated from methodology — the
│                            session log (dated diary, newest first), a small
│                            mutable open-threads file read at session start,
│                            dated snapshots with as-of headers, the pending
│                            outreach queue, per-company call briefs, and
│                            generated views (e.g. application_history.md,
│                            rendered from job_tracker.csv, never hand-edited)
│
├── dev/                     OPTIONAL, contributors and admins only: what this
│                            owner adds to framework/dev/ (CLAUDE.md, evals/,
│                            plans/, tests/). bootstrap does not create it
│
├── agents/                  OPTIONAL overlays on framework/agents/*.yml: what
│                            this search adds to a sub-agent's load list (see
│                            "Agent records" below)
│
├── scripts/                 tooling for the data layer. Which scripts get
│                            installed is bootstrap.py's COPIES; what each one
│                            does is its own docstring, indexed by the map
│
├── feedback/                external input received along the way — advice
│                            from a specific person, a shared template, anything
│                            that's a source document rather than a work product
│
└── resume/                  generated resume files and the script that builds
                             them
```

## Working folders

Three folders beside those are ignored by the private repo and are told apart by
how long their contents live:

| folder | holds | cleanup |
|---|---|---|
| `private/run/` | one folder per sweep or review run: fetched pages, records, logs, reports | the daily-log tool lists entries untouched for 60 days at `close` and deletes them only on `sweep --delete`; the open sweep's folder is never listed |
| `private/.cache/` | views a script regenerates, such as the context map | never swept |
| `private/temp/` | scratch made by hand, and the day's working notes (`today.md`) | by hand |

A session runs `sweep --delete` only after the owner has seen the list and
agreed. Age is modification time, so files moved into `run/` with their old
times count as old at once. `.cache/` and `run/` each carry their own ignore
file, written when the context map is built.

Lint errors when a skill, agent record or root doc names something under `run/`.
Research files and job descriptions worth keeping go in `private/data/research/`,
one folder per topic.

**The graduation rule:** a file is born in `run/`. It moves to `data/` when it
acquires a reader: a skill points at it, it records why a rule exists, or it
would be wanted after a dead laptop. Nothing graduates by sitting still.

---

## Required files

| Path | Purpose | Template |
|---|---|---|
| `private/profile.yml` | Structured facts: identity, comp floor, location constraints, role criteria, lane definitions, title lists, contact/EEO defaults. The one file every generic reference to "the candidate's floor" or "the candidate's constraints" resolves against. | `framework/templates/profile.yml` |
| `private/experience_summary.md` | The verified source of truth for every role, claim, and number. Everything else defers to this file; if a document and this file disagree, this file wins. Exists specifically to prevent claim drift across sessions — a resume bullet or cover letter line should never introduce a fact that isn't traceable back here. | `framework/templates/experience_summary.md` |
| `private/skills/*.md` | The filled-in version of the framework's methodology, one file per concern: which resume leads with what, actual board filters and saved queries, outreach and screen-call patterns, any domain-specific positioning. Methodology only — state (logs, queues, snapshots) lives in `data/`. | `framework/skills/*.md` — same concern, generic version. The mapping is by concern, not filename; a private instance may use different names (e.g. `resume-lane-strategy.md` ↔ `resume_strategy.md`) |
| `private/job_tracker.csv` | Application log, and the ONLY hand-edited application record. Column schema below. Every human-readable view of it (history tables, summaries) is generated by script rather than maintained in parallel — two hand-maintained files describing the same applications will eventually disagree. | `framework/templates/tracker_schema.csv` |
| `private/data/session_log.md` | The dynamic log: dated, chronological session entries, newest first. Read fresh from the live repo each session (top entry), never baked into static context. | none — starts empty, grows with use |
| `private/data/open_threads.md` | Small, mutable statement of what's currently open and due. Overwritten (not appended to) at every session close, and read first at every session start — so open state never depends on which log entry happens to be on top. | none — seeded by `bootstrap.py` with the setup steps |
| `private/dev/` | OPTIONAL, for a contributor or an admin. `private/dev/X` adds to `framework/dev/X`, as `private/X` adds to `framework/X`: `private/dev/CLAUDE.md` for the owner's own upkeep habits, `plans/` for dated plans, `tests/` for tests of the instance's own scripts (`test_*.py`, run by `run_checks.py`). | `framework/dev/CLAUDE.md` |
| `private/dev/evals/` | OPTIONAL. Routing eval cases that need this instance's real data, one folder each, with their own names. Layout: `framework/dev/evals/README.md`. | `framework/dev/evals/` |
| `private/CLAUDE.md` | Scope and git rules for a session opened inside `private/`, which some harnesses load by themselves. Short; the manual is `skills/session_init.md`. | `framework/templates/private_CLAUDE.md` |
| `private/skills/session_init.md` | The one skill that loads every session unconditionally rather than on demand: directory map, startup checklist, tool notes. Meant to be stable, safe to load once into a persistent context feature and mostly forget about. The public root `SESSION_INIT.md` checks for this file and loads it if present. | `framework/templates/session_init.md` |

## Optional / generated (not required for the framework to function, but expected to exist once in use)

| Path | Purpose |
|---|---|
| `private/data/scoring_terms.md` | OPTIONAL. The shared table of terms, baseline kinds, core-work kinds and rule cards scorers look up (shape: `framework/templates/scoring_terms.md`; used by step 2a of `skills/match-gap-scoring.md`). Hand-kept from the verified record; `bootstrap.py` does not create it. |
| `private/data/dashboard/application_history.md` | GENERATED from `job_tracker.csv` by a script in `private/scripts/` — human-readable submitted/closed/vetted tables plus summary counts. Never hand-edited; fix the tracker and regenerate. |
| `private/data/dashboard/funnel_report.md` | GENERATED by the daily-log tool at the Friday weekly close: the funnel report (response/advance rates and their splits) captured to disk so the weekly measurement is committed, not just printed. Rewritten each weekly close; never hand-edited. |
| `private/data/dashboard/` | Every rendered view the candidate reads, and nothing else. **Committed, unlike the assistant's own working views**, because the search gets checked from a phone through a web view of the repository when the machine is off, and a file in the ignored `.cache/` never leaves the machine that made it. Its `README.md` is generated by scanning the directory, so a view added here needs no list edited. Never hand-edit a view: fix the record and regenerate. |
| `private/data/archive/` | Session-log entries older than roughly three weeks, one file per month, moved by the daily-log tool at close. Keeps the live log readable without losing history; nothing here is ever edited after the move. |
| `private/data/handoff.md` | The baton between harnesses. **`STATUS:` is the only line any tool reads** — `OPEN` means unconsumed and must be acted on, `CLEAR` means nothing pending and the body below is the last handoff kept for shape. Consumed with the daily-log tool, never by hand-editing the status. |
| `private/data/hubspot_watch.md` | Per-company board watch with title-based repost detection. A standing recurring check that runs when search work runs, **not automatically at session start** — init is read-only orientation and must not fire side-effecting checks. |
| `private/data/star_stories.md` | The story bank: CONTENT, not methodology. How to build a story — the beats, the question bank, what each question tests — lives in the screen-prep skill. A story here is a finished artifact to draw on under pressure, not a worked example of the format. |
| `private/data/resume_decisions.md` | Dated history of what changed in the resume, when, and on whose advice. **Not methodology** — the current per-lane strategy lives in the resume-strategy skill. This file answers "why is it this way" after the reasoning has left memory. |
| `private/data/scoring_decisions.md` | The same split for scoring: dated history of what changed in the match/gap procedure, when, and on what evidence. **Not methodology** — the live steps, formula and gate registers stay in the scoring skill. **Both files exist because a methodology file that accumulates dated narrative stops being loadable**: each was created when a size warning exposed the drift, and in both cases the size was the symptom rather than the problem. |
| `private/data/resume_platform_copies.md` | Inventory of every platform storing its OWN copy of the resume, with last-confirmed dates. **A stored copy drifts from the canonical build unless refreshed deliberately**, and this exists because a platform auto-attached a cached stale resume to new applications. |
**A WRITE-ONCE RECORD IS ANNOTATED, NEVER REWRITTEN.** A dated stack rank or
one-off study states what was true the day it was written, so repointing its
references at a successor would assert it had cited something that did not yet
exist. When a path it names later moves or dissolves, the file gains a
`<!-- moved-refs ... -->` block below its title — `old/path -> new/path (why,
date)`, one per line — and **the body is not touched**. The reference check
treats an annotated path as resolved, so the record stays both honest and
checkable; **exempting the whole directory instead would hide genuinely new
breakage in it.** The annotation's right-hand side is itself verified to exist,
because a note claiming a file moved somewhere it is not is worse than the dead
reference it was meant to explain.

| `private/data/builtin_seen.csv` | Built In harvest cache: one row per board id that any harvest has returned, with its first and last harvest date, the search terms that surfaced it, its band and gate result, its scores and its tracker row if any. Dedup runs against it before any fetch. Not the application record: the tracker stays the only hand-edited application log. Maintained by the instance's harvest scripts. | (none) |
| `private/data/builtin_cursor.json` | Per-sweep, per-phrase harvest cursor for Built In: pages used against the three-page cap, the last page, gaps, the duplicate streak and whether the phrase has stopped. Written only by the harvest script. | (none) |
| `private/data/sweeps/` | Procedurally generated search output — the sweep-effort ledger `sweeps.csv` and its archive, and any per-sweep stack-rank file. **The tracker is the durable per-sweep record**: every vetted role is a row carrying its `sweep_id`, its rank and its flags, so a stack rank can be re-rendered from it and a per-sweep rank file is optional. **Apply queues are DEPRECATED (2026-11-16)**: they belonged to the apply-agent flow, which is retired because it was slower and costlier than the owner applying himself; existing queue files are kept as history. **Separated because it grows without bound**: a data layer where forty generated files bury ten live-state ones is one nobody browses, and browsing it from a phone is how the search gets checked in the evening. |
| `private/data/probe_logs/` | One file per board or ATS holding the dated PROBE HISTORY behind that surface's skill: measurements, withdrawn claims, how each rule was found. A board or ATS overlay under `skills/` points here with a `Measurements: data/probe_logs/<name>.md.` line. **It exists because a skill holds learnings, not history**; the skill states the current rule and this file keeps the account. Loaded by nothing; read only to learn how a rule was found. |
| `private/data/research/` | **Optional.** Research files and job descriptions worth keeping, one folder per topic, as they arrived. Lint does not check their links. Cited from briefs and contact records. |
| `private/data/watches/` | **Optional.** What a watch script has already seen, so it reports only what is new. Written and read by that script. |
| `private/data/ats_boards/` | **Optional.** What this search brings to a sweep of the public ATS board map (`framework/ats_boards/`), which holds only where a board is: `board_notes.csv` (one row per board swept or tried: this search's own terms and location filter for it, its quirks, when it was last swept, when it was last tried and how that ended, and when its vocabulary was read; schema below), `terms.txt` (the default search terms, one per line, `#` comments; the owner writes it by hand from the instance's query-construction skill, there is no template and no script creates it), `vocab.txt` (single vocabulary words for the harvester's `--vocab` pass, one per line, `#` comments: the words a board's titles are checked for on its first sweep; written by hand like the terms, and the public scripts hold none), employer pick lists the owner wrote, and, when wanted, boards of employers outside the published lists in the same shape as the public map (an `ats/` folder of per-system files and its `log/`). `framework/scripts/ats_harvest.py` reads the notes on EVERY run, named or by rule (this file by default, `--notes <file>` for another, `--no-notes` for none; its `--list` and `--oldest N` read each board's dates from them, to list or to choose the boards whose turn was longest ago), the terms, the vocabulary words and whichever pick list it is given (`--employers`), creates `board_notes.csv` on its first real run, upgrades a file whose header predates the newer columns, and writes back only the stamps; it and `framework/scripts/ats_fetch_postings.py` refuse to read or write any of this, or a sweep's results, at a path in the public repository. `bootstrap.py` does not create this folder: it is optional and appears when the owner first sweeps the map. |
| `private/data/analysis/` | Dated one-off studies — comp analyses, lane explorations, runway math, interview-day records, proposals. Written once and referenced later; a history archive for a skill may be appended to under a new dated heading, but a finished study is not rewritten. Same reason for the split as `sweeps/`, different lifecycle: these accumulate by decision rather than by process. |
| `private/data/README.md` | GENERATED by `framework/scripts/build_data_index.py`, which lifts every description in it from THIS FILE's rows rather than restating them — one place defines a directory's purpose. It also **checks conformance**: anything on disk with no row here is reported as undocumented, and anything with a row but no file is reported as missing. Describes the layout only; `ls` answers what is inside. |
| `private/data/companies/*.md` | One glanceable brief per company with a live thread: contacts and relationship state, open roles and their gates, gaps to name proactively, next actions. Built to be read mid-phone-call. **A `## Scheduled` block holds every live commitment and deadline for the thread, one parsed line each** (`- <WHEN> | <KIND> | <WHO> | <NOTE>`, where `<WHEN>` may be `TBD` for a stage that exists but has no date) — an interview loop spans several people, so the loop lives here rather than on any one contact record. Live items only: a held stage leaves the block, a cancelled one is removed and the reason goes in the log. |
| `private/data/assessments/*.md` | One reference card per automated coding-assessment platform, written AFTER a real sitting and carrying only what is true of that platform and false of others. **These are DATA, not skills: no agent sits an assessment, so nothing here is executed** — they are read by the candidate before going in. Platform-independent preparation stays in the screen-prep skill. Write a card only for a platform with measured history; inventing guidance for an unused one gives it the standing of guidance paid for in failed assessments. |
| `private/data/contacts/*.md` | One record per contact whose value is NOT tied to a single employer — an agency recruiter who spans clients, a peer, a community contact. **A contact who IS the company stays in that company's brief**, read in context; the test is whether their value survives if the company goes away. Each record carries YAML frontmatter (`name`, `company`, `role`, `owed_by`, `last_contact`, `next_contact`, `next_action`, `acquired_via`, `linkedin`, `email`, `phone`, `channel`, `note`, `referral_type`, `referral_state`, `referral_cost`), referral provenance recorded at BOTH ends so a hub's yield is visible without a hand-kept tally, and a dated contact log newest-first. **`referral_type` names WHAT KIND of help this person can give, because the kinds have different economics and were being managed identically:** `internal` (an employee who can file a referral at ONE employer — a one-shot favour that is spent when used), `agency` (a recruiter with a book of reqs across many clients — not spent but ACTIVATED, and their inventory is frequently not on any public board), `peer` (no placement power), `own_employer` (inside the company being left — a reference or a future colleague, never a referral), `none`. **`referral_state` is `never_offered` · `live` · `informal_lead` · `listed_on_application` · `spent` · `dead`**, so an offer that was made and never used is distinguishable from one already cashed and from one whose employer has nothing to point it at. **`referral_cost` records what using it costs THEM**, per the cost-not-outcome rule — the lens that decides whether a favour is worth spending and when it has to be repaid. **`channel` is free text and unparsed: how the last real exchange travelled, because a reply should use the same one.** **What a contact's employer has open right now is deliberately NOT frontmatter: it rots in days, and a stale answer that looks authoritative is worse than none.** That join is computed by the view. **`last_contact` is a DATE, never a duration** — elapsed days are computed by the index, so nothing in the file goes stale by sitting still. **`next_contact` is the SELF-IMPOSED follow-up only**; a booked meeting or a hard deadline goes in the same `## Scheduled` block the company briefs use, because a scalar cannot hold a multi-stage loop and the second booking would overwrite the first. **Frontmatter stays flat `key: value` scalars** — the parser splits on the first colon, so a nested list reads as present-but-empty and a `HH:MM` line becomes a garbage key, both silently. |
| `private/data/*_snapshot.md` | Dated state with an explicit as-of header (market/layoff context, employer research, anything that rots). Snapshots live here so methodology files stay timelessly true. |
| `private/data/pending_outreach.md` | The outreach queue: connection requests sent, messages queued for acceptance. State only — the how-to lives in `skills/`. |
| `private/data/network_roster.md` | The known-humans roster: one row per person in the candidate's own network who has NO contact record yet, carrying current employer, title, start date, location, full prior-employer history with dates, and a relationship note the source platform cannot supply. **Employer is the join key for referral-first search**, so a known human whose employer is unrecorded is a referral that cannot be seen — this file exists to make that pool visible without paying for a full record per person before anyone is engaged. **Promotion rule, mirroring `pending_outreach.md`: a row graduates to `data/contacts/<first-last>.md` when the person is actually engaged, and comes OUT of this file** — a name in both places is two owners for one fact. **AUTHORED, not generated, and deliberately NOT under `data/contacts/`**, because the contact-index builder globs `data/contacts/*.md` and would render a roster as a junk contact row in the index and the calendar. Also the right home for the negative result: someone job-seeking, between roles, or outside the candidate's field is recorded as such, so they are never mistaken for an unexplored door. |
| `private/data/sweeps/sweeps.csv` | The search-EFFORT ledger, one row per board sweep: `sweep_id, date, board, query, lane, screened, already_known, minutes, rows_created, signal, provenance, notes`. The tracker records what a sweep produced; this records what it cost, which is the only way a board can be judged on yield per unit of effort rather than on raw volume. `screened` (listings actually looked at) and `already_known` (of those, how many were already tracked) are **unrecoverable once the tab is closed** — the tracker keeps only survivors, so nothing downstream can reconstruct either number. `minutes` is measured from `sweep.py start` to `sweep.py stop`, or timed by a person and passed in, or blank; never estimated (rows before 2026-12-30 may hold estimates). Machine-managed by `sweep.py`; `provenance` says whether a row was recorded live or reconstructed after the fact. |
| `private/data/answers/` | **Optional.** Copy-and-paste answers for application forms. **`private/data/answers/general.md`** holds only the fields the owner pastes often (for example email, phone, profile links, address, the default salary), each in its own fenced code block so a markdown preview offers a copy button; the owner chooses what belongs there, and anything else is kept out. **One file per company** (`<company>.md`) holds the answers written or stored for that company's questions, again one fenced block per answer, with the date and the roles applied for. **Every fact about the candidate in an answer must come from `experience_summary.md`**; when it changes, fix the answer. A question that appears again reuses the stored answer, with the company changed. `general.md` holds personal contact details, so this folder stays in the private repo. |
| `private/data/employer_ats_registry.md` | Company → ATS → verified board token, appended as each is confirmed, so a board can be pulled in seconds instead of re-discovered. **Tokens live here (the instance's OWN boards; the public reference map in `framework/ats_boards/` covers large US employers from published lists separately and nothing is copied between them); a board's QUIRKS graduate to `skills/boards/<name>.md` once that board is actually worked** — the registry answers "where is it", the skill answers "what goes wrong with it". |
| `private/data/rituals.yml` | Last-run stamps for non-daily rituals (weekly review, resume release, and so on), machine-managed by the daily-log tool, which warns at session start when a cadence has elapsed. A ritual may carry `anchor: <weekday>` instead of a rolling cadence; the weekly review uses `anchor: friday`, coming due each Friday, running at that day's end-of-day `close`, and committed separately as `weekly-review: <date>`. A mid-session checkpoint (`close --mid-day`) deliberately never runs or stamps it, because the review's judgment half is in-session work. |
| `private/resume/build_record.yml` | GENERATED by the resume renderer on every build: per-lane timestamp, output name, and content-file hash — the mechanical answer to "is any platform-stored copy older than the last build." |
| `private/scripts/*.py` | The installed tooling. **Which scripts land here is `bootstrap.py`'s COPIES; what each does is its own first docstring line, indexed into the context map** — this row deliberately does not list them, because the list it used to carry was two scripts out of date. The one behaviour worth stating at contract level is the daily-log tool's commit discipline: fold the day's working entries into the log, archive old ones, regenerate views, and make or amend a single daily commit — and on a due Friday a bare `close` runs the Friday-anchored weekly review as its own `weekly-review:` commit ahead of the daily one, while `close --mid-day` deliberately skips it. |
| `private/.cache/context_map.md` | GENERATED at session start by `framework/scripts/build_context_map.py` (invoked from the daily-log tool's `open`): every skill's Load-when header (routing), every script's first docstring line (tooling), materialized into gitignored `.cache/` so the index is in context from the first moment. A contributor or an admin also gets `private/.cache/dev_map.md`, the same for `framework/dev/` plus the ripple map. A view, never a source — rebuilt each session, never hand-edited. |
**EVERY VIEW THE CANDIDATE READS LIVES IN `private/data/dashboard/`**, whose
`README.md` is generated by scanning the directory — a web view renders it on
arrival, turning the folder into a menu instead of a listing. Add a view to the
folder and it appears there; nothing maintains a list.

**WHERE A GENERATED VIEW IS WRITTEN IS DECIDED BY WHO READS IT, and every one
states its audience in its own header.** A view the ASSISTANT reads to orient
itself — what skills exist, who the search knows — belongs in the gitignored
`.cache/`: it is rebuilt every session, it is worthless the moment it is stale,
and committing it adds a daily diff nobody reads. A view the CANDIDATE reads
belongs in `data/`, committed, because the search gets checked from a phone
through a web view of the repository when the machine is off, and a file in
`.cache/` never leaves the machine that rendered it. **Any link inside a
committed view is computed relative to that view's own directory** — a wrong
relative link does not fail, it renders as a link to nothing, and a web reader
is one tap from a 404 instead of a brief.

| `private/data/dashboard/contact_index.md` | GENERATED at session start by `framework/scripts/build_contact_index.py` (invoked from the daily-log tool's `open`) from the frontmatter of `data/contacts/*.md`: what needs a decision, time since last contact, and who referred whom. **Elapsed days are computed here so the records carry only dates.** A view, never a source — never hand-edited. |
| `private/data/dashboard/referral_map.md` | GENERATED alongside the contact index by `framework/scripts/build_contact_index.py` from the same contact frontmatter (`referral_type`, `referral_state`, `referral_cost`) and committed with the other candidate-facing views: who can open a door, at which employer, whether the offer is still live, and what using it costs them, grouped by kind of help. Records lacking `referral_type` are listed as unclassified rather than dropped. What an employer has open is deliberately not here; it rots in days. Never hand-edited: fix the contact record and regenerate. |
| `private/data/dashboard/calendar.md` | GENERATED at session start by the same script **and COMMITTED** (unlike the assistant's own views, which live in the gitignored `.cache/`) — the search is read from a phone through a web view of the repository when the machine is off, and a file in an ignored folder never leaves the machine that made it. Internal links are computed relative to its own directory so they resolve in that web view. Built from four sources: the `## Scheduled` blocks of `data/contacts/*.md` and `data/companies/*.md`, the `next_contact` field of each contact record, any line in the open-items file's hard-dates section that LEADS with a bold date (that section stays prose by design, so anything else in it is simply not an event), and `rituals.yml` for the cadence chores the daily-log tool runs. **Ritual dates render in their own trailing section and never mix with the rest** — a tool's chore listed beside a person's commitments reads as something owed and makes the real items harder to see. Sections: overdue first, then this week, then upcoming, then **stages that are real but undated** — the ones a purely chronological view has nowhere to put and therefore loses. Lines that do not match the block grammar are reported under `DIDN'T PARSE` rather than dropped. A view, never a source — never hand-edited; fix the block and regenerate. |
| `private/resume/resume_content.yml` | Authored single source every resume lane renders from: the per-employer bullet pool, lane titles/summaries/ordering, and a two-layer skills ledger — `skills` (group→item→children tree of on-resume tech, each node optionally tagged `depth`/`years`/`aliases`) plus `context_ledger` (off-resume tech: evaluated-not-adopted, honest-gap, tooling-only). The renderer prints names only, dropping every tag. Also the match/gap source of truth: a JD's stack terms resolve against both ledger layers, never from memory. Bullets and ledger facts trace to `experience_summary.md`. | `framework/templates/resume_content.yml` |
| `private/resume/*.docx` / `.pdf` | Generated resumes, one pair per lane, built by `private/resume/build_resume.py` (installed from, and kept identical to, `framework/scripts/build_resume.py`) from `resume/resume_content.yml`. Optional content keys (all in the template, commented): `identity.phone`/`email`/`linkedin`/`linkedin_url` for live links, `{text, link_text, url}` bullets, omittable lane `summary`/`competencies`, lane `dormant`, and paste lanes with `inherit`: `format: text` (plain text) or `format: copy_blocks` (markdown with one copyable code block per Job Title, Company, Start Date, End Date and Description, an optional employer `company` key and an optional top-level `volunteer_export`). |
| `private/resume/site_extension.py` | Optional. Instance-specific output the generic builder must not carry (e.g. a static-site page). If present beside `build_resume.py` and it defines `write_site(content, lane_key, content_path)`, the builder calls it once per lane after the normal outputs; it returns the written Path or None. Absent means the builder does nothing extra. Not installed by bootstrap; the instance writes it. | none (instance-specific) |
| `private/feedback/*.md` | External input: feedback received on a resume or approach, a template shared by someone else, written up with enough context (who, when, on what) to still make sense read cold later. Optional — none need exist; create one only when feedback actually arrives. Shape: `framework/templates/feedback.md` (a free-text record of the feedback plus an actionable takeaways list). |
| `output/*.pdf` (repo-root sibling, also gitignored) | Generated cover letters and one-off deliverables. Not part of the contract since these are per-application artifacts, not standing state. |

---

## `profile.yml` schema

```yaml
identity:
  name: string
  middle_name: string               # optional, for forms with a separate middle-name field
  legal_name: string                # optional, full legal name for forms/attestations that
                                    # require it rather than the preferred display name
  email: string
  linkedin: string
  github: string                    # optional, profile URL for forms that ask
  website: string                   # optional
  resume_url: string                # optional, where the resume or portfolio is hosted,
                                    # for forms with a link/URL field
  phone: string
  location: string
  address: string                   # optional, only if a form needs a street address

application_defaults:
  authorized_to_work_us: boolean
  requires_sponsorship: boolean
  work_authorization_type: string    # the exact option to pick from an ATS dropdown
                                     # (e.g. "US Citizen", "Permanent Resident", "H1B").
                                     # authorized_to_work_us and requires_sponsorship are
                                     # consistent with SEVERAL dropdown options, so neither
                                     # answers the question a form actually asks. Without
                                     # this key a session must either guess a legal
                                     # attestation or leave the field blank; the instance
                                     # that added it had left it blank five times first.
  desired_salary_usd: number         # what to type in a "desired salary" field
  salary_ask_rule: string            # optional: how to derive the number for a salary ask
                                     # from a posting's stated range (read by scoring and
                                     # application-prep skills; desired_salary_usd is the
                                     # fallback when no range is posted)
  salary_ask_divergence: string      # optional: what to do and record when the number
                                     # actually entered differs from salary_ask_rule
  current_salary_usd: number         # optional: for forms that ask for current compensation
  gpa_claimed: string                # optional: answer for GPA fields; note whether it
                                     # is verified against a transcript
  eeo_policy: string                 # the standing instruction for demographic questions
  submission_review_required: string # standing rule on owner review before any
                                     # application is submitted; binds every session
  reasons_for_leaving:               # per employer, the stated reason if asked
    <employer_key>: string

constraints:
  remote: string                    # e.g. "fully remote only"
  relocation: string                # optional: relocation policy in prose, including any
                                    # places that are exceptions
  base_salary_floor_usd: number
  target_salary_band_usd: string    # optional: preferred band above the floor ("low-high")
  housing_consequence_threshold_usd: number  # optional: comp below this has a
                                    # household-level consequence worth flagging
  comp_priority_threshold_usd: number  # optional: roles whose range reaches this are
                                    # ranked ahead of otherwise equal roles
  comp_range_rule: string           # optional: how a posted range is judged against the
                                    # floor (e.g. whether the top or the bottom counts)
  floor_review: string              # optional: notes on when and why the floor is revisited
  comp_flex_tier: string            # optional: how sub-floor roles are handled, if at all
  contract_tier: string             # optional: how contract/hourly offers are converted
                                    # to an annual figure and judged
  accept_and_continue: string       # optional: whether accepting an offer ends the search
  lateral_ok: boolean
  no_relocation_to: [string]        # list of states/regions, if any
  excluded_employers: [string]      # optional: employers never applied to. A named employer whose company name
                                    # holds one as a whole word or phrase is skipped at harvest with no request
                                    # made. Read by framework/scripts/ats_harvest.py
  relocation_reason: string
  travel: string

role_criteria:
  seniority: [string]
  level_avoid: string               # optional: the level rule in prose, for a reader (which title levels the owner
                                    # will not submit to, and why). It EXPLAINS level_avoid_words and is applied
                                    # by nothing
  level_avoid_words: [string]       # optional: the same rule as a list, and the one that is APPLIED: a listing
                                    # whose TITLE holds one of these as a whole word or phrase is dropped at
                                    # harvest, before any posting is fetched or scored. Read by
                                    # framework/scripts/ats_harvest.py; a harvest agent on a board outside the
                                    # map drops on the same list. Each entry is text (quote a bare no, yes, on,
                                    # off or number). WHICH GOVERNS: the two lists (this one and
                                    # constraints.excluded_employers) are what a harvest applies; the prose is
                                    # the reason and must be kept in step with them. Change the rule where the
                                    # instance records its decision, then the list and the prose together
  level_stretch: string             # optional: the owner's rule for stretch levels in prose, for a reader (what to
                                    # do with a posting at such a level, for example whether a human has to be
                                    # attached first). It EXPLAINS level_stretch_words and is applied by nothing
  level_stretch_words: [string]     # optional: title words for levels the owner will consider but wants kept
                                    # apart. A posting whose TITLE holds one as a whole word is NOT dropped at
                                    # harvest: it is scored like any other and presented in its own section below
                                    # the main stack rank (stack-rank-presentation.md). A word listed here must
                                    # not also be in level_avoid_words, which would drop it first
  scope: string
  domain: string
  title_is_secondary_to: [string]

lanes:                              # OPEN-ENDED. Name the lanes this search
                                    # actually runs; two is not a fixed number.
  <lane_key>:
    label: string
    org_size: string
    titles: [string]
    ceiling: string                 # optional: the scope boundary this lane
                                    # will not cross, and why
    ordering: string                # optional: how roles rank INSIDE the lane
    resume: string                  # optional: which resume lane is sent
    boundary: string                # optional: the hard edge of what this lane
                                    # covers (e.g. which kinds of team it does not open)

linkedin_open_to_work_titles: [string]

kit:
  role: string                      # user (the default when absent), contributor or admin. Decides whether
                                    # the upkeep in framework/dev/ is shown: its index at open, its checks at
                                    # close, its pointer in the routing. Defined in CONTRIBUTING.md
```

Any framework skill or script that needs a personal value reads it from here at
runtime. If you're extending the framework and find yourself wanting to hardcode a
number, add a key to this schema instead.

## Agent records

One file per kind of sub-agent: `framework/agents/<name>.yml` is the generic
record and `private/agents/<name>.yml`, when present, is this search's overlay.
The review agents' records are in `framework/dev/agents/`, with any overlay in
`private/dev/agents/`; the schema is the same.
The coordinating session is not an agent and has no record.

A record is flat `key: value` lines. A list is inline, on one line: `[a, b]`.
A `#` starts a comment.

| key | meaning |
|---|---|
| `name` | the file's name without `.yml` |
| `model` | a class: `reasoning`, `standard` or `fast`. The coordinator maps it to what its harness offers (most capable, middle, smallest); no model identifier is written here |
| `effort` | `high`, `normal` or `low` |
| `partition` | `per-surface` (one agent per board), `batch` (split by count) or `single` |
| `batch_size`, `max_parallel` | optional limits for a partitioned role |
| `skills` | the COMPLETE list of skill files resident in the agent, as paths from the kit root. It includes every skill named in a listed skill's `Depends on:`. Data files a skill depends on go in `reads`; a role that does not judge (ranking) may leave them out |
| `derived` | optional: `board` or `ats`. The agent also loads that framework file for the surface it is given, and the like-named private overlay if there is one |
| `reads` | optional: non-skill files resident at the start, listed only where the role judges against them |
| `capabilities` | what it may do: `read-files`, `write-output` (inside the folder it is given), `fetch`, `browser`, `run-commands`, `write-report` |
| `commands` | optional: which commands a `run-commands` agent is limited to |
| `timeout_minutes` | optional |
| `budget_tokens` | optional ceiling on the estimated size (bytes / 4) of `skills` plus `reads`; lint errors above it, and `lint_skills.py --report` lists every agent's size |
| `returns` | a contract named in `framework/skills/agent-contracts.md`: `harvest`, `fetch`, `score`, `rank`, `process`, `report` or `assessment` |

**Merging an overlay:** a list key adds to the public list; any other key
replaces the public value. A public record names only public files, so it reads
correctly with `private/` deleted.

**When to add a record.** An agent exists for judgement or for isolation. If a
script can do the work and nothing needs isolating, run the script. A new record
needs a different model, effort or skill set; a different task is not a reason.

---

## `job_tracker.csv` column schema

```
date_applied, response_date, company, role, salary_range, location, remote,
job_url, application_status, cover_letter_sent, linkedin_dm_sent, dm_recipient,
hiring_manager, source, lane, resume_version, notes, found_via,
sweep_id, tech_fit, mgmt_fit, hard_reqs, mgmt_reqs, nice_reqs, peak_stage, core_work
```

**`response_date`** is when the company responded (rejection, screen invite,
etc.), left blank until something happens. **`dm_recipient`** is who an
outreach DM was actually sent to (may be a recruiter); **`hiring_manager`** is
the identified hiring manager for the role, if known, which may be the same
person or someone different from `dm_recipient`.

**`source`** is where the role was found or how it arrived: a board name
(`linkedin`, `wellfound`, `indeed`, `wttj`, ...), `referral` (a warm contact
pointed at it), `recruiter` (inbound outreach), or `direct` (found on the
company's own site). **`found_via`** sharpens `source` to the specific
discovery point: the board listing URL where the role was first seen (which
may differ from `job_url` when the JD lives on the company's ATS), a search
query, a newsletter, or a person's name for referrals. URL preferred, short
text allowed, blank when it would only repeat `source`. **`lane`** is which
lane the application ran in. **The values are whatever `profile.yml` `lanes`
names** — an instance running IC and people-leadership lanes uses `ic`/`pc`; one
that also pursues first-line engineering management adds `em`. **The schema does
not fix the count**, and a reader that enumerates lane values rather than
deriving them from `profile.yml` will go stale the first time a lane is added.
**`resume_version`** identifies which resume build was submitted (a filename
or a date tag, e.g. `ic_2026-07-01`). These exist for funnel analysis:
response rate by source, discovery point, lane, and resume version is the
difference between "volume isn't working" as a feeling and as a measurement —
including which specific places keep turning up roles worth applying to.

**`application_status` values:** `researching` (identified, not yet applied) ·
`skipped` (vetted, decided not to apply — keeps the judgment on record so the
same role isn't re-evaluated from scratch) · `applied` · `dm_sent` (outreach
sent to a hiring manager or recruiter) · `phone_screen` · `interview` ·
`offer` · `declined_by_us` (withdrew after applying) · `declined_by_them` ·
`closed_no_response` (applied, the posting later came down, and no reply ever
arrived — a real submission that is no longer pending, and distinct from both
`declined_by_them`, which requires an actual rejection, and `skipped`, which
means never applied at all).

**`peak_stage`** is the FURTHEST stage an application ever reached —
`phone_screen`, `interview`, `offer`, or blank for never advanced. It exists
because `application_status` is current state and the two cannot share one
field: a terminal value overwrites an advancing one, so **every screen and
interview that ends in a rejection erases itself**, and an advance count built
on live status decays toward zero exactly as a search progresses. The deepest
results vanish first, because they are the ones most likely to have concluded.

It also makes rejections readable. A rejection at the résumé screen and a
rejection after a full interview loop are the same `application_status` and
diagnose opposite problems — one says the resume is not getting you into the
room, the other says the room is not converting. Outcome and depth are
orthogonal, which is why this is a separate column rather than a new status
value: adding `declined_after_interview` to the enum would conflate them and
force a migration of every existing rejection.

**It only ever ratchets upward**, raised automatically from
`application_status` by the daily-log tool. Nothing is hand-maintained: edit
the status exactly as before. Lowering it requires a deliberate hand edit,
because silently losing a high-water mark is the bug the column exists to
prevent. **Do not try to derive this on read instead of storing it** — both
obvious derivations fail. Notes prose says "interview" about automated video
screeners, scheduling mail, interview prep and negations like "never
interviewed"; a walk of version-control history keys on company plus title,
which changes when a row is retitled mid-process and then counts one
application as two.

**`sweep_id`** links the row to the search effort that produced it, keyed to
`private/data/sweeps/sweeps.csv` (`<board>-<YYYY-MM-DD>`). Without it the tracker
records what was found and never what it cost: "167 LinkedIn rows" could be
three sweeps or thirty, and a board cannot be judged on yield per unit of
effort. Written automatically by `sweep.py end`; blank is legitimate for a
row that did not come from a sweep (a referral, an inbound recruiter).
**`<board>-unknown` is a reserved form** meaning the board is known and the
sweep is not — rows that predate the ledger, or a sweep nobody opened. It is
a label, never a sweep: readers must exclude it from per-sweep rates, since
counting it would attribute rows to a sweep that has no screened count.

**`tech_fit`** and **`mgmt_fit`** are the per-dimension match scores, applied to
two independent requirement sets: the technical one (stack, systems,
architecture, scale) and the management one (hiring, performance and career
development, cross-functional partnership, standards ownership, span of
control). They live in columns rather than only in prose so the tracker can
answer "what cleared the bar and never got applied to", which is the single
most common way a good role is lost: a stack rank gets worked top-down and the
day ends.

**Two scales exist, and a row says which it is on.** A row scored by the
labelled method has `s:` and `b:` labels on the items in `hard_reqs`
(`scripts/fit_score.py` is the one definition of that method and its
constants: a required score pulled toward a pooled match rate so a short list
cannot reach the top, baseline items at a fraction of a skill's weight, and a
preferred adjustment that is exactly zero when the list is empty). Its bar is
`fit_score.BAR`. **A row with no labels is on the older scale,
`hard_match_pct + 0.5 × nice_match_pct`, uncapped, with a bar of 100 that bends
for a posting with no preferred list**, and it is neither rescored nor
compared with a labelled row: readers look at the labels to choose the
scale and the bar (`scripts/backlog.py`, `row_floor`).

**A dimension the posting does not ask about is `N/A`, never `0`** — the same
rule the preferred list already uses. A posting with no management requirements
has a blank `mgmt_fit`, and that is not a failing score.

**THE BAR IS PER DIMENSION. THERE IS NO COMPOSITE.** *Full match on the
requirements is viable* is a claim about one requirement set, so two sets need
two readings. Averaging them hides the shortfall that matters: a role scoring
122 technical and 80 management is not "101 and viable", it is strong on one
half and short on the other, and the short half is the one that decides it.

**Rank by `min()` of the dimensions present.** Selection, not blending — the
numbers stay visible, nothing is averaged away, and no weighting constant gets
invented. The dimensions are `tech_fit`, `mgmt_fit` and, on a labelled row, the
core-work score computed from `core_work`. For a posting with only a technical
set `min()` is just `tech_fit`, so a history scored before the second dimension
existed stays comparable and needs no rescoring.

**THE SCORE RANKS. IT DOES NOT GATE.** Gates are a separate register —
requirements that are historical facts a candidate cannot acquire, location,
and the comp floor. A low score on either dimension is a named gap to be stated
plainly, not an exclusion. **Do not let a dimension score become a gate**: it
would be the only score-gate in the system, and it would fire hardest on the
dimension with the thinnest data.

**One gate keys on text and not on a stated fact, and it is a documented exception.** A posting that states an explicit entry-level marker (the markers are in `match-gap-scoring.md`) is gated `entry-level` and not scored unless its posted band clears the pay floor, in which case it is scored and flagged `LEVEL-BELOW`. It is the comp-floor gate applied early, and it is the one case where an undisclosed band does not proceed. It is not a score gate: no score decides it.

**`hard_reqs`** and **`mgmt_reqs`** are the requirements THEMSELVES, one list
per dimension — pipe-delimited, each item prefixed `+` matched, `~` adjacent or `-` missed:

```
+BS/CS or equivalent | +6 yrs engineering | +Java named | -applied cryptography
```

**A row scored by the labelled method labels every item** `s:` (a skill: a named
technology, system, domain or kind of work; years tied to a domain count as a
skill) or `b:` (a baseline: plain years, a degree, work authorization, a soft
skill), as in `+s:Java: 12 yrs | -s:Kubernetes | +b:BS or equivalent`. The mark
before the label is `+` met, `~` adjacent (close enough to transfer; it counts a
fraction of a met item) or `-` missed, as in `+s:Java: 12 yrs | ~s:Postgres:
similar engine | -s:Kubernetes`. A cell whose items carry no label is a row
scored before labels existed, and every item in it counts as a skill. An instance
MAY keep `data/scoring_terms.md` (shape: `framework/templates/scoring_terms.md`),
the shared table of terms, baseline kinds, core-work kinds and rule cards that
scorers look up; it is optional and `bootstrap.py` does not create it.

**A score without its requirements is not readable**, and a count was never
enough to make it readable. A vague posting scores HIGH precisely because it
asks for little that can be missed — the count tells you a score came from two
requirements, but only the list tells you *which two*, and that is what decides
whether the score means anything. The case that forced this: an employer whose
every posting shares one identical boilerplate required block, so the hard-match
percentage is 100% board-wide and carries no information. A count cannot show
that. A list shows it at a glance.

**The count is derivable from the list, so it is no longer stored.** Any reader
that sorts on a dimension score must show **the count** beside it and make
**the list** reachable — a flag, a detail view, the row itself. *(Softened
when the first reader was migrated: a full requirement list does not fit a
summary line, and a rule that cannot be followed gets ignored rather than
obeyed. The count in the summary and the list one keystroke away is what the
rule was actually protecting.)*

**Legacy rows hold a bare integer** where the list had not been adopted yet.
A reader distinguishes them trivially and must not treat an integer as a
one-item list. They were not backfilled: the requirements of a posting scored
months ago are not recoverable from a count, and inventing them would be worse
than leaving the row honest about what it knows.

*(A `tech_named_reqs` column counted how many hard requirements named a
specific technology. It was removed once the lists replaced it — the list shows
that directly, and a heuristic standing in for information nobody stored stops
earning its column the moment the information is stored. An instance still
carrying the column in historical rows can leave it; nothing reads it.)*

**`nice_reqs`** holds the preferred/nice-to-have items. **A row scored by the
labelled method holds them as a pipe-delimited labelled list, like the others;
an empty cell means the posting named none, and that adds exactly nothing to the
score.** A legacy row holds a bare integer, the number of items named, where
**0 is a meaningful value and not a blank**: on the older scale a posting that
named none had a ceiling equal to its requirement match, so a screening
threshold had to bend for it. A reader distinguishes the two and never reads an
integer as a one-item list.

**`core_work`** is the two or three kinds of work the posting mostly consists
of, one item each as `share:mark:work` (shares are percent and sum to 100; the
mark is `met`, `adjacent` or `missed`), judged from the duties and not from the
requirements list. `scripts/fit_score.py` turns it into the core-work score,
the third dimension a labelled row ranks on. **It is optional and trailing**: a
tracker that predates it has no such column, a reader treats a missing column
and a blank cell the same way, and a row without it ranks on the dimensions it
has. An item that does not parse (a missing share, an unknown mark) is skipped,
and `fit_score.py` prints how many it skipped, so a malformed cell is visible. Add the column at the end of the header, with a blank on every existing
row, before the first row that carries one.

## `data/ats_boards/board_notes.csv` column schema

```
company, system, host, board_id, site, terms, location_filter, quirks,
last_swept, sweep_id, listings_seen, listings_kept,
last_attempted, last_outcome, vocab_on, updated_on
```

One row per board, **keyed like a row of the public map**: `company`, `system`
(the working file's name), `host`, `board_id`, `site`. The public map says where
a board is and whether a script can search it; this file holds what one search
wants from it, which is why it is private. CRLF line ends, like the map's files.

**`terms`** is this board's own search terms, `|`-separated. When present they
REPLACE the default terms file for this board (an employer that titles its roles
differently needs different words). Blank means the default terms. **`location_filter`**
is `|`-separated pieces of location text: a listing is kept when its location holds
any piece (case ignored), dropped when it holds none, and kept and counted when the
board gave no location at all. It is applied after the search because no system has
a proven server-side location parameter (each system's `capabilities` in the
`framework/scripts/ats_adapters/` package). **`quirks`** is free text about searching this
board for this search (a term that floods, a title vocabulary); a fact about the
public site that would help anyone belongs in the system's framework skill instead.

**`last_attempted`** is the date a run last ASKED this board for anything, and
**`last_outcome`** is how that ended, one of five words:

| `last_outcome` | means | what `--oldest` does next |
|---|---|---|
| `answered` | a search answered | the board goes to the back of the order |
| `failed` | transient: a timeout, a 5xx, a certificate that would not verify, or a 429 stop. Nothing durable was learned | eligible again when its turn comes round |
| `refused` | a 401 or 403 | HELD: not chosen again (see below). The refusal is recorded in the map with `ats_mark.py ... recorded --verdict blocked`; the board is not probed to confirm it |
| `gone` | a 404 or 410, or a search redirected away | HELD |
| `unusable` | the board answered with nothing a script can use: a 200 in a shape that is not the system's, a status that is neither transient nor one of the above (a 400, say), or a response too large to read in one response | HELD |

A HELD board is not chosen again by `--oldest` until the public map row's
`last_checked` is a LATER date than `last_attempted`, or the row has left the searchable
set. Dates are whole days: a check made on the day of the attempt does not count, and the
plan states the date from which one does. A run that names the employer is not held
back; its plan prints a warning with the earlier outcome and its date. **`vocab_on`**
is the date the board's vocabulary was read by the harvester's `--vocab` pass; blank
means never.

**Who writes what.** `framework/scripts/ats_harvest.py` READS this file on every
run, named or by rule, unless `--no-notes` is given: `terms` and `location_filter`
for each board it searches, and `last_swept`, `listings_seen`, `last_attempted` and
`last_outcome` when it lists the candidates (`--list`) or chooses boards by rule
(`--oldest N`). A board's turn in that order is the later of `last_swept` and
`last_attempted` (an answered attempt that was not a sweep, which is a vocabulary
pass, takes no turn); no row, a blank date, or a value that is not a date means never,
and a value that is not a date is warned about. Both match a row on the whole key
above, never on `company` alone. The path is this file by default and `--notes <file>`
gives another; either is refused when it resolves inside the public repository.

In a real run it STAMPS **every board it tried**, as soon as that board is done:
`last_attempted`, `last_outcome` and `updated_on`, whatever the board did. When the
board answered a harvest it also stamps `last_swept`, `listings_seen` (distinct
listings the board returned, before any drop; for a system with no keyword search,
the listings that matched a term) and `sweep_id`, which is set to the run's
`--sweep-id` or to BLANK when the run was given none, so a row never shows a new date
beside an older sweep's id; the same stamp BLANKS `listings_kept`, because the figure
there described the sweep before. A board that did not answer keeps its `last_swept`,
`sweep_id`, `listings_seen` and `listings_kept` as they were. A vocabulary pass
(`--vocab`) stamps `vocab_on` when the board answered, and the attempt, and never
`last_swept`; a vocabulary pass that only `failed` stamps NOTHING, so it does not take
the board's turn in the order. A board that was not asked at all (its host was stopped earlier in the
run) is not stamped. It adds the row when the board has none. A dry run stamps
nothing and says where a real run will.

Each stamp is made under a lock on the folder (a `.lock` file there, which the
instance's `.gitignore` should cover along with `*.tmp`): the file is read again, only
that board's row is changed, and it is written through a temp file, so an edit made
while a run is in flight, by a person or by a harvest of another system, is kept. It
never touches `terms`, `location_filter` or `quirks`, and it refuses, before any request
and without rewriting anything, a file with a ragged row, a file with two rows for one
board (the key above), and a header that names a column twice; the message names the
lines or the column. **A file whose header predates `last_attempted`, `last_outcome` and
`vocab_on`** is read as if those columns were blank and is upgraded by the first stamp,
under the same lock, every row and cell kept (`upgrade_notes` in the script does the
same on its own). A file that lacks any of the other columns is refused. `terms`,
`location_filter`, `quirks` and `listings_kept` (how many of those listings survived to
a tracker row, known only after dedup and scoring; it belongs to the sweep named in
`sweep_id`) are written by a person or the coordinating session; the vocabulary pass
writes a report for them to read and never writes `terms`.

---

## Why this split exists

The framework should read correctly with `private/` deleted entirely — every
sentence in `framework/` and the public root should still parse as general guidance,
not become a dangling reference. That's the test for whether something belongs in
`framework/` or `private/`: if removing your real data breaks the sentence, the
sentence has a personal fact in it that should have been a variable.
