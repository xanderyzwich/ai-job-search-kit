# Changelog

The public framework's history, newest first. Dates are commit dates; the
framework is extracted from a working private instance, so entries here
generally land after the pattern they describe survived real use. The
private search data has its own repository and its own history — nothing
from it appears here.

## 2026-12-30 — a script draws the second-scorer sample, and minutes are measured

Backlog item F-005 listed four sweep rules as status unknown. All four had been
written into `agent-contracts.md` the day before, and none was enforced: no script
mixed the scoring batches or drew the overlap sample, and `sweep.py` asked for "rough"
minutes while the rule said never to estimate them. A skipped sample left no trace. In
one instance two invented figures had to be corrected by hand (42 minutes to 5, 24 to 9)
and about a dozen more rows were marked as guesses.

- **`score_batches.py plan`** deals each employer's postings evenly across the batches
  and picks about one posting in ten for a second scorer. It runs once per chunk and
  keeps to one in ten over the whole sweep.
- **`score_batches.py check`** compares where the two scorers place each posting, not
  their raw scores, and reports a move of more than a fifth of the list. It fails while
  a score is missing. It changes no score. The fifth is a first guess, not a measurement.
- **Minutes are measured, from `sweep.py start` to the new `sweep.py stop`**, run when
  the results are presented. The first version counted to `end`, and a review showed a
  sweep left open for nine hours recorded as nine hours of work. With no `stop`, more
  than 3 hours is left blank; with one, more than 12. A `--minutes` figure longer
  than the sweep has been open is refused. Older rows may still hold estimates.
- **`fit_score.py` accepts one record per file**, which is what the contract tells a
  scoring agent to write. It crashed on that shape before.
- **Each kind of score has its own folder**, so none overwrites another: `scores/`,
  `scores_overlap/` for the sample, `scores_second/` and `scores_third/` for postings
  near the bar.
- **A sweep the map fetcher did not fetch needs a list first.** The coordinator writes
  `postings.csv` (`id`, `company`, `file`) and passes it to `plan` with `--postings`.
- **The handoff skill no longer asks for "rough minutes",** and says to run `stop`
  before handing over an open sweep.
- **`sweep.py end` says when a scored sweep has no compared sample.** It never refuses to
  close. Nothing can prove that an agent did not read the other scorer's folder, or that
  the sweep was opened before the agents were started; those two stay instructions.

**Not yet proven.** Tested on made-up postings only; F-016 in the backlog is to try it on
real sweeps and set the limit for a large move from what they show.

**To adopt.** Run `python3 framework/scripts/bootstrap.py --update`. If your own notes
give the sweep steps, add `plan`, `check` and `sweep.py stop` to them, and drop
`--minutes` from the closing command.

## 2026-12-30 — run_checks.py also runs an instance's own tests

An instance's private scripts had no home for tests. The first one written went into
`private/dev/tests/`, and nothing ran it, indexed it or mentioned it: the next
session to change those scripts would not have known it existed.

- `run_checks.py` now also runs `private/dev/tests/test_*.py` when there are any,
  marked `(private/)` in its output. It finds them by name, so there is no list to
  keep. GitHub and a fresh fork have no `private/` and see no difference.
- The contract and `framework/dev/CLAUDE.md` name the folder.
- The scoring-terms template now says to separate aliases with commas and to keep a
  scorer's notes out of the name. In a developed instance one row's aliases never
  matched because of semicolons, and 48 decided terms could not be found by their
  plain name because `[?]` or a comment had been stored as part of it.

## 2026-12-30 — review fixes for the framework/dev/ move: --update knew too little, and an old copy stayed silent

Three review agents read the move after it was published. Nothing severe, but
two of the finds were in the new `--update`, and one was a warning lost in the move.

- **`--update` refused the kit's own copies.** It recognised them by git history
  alone, so installing a script, amending the commit and updating again reported
  "may hold your changes". It now also records what it installed, in
  `private/.cache/installed.json`.
- **An upgraded instance was never told to run it.** The notice lived in
  `daily_log.py`, which is itself an installed copy, so the old one could not say it
  was old. `build_context_map.py` says it now, on its first line, the only line an
  older daily tool passes on. Tried with the real previous version.
- **A script the owner changed on purpose was an error at every close,** with advice
  that could not fix it. It is a warning now.
- **A user had stopped being warned about personal data in the public half.** The
  scan moved into `framework/dev/` and only the other two roles ran it. It runs for
  everyone again at close, and prints for a user only when it finds something.
- **An admin with no `framework/dev/` got no skill check,** and nothing said so.
- The lint that keeps search files independent of `dev/` missed imports, relative
  paths and names without an extension. It read as clean while a skill still leaned
  on the ripple map by description, which no pattern catches.
- **The three reviews did not know where their own rules had gone.** Every path they
  named still worked, but none named `framework/dev/CLAUDE.md` or
  `private/dev/CLAUDE.md`, which had just received the rules they enforce. The owner
  asked; no check would have. They name both now, the ripple map has a row for it,
  and the dogfood review compares the four `CLAUDE.md` files on every run.
- Also: the README and SESSION_INIT trees show `dev/`; the board map's test command
  works again; the contract names the review agents' folders; `kit: {role: admin}` on
  one line is read the same way by both tools.

## 2026-12-30 — everything for changing the kit moves to framework/dev/

The kit was handed to a person who wants to run a job search with the upkeep of
the kit mixed in: three upkeep skills, four review skills, four review agents,
the evals, the backlog and ten test files sat beside the search skills. The index
an assistant is told to read at the start of every session was 53.7 KB on a fresh
copy, and 42 KB of it (78%) was the ripple map, which only matters when someone
edits the kit. An admin's own search sessions paid for it too.

**What changed**
- `framework/dev/` holds the upkeep skills, review agents, check scripts, tests,
  evals and the backlog. `framework/dev/CLAUDE.md` is the way in and carries the
  rules that used to sit in the root `CLAUDE.md`.
- `private/dev/` mirrors it for an owner who changes the kit. `private/evals/`
  is now `private/dev/evals/`. Bootstrap does not create the folder, because a
  user has nothing to put there.
- Two rules: `private/X` adds to `framework/X`, and `private/dev/X` adds to
  `framework/dev/X`; and nothing outside a `dev/` folder depends on anything
  inside one. The lint checks `framework/` for the second, and a test deletes `framework/dev/`
  and runs a new user's whole first day.
- The skill check is two scripts. `framework/scripts/check_skills.py` is for
  everyone: can this instance's own skills be found, do links resolve, are the
  installed scripts current. `framework/dev/scripts/lint_skills.py` adds the rules
  for the shared half.
- The index is two files. `context_map.md` lists what a search uses,
  8.6 KB on a fresh copy.
  `dev_map.md`, with the ripple map, is built only for a contributor or an admin.
  The session-start routing names the upkeep folder only to those two roles.
- `daily_log.py` calls into `dev/` in one place, `framework/dev/scripts/daily.py`,
  and not at all for a user.

**What it does not show.** The index is smaller. Whether a session now picks the
right skill more often has not been measured since the move.

**If you pulled this into an existing instance,** run
`python3 framework/scripts/bootstrap.py --update`. Until you do, the old installed
daily tool looks for the checks where they used to be, finds nothing and skips
them without saying so. Move `private/evals/`, if you have one, to
`private/dev/evals/`.

## 2026-12-30 — bootstrap.py --update refreshes the installed scripts

Nine scripts are copied into `private/` at setup, and the copies are what run. After
a `git pull` they stayed old, and the only advice was to copy them again by hand.
That step was missed twice on 2026-10-20 alone.

- `bootstrap.py --update` replaces a copy only when git's history shows it is a
  version this kit once shipped. A copy that matches none may hold the owner's own
  changes, so it is left alone, named, and the command to compare it is printed.
- `daily_log.py open` says when copies differ from the kit's.
- A kit downloaded without its git history cannot prove a copy is old, so
  `--update` leaves every differing copy alone there.

## 2026-12-30 — Site terms, privacy, liability, and a way to contribute

**The problem.** The kit explained how to read LinkedIn, down to the address of a profile's work history, and nowhere said that LinkedIn restricts automated tools and can restrict the account. For someone looking for work, that account is hard to replace. It also said nothing about where a resume and a salary floor go once an assistant reads them, or who is responsible for what gets sent. And although the repository is public, it had no path for anyone else's change: the only upkeep rules were the owner's, written as if every reader owed them.

- `TERMS_AND_PRIVACY.md` covers all three in plain words, linked from the README and the quickstart, published on the site, and shown in short when setup finishes. When an assistant runs the setup, its first step is to show the notice itself, since the user may never see that output. Nobody has to type yes: the owner chose a notice over a gate.
- **It links to each site's current terms and does not quote them.** The first draft summarised the clauses. The owner pointed out that a copy would go out of date and that people should see what the terms say now.
- **The assistant has to say it, not only the documents.** Each board file has a `Site terms` line, `sweep.py start` prints it with an instruction to tell the user, the root `CLAUDE.md` extends that to profiles and single postings, and the skill check fails a board file without the line. Four board files have links. The other eight say that nothing is on record, which is not the same as cleared.
- `CONTRIBUTING.md` defines three roles. A user owes the framework nothing. A contributor passes the checks and describes the problem. An admin writes the changelog entry, runs the three reviews and merges. One "maintainer" switch was considered and dropped, because it left contributors undefined.
- `run_checks.py` runs every Python test, the skill check and the personal-data scan. GitHub runs the same command on each pull request. The copy there has no private folder, so it cannot recognise a name; the contributor's own run and the reviewer have to.

## 2026-12-30 — A new user can set this up without the author's machine

**The problem.** The kit was tried from a clean clone for the first time, as someone else would meet it. Setup finished without complaint, and then the first command of the first session crashed: two Python packages are needed, and no document or script said so. The skill check reported 41 errors on an untouched copy, and the end-of-day command showed the new user that the framework's changelog was missing entries, which is not their concern. None of this was visible from the author's own copy, where the packages and private files had been in place for months.

- `bootstrap.py` checks the machine first: the Python version, git, a git identity and both packages. If something needed is missing it stops before creating anything and prints the command that fixes it. It installs nothing itself. `--check` runs only the check, and afterwards lists what is still blank. The packages are in `requirements.txt`, and `QUICKSTART.md` opens with what you need.
- The daily tool and the resume builder name a missing package instead of crashing. Closing the day without a git identity stops before touching the notes; it used to crash at the commit.
- The templates carry the setup. The private session file works as copied, the private folder gets its own `CLAUDE.md`, and the open-threads file starts with the setup steps, so the assistant's first session has its work listed. The owner chose this over shipping an invented candidate as a worked example. The profile no longer comes with answers filled in: it used to say remote only, authorized to work in the US and no sponsorship needed.
- The skill check accepts a public file naming an optional private file, if `CONTRACT.md` or the installer declares it. A path declared nowhere is still an error. A fresh copy now has 0 errors.
- `profile.yml` has `kit.role`: `user`, `contributor` or `admin`. Only an admin sees the changelog check. A user sees errors, not upkeep warnings.
- The seeded weekly review had no weekday, so it never ran for a new user, and every session said it had never run. It is now set to Friday.
- `test_new_user.py` runs the whole first day in a fresh copy of the public files, with and without the packages.

## 2026-12-29 — Framework work left open has one index

<!-- covers: c032e9c 1f69fcc · backfilled 2026-12-30 -->

**The problem.** Finding out what was left of a multi-step framework plan meant re-reading the 327-line plan and checking each step against the repository. Nothing in the public half said what was open, so every return after a gap would pay that again.

- `framework/BACKLOG.md` lists the work by ID, each item with a status, why it matters and where the detail lives: 8 open and 3 deferred at the start. A deferred item says what would reopen it. A closed item leaves the file and gets an entry here.
- `CLAUDE.md` points to it, and says to check it before starting framework work.
- Both commits went out without this entry and without the three reviews the maintenance rule asks for. The entry was missing for a day, and a trial setup from a clean clone is what showed it.

## 2026-12-29 — The eval runner sends each turn after the last one is answered

**The problem.** At distance 50 the runner wrote all fifty messages to the CLI at once and graded the output afterwards. The CLI answered fewer turns than it was sent, so each of the three sessions that ran was counted as an error, and the run stopped after three in a row ($0.27 spent of a $12 cap). The test stand-in masked this because it read all its input before answering.

- `run_evals.py` now writes one turn, reads its result, then writes the next. A session that ends early is an error that says how many turns were answered and the last stderr line. A session that hangs is killed at `--timeout`.
- `test_run_evals.py`'s stand-in now answers as messages arrive, like the real CLI, and a new test covers a session that stops early.
- Checked live: one case at distance 5, both arms, 2 of 2 passed (`private/run/evals/routing-2026-12-29-144333.json`).

## 2026-12-29 — Shared skills name capabilities, not harness tools

**The problem.** A few shared skills named one harness's tools, so they did not read correctly anywhere else.

- About a dozen lines in five files changed. The names are replaced by the capability; `framework/adapters/claude.md` maps each back to its tool.
- Lint fails on a listed tool name in `framework/skills/`, `templates/` or `agents/`.
- Also: `run_evals.py` refuses a case that names a missing file, and the eval folders are now in the directory trees.

## 2026-12-29 — The skill routing is put back into context by hooks

**The problem.** The routing map was generated once, early. In a long session it drifts far from the decision it should steer, and compaction drops it.

- `.claude/settings.json` adds two Claude Code hooks. At session start, resume, clear and after compaction: every skill with as much of its condition as fits, and the sub-agent roster, kept under 9,500 characters. On every message: a names-only reminder of about 1,300 characters.
- Both come from `build_context_map.py --tier0`, which writes nothing. Set `CONTEXT_HOOKS=off` to silence them.
- The effect has not been measured yet. A failure to build the routing says so instead of printing nothing. Tests: `test_context_map.py`.

## 2026-12-29 — Routing evals

<!-- covers: 5edcc66 -->

**The problem.** A skill that is never loaded fails silently, and there was no way to measure how often that happens or whether a change to delivery helps.

- `run_evals.py` runs a request at session start, at a later turn or after compaction, with delivery hooks off and on, and records which skills the session read.
- Public cases in `framework/evals/` use invented data; instance cases go in `private/evals/`. Schema: `framework/evals/README.md`.
- `leak_scan.py` now also reads `.yaml`, `.json` and `.sh` under `framework/`.
- No measurements are published yet. Every run is a real model session on the signed-in account; `--dry-run` counts them and `--max-usd` caps them. Tests: `test_run_evals.py`.

## 2026-12-29 — Lint checks agent records and pointers into run/

**The problem.** Nothing checked that a record's files existed, and a file name could pass the reference check only because a disposable run folder happened to hold one: with that folder removed, the same tree failed with 13 errors.

- **Agent records:** a named skill or read that does not exist is an error, as is a list not written inline. A new optional `budget_tokens` key caps what is resident when the agent starts; `lint_skills.py --report` lists each agent's estimated size and the skills no record names. No ceilings are set yet.
- **Pointers into `run/`:** an error in a skill, agent record or root doc; a counted warning in data files. They no longer fail the ordinary reference check, so sweeping `run/` cannot break lint.
- `data/research/` holds research files and job descriptions worth keeping; lint does not check their links. `data/watches/` holds what a watch script has already seen.
- A key the record schema does not define is an error.
- Tests: `test_lint_agents.py`.

## 2026-12-29 — Working files sorted by how long they live

**The problem.** One ignored scratch folder held sweep output, review reports, the generated context map, backups and one-off scripts together. In one instance it had passed a thousand entries: nothing could be cleared safely, because nothing said which of them still had a reader.

**What changed.**

- **`private/run/`** takes one folder per sweep or review run. **`private/.cache/`** takes regenerated views, starting with the context map. `temp/` is left for hand scratch and the day's notes.
- **A sweep of `run/`.** `daily_log.py close` lists entries untouched for 60 days; `daily_log.py sweep --delete` removes them. It never deletes on its own, never lists a folder holding the open sweep's files and never follows a link; a session runs `--delete` only after the owner has agreed to the list. `test_run_sweep.py` holds its tests.
- **The graduation rule** in `CONTRACT.md`: a file moves to `data/` when it acquires a reader.
- **`bootstrap.py`** now writes the private repo's ignore rules, which a fresh instance did not get.
- Existing files under `temp/` were not moved.
- **Upgrading an existing instance:** `.cache/` and `run/` ignore themselves from the first context-map build. Re-copy `framework/scripts/daily_log.py` to `private/scripts/` to get the sweep.

## 2026-12-29 — Sub-agents are declared as records

**The problem.** What each kind of sub-agent loaded was a prose table, its model and effort were chosen again at every dispatch, and how work was split among agents was remembered rather than written. Nothing could check any of it, and the framework's own audit said so. It had a cost: a large scoring run had its agents run out of time with part of the work unwritten, because nothing recorded how much one agent should take.

**What changed.**

- **`framework/agents/`**, one record per kind of sub-agent: model class, effort, partition, the complete list of resident skills, capabilities and return shape. Model and effort are classes, not identifiers, so a new model release or another harness changes no record. An instance adds to a record in `private/agents/`.
- **`agent-contracts.md`** points at the records instead of carrying its own table, and gains dispatch rules: the coordinator allocates the sweep id, no agent is asked for a number it could only guess, scoring batches are interleaved, and about one posting in ten is scored twice (also written into the scoring and pipeline skills).
- **A runner record** covers wrapping a long command so it can be watched, and the review agents and the term-assessment agent have records of their own.
- **Lint:** a per-sweep harvest cursor that exists only while a sweep is running is no longer reported as a missing file.

## 2026-12-09 — Term review: table lookup, agent proposal, owner confirmation

**The problem.** A scorer meets requirement terms the shared table does not list. In one instance that was 765 pending review rows, of which 248 had an agent proposal. The agent's proposals were checked by hand, and the first check found that 158 of the 248 quoted lines were not in the record, while the import checked only met marks, so 90 adjacent quotes went in unchecked. On a corrected check, 51 of the 158 matched the record and 107 did not.

**The change.** `framework/skills/term-review.md` describes one method: a table lookup first, an agent proposal on a miss (a verbatim record quote, never a mark it cannot support), and the owner's confirmation last. The skill requires the instance's importer to refuse a met or adjacent mark whose quote is not in the record, and an absence of support is left as an open question rather than defaulted to a miss.

**Not yet public.** The tooling that runs the steps stays in the instance until it is promoted; the skill says so.

## 2026-12-09 — Harvest against a seen store, in chunks, under a page cap

**The problem.** Dedup compared harvested listings only with the tracker, and the tracker keeps only the postings that survived vetting. Anything an earlier harvest had returned and deliberately left unscored was invisible, so a later sweep fetched and scored it again. Queries also ran until the board ran out of pages, and a whole week's token budget went into re-reading postings that could never reach the target.

**What changed.**

- **`sweep-pipeline.md`, step 4 and the dedup rule.** Dedup now runs first against the instance's seen store, one row per board id that any harvest has returned, and only then against the tracker. The seen store is a harvest cache, not the application record.
- **Chunked harvest to a target.** A sweep harvests one page at a time, dedups and gates each chunk, fetches and scores only its survivors, and stops when the target count clears the bar. A sweep opens with a written budget (pages per query, fetches, scoring agents).
- **Lazy scoring.** One scoring pass per chunk; a second blind score only for postings that would enter the target set; a third only where those two disagree on core work.
- **`boards/builtin.md`.** Three pages per query, counted across chunks, and multi-word title phrases in place of bare one-word queries. An empty page after retries is recorded as a gap for that phrase, and three consecutive all-duplicate pages end a query.
- **`match-gap-scoring.md`.** The single-posting dedup note now names the seen store as well as the tracker.

**Where the instance keeps its data.** The seen store and the per-phrase cursor are instance files under the private data folder; their schema is in `CONTRACT.md`.

## 2026-12-08 — A shared scoring vocabulary, and an adjacent mark for items

**The problem.** Independent scorers reading the same posting disagreed by a wide margin. In one instance a second blind pass differed from the first by about nine points on average, a third of the postings by more than ten, and a handful by thirty or more. Identical advertisement text scored sixty-two on one copy and seventy-seven on another. The arithmetic was not the cause: `fit_score.py` is deterministic. The judgements before it were: whether "event-driven" is met, whether "4+ years of coding" is a skill or a baseline, whether a posting that is mostly platform work is one kind of work or another. Each scorer judged every term afresh.

**What changed.**

- **A scoring terms file**, `framework/templates/scoring_terms.md` (the shape) and the instance's `data/scoring_terms.md` (the content). It holds a skill table (a term, its aliases, the candidate's mark and the evidence), a baseline list, a fixed menu of core-work kinds, rule cards for the questions scorers answered differently (entry markers, remote verdicts, manager-word false positives, "such as" lists, years shortfalls), and a contested list for terms the owner has yet to rule on. Scorers look terms up instead of judging them; a term not listed is marked `?` and goes to the owner. The file is optional and is not created by `bootstrap.py`.
- **Every mark in it comes from the verified record**, so the table is only as good as the record: a fact the candidate has but the record lacks is scored as missed in every posting. When the owner names something the table calls missed, the record is corrected first. This was found the hard way: testing and ticketing tools the candidate had used for years were scored as missed because nobody had written them down.
- **An adjacent mark for items, `~`.** Items were met or missed, which forced scorers to round "close but not the same" in different directions. `~s:` and `~b:` count a fraction of a met item (`ITEM_ADJACENT` in `fit_score.py`, held beside the core-work adjacent value). Existing rows are unaffected: `+` and `-` read as before, and `backlog.py` reads the new mark as a listed item.
- **A second score for postings near the bar, and a third for disputed core work.** After the numbers are computed, the coordinator gives every posting within ten points of the bar or above it to a second scorer who has not seen the first score; where the two core-work scores are more than about fifteen points apart a third decides and the median is used. The rest of the sweep keeps its single score.
- **Unlisted terms are scored, not dropped.** A term the table lacks takes the scorer's real mark with `[?]` in the item text and a line in an `unlisted` list on the record, so the script still counts it and the owner can rule on it later.
- **`match-gap-scoring.md` gains step 2a**, which says to read the terms file first, and how to measure it.

**How it was tested, and how far to trust it.** A random sample of postings that had been scored more than once (not only the ones that disagreed, which would have narrowed on any re-score) was scored again by three blind scorers using the table. The average gap between scorers fell by about forty percent, the item-level gap by about a half, and the gap in the core-work dimension by about two thirds. After the table was revised from the owner's rulings, a second retest brought the item-level gap down further and removed every gate and remote-verdict disagreement, but **the core-work gap did not improve further**: the menu fixed the labels but not which two or three kinds a scorer thinks a posting mostly consists of, and a few postings still swung by more than thirty points. That residue is why the third score exists. **Agreement is not accuracy:** scorers sharing one table can all be wrong together, so the owner's review of the missed rows is the accuracy check, and the sample was small.

**What was not done.** The core-work menu is not enforced by the script; a scorer can still write a free-text kind, marked `?`. The constants in `fit_score.py` were not changed. Rows already scored are not rescored.

**To adopt.** Copy `framework/templates/scoring_terms.md` to `private/data/scoring_terms.md` and fill it from the verified record, starting from the terms the instance's own scored postings repeat most. Re-copy `fit_score.py` and `backlog.py` to the instance's `scripts/`.

## 2026-12-07 — Commit before the review, amend after

The post-change review (standards, ripple, dogfood) used to run over an uncommitted working tree, with the fixes it called for made before anything was committed. **The primary edits could therefore be lost** to a clobbered file or a crash between the edits and the review fixes, which happened once during the scoring change that day: a stray line emptied a template while the batch was still uncommitted, and git was the only way back. `skills/framework-audits.md` now says to **commit the primary edits first, run the three agents over the commit, and fold their confirmed fixes in with an amend**, and only while the commit is unpushed; once it has been pushed a fix is a new commit. The result is still one commit per batch, and the agents scope to a commit instead of a dirty tree. Nothing else changed.

## 2026-12-07 — A scoring method that reads the items, not the percentage, and asks what the job actually is

**What this is for.** The score exists to find roles whose requirements and preferences include what the candidate can do, and to put those roles at the top of a stack rank. This change keeps that goal and fixes the places where the old number stopped serving it. Nothing here makes the score a verdict: it still ranks, it does not gate, and the owner still picks.

**The problems it addresses.** The old score was `hard_match_pct + 0.5 × nice_match_pct`, uncapped, with a bar of 100. Used on a large body of itemized postings (one instance's history of well over a thousand scored rows) it misbehaved in six ways, each of which put a poor or unprovable role high in the list or a good one low:

- **A short requirement list scored near the top.** Three items all met scored a perfect 100 and outranked a long, honest list with one miss, because a percentage over three items carries almost no information.
- **An empty preferred list capped the score, and a patch made it worse.** A posting that named no preferred items could not exceed 100, so a flat bar excluded the cleanest matches, and the fix (lower the bar by a margin, add a flat allowance when sorting) rewarded a missing section.
- **Boilerplate inflated the match.** About a quarter of requirement items were generic ("communicates well", "bachelor's or equivalent", a plain count of years) and were met far more often than the skill items (about 83% of the time against about 66%), so a list padded with them scored high for reasons that carry no signal. On the same history, lean lists of two to four requirements had a median old score near 100 against about 83 for lists of eleven or more.
- **One preferred match could cover many misses.** One matched preferred item gave a full fifty points, enough to lift a role missing several named skills above the bar.
- **Ties were broken arbitrarily.** The cap and the allowance produced many exact ties (about a fifth of one sweep's ranked roles sat in a handful of exact-tie groups), and the order inside a tie was an accident of the sort.
- **A matching list did not mean matching work.** A posting whose requirements the candidate meets can still be a job that is mostly another kind of work, and nothing in the score noticed.

**What changed.**

- **Scorers return judgements, and a script does the arithmetic.** `framework/scripts/fit_score.py` is the one definition of how a scorer's labelled items and core-work judgement become the stored numbers, with a test file whose hand-worked cases fail loudly when a constant moves. A scorer can no longer get a sum wrong, and a constant lives in one place.
- **Items are labelled** `s:` (a skill) or `b:` (a baseline: plain years, a degree, work authorization, a soft skill). A baseline weighs a quarter of a skill, so it cannot lift a score by itself. Years tied to a domain count as a skill.
- **The required score is shrunk toward a pooled match rate**, as if a few imaginary items had been added to every list. A short list moves less than a long one, so it cannot reach the top on three easy items, and a long list barely feels the prior.
- **The preferred items adjust the score up or down around the pooled preferred rate**, and an empty list adds exactly nothing. Preferred items are now stored one by one in `nice_reqs`, not as a count. The no-preference allowance is gone for rows scored this way.
- **A core-work score** answers what the job mostly is. A scorer names the two or three kinds of work the posting consists of, from its duties and not its requirements, shares them out, and marks each `met`, `adjacent` or `missed`; the score is the share-weighted value. A row now ranks on the minimum of its technical score, its management score and its core-work score. The bar is 80 on this scale, and the scale is not comparable with the old one.
- **An entry-level gate with a pay exception.** A posting that states an entry marker (an experience range ending at three years or fewer, or "entry level", "graduate", "intern", "junior", "associate", or a title ending in "I") is gated unless its posted band clears the pay floor, in which case it is scored and flagged for the owner. This is the pay gate applied early, since such a role that shows no clearing band is almost always under the floor. **Years of experience are deliberately not scored as a gap in either direction**: a posting that asks for five and one that asks for ten can describe the same job.
- **Stretch levels are scored and shown apart, not dropped.** `role_criteria.level_stretch_words` in the profile lists title words for levels the owner will consider but wants kept separate. Those postings are scored like any other and presented in their own section below the main stack rank. The harvester's `level_avoid_words` still drops what it lists; nothing in the harvester changed. The core-work score is what keeps a role whose real work is organization-scale direction low in that section.
- **One ad is one row.** Postings of one employer with the same title and a near-identical description collapse into one row in the stack rank.
- **Two scales, one list.** `backlog.py` decides each row's scale from its labels (`row_floor`) and holds an older row to its old bar, so nothing already in a tracker is rescored or reinterpreted. A new optional trailing column, `core_work`, holds the core-work items.
- **A harvest tells you when a word is in both level lists**, since the drop list wins and the title would be dropped, not shown apart; and the open-time backlog line says so when `backlog.py` or `fit_score.py` is missing, where it used to skip silently.
- **A count that disagreed with its list is fixed.** The open-time backlog line read only `tech_fit` while the list it points at ranked on every dimension and allowed a split row through; it now calls the same function.

**How it was tested, and how far to trust it.** The method was run once, side by side with the old one, over one instance's scored postings, with a sample scored twice by independent scorers as a control. The two orders agreed in general (a rank correlation of about 0.85, and about four fifths of the top thirty in common) and differed where the problems above predict: about one role in six moved twenty or more places, and the biggest drops were the short-list, boilerplate and preferred-inflated roles the method was written to fix. The core-work score then moved the top thirty further than the formula had, demoting roles whose requirements matched while the main work did not (the rank correlation with the new score fell to about 0.73). Core-work scores varied between independent scorers by a median of about seven points, with a few gaps near thirty (the adjacent-versus-met call), so a small difference between two roles is noise and only a large one is a signal. The pooled match rates used as the prior (about 70% for required items, about 40% for preferred) came from that one history. **The constants are defaults set on one candidate's history, not laws**: measure the pooled match rates on an instance's own itemized rows before relying on them, and change them in `fit_score.py` only.

**Not done here.** Rows scored the old way are not rescored (their labels, or the lack of them, are how readers tell the scales apart). Level is still not a search keyword, and no score became a gate. The marks (met 1, adjacent 0.7, missed 0) and ranking by the minimum are conventions chosen for this method, not measured rules. The instance's own scoring skill, sweep rows and profile are the instance's to update.

**To adopt it in an instance.** Copy `fit_score.py`, `backlog.py` and `daily_log.py` (`bootstrap.py` does); add `core_work` at the end of the tracker header with a blank on each existing row; score new postings with labelled items and core work, then run `fit_score.py` over the records; and, if there is a level the owner will consider but not cold-apply to, move its word from `level_avoid_words` to `level_stretch_words` with the prose rule beside it.

## 2026-12-03 — A known weakness of local title matching, and a check before scoring

On a system whose API has no keyword search, the harvester pulls the whole board and matches each term against the titles itself, by whole word. **The words of a term may appear in any order and anywhere in the title**, so `engineering manager` also matches a program-management or field-engineering manager's title. A board searched by its own site's engine does not do this, which is why a whole-board pull returns visibly more off-target roles than a keyword board. `framework/skills/ats-board-sweep.md` now says so beside the whole-word rule. Step 11 gains a check before scoring: a cache file holds a posting's title but not the term that found it, so the coordinator compares each kept record's title in `harvest.json` with its `query` as a phrase and tells the score agents which titles matched only out of order. The skill also says that a domain word real developer titles carry (security, data, platform) is never on its own a reason to drop a title. **The matching itself is unchanged**: changing it is a change to `Adapter.matches` and owes everything the ripple map lists for the adapter package.

## 2026-12-02 — The site publishes its own sitemap

The owner's main site keeps an index of every sitemap on the domain, and it names this site's at a fixed address, `sitemap.xml` at the top of the site. **Until this change that address pointed at nothing**: the index listed a file this site never produced, which a search engine reading the index would have reported as an error. **The build now writes that file** (`site/_site/sitemap.xml`) after every production build, from the same `PAGES` list the pages come from, so nothing is listed by hand and nothing can be listed that was not built. The work is done by a small shared utility, `site/scripts/sitemap.cjs`, with its tests in `site/scripts/sitemap.test.cjs`; the same two files serve the owner's other sites and are kept byte-identical across them; their source is the owner's main-site repository, so a change to either is made there and copied, never edited here. **A page's `<lastmod>` is when its source file last changed in git**, the real file at the repository root rather than the copy the build generates (that copy is untracked, so its date would be the time of the build). That is why `.github/workflows/site.yml` now checks out the full history (`fetch-depth: 0`): in the default depth-1 clone every file's last commit is the newest one, and the utility then leaves the dates out with a warning rather than publish a wrong one. The workflow runs the utility's 15 tests before building. Checked on the first build: 4 pages listed, all 4 with a date, and each date equal to that file's last commit in git. The boundary is unchanged: the sitemap reads only the built pages and asks git for the dates of the four files `PAGES` names. No `robots.txt` is added here, since crawlers read only the domain's own, which names the index.

## 2026-12-01 — A project site, and a changelog people can read

The kit had no way to be shown except the repository itself, and its four root documents are long. **`site/` is now a small Eleventy project** that renders `README.md`, `QUICKSTART.md`, `ARCHITECTURE.md` and this file as a site, built the same way as the owner's other project sites and sharing their theme. Nothing is written for the site by hand: `site/eleventy.config.js` copies the four files, named one by one in `PAGES`, into a generated folder, and a relative link in them goes to the matching page or to the file on GitHub. **The build reads those four files by name and nothing else outside `site/`.** It never globs the repository, so it cannot reach `private/` or `output/`, and the config refuses a page that is not a root-level file. `.github/workflows/site.yml` builds and deploys it to GitHub Pages on a push to `main` that touches one of the four files or `site/`; Pages has to be switched on in the repository's settings once before the first deploy.

**This changelog is folded on the site.** Each entry's heading stays visible and its body opens on a click (a plain `<details>` element, so folding works without JavaScript; a short script adds expand-all and collapse-all, opens an entry when a link points into it, and opens every entry for printing). The newest entry starts open. Each entry gets an id from its date and the first words of its title, so a link to one keeps working. There is no separate index at the top: with the bodies folded, the headings are the index.

**The entries themselves were made easier to read, with only whitespace changed.** Many were one paragraph of several hundred words, the longest over a thousand. A paragraph break now comes before each mid-paragraph bold lead-in and before "Not done here:", and the longest remaining paragraphs were broken where their topic turns. Not one word, mark or heading changed: a check compared the file before and after with whitespace collapsed and found them identical, and a word-level diff shows no changed word. The `covers:` comments that `scripts/check_changelog.py` reads are where they were. The directory trees in `README.md` and `SESSION_INIT.md` list `site/` and the workflow, and `.gitignore` covers the site's installed packages and its two generated folders.

**The leak scan now reads the site.** `scripts/leak_scan.py` looked only at `framework/` and the root's markdown, and only at `.md`, `.py`, `.yml` and `.csv` files, so its full run would never have seen a name typed into the site's layout or the workflow (only `--staged`, which reads whatever is staged, would have). It now also reads every file under `site/` and `.github/` that git tracks or would add, in the text types those folders can hold, asked of git so installed packages and build output (both ignored) are never read, skipping only `package-lock.json`. Its first run there flagged eight lines, every one a layout class in the page markup that spells a one-word employer name, so in markup and stylesheets a `class="..."` list and an `@apply` rule are removed before matching, and nothing else on the line is. Two new control probes prove both halves: a name inside a class list passes, and the same name in a page's text still fires. The leak-triage review skill now names that blind spot. `scripts/check_changelog.py` counts a change to `site/` or `.github/` as one that owes an entry, and the ripple map has a row for the site: the page list, the workflow's paths that repeat it, the CHANGELOG heading form the site parses, and the two guards a new public folder must be added to. `CHANGELOG.md` is published on the site but stays skipped by the leak scan, which that row says.

## 2026-11-30 — An Ashby adapter: the posting API's board list, which carries every description

Ashby boards were read by hand-written one-off pulls of the public posting API, a method `skills/ats/ashby.md` had recorded since 2026-10-23, while the map could not use it: the one row of `ats_boards/data/ats/ashby.csv` stayed `browserless = unknown` with no check date, because no adapter existed, so no sweep from the map could reach an Ashby board. That was a conversion, not a discovery, so it is now `scripts/ats_adapters/ashby.py`, registered in the package, and the probe, the harvester and the posting fetcher take Ashby boards as they take Greenhouse ones: one whole-board request per board, no keyword search (titles matched locally by whole word), one shared API host (`api.ashbyhq.com`, so a refusal or a second 429 stops every remaining Ashby board), and `identity` `by-eye` because the skill records that a bare slug can answer for an unrelated company.

**The skill gained what the adapter needed and did not yet say:** the keys of the posting API's jobs, read from the saved responses of two earlier cross-board pulls (2026-11-20 and 2026-11-23): `id` is a UUID, `location` a string, `jobUrl` carries the org in the employer's own letter case, `descriptionHtml` is plain HTML, `workplaceType` is `Remote`/`Hybrid`/`OnSite`/null, and `isRemote` is true on Hybrid postings too, so it is not read.

**No single-posting call is recorded**, and none was invented: the description is in the board list, so a posting is taken by its id from that list. Asked naively that would be one whole-board request per posting (a large board's list runs to megabytes, so 40 survivors on one board would pull it 40 times), so the adapter declares `board_fetch` (a new `base.Adapter` attribute) and `scripts/ats_fetch_postings.py` passes such a system a per-run memo: each board's list is asked for at most once per run, every other posting of it is picked from the answer held, and those postings carry `asked=False` (a new `Posting` field), so they cost no request in the printed `requests=`, no pause and no count toward a host's two-failure stop. A 429 is never held, so the one re-ask still reaches the network; every other answer is held, so no board is asked twice. The dry run's "at most N request(s)" counts one per board for such a system.

**The probe** would have sent the same whole-board request twice per row (the search, then the "fetch"); `Adapter.remember` now holds its search answer as the list, so an Ashby probe costs one request, and the probe's header says what `yes` means for such a system (`probe_request` is unchanged). A posting missing from the list is reported as `not-listed`, with the adapter's reason, and its own what-to-do (drop it from the survivors list; a browser pass adds nothing), never as closed; and the fetcher now writes the adapter's reason after every `not-a-posting`, which it used to drop. A 404 of the board list is the board's, not a posting's, so the fetcher files it `retryable`, never `gone` (closed). Every Ashby posting of a board shares one `api_url`, which `--only` accepts and which then selects the whole board; the usage says so.

The public posting URL is the posting's own `jobUrl` when it has the documented form for its id, so its employer-cased org matches a tracker's copy for exact-URL dedup; otherwise it is built from the slug. `describe` carries `workplaceType` into the cached posting's `remote`. `publishedAt` is not read as a posting date (it can be a republish date).

A 404 from the posting API is declared as not proof the board closed (the API can be dark for a listed board), so the harvester prints marks rather than a probe command, and `skills/ats-board-sweep.md` and the README say to look at the board page before retiring. `scripts/test_ats_boards.py` used Ashby as its example of a system with no adapter; it now uses Lever.

Not done here: the README's step 8 (probing `data/ats/ashby.csv` and rebuilding the overviews), which needs the network. Gen Digital's row, the one Ashby row on the map, was then probed `yes` with one request and confirmed by its sample titles. <!-- covers: 00f626e · backfilled 2026-11-30 -->

## 2026-11-30 — A by-eye identity check may be made by the coordinating session

The map's docs said "a person" compares the sample titles a probe prints before a `by-eye` row is recorded `confirmed`. In practice the comparison was made by the session that ran the probe (all 20 Greenhouse rows confirmed on 2026-11-30, by the session, not a person), and the owner chose not to review every board by hand, since each board is seen again when its roles reach a stack rank. The probe's docstring, the `identity` capability note in the adapter base and the README now say a reader (a person or the coordinating session, never code) makes the comparison. What a confirmation needs is unchanged: titles that plainly belong to the employer, recorded with `ats_mark.py ... confirmed`.

## 2026-11-30 — The Greenhouse adapter reads the posting's description

The Greenhouse adapter declared its `description` `unproven`, so the posting fetcher asked nothing of that system and handed the public posting URLs to `scripts/fetch_jds.py`, whose page read often fails on a branded board (the public page lazy-renders its description or redirects to the employer's own site). A real list and single-posting response was then read on each of 20 boards, and what was seen is recorded, with the date, under "Single-posting fields" in `skills/ats/greenhouse.md`: the list's `jobs`, each posting's numeric `id`, `title` and `location.name`, and `content`, the full description as HTML whose markup the API entity-escapes.

`scripts/ats_adapters/greenhouse.py` now declares `description` as `content`, and its `describe` returns that field unescaped once, with the title and location name; `posted` and `remote` stay blank, because `updated_at` is not a posting date. The probe's request, the search, the posting check and the URLs the adapter builds are unchanged (`absolute_url` was seen and is not read). The capability table in `ats_boards/README.md` is re-rendered from the package; the fetcher's tests carry a Greenhouse answer in the recorded shape, and the harvester's tests now hold the unproven-description closing line on the one system still unproven. How often that fallback failed on these boards was not measured before the change. <!-- covers: 4be0ca2 · backfilled 2026-11-30 -->

## 2026-11-25 — A refusal is recorded and never re-asked, every stop says what to do next, and local matching is by whole word

Three reviews of the entry above (standards, ripple, dogfood) found the same thing from three sides: the tools said "a refused request is never sent again" and four documented paths sent one. The posting fetcher filed a refusal under `retryable` and printed "run it again"; the harvester's board issue for a 403 printed a probe command as step 1, which is the same search to the same host minutes later; the probe kept asking a shared API host after a 403 (eight more requests in the reproduction); and the documented fallback, `scripts/fetch_jds.py`, retried a 403 three times per URL and went on to the next URL of the same host (twelve requests for four URLs). The owner made fifteen decisions the same day and this batch applies them.

**A refusal is recorded, not re-asked.** A board that answers 401 or 403 now gets the exact `ats_mark.py ... recorded --verdict blocked` line as its next step and no probe command; the probe asks such a board again only when the owner deliberately chooses to, on a later day. In the fetcher a refusal is its own kind of failure, `refused`, counted against the gate and never the subject of "run it again" (the closing lines say not to ask that host again today), and the postings not asked because their host had refused carry it too; the `kind` of a failure is now one of five (`gone`, `unfetchable`, `refused`, `retryable`, `unmatched`) and a test holds every place that lists them to all five.

The probe stops a host for the rest of its run after a 401/403 from it or its second 429, leaves the rows it had not asked exactly as they were, and lists them. `fetch_jds.py` returns a 401/403 on the first answer, stops that host for the run, records the rest as not asked, and now reads its own `--failures` file as a URL list (its "re-run with that as the url list" hint used to end in a traceback, or in the keys of a JSON object being fetched as URLs) without re-sending the entries a host refused.

**429s are counted per host in all three tools.** On a system whose API is one shared host the harvester counted them per board, so four boards drew four 429s, four thirty-second waits and four re-asks from the host the plan said it would leave alone at the second.

**A `yes` needs the posting.** For the one system with a shared API host the probe wrote `yes` when the single-posting answer was any JSON object without an id (an error object at 200), or when either call had landed on another host or on plain http. It now writes `yes` only for a JSON object whose `id` is the id asked for, answered by the API host over https; anything else is `partial` with a `method` that says what was wrong, and a list from another host is not an answer. That system's public posting URL is always built in the one form its skill establishes; it used to be built on whatever host the row carried, an employer's own domain included.

**Outcomes, and no silent stop.** `last_outcome` gains `unusable` (a response in another shape, a status that is not an answer, or a response over the read limit), which had been stamped `gone`; `gone` is now only a 404, a 410 or a redirect away. Every stop adds a board issue with a kind, one plain sentence and the right next command, where two kinds of stop used to add none and left a board held back with nothing saying why.

A response longer than the read limit is said to be "too large to read in one response" (it was reported as an unexpected shape, and the re-check then demoted a live board to `unknown`, for which the skill's table said "probe it" again, for ever); the probe records such a board as `partial`. Where a system's skill records that a 404 means a wrong board token or an employer that moved, the issue gives the marks to choose from and no probe.

The skill's skipped-row table was walked row by row: none now sends a row the probe has already judged back to the probe. A held board's plan line states, in dates, from when a re-check counts, and a run that names a held board is allowed but warned about in the plan. A run in which no board answered exits 1 and no longer ends "next: dedup" over an empty harvest.

**Whole-word matching.** Local keyword matching was by substring while every document said "word", so a short term matched inside longer words; it is now by whole word, case ignored, with Unicode-aware boundaries, and says so wherever it is described. The vocabulary report of a whole-board system also lists the titles that matched no word, which are the ones that show what the word list lacks, and a vocabulary pass that only failed no longer takes the board's turn in the order.

**Identity.** Each system's capabilities now say whether identity can only be judged by eye; where it can, the probe prints the `ats_mark.py ... confirmed` line with its sample titles, `--list` marks rows nobody has confirmed and a plan that includes one prints a note. It warns and holds nothing back.

**Smaller things.** A notes file with two rows for one board (reads took one row and the stamp the other, so the rule chose that board on every run) or a column named twice is refused before any request; a real probe run ends with the `build_ats_index.py` command, because the overview is stale and the validator fails until it is run; the fetcher no longer stores one posting twice after a name collision, a failure and a reorder, names an unmatched `--only` entry on its COMPLETE line, and gives a 200 it could not read its own advice instead of "run it again" for ever; the first-person check catches contractions written with a typographic apostrophe.

**The checklist for adding a system** gains what adding the fifth one actually touched and the list did not name (two class attributes every module declares, the re-export and the README renderer a new capability value needs, and a test file that uses named systems as its examples of a system with no adapter), and the package's own docstring points at that checklist instead of carrying a shorter one.

**Tests and what they were measured to catch.** The entry above said that of 127 mutations three survived and all were equivalent; a review could not reproduce that and measured 18 survivors of 145, nine of them real gaps. Re-measured here with that review's script before any change: 145 mutants, 127 killed, 18 survived. After this batch, with the script's targets adapted to the rewritten code (127 of the 145 unchanged, 16 adapted, 59 added for the new behaviour): 202 mutants, 199 killed, 3 survived, 0 not applied. The three survivors are ones that review had already set aside as equivalent or covered by a second check (a job id that is not text is coerced before it is tested; an answered attempt on the very day of a sweep; a path option that a second guard also checks); that reading was not re-proved here.

`scripts/test_ats_boards.py` has 87 tests, `scripts/test_ats_harvest.py` 137, `scripts/test_ats_fetch_postings.py` 32 and the new `scripts/test_fetch_jds.py` 4: 260 in all, offline. No file under `ats_boards/data/` changed, and no request was made to write any of this: where the description of that one system's posting lives is still unproven, because no real response has been read.

## 2026-11-25 — A fetch gate that cannot say COMPLETE about the wrong thing, a rule that does not re-ask a board that said no, a vocabulary pass, and a fifth adapter

Three reviews of the sweep tooling found two places where the posting fetcher's completion gate could pass on something it had not read, one where the harvester's rule kept going back to a board that had refused it, and a checklist for adding a system that left eleven things unwritten; the owner made four decisions the same day.

**The fetcher** (`scripts/ats_fetch_postings.py`) named a cache file by the end of the posting's URL and took the name alone as a hit, so two employers' postings with the same long path shared one file: the second overwrote the first in one run, and across runs was counted cached and scored from the other employer's text, with the gate passing both times. It now compares the `url` inside a cached file with the record's on a hit and again before a write, gives a posting whose name is taken the name plus a short hash of its whole URL, fetches a record that appears twice once, and writes the file name of every posting to `fetch_index.json`.

Its gate now knows three kinds of failure: `gone` (404 or 410, the posting closed) and `unfetchable` (a system whose description field is unproven) are listed by name with what to do and are not held against the rate, because running again never heals them; everything else is `retryable` and counted. An `--only` entry that matches no record counts against the gate (a survivors list of ten of which nine match nothing used to end "1/1, COMPLETE"); a `--limit` run ends PARTIAL, never COMPLETE; "run it again" is printed only when something is retryable; a value of the wrong type in a harvest record is a counted failure, not a traceback. For the unfetchable postings it writes `fallback_urls.json`, a plain list that `scripts/fetch_jds.py` takes as it is, which is now the only case in which a map board's postings go to that script.

**The harvester's rule** (`--oldest N`) stamped only boards that answered, so a board that refused, was gone or failed stayed at the head of the order and was asked again by every later run. Two columns are added to the instance's notes, `last_attempted` and `last_outcome` (`answered`, `refused`, `gone`, `failed`), stamped for every board a run tried; the order is the later of `last_swept` and `last_attempted`; and a board that refused or was gone is not chosen again until the probe has re-checked it on a later date (the plan lists it as waiting, with the command), while one that only failed is eligible again. A notes file with the older header is read as it is and upgraded under the lock by the first stamp.

Every run, named or by rule, now reads and stamps the instance's default notes file unless `--no-notes` is given (a named run used to ignore a board's own terms silently when `--notes` was left out), the default path goes through the boundary guard, a dry run says where a real run will stamp, and a date that cannot be read is treated as never and warned about.

**Owner decisions.** (1) The user agent is a browser's: one constant in `scripts/ats_adapters/base.py`, read from `scripts/fetch_jds.py` so the string is defined once, sent by the probe, the harvester and the fetcher. What does not bend is written in the code and pinned by tests: one user agent for the whole run, never switched or varied after a refusal, a CAPTCHA, a login wall or a robots rule, and a refused request is never sent again. Every verdict the probe writes now ends its `method` with `browser UA`; the map's existing verdicts were earned with the earlier script user agent, the README says so, and no data row was edited.

(2) The probe is not a step of every sweep: the harvester's first search of a board is the check that it still answers, and the probe is for a board's first proof, a re-check after the harvester reports an issue, and rows past `--max-age-days`. The sweep skill, the pipeline skill, the README and the probe's docstring say the same thing, and the dry run no longer prints a probe-first line for a fresh row.

(3) `ats_harvest.py --vocab` is a vocabulary pass for a board's first sweep: one page per word of the instance's own word list, the reported total and the titles on that page per word in `vocab_report.json`, a true request ceiling, a `vocab_on` stamp, and never a write to a board's `terms`. The script holds no words.

(4) Greenhouse has an adapter, `scripts/ats_adapters/greenhouse.py`, built by following the README's checklist and fixing the checklist wherever it was incomplete. It encodes only what the system's skill records: the boards API's whole-board list and single posting. Two capability values are new: `local` keyword search (the API has none, so a board is pulled once per run and every term is matched against the titles, never one request per term) and `whole-board` paging.

An adapter may now declare its own API host, which replaces the scripts' three hard-coded exceptions for one system by name; because that host is shared, one refusal ends the run for every remaining board, which is kept as the cautious reading. The description field is not named by the skill, so it is `unproven` and the fetcher reads none; a 200 is not identity, so the probe prints sample titles for a person to compare. The 20 existing rows were not edited and are picked up by the probe as they stand.

**Also:** the blanket "text in quotation marks is not checked for first person" exemption in `scripts/ats_common.py` is removed (any sentence could be carried into the append-only log by quoting it; every cell of the map and every log detail still passes without it); `ats_probe.py --only` takes `--host`, `--board-id` and `--site` and refuses a name that matches nothing; a plan line and a re-check command name the one board when an employer has several; `--oldest` takes plain digits only.

The per-system tables in the tests are gone: the probe's one-row request, the documented request, the pace evidence and the ids are declared in each module and checked for every registered system, so a new system brings its own lines. The seven single mutations the review found alive are killed. (Corrected later the same day: this entry went on to say that of 127 mutations of the logic three survived and all were equivalent. Nothing on disk reproduced that figure, and the next review measured 18 survivors of 145, nine of them real gaps. The entry above this one gives the figures as measured.) `scripts/test_ats_boards.py` has 87 tests, `scripts/test_ats_harvest.py` 120 and `scripts/test_ats_fetch_postings.py` 29: 236 in all, offline.

## 2026-11-25 — One module per adapter, a sweep chosen by last sweep date, and every per-system skill in one folder

Three things about the board map's sweep tooling were in the wrong shape for what comes next, which is more systems and regular sweeps.

**The adapters were one file.** `scripts/ats_adapters.py` held four systems, their capability table and the shared HTTP manners in 577 lines, and adding a system meant editing that file in three places, a probe wrapper in `scripts/ats_probe.py` and an id list in `scripts/ats_common.py`, with an assertion to catch the three disagreeing.

It is now the package `scripts/ats_adapters/`: `base.py` (the one HTTP function, the 429 manners, the redirect and refusal handling, the `Page`, `Posting` and `Adapter` shapes), one module per system (`workday.py`, `oracle.py`, `eightfold.py`, `amazon_jobs.py`, each declaring its adapter, the ids its requests need, its own `capabilities` entry and the name of its skill), and an `__init__.py` whose `SYSTEM_MODULES` line is the registry and which assembles `ADAPTERS`, `CAPABILITIES`, `CAPS` and `ADAPTER_IDS`. Adding a system is one module and one line: `ats_common.ADAPTER_IDS` is now read from the package (one direction only; the package never imports `ats_common.py`, and a test scans for that), and the probe builds its table from the registered adapters instead of a wrapper per system.

This is a move, not a change of behaviour: the scripts still say `import ats_adapters`, the requests are the same bytes (the probe's byte-for-byte test and the 183 existing tests pass with no assertion changed; the only edits to them are targets that moved: the tests that replace the shared opener now replace it on `ats_adapters.base`, where `call` reads it, the scan for a switched-off TLS check reads every file of the package, and one test reads the Eightfold skill from its new folder. The package deliberately does not re-export the opener, because a copy replaced on the package would do nothing and the real opener would go to the network).

`scripts/build_context_map.py` now indexes a package under `scripts/` as one entry from its `__init__.py` docstring, since a `*.py` glob would have dropped the adapters from the generated tooling index without a word.

**The harvester could only be told names.** A session had to pick employers from a list of hundreds, and nothing said which boards had waited longest. `scripts/ats_harvest.py --list` now also reads the instance's board notes and prints each searchable board's `last_swept` and `listings_seen`, sorted the board swept longest ago first with the never-swept ones (no notes row, or a blank `last_swept`) first of all; it works with no notes file, makes no request and writes nothing.

`--oldest N` chooses by that order: the N searchable boards (`browserless = yes`, `board_status = live`, checked within `--max-age-days`) swept longest ago, ties broken by company name so the same files always choose the same boards. It is the owner choosing by rule, not an every-row option: N is required, has no default and stops at 50, it cannot be combined with `--company` or `--employers`, excluded employers are left out before the N are counted, and a searchable board whose check is too old is not chosen but counted, with the probe command that refreshes it and the names of those that would have been chosen first.

The plan, in a dry run and again in a real run before its first request, prints exactly which boards were chosen and each one's last sweep date, so the dry run is the confirmation step; the request ceiling is computed from the chosen boards as before. `--source <name>` narrows `--list` and `--oldest` to one published list and refuses a name no row carries, listing the ones present.

The notes are matched on the map's own key (company, system, host, board id, site), which the stamping already used, so an employer's second board on one system is not hidden by the sweep date of its first. An `--oldest` run always has a notes file (the instance's own by default), because the stamp is what moves a swept board to the back of the order; a run that names its employers still touches notes only when given `--notes`. The report gained `selection`.

**The per-system skills were in two folders.** Two vendors' API skills sat in `skills/boards/` beside the job boards and the rest in `skills/ats/`, so "the system's skill" had no one address. `skills/boards/eightfold.md` and `skills/boards/workday-cross-tenant.md` moved to `skills/ats/` under their existing names (the Workday file keeps its name because an instance may already hold a different `ats/workday.md` of its own, about that vendor's forms); `skills/ats/` is now one file per ATS vendor and `skills/boards/` holds only job boards, the surfaces that list many employers' jobs.

Each adapter names its skill, and the map's README has a third rendered table that links every searchable system to its adapter module and its skill; "When a system gets an adapter" there is now the per-module steps. An instance's overlay written under its own `skills/boards/` before the move is still read: the two moved skills say so.

`scripts/test_ats_harvest.py` gained 15 tests (every module in the package registered and nothing else, every registered system with its capability keys, ids, README rows, module and skill, the package never importing the module that reads it; and for the harvester: never-swept first, a blank or unreadable date as never, the order and its tie-break, N required and bounded, the rule exclusive with naming, an excluded employer not counted, a stale board not chosen and the refresh line, `--source` and an unknown source, two boards of one employer kept apart, `--list` with no notes file, the choice printed before the first request, the ceiling, the rule moving on as boards are stamped, and no request in `--list` or `--dry-run`): `scripts/test_ats_boards.py` 87 tests, `scripts/test_ats_harvest.py` 90, `scripts/test_ats_fetch_postings.py` 21, 198 in all, on stubbed HTTP. Nothing here contacted a board, and no row of the map changed.

## 2026-11-25 — A harvester and a posting fetcher sweep the board map, and how each system is asked lives in one module

The map said where a large employer's board is and whether a script can search it, but sweeping it was still done by hand from the README's recipe, and the requests themselves existed only inside the probe. `scripts/ats_adapters.py` now holds, once, how each of the four searchable systems is asked and read (the search request with a term and an offset, the posting fetch, the parsing of a result into title, job id, URL, location and posted date, and the reporting caps that used to be the probe's `CAPS`) plus a `CAPABILITIES` table per system.

That table says only what this repository has seen work: no system has a proven server-side location parameter, and one system's keyword search and paging are marked `unproven` because only its one-row request was ever sent; an unproven paging parameter is not sent at all. `scripts/ats_probe.py` uses the module and behaves as before (a new test runs the probe itself against a recording stub and compares the URL and the bytes of the body of its one-row request for all four systems, so neither the row count nor the key order can change unnoticed).

`scripts/ats_harvest.py` does the listing harvest, step 3 of the sweep pipeline, for boards in the map (step 2 stays `ats_probe.py --only` on the picked boards on the day; `--max-age-days` is only a backstop behind it): it searches only rows that are `browserless = yes` and `board_status = live` and were checked within `--max-age-days`, for employers the owner names, with terms from a private file (an empty one is refused; a whole-board pull is the explicit `--all`), drops by title level word and skips excluded employers before any posting is fetched (the rules are two new optional profile keys, `role_criteria.level_avoid_words` and `constraints.excluded_employers`, because the existing `level_avoid` is prose for a reader), and writes `harvest.json`, the dropped listings and a report to a private folder.

It shares its manners with the probe (an identifying user agent, a pause after every request and never under a system's own floor, a stop on a refusal, TLS never disabled, a capped total reported as a floor) and it never writes to the map: a board that answers 404 or 410, or redirects to another host, is reported as a `board_issues` entry carrying the probe command that re-checks it and the `ats_mark.py` command to run if the re-check agrees. It refuses a terms, notes, employers or output path inside the public repository; that guard moved to `scripts/ats_common.py` and the identifier shares it.

The instance's side is a new optional folder, `private/data/ats_boards/` (per-board notes with their own terms and location filter, the default terms, pick lists), whose schema and writer rules are in `CONTRACT.md`; the harvester writes back only the sweep stamps. `skills/ats-board-sweep.md` is the method end to end, the map's README gained "Sweeping from the map" and a capability table that a test compares with the module, and the ripple map has entries for the three scripts and the notes schema.

Three reviews of that first version, before any real run, found the manners and the durability thinner than the prose, and the step after the harvest missing; what follows is the version as it stands. A 429 is never retried sooner than its `Retry-After` asks, by the probe either (it used to cap the wait at 60 seconds): the harvester waits a first one out once, for as long as it asks and at least 30 seconds, and stops asking a board at its second 429 of the run, in a row or not, or when one asks for more than two minutes, so the "at most N request(s)" the plan prints counts every re-ask and a test holds it to a board that answers 429 then 200 for ever. A refusal stops the host, not just the row.

A redirect to another host is not followed at the HTTP layer and is reported as the board issue, with a follow-up command that is one plain line, safe to paste. A term ends at an empty or a short page, never at the reported total alone, and the report says so when the rows read fall short of that total. The location filter is applied before a job id is taken as seen, so two positions under one requisition number are each judged by place.

The three output files are rewritten after every board and the report says `complete: false` until the last one, so an interrupt keeps what finished; a run with nothing to search exits 2 and writes nothing, so its folder stays usable. The notes are stamped board by board under a lock on their folder, from a fresh read, so an edit made during a run (a person's, or another system's harvest) is kept; a new stamp sets `sweep_id` to the run's id or blank and blanks `listings_kept`, which described the sweep before.

A `--profile` path that does not exist is refused (only the default profile being absent means no rules), a word list entry that YAML read as a boolean or a number is refused, `--delay` must be a finite number, and each skipped row is printed with what to do next. `--list` prints the rows a script can search, for the owner to pick from. The probe now holds each system to the same floor as the harvester, and that floor is labelled honestly: one figure is a spacing a skill records, the others are the tools' default and no longer described as observed.

`scripts/ats_fetch_postings.py` is the step that was missing: it reads `harvest.json` (optionally only the job ids or URLs the coordinator lists after dedup), fetches each posting through the same adapters with the same manners, reads the description only from the field that system's skill establishes (three systems; the fourth is marked `unproven` and is not fetched), and writes a cache named and shaped like `fetch_jds.py`'s with the same completion gate, because `fetch_jds.py` cannot read a JSON posting or a harvest file. A `harvest.json` record now carries the harvest row of `skills/agent-contracts.md` under its own names (`comp` blank, `remote` and `live` `unknown` until the posting is read) beside the fields the fetch needs.

The shared check for personal text no longer refuses a quoted nav label or tagline, a numeral after a label word, a host beginning `me.`, or a phone-shaped run of digits inside a URL or id, and every `--detail` the harvester writes into a command is checked against it. The tests of a boundary guard, in all three test files, now run against a temp folder standing in for the repository: two of them wrote into the real tree when the guard they tested was broken. A mutation run over the scripts (one change at a time, 139 changes) leaves 2 unnoticed, both one of a pair of refusals that are each other's backup.

Everything was built and tested offline (`scripts/test_ats_boards.py` 87 tests, `scripts/test_ats_harvest.py` 75, `scripts/test_ats_fetch_postings.py` 21, all on stubbed HTTP); no board was contacted, so the field names read from a result row and marked `unproven` in the module, what a `total` does after the first page, and where one system nests its description are still to be confirmed on the first real run and recorded in that system's skill.

## 2026-11-25 — No documented board-map command leaves a map its own validator rejects

Three reviews of the restructured board map found the same thing from three sides: the tools and the validator had been hardened separately, so an ordinary, documented command could leave a map the validator then refused, or a change the log did not hold. Each such path is closed, and each has a test.

In `scripts/ats_probe.py`, a real non-answer (a refusal, a 404, a response that needs a browser; never a timeout or a certificate failure) from a `live` board now sets `board_status` back to `unverified`, because `live` means a search last answered; a mark made while a probe run is in flight wins (the probe re-reads the row under the lock and leaves alone one that was retired, hand-recorded or given other ids meanwhile); a forced probe of a retired board that still does not answer writes nothing; and an option the probe does not know is refused instead of ignored, so a mistyped `--dry-run` cannot become a real run.

In `scripts/ats_mark.py`, everything a filing writes is checked before anything is written (the company name, hosts, ids, the careers URL, one source per employer, one employer per board), an option the action does not use is refused, `recorded` is refused on a retired board and `live` on one that is not retired, a correction clears the confirmation that was about the wrong ids, `--board-id` picks between two boards that differ only there, the folder must already be a folder of working files (the data folder one level up is refused), and a mark is all or nothing: if any write fails, every file is put back as it was. An employer hand-filed as `unidentified` can now be placed later, with a `superseded` log line for the waiting row.

The log is now counted rather than consulted for presence: per employer and system, `identified` lines minus the lines that end a row must equal the rows in the file, and a move within one system logs the new board as `identified`, so a row deleted by hand is noticed after such a move and when an employer has two boards on one system (the existing 1,015 lines fit the rule unchanged; no line was rewritten). Log lines put the ids or verdict that were before the free-text detail, so a long detail cannot push them off the end, and text is trimmed after it is cut.

The shared check for personal text also catches a currency amount and more first-person wording, runs over the company, URL and id columns as well, and is described as what it is, a net and not proof. The validator checks the log's line endings, company and system name too; its tests now plant one fault at a time, rebuild the overviews, and assert that check's own message, where before most of them passed on the stale-overview message alone (a mutation run that removes one check at a time went from 1 of 29 removals noticed to 29 of 29; the suite went from 60 tests to 87).

Every board-map tool answers `--help` without doing anything else, `scripts/build_ats_index.py` takes an optional data folder so a copy can be rebuilt and refuses any other argument (it used to rewrite the real overviews whatever it was given), the folder lock no longer creates a folder and its file is ignored by git, and the README, the two skills that lacked the `board_status` filter, the sweep rule and the ripple map say what the code now does.

Left for a later decision: the log still names a board by host only, so it cannot say which of two boards on one host a line is about, and `recorded` still means two things (a hand-recorded verdict, and an employer the identifier could not place).

## 2026-11-25 — The board map keeps its history, and a board that disappears is marked, not deleted

The map exists to be swept, and three things made it fragile for that: one row mixed how a board was identified with whether a script can search it, so re-checking one overwrote the other (the evidence for 277 rows had to be reconstructed); a one-off fold deleted a verified board and nothing noticed; and a board that an employer switches off had nowhere to be recorded except a free-text note.

Each row now has three parts with separate writers: identity (`identified_on/by`, `confirmed_on/by`, never touched by the probe), board status (`board_status`: `live`, `unverified`, `retired`) and verdict (`browserless` plus `verdict_source`: `probe` or `recorded`). `scripts/ats_mark.py` is the route for everything a person, a browser pass or a sweep learns about one board (filed, corrected, moved, retired, live again, confirmed, refusing scripts, removed); a retired row stays in its file with its verdict cleared and is skipped, and bad input is refused without changing anything.

Every change of state adds a line to an append-only log, `ats_boards/data/log/observations.csv` (1,015 lines reconstructed from the existing rows and from the rows an earlier fold replaced; it records what kind of observer saw something, never who was looking). `scripts/validate_ats_boards.py` checks the whole map (columns, vocabularies, ids, duplicates, that each `yes` is earned, stale overviews, and through the log that no row or file has gone missing) and runs at every close. `scripts/ats_common.py` is the single definition of the columns, the vocabularies and which systems have an adapter; writes take a folder lock so a probe run and a mark cannot overwrite each other. 60 offline tests, including one that runs the validator after every kind of mark.

## 2026-11-25 — A browser pass placed every employer the script could not

The script left 203 rows unplaced and 76 boards whose tenant name did not match the employer, which a probe cannot vouch for. A browser pass over all of them (a posting's Apply link, board branding, a vendor-scoped web search checked against the vendor's own API, or a DNS alias; each row's `notes` say which) placed every one: no row is `unidentified` now. Four rows held another company's board or a wrong id and were corrected, seven rows were superseded by the system actually in use, two employers listed under two names are kept once, four list constituents the script could not try were added, and a Phenom front end gives way to the system behind it where that was found.

The 107 newly filed adapter-backed boards were probed once: 105 answered a search and a posting fetch. The map now holds 519 employers and 311 of them have a board confirmed searchable without a browser (60 of the first hundred, 251 of the S&P set); for a few that board is a regional or subsidiary one, which the row's notes say.

Boards a browser saw refuse a script, or whose `robots.txt` disallows scripts, are recorded as such in the row, and `scripts/ats_probe.py` now skips any hand-recorded row unless one is forced by name. The README gained what the pass taught: cheaper kinds of evidence, Workday hosts without a pod number, and the systems that still have no adapter.

## 2026-11-24 — A second published list, and a probe flag for new rows only

No openly licensed list of the Fortune 500 beyond its first hundred could be found (the available datasets carry no licence or are Fortune's own compilation), so the map continues with the S&P 500 constituents from Wikipedia (CC BY-SA 4.0) as a separate `sp500` source, holding only the constituents not already in the first hundred. 417 employers (428 rows, because some run two systems) were identified in nine parallel chunks of fifty and every adapter-backed row was probed once (199 rows, including 20 of the first hundred that had never been probed): 166 of the 417 are confirmed searchable without a browser and 181 rows are unplaced for a browser pass; the first hundred went from 29 to 49 confirmed.

Each filed row keeps how it was identified in `notes`, a `source` must be a safe file name, and a board that appeared under two company names was removed. `scripts/build_ats_index.py` now writes one overview per source (`fortune_500.csv`, `sp500.csv`), and `scripts/ats_probe.py` gained `--only-unchecked`, which probes just the rows with no check date so a batch of new rows does not re-contact boards that already have a verdict.

## 2026-11-24 — A script that identifies each employer's job-board system, in parallel

Identifying which system an employer runs was done one company at a time, by reading a careers page and, when that named nothing, by hand. `scripts/ats_identify.py` does it for a whole list from a homepage: careers link, careers page, one hop to the real jobs site when the careers page is only marketing, a Phenom search-results page, and one posting's Apply link. It is polite by construction (one request per host per interval, `robots.txt` honoured for every path including a redirect's target, a host that refuses twice left alone, a vendor's own pages never fetched, a certificate that will not verify recorded and never bypassed) and it files rows with no verdict, leaving proof to `ats_probe.py`.

It was tuned against the first fifty employers, whose answers were already known (`data/identify_validation.csv` records the result per company: 32 of the 40 a script can reasonably place were right, none wrongly placed, the rest weak or missed; in-house systems and employers that refuse a script are counted apart), then run unseen on the next fifty: 28 placed, 22 left for a browser (two of them only weakly identified). That second fifty added 52 rows (30 in system files, because two employers run two systems, and 22 `unidentified`); the map now covers the 100 largest companies, most rows `untested` or `unknown` until probed.

Reviewed three times; the reviews' findings (a vendor's pages were fetched, redirects skipped the pacing, a generic robots rule could override this agent's, vendor marketing hosts and substring domain matches could file a wrong system, and the README pointed a personal list at the public folder) are fixed and have offline tests in `scripts/test_ats_boards.py` (run it with `python3 -m unittest`; it makes no network calls).

## 2026-11-24 — A public map of which large employers' job boards a script can search

Sweeping a job board starts with knowing which system it runs and whether a script can read it without a browser; that had to be rediscovered per employer. `framework/ats_boards/` now holds that for the Fortune 500 employers: one working CSV per job-board system (`data/ats/<system>.csv`, what a sweep reads, so every board of one system is one file) and a single generated overview (`data/fortune_500.csv`: company, system, searchable without a browser, job count, last checked). `scripts/ats_probe.py` is the only writer of the answer columns: a board is `yes` only when an anonymous search AND a fetch of one real posting both worked that day, a refusal is recorded as `blocked` and never worked around, and the query is empty so no search term can reach a public file. `scripts/build_ats_index.py` regenerates the overview.

The first batch is the 50 largest companies taken in list order; 29 of them came back `yes` (22 Workday, 3 Oracle, 3 Eightfold, 1 Amazon). Thirteen employers the first page-fingerprint pass could not place were identified by following a posting's Apply link (nine of them in a browser, in under thirty minutes in total), which is the method the README now describes; one employer that runs two systems has a row in each file, and a `front_end` column keeps a marketing site apart from the system behind it.

The probe also records a TLS certificate that will not verify as `unknown` with the reason, never disabling verification, and the rest follow in steps. `scripts/leak_scan.py` gained a path-scoped exemption so employer names inside `ats_boards/data/` do not trip the employer-name check, with a control that proves figures, addresses and person names are still caught there.

## 2026-11-23 — The resume builder can export copyable per-field blocks

Application forms often ask for a job's title, company, start date, end date and description in separate boxes, and the plain-text paste export made the owner hand-split every role. A new lane format, `copy_blocks`, writes the paste export as markdown with one fenced code block per field, so a markdown preview offers a copy button on each. It inherits a lane's bullet orders and context lines like the text export, takes an optional `company` key per employer (so a name such as one with internal capitals keeps its case) and an optional top-level `volunteer_export` block that adds the volunteer role from the `community` items.

Two safeguards came with it: the LinkedIn character check now counts the whole pasted description in both paste exports (it had left the context line out), and the build warns if a quotation mark reaches the export, because some forms reject them. The export started in the instance's site hook and was promoted here the same day; the document output of the existing lanes is unchanged (checked byte for byte on the rendered document XML). The template, the contract's resume row and the end-of-build message describe it.

## 2026-11-20 — Stack ranks have a fixed table format, and the caveat column is required

The stack-rank skill described what a row carries but not what the table looks like, and a reply went out as a narrow table with no caveats; the owner had to ask again. The desktop app shows its expand button and side-scroll view only when a table overflows its width, and measured in use a table without caveats (about 150 characters per row) stayed narrow while rows of about 210 characters or more triggered the view.

The skill now has a table-format section: the rank goes out both as a table in the reply and as a file sent to the side panel so it can sit beside the owner's browser tabs; the columns are fixed (number, score, company, title, comp, resume, posting link, caveat); the caveat column is required for the mechanical reason above and is never padded; the resume column names the variant the lane calls for. The instance's presentation section points at it rather than restating it.

Follow-up in the same batch, from the three post-change reviews: the skill's "what a row carries" list now maps onto the fixed columns (level and lane ride in the Title cell; requirement and preference ratios in the Caveat cell), `search-apply-ritual.md` no longer asks for ratio columns the table does not have, the recorded incident was dropped from the skill (it lives here), and the width measurement is marked provisional.

## 2026-11-19 — A copy-and-paste bank for repeated application answers

Short-answer questions recur across applications ("why this company", the hardest project, how you stay current), and each answer had been drafted from scratch and lived only in a chat. In one day nine answers across six employers were drafted from scratch, several leaning on the same two stories with slightly different wording, so a later application could contradict an earlier one without anyone noticing.

The contract now describes an optional `private/data/answers/` folder: a `general.md` of form fields and one file per company, every answer in its own fenced block so a markdown preview offers a copy button (the first version, a single file of plain paragraphs, was replaced the same day because plain paragraphs cannot be copied with one click), each fact meant to trace to the experience summary or to an account the candidate gave, which the note on that answer states.

A review of twenty claims in the first version found six that went beyond the record, such as a count of failed payments and a claim of having built event-driven delivery, and they were corrected before the file was committed; the review is why the rule says to re-check new answers the same way. The generated data README flagged the file as "not in CONTRACT" as soon as it existed, which is how the missing contract row was caught. The cover-letter skill now says to check the bank before writing an answer, and the ripple map gained a row for a new file or folder at the root of the data folder, and the layout trees name the folder.

The general file started out holding more than the owner pastes (name parts, a formatted phone, the resume rule, a list of employer limits that would go stale); the owner cut it to the nine fields they use and the contract now says the owner decides what belongs there.

## 2026-11-18 — Board and ATS mechanics promoted; the sweep method written down

The mechanics of reading each job board and ATS (endpoints, data shapes, how
listings lie, what cannot be verified without a browser) now live in
`skills/boards/` and `skills/ats/`; an instance's same-named file is an overlay
holding only its own filters, results and decisions. Three method skills are new:
`sweep-pipeline.md`, `match-gap-scoring.md` (including the pay-tier early stop)
and `stack-rank-presentation.md`; `search-criteria.md` gained the rule for
converting an hourly rate to a salary comparison. The contract, bootstrap comment,
surface template and ripple map describe the overlay shape. A fourth review skill, `reviews/leak-triage.md`, is dispatched read-only when the leak scan reports hits; it classifies each as a common word, a technology or vendor, a real mention or an unnamed count and reports to the coordinator, who alone adds markers or stop words. Three single-employer
careers sites and the deprecated apply-form ATS skills were deliberately not promoted.

## 2026-11-18 — Public board skills carried one person's search results

The first promotion of board mechanics copied measured counts straight from the
instance: how many postings a query returned, how many were already tracked, how
many a run dropped, what one state's sweep found. They read as platform facts but
were a search's history, so the public skills disclosed how much work one person
had done and where. Those figures now live in the instance's `data/probe_logs/<name>.md`,
each overlay points there with a `Measurements:` line, the public files keep only the
lesson, and the standards review checks that any figure in a public board skill is a
platform fact. Dated capability tables and "never probed" status stay public because they
describe the platform.

## 2026-11-18 — Post-change review is now a codified step

Three review skills (`skills/reviews/standards.md`, `ripple.md`, `dogfood.md`)
let a fresh agent check a change in isolation: against the declared rules,
against the ripple map, and against the instance's own conventions. The audits
skill is the dispatcher (three agents in parallel, coordinator verifies and
fixes in the same batch), the maintenance skill's closing section points to it,
and `reviews` is a collapsed directory in the context map. Each reviewer writes its own report file, since the three run concurrently.

## 2026-11-18 — The linter learned to say true things, and a plain word broke the leak scan

New instances now also get `data/probe_logs/` from the installer, which the contract
row alone did not give them. <!-- covers: ae7b389 · backfilled 2026-11-18 -->

The leak scan broke the day after a batch of new company files landed. It derives
its patterns from the private company briefs, and two of the new names defeated its
generic-word guard: one employer whose entire name is a plain English word, and one whose name
starts with a token containing a digit, which the alphabetic-only filter dropped,
leaving a lone generic word as a pattern. Four
false hits in public files, and a scan that cries wolf on every close is a scan
nobody reads. Name parts with a digit now count, and a pattern that reduces to one
generic word is skipped.

The communication-logging skill was trimmed from 484 to 437 lines: dated anecdotes,
post-mortems and measured counts moved to a private history file, and the
applied-only boundary for company briefs now points at the template that owns it.
Every rule, field definition and parsed grammar stayed, and the scheduled-block
section was left untouched on purpose.

The skill linter gained four things, each traced to something that went wrong in a
single day. An `absent-refs` annotation lets a skill say a file is deliberately
missing, with the same guard as the moved-refs one: it errors the moment the file
exists. Five of the morning's eight lint errors had been exactly that kind of true
statement. A skill may declare its own size budget and reason, so a large skill warns
at its own number and prompts a conversation instead of growing past a global
limit nobody believes in. Board and ATS capability tables now warn at 60 days,
because two were months stale while the skills said to re-probe every sweep. And a
`--report` view prints dated-marker density without ever warning, since a date on
a learning is legitimate and a raw count would be noise.

The calendar renderer also stopped dropping hard dates it could not read: a bullet
whose bold run wraps onto a second line is now joined, and the bold and trailing
halves are both kept in the label.

## 2026-11-17 — The apply agent lost a race against the person it was built to help

The apply flow delegated form-filling to a browser agent that filled and
stopped, with the human reviewing on the live form. It was designed on the
assumption that the agent would be faster than a person typing. In real use the
owner found the opposite: delegated filling was significantly slower than
applying by hand, and it cost more, an agent's time and tokens plus a review
pass, to produce what a person does from the posting in a fraction of the time.
No timings were taken; the judgment is the owner's, from doing both. The owner
now applies personally.

Three framework skills still taught the agent as the default. Each now opens
with a deprecation note stating the finding and the new default: the
coordinator presents company, role, comp range and apply link, the human
applies, and the coordinator logs the resume and salary the human reports. The
old material stays for anyone who still wants browser-assisted filling, and
browser delegation for reading (harvest, fetch, liveness) is untouched.

The same session settled a rule that the long files had been breaking: a skill
holds what the task needs plus guards against tangents, learnings included, and
nothing else. State and history, meaning dated counts, probe logs and the story
of how a rule was found, belong in data files. The maintenance skill now states
the rule with a delete-it test, and treats a file growing past the size warning
as suspected of carrying history before the limit is questioned.

The resume builder is the other half of that story. The instance had been
improving its installed copy for months, hyperlinks, a margin that derives the
tab stop instead of hardcoding it, optional sections, and the framework copy had
fallen 247 diff lines behind, so a fresh install would have received the older
renderer. The drift check never saw it: it compared `scripts/` to `scripts/`,
and this file installs under `resume/`. The generic improvements are now in the
framework builder; website output, which targets one person's static site
generator, stays in the instance behind a small optional hook, a
`site_extension.py` the builder calls per lane if it exists. The drift check now
covers the builder's install path too.

Four more gaps from the same review are closed. The profile schema documented
about twenty fewer keys than the live profile used, so a new user would have met
those fields only by reading someone else's file; they are now in the contract and
the template with generic descriptions. The apply-agent notices spread from three
framework skills to every instance skill and reference doc that still describes
form-filling, and to the old apply-queue files, which are kept as history rather
than deleted. A new `data/probe_logs/` directory holds the dated probe history
that skills no longer carry. And the dead-reference check now scans the root docs
as well, because the instance README had been pointing at a skill dissolved weeks
earlier and nothing looked there. The contract also says the tracker, not a
per-sweep rank file, is the durable record of a sweep.

The maintenance skill itself had grown to 468 lines and drew the size warning, and
the instinct was to purge history from it. It held almost none, five dated
sentences. Its bulk was the 184-line ripple table, which is consulted after a
change, is generated verbatim into the context map every session, and needs to be
read in full only when someone edits it. It is now its own skill, and the
maintenance skill keeps the rules for where things belong, at 288 lines with a
pointer to the new file. The context-map generator reads the table from there.

A consistency, ripple and dogfood review of the whole repo found the same kind
of drift in smaller places, fixed in this change: the contact template lacked
the referral fields all 49 live records carry, and the channel field that 16 carry, and the contract had
no row for the generated referral map; the contact-index script was in use but
missing from the bootstrap copy list; the two root docs claimed a root `temp/`
was ignored when the scratch directory lives under `private/` and a root-level
one is deliberately left visible so a misplaced file shows up; and one
personal first name had reached a public skill, which the leak scan cannot
catch because it skips given names that are also plain words.

## 2026-11-05 — Half the network was a different asset, managed as if it were the same one

The contact records carried an employer and a relationship note, which is
enough to answer "who do I know" and not enough to answer "who can refer me,
and is that offer still available."

Reading thirty-two of them against that second question turned up a split
nobody had named. Some contacts are employees who can file an internal referral
at one employer — a one-shot favour, spent the moment it is used, and worth
nothing if that employer has no suitable opening. Others are agency recruiters
carrying a book of requisitions across many clients. Those are not spent at
all; they are activated, and they keep working in the background.

**More than half the network was the second kind**, and the files treated both
identically.

The distinction has teeth. A sweep of one agency's public board the day before
had found seven requisitions within two hundred miles and no software among
them — while a recruiter at that same agency's local office had described a
live role with a salary attached.

**The inventory that mattered was not on the
board.** For an internal referral the employer's public listings are the whole
opportunity; for an agency they are close to irrelevant.

So the contact schema gains three keys: what kind of help the person can give,
whether the offer is untouched, live, already spent, or dead because their
employer has nothing to point it at, and what using it costs them.

One thing is deliberately NOT in the schema: whether that employer has anything
open right now. It rots in days, and a stale answer that looks authoritative is
worse than no answer. That join belongs to a generated view, computed when
read.

The general shape: **a field that records what someone IS belongs in the
record; a field that records what their employer is DOING TODAY does not.**
Durability, not subject matter, decides where a fact lives.

## 2026-11-04 — Anything above the fold point was invisible to the tool that writes the log

The daily-log tool folds each day's working notes into the session log by
inserting before the first `## Session Notes` header, and archives old days by
scanning for that same header. Both operations start from the first conforming
heading and work down.

Nothing looks above it. A heading that does not match the pattern, sitting
higher in the file, is outside the reach of the folder and the archiver alike —
permanently, and with no error anywhere.

Two blocks were found sitting in that dead zone. One was a 97-line day's entry,
stranded for three weeks by a heading written in a near-miss format. The other
was 540 lines across eleven sections, dropped there while a correctly-placed
version of the same day already existed further down the file. Both were
recovered and verified by comparing line multisets before and after, so nothing
was lost, duplicated or invented in the repair.

Neither was written by the tool. Both were written by hand, which is why no
amount of care inside the folding code would have caught them, and why the
check has to look at the file rather than at the writer.

So: a warning at open and at close when any `## ` heading appears above the
first `## Session Notes`, naming each one. It is deliberately placed beside the
existing warning for a day's notes written to the wrong directory — the same
class of failure, where work lands somewhere nothing reads and the absence of
an error reads as success.

It would have fired every day for three weeks.

The general shape: **a tool that processes a file from an anchor cannot see what
sits above the anchor, and will never say so.** Every "insert before the first
X" has a region above X that is silently out of scope, and the only way that
region reports itself is a check written specifically to look there.

## 2026-11-03 — A script three skills referenced and the installer never copied

Adding a fetcher prompted a check nobody had run: compare what `bootstrap.py`
copies into a fresh instance against what is actually in `framework/scripts/`.

The new script was missing from the list, which was expected — it had just been
written. What was not expected is that `funnel_report.py` was missing too, and
has been.

**Three skills reference it by name.** It works perfectly in the
instance it was written in, because it was created there directly and never
needed installing.

That is the shape worth recording.

**A framework extracted from a living
instance cannot test its own installer by using it** — every gap of this kind
is invisible precisely where the work happens, and visible only on a machine
nobody is sitting at. The developed instance has the file; the fresh one gets a
skill pointing at nothing.

Both are now in the copy list, with a comment beside it saying to keep the list
in step with the directory and naming this failure as the reason.

Verified the way the gap should have been found in the first place: bootstrap
run into an empty throwaway instance, then assert both scripts are present.
That takes seconds and had never been done.

## 2026-11-03 — A partial harvest is not a small harvest

An ad-hoc loop fetched 339 job postings. 213 of them failed. It printed the
count and moved on, and the 126 that survived were analysed as though they were
the corpus.

They were 37% of it. Worse, the loop walked insertion order, so the survivors
clustered in whatever was fetched first — one search query's results — and the
frequency analysis built on them under-represented three whole title families.
Nothing in the output said any of this. The numbers looked like numbers.

**The gaps in a partial fetch are not random**, which is the entire problem. A
sample that is missing a third of its population at random is a smaller sample;
one that is missing a third correlated with how it was collected is a different
population wearing the first one's name.

Two defects produced it, and the second is worse.

The first was no retry. A bare `except` counted the failure and continued, so a
transient blip meant permanent loss for that URL. Re-probing six of the failures
an hour later returned 200 with full content in under a second each — the URLs
were fine the whole time.

The second was that the same bare `except` discarded the status code and the
exception type. So the cause was a guess, "rate limiting," and the guess then
shaped the proposed fix: exponential backoff, which is the remedy for a server
asking you to slow down, designed before anything had been measured.

**The
label was dropped when the probe contradicted it and the solution was kept
anyway** — which is how a remedy outlives the diagnosis that justified it.

So the fetcher now retries plainly and briefly, because transient is what was
actually measured, and there is deliberately no backoff curve. It records what
each attempt did to a failures file, and the documentation says to read that
file before changing the retry strategy rather than reaching for a reflex.

And it has a completion gate: below a required fetch rate it prints NOT
COMPLETE and exits non-zero, so a partial corpus cannot be handed downstream
looking whole. That is deliberately an exit code and not a warning. A warning
in a successful-looking run is a line nobody reads twice.

The general shape: **a process that can partially fail must report completeness
as a first-class result, not as a count the caller is trusted to check.** The
count was there the first time. It was `126` next to `213`, and it was read as
progress.

## 2026-11-03 — The ranking rule became a gate the moment a real row met it

Two commits had established that a scoring dimension ranks and never gates.
Gates are a separate register — requirements that are historical facts, the
location constraint, the comp floor — and a score was explicitly not allowed to
join it.

Then a synthetic row was fed through the backlog lister: strong on one
dimension, short on the other. It did not rank low.

**It disappeared.**

The lister takes a floor argument and shows what clears it. That floor was set
when there was one dimension, and a row now ranks on the minimum of the
dimensions it has — so a posting scoring 140 technical and 80 management ranks
at 80, falls under a floor of 100, and is filtered out entirely. The rule said
the score ranks; the implementation gated on it, through a threshold written
before the rule existed and never revisited.

That is the whole lesson.

**A policy about how a number is used lives in every
place the number is compared, not in the place it is defined.** Nothing in the
diff looked wrong — the ranking function was correct, the floor was unchanged,
and the interaction only appears when a row exercises both.

A row whose minimum falls under the floor now still surfaces if any single
dimension clears it, flagged SPLIT. It ranks at its weak dimension, which is
honest, and it stays visible, which is the rule. A row short on every dimension
is still excluded, because that is the floor doing its actual job.

The same pass found a second defect in the same function: the THIN flag, which
marks a posting naming too few requirements to trust its score, counted only
the technical set. A posting with two technical and three management
requirements is a five-requirement posting and was being flagged as thin.

Neither was found by reading. Both came from running five rows through the path
that actually runs, including one control that should NOT fire each flag —
which is the only way a flag's silence can be distinguished from a flag that
cannot fire at all.

## 2026-11-03 — A column that proxied for missing information, after the information arrived

`tech_named_reqs` counted how many of a posting's hard requirements named a
specific technology. It existed to answer a question the stored data could not:
is this score real, or is it high because the posting asks for almost nothing?
A requirement count alone could not tell those apart, so a second count stood
in — many requirements but few naming a technology meant words without
substance.

It was a good proxy. It is now a worse version of something stored directly.
Once the requirements themselves are in the row, "do these name technologies"
is a question you answer by looking, and the column measures one property of a
list that is sitting right there.

So it is removed from the schema, from the template, and from the two skills
that told writers to fill it. Nothing read it after the backlog lister was
migrated, which is the condition this was waiting on — the previous commit
dropped its one consumer, this one drops the column. An instance whose
historical rows still carry the values can leave them; nothing looks.

Worth separating the two halves, because only one of them was a mistake. The
proxy was the right call when it was made: it answered a real question with the
data available, and the alternative was leaving the question unanswerable. What
would have been wrong is keeping it afterward.

**A proxy earns its place by the
absence it covers, and stops earning it the moment that absence is filled** —
which is easy to miss, because a column that has been correct for months does
not announce the day it becomes redundant.

## 2026-11-03 — The first reader bent the rule that had just been written

The backlog lister ranks everything still unapplied by its score. Migrating it
to the two-dimension model was meant to be mechanical, and two things came out
of it that the design had not anticipated.

The first was a rule that could not be followed. The contract had just said
that any reader sorting on a score must show that dimension's requirement list
beside it. A requirement list does not fit on a summary line — four or five
items, each a sentence fragment — and a rule that cannot be obeyed gets ignored
instead. So the rule was softened the same day it met an implementation: show
the count in the summary, make the list reachable behind a flag. That is what
it was protecting anyway. Writing a rule and implementing it in the same change
is how you find out which one was wrong.

The second was the live output, which proved the previous change immediately.
The migrated lister prints a THIN flag when a posting names two or fewer hard
requirements, and an asterisk when a row holds a legacy count rather than a
list. The first screen of results was one employer, nine rows deep, every row
reading `2t*` and flagged THIN — the identical boilerplate requirement block
that had taken a hundred and eighty-three postings to notice, now visible as a
column of repeated digits before anything was read.

The ranking itself is `min()` of the dimensions a row actually has, so a row
short on one half cannot average its way up, and a row with only the original
dimension ranks exactly as it always did. The flag that used to guess at
vagueness — many requirements, few naming a technology — was dropped rather
than ported: it was a heuristic standing in for information nobody stored, and
the information is stored now.

## 2026-11-03 — The denominator was stored and the numerator was thrown away

Every scored row carried how many hard requirements a posting named. The rule
was sound and already written down: a score without its denominator is not
readable, because a vague posting scores high precisely by asking for little
that can be missed.

The count did that job and no more. It could say a score came from two
requirements. It could never say *which two*, and that is the part that decides
whether a score means anything.

What exposed it was an employer whose every posting shares one identical
boilerplate required block — degree, years, a language list. Every row read
`hard_reqs=2`, every hard-match percentage came out at 100%, and the scores
were therefore all equal and all meaningless. Noticing that took reading a
hundred and eighty-three postings. The lists would have shown it on the first
two rows, side by side, identical.

So the column now holds the requirements themselves, pipe-delimited, each one
prefixed matched or missed, one list per scoring dimension. The count is
derivable from the list, so it is no longer stored separately, and the column
that counted how many requirements named a specific technology is deprecated —
the list shows that directly.

Rows scored before the change keep their bare integer. They were deliberately
not backfilled: the requirements of a posting scored months ago are not
recoverable from a count, and reconstructing them would produce rows that look
informative and are not. A reader distinguishes an integer from a list
trivially and is told not to treat one as the other.

The general shape, which is the reason to write this down at all: **storing a
summary statistic and discarding what it summarised is a lossy decision made
once and paid for repeatedly.** The count was cheap and it was never the
expensive thing — the postings were already being read in full to produce it.

## 2026-11-03 — One score could not describe a role that asks for two different things

The tracker carried a single match score, `tech_fit`, computed as
`hard_match_pct + 0.5 × nice_match_pct` over a posting's requirements. It
worked for three months because every posting being scored was an individual
contributor role, where the requirements are one kind of thing.

Opening a management lane broke it immediately, and not in the way expected.
The assumption had been that management postings would need a different
scorer. They do not. **63% of the engineering-manager postings measured name
hands-on coding** *(refined to **59%** later the same day when the corpus was
completed — 126 postings had been analysed because 213 fetches silently failed;
the figure moved, the conclusion did not)*, and most name a stack — a
management posting is not
"management instead of technical", it is both at once. The same is true in
reverse: individual-contributor postings routinely ask for mentoring,
standards-setting and cross-team influence.

So the problem was never two scorers. It was one score being asked to describe
two independent requirement sets, with no way to say which half was short.

The first design proposed per-lane weights — blend the two dimensions, weight
by lane. Three things were wrong with it, and all three are worth recording
because each is a tempting mistake:

- **The weights were invented.** A constant with nothing behind it, silently
  deciding rankings.
- **It made the score depend on how the posting was found.** A posting
  reachable from two different searches would hold two different scores, which
  is incoherent — the posting does not know which query surfaced it.
- **It averaged away the information the dimensions existed to expose.** A
  role strong on one half and short on the other came out looking moderate on
  both.

The fix was not a better weight. It was noticing that "full match on the
requirements is viable" is a claim about *a requirement set* — so two sets need
two readings. One formula, applied twice. The bar applies to each dimension
independently. Ranking is `min()` of the dimensions present, which is selection
rather than blending: both numbers stay visible and no constant is invented.

Two rules travel with it.

**A dimension the posting does not ask about is N/A,
not zero** — so a history scored before the second dimension existed stays
comparable and needs no rescoring, because `min()` over one dimension is that
dimension. And **the score ranks, it never gates.** Gates are a separate
register: requirements that are historical facts a candidate cannot acquire,
location, the comp floor. A score-gate was drafted and cut — it would have been
the only one in the system, and it would have fired hardest on the dimension
with the thinnest data, since the management requirement set is stated far less
completely than the technical one.

The general shape: **a scoring dimension is a property of what is being
measured, not of how you went looking for it.** The moment the measurement
depends on the search, the same object can hold two values.

## 2026-11-03 — The schema counted the lanes, and the count was incidental

A search that runs two tracks — individual contributor and people leadership —
produced a contract that said so. The tracker's `lane` field was documented as
"`ic` or `pc` in the two-lane pattern," and the profile schema listed exactly
two keys by name.

Neither of those was a decision. They were a description of one instance,
written down as though it were structure.

The cost shows up the first time a search opens a third track. Here it was
first-line engineering management, which is neither of the existing two: it
carries management requirements the IC lane never scores, and a scope ceiling
the people-leadership lane does not have. Every file that enumerated the two
values became wrong on the same day, and nothing in the contract suggested the
list was meant to grow.

So `lanes` is now open-ended, keyed by whatever the instance names, with
optional room for a lane to declare its own ceiling, its own internal ordering,
and which resume it sends. The `lane` column is documented as taking whatever
`profile.yml` defines, with a warning attached: a reader that enumerates the
values instead of deriving them will go stale the next time this happens.

The general shape is worth naming, because a framework extracted from one
working instance is especially prone to it.

**A count that comes from the
instance is not part of the contract.** Two lanes, four boards, three resume
variants — each of those is a fact about one search, and writing it into the
schema turns a description into a constraint nobody chose.

## 2026-11-03 — A warning about a missing value outlived the value arriving

The contract described work authorization with two booleans: authorized to work,
and requires sponsorship. An application form does not ask either of those. It
asks for a status from a dropdown, and both booleans are consistent with several
of the options at once, so neither one answers it.

An assistant filling such a form has two bad choices. Guess a legal attestation
on someone's behalf, or leave a required field blank and ask. The instance
behind this framework chose to ask, which was right, and wrote a careful note
explaining that the profile recorded authorization *without naming a type*, so
inferring one would be an unverified guess.

The key was added to that profile the next day. The note was not.

Five more applications left the field blank and asked again, across seven weeks,
because each session inherited the warning rather than re-reading the file it
described. The warning was accurate for one day and then became a description of
a gap that no longer existed — and nothing about it looked stale, because a
caution against guessing reads as timeless even when its premise has expired.

So: `work_authorization_type` is contracted, with the reasoning attached to the
key rather than left in a session note. And the general shape is worth naming,
because this framework is built almost entirely out of written-down warnings.

**A
warning that something is absent is a claim about current state, not a
principle.** It has a shelf life, it expires silently when the absence is filled,
and the file it points at is the only thing that can retire it. Re-read, then
repeat it.

## 2026-11-02 — The completeness check could not reach the references nobody wrote down

Closing a thread has always owed an update to every file that mentioned it, and
the skill said so. What it did not say was how to find them.

A thread closed and the obvious three files were updated: its own company
brief, the tracker, and the open-threads queue. A `grep -rli` on the company
name then found two more, and both were inside *other* companies' briefs. One
justified how much effort a rival interview's assessment deserved on the
grounds that it "serves both" — an argument that had just become false. The
other ranked three threads by how far along each was, and the one that had died
was the furthest along and the best paying.

Neither is reachable by diligence. A checklist scoped to "this thread's files"
will never open another thread's brief, because nothing structural connects
them — the reference exists only inside somebody's reasoning about a different
decision. The failure is silent in the worst way: both files still read as
current, and both were load-bearing for a judgment call.

So the check now names the command rather than the intention. `grep -rli` takes
seconds, and it is the only step that finds a reference you did not write and
cannot remember. The same technique, on the same day, found a withdrawn claim
about a URL form sitting in a contact's record, where it would have told a
future session to send that person a link that resolves to someone else's job.

## 2026-10-30 — A load-bearing file the contract did not know existed

The contract's job is to say what `private/` must contain. A registry of
company → ATS → verified board token had been accumulating there for weeks,
and the contract had no row for it.

That is worse than a documentation gap, because of what the contract is FOR.
It is the file a fresh instance is rebuilt from, and the file an audit reads to
ask whether the private half still matches its own definition. A file that is
absent from it is a file the rebuild drops and the audit cannot miss — so the
thing most likely to be lost is whatever grew up after the contract was last
read, which is exactly the thing worth keeping.

**It had also become load-bearing while nobody was looking.** The registry is
what turns "sweep that board" from a discovery exercise into a lookup: the
token is already verified, so the work starts at the query instead of at the
hunt. Every entry in it is a board that can be swept on demand and has not
been, which makes a grown registry the densest reserve of unspent search an
instance holds — and it was documented nowhere the contract could see.

**Writing the row forced an ownership question that had been answered only by
habit.** Both the registry and a board's skill file describe the same board,
and that is the shape that quietly produces either two owners for one fact or
one file holding two. The split now stated in the row is the one practice had
already settled on: **the registry says where a board is, and
`skills/boards/<name>.md` says what goes wrong with it.** A token is a lookup
and belongs in a table that is appended to; a quirk is a lesson and belongs in
the file you read before working that board.

**A board earns a skill file by
being worked, not by being found** — so a row here is cheap and a skill file is
not, which is the property that keeps the registry worth appending to.

**The general rule, which is the only part worth copying:** a file that becomes
load-bearing between contract reads will not announce itself. Nothing fails, no
check fires, and the omission is only visible to someone asking "what is in
here that the contract does not mention?" — a question worth asking on the
cadence the contract is actually read, not the cadence it is edited.

## 2026-10-28 — A channel the schema cannot store is a channel the record silently drops

The logging skill already required every entry to name its channel, and already
said the ADDRESS belongs in frontmatter so a thread stays reachable later. It
named two fields for that: the profile URL and the email.

Then a lead arrived **by text**, from a contact whose record had no number to
text back. The entry could state the channel correctly and the file still could
not reach the person through it — which is precisely the failure that section
exists to prevent, arriving through the one channel it had no field for.

Contact records now carry `phone:` alongside `linkedin:` and `email:`. Nothing
parses it; it is there so the address has a home that is a field rather than a
sentence buried in a log entry.

**The control had to move with the schema, and that is the part worth copying.**
The leak scan carried universal patterns for money and email addresses, and none
for telephone numbers — so the new field would have introduced, on day one, a
class of personal data the public-half scan could not see. The scan now carries
a phone pattern, controlled in the same self-test as the others, and
deliberately narrow: it requires the punctuation a written number carries, so a
bare run of digits — an id, a timestamp, a row count — does not match. An
unpunctuated number is a known blind spot and is accepted, because widening it
would fire on every long integer in the repository, and a scan nobody reads is
the same failure as no scan.

**Adding a field that stores a new class of private data, without extending the
check that keeps private data out of the public half, is how a control quietly
stops covering what it is believed to cover.** The pattern was proved end to end
against planted numbers before the result was trusted, not merely asserted by
the regex matching its own probe.

## 2026-10-28 — A tool the framework names can become a company the search is working

The daily-log tool's docstring named the specific git client its author pushes
with. Harmless as documentation, and for months it was.

Then the leak scan — which derives its patterns from the private half rather
than from a typed list — started flagging it. Not because the sentence had
changed, but because **the private half had: that client's maker had become an
employer in the live search**, so its name was now a company name, and the
scan correctly found one sitting in a public file.

It was a false positive about the boundary and a true one about the writing.
The sentence did not need the brand at all; a public framework has no business
telling its readers which GUI someone else prefers. Generalizing it to "your own
git client" removed the finding and improved the line.

**The reusable part is the collision itself.** A leak scan derived from live
private data has a vocabulary that grows, so a public file that was clean when
written can start matching later without anyone touching it. That is the scan
working, not misfiring — but it means a finding on an old, unchanged line
deserves the question *what changed on the private side?* before it is dismissed
as noise. Dismissing it is how a scan everyone has learned to ignore stops
catching the real one.

## 2026-10-21 — A known human with no recorded employer is a referral you cannot see

*(Entry backfilled 2026-10-22 with the contract row it documents, which was
committed without one.)*

The contact records hold people the search is actively working. They are
expensive per person, so everyone else — the wider network, the people a
candidate simply knows — had no home at all, and the employer field that makes a
referral findable went unrecorded for all of them.

The gap showed up as soon as anyone tried to use it. Cross-referencing known
people against open, un-applied roles ran on nine of twenty-one contacts and
still surfaced one employer with roughly ten known humans against eight open
roles, as the strongest referral position in the dataset.

**Every unrecorded
employer was a result that join could not return.**

The contract now describes a roster file for exactly this: one row per person
with no contact record yet, carrying current employer, title, prior employers
with dates, and a relationship note the source platform cannot supply. It is
**authored rather than generated**, and deliberately **not** under the contacts
directory, because the index builder globs that directory and would render a
roster row as a junk contact in both the index and the calendar. A row graduates
to a real record when the person is actually engaged, and leaves the roster then,
so a name never sits in both places.

It is also the right home for the negative result. Someone job-seeking, between
roles, or outside the candidate's field is recorded as such, so a later pass
cannot mistake them for an unexplored door.

## 2026-10-22 — The log scaled an obligation to the outcome instead of to what it cost them

A contact forwarded a hiring post into the candidate's messages. The thread then
produced a reply from a vice president inside a day, and the record wrote that
result back into the favour, logging the outcome as owed to her on the reasoning
that an unreported result teaches a referrer to stop referring.

**That reasoning is correct and was applied to the wrong act.** It holds for
someone who puts a referral through an employer's internal system, or spends
public credibility vouching for you. A forwarded link costs the sender nothing.
The candidate's own description: *"a quick 'I'll send this to him,' not any
investment on her part."*

**The tell was in the file already.** The entry said "she did a favour and is
owed nothing" and then invented an obligation in the following clause. When a
record contradicts itself in one breath, the hedge is usually the error.

This is not a tidiness problem.

**A manufactured obligation becomes a queued
message and eventually an unnecessary touch on someone's inbox** — precisely the
cost that referral etiquette exists to prevent, so inventing one is not the safe
direction to err in. The skill now asks what the act cost the other person, not
what it produced, and states that the candidate's own account of a favour
outranks any inference drawn from how well it worked.

## 2026-10-22 — A log that says "followed up" cannot say whether you can follow up again

`communication-logging.md` required the date, the result, the direction of who
owes what, and the next step.

**It never required the CHANNEL**, and two threads
broke on that in a single audit.

One contact read 2nd degree on the professional network and so looked like a
cold name on a referral list. He had asked for and received both resumes months
earlier — **the whole relationship ran on email** and the network invite was
never the channel at all. The degree was measuring something nobody used. A
second, live recruiter thread had no email recorded and no messaging path,
because she had arrived through an inbound credit-gated message; nothing in the
record said so, so "wait for her reply" read as a choice when it was the only
option available.

**The channel is what says whether a thread can be picked up**, and the options
are not interchangeable: a first-degree message is free and unlimited, a
credit-gated one is rationed monthly, a connection request may never be
accepted, and an email bypasses the platform entirely. The skill now requires
one clause naming where each communication happened, and requires capturing the
profile URL and the email address **at the moment they appear in a message
header** rather than when someone finally needs them.

**The rejected alternative was a connection-degree field**, which is what the
audit originally proposed. It was turned down for the right reason: degree
changes the instant an invite is accepted, so a stored copy is a mirror that
rots, and **profile URL plus email plus a channel-bearing log answer every
question degree was standing in for** without needing a re-check cadence. The
kit already deletes mirrors on sight; this is that rule applied to a field that
had not been written yet.

## 2026-10-20 — The leak scan failed on the two states every new user starts in

Written and verified against a populated instance, the scan exited non-zero on a
fresh clone and on a freshly bootstrapped one — because it derived zero name
patterns and treated that as a broken control.

**Both are states every new user
passes through**, and the same blind spot that had already produced three
defects in the generators that morning.

The distinction it was missing: **an instance with no private data has nothing
that could leak**, so zero name patterns is the correct answer there. What must
never pass is the inverse — private data present and patterns empty, which means
derivation broke and a clean result describes a public half the scan never
examined. That now hard-fails and says why.

**The figure and address checks are universal and run either way**, because a
hard-coded salary can be written into a framework file on day one, before any
private data exists. Verified by planting one on a fresh clone and watching it
report.

All three paths were proved rather than reasoned about: clean exits 0, findings
exit 1, broken derivation exits 2, and a real name planted in a public file is
still caught on the populated instance.

**The rule written four commits earlier
— a zero is not an answer until the check has proved it can fire — applied to
the check that enforces it.**

## 2026-10-20 — Five checks returned zero, and every zero was read as good news

A day of moving files produced a pattern worth naming.

**Every check that can
report "nothing found" can also report it because the check is broken, and the
two are identical in the output.** Five times in one session:

a shell silently declined to split an unquoted list, so a loop over twenty
search terms ran once against the whole string; a glob matched nothing and
aborted its loop before the first iteration, printing zeros for every term; a
case-sensitive match missed an uppercased heading and looked like content lost
in a split; phrase searches spanned a line break, twice, each looking like a
deleted block; and a name scan derived only from contact records passed a
planted real surname, because that person was named in a company brief instead.

**None of them errored. All of them reassured.**

Two fixes, and the second matters more than the first. The rule — *a zero is not
an answer until the check has proved it can fire* — is written down with its
five examples. And the highest-stakes check in the kit stopped being an ad-hoc
grep: **the public/private leak scan is now a script whose patterns are DERIVED
from the private half** (employer names from brief filenames, people from both
contact records and the `###` headings inside briefs' contacts sections,
personal values from the profile) **and which refuses to print a clean result
unless a known-positive control matched first.**

It caught two real leaks in its own first hour, both written by its author: a
real salary band in its docstring, and a real employer and a real contact used
as illustrative examples in a public comment.

**A scan that cannot catch its own
author is not a scan.**

It also had the exact failure it exists to prevent: a planted real surname
sailed through a clean run because the patterns came only from contact records,
and sixty-one people in this instance are named in company briefs with no record
of their own. That gap was found by planting the name — which is the rule the
same commit writes down.

Separately, the same sweep found an installed script that had drifted from its
canonical framework copy, pointing at a ledger that had been moved hours
earlier.

**That is the second installed-copy drift in one day**, both missed by
a ripple rule that has said "re-copy after an upstream change" for weeks. A rule
missed twice in a day by the person who wrote it is a rule that needs a check,
so the linter now diffs every installed copy against its source. The conclusion
generalises: **the answer to a rule that keeps being missed is not a clearer
rule.**

## 2026-10-20 — A rule that broke itself in the commit that added it

<!-- covers: 56556f8 · backfilled 2026-10-20 -->

Adding the method-travels placement test to the maintenance skill put that file
at 451 lines against the 450-line advisory it applies to every other skill.

**A
rule about keeping files loadable, breaking the limit in the act of being
written.**

Tightened by three lines rather than left as a warning created in the same batch
that created the rule. It is a small thing, recorded because the alternative —
one warning, permanently, on the file everyone loads before changing anything —
is exactly how an advisory stops being read.

## 2026-10-20 — A second test: method travels, research about one employer does not

Decomposing a 728-line call-prep skill turned up a section that passed the
skill-vs-data test and was still in the wrong place. Its question bank held two
things at once: a list of likely questions sourced from third-party guides for
ONE employer, and a rubric for what a senior loop is actually scoring.

**Both
are method — nobody but the reader executes either** — so the first test said
leave them.

The second test separates them. The rubric travels to every interview there will
ever be. The question list is research about one company's hiring process, it
belongs in that company's brief beside everything else known about them, and it
goes stale the moment that thread closes.

**The tell is a proper noun in a
rule:** when a sentence of method cannot be written without naming a specific
employer, board or platform, it is usually research wearing method's clothes.

The costs differ, which is why it matters. Method that travels is loaded often
and should be short and durable. Research about one employer is loaded once, by
one reader, at one moment — and sitting in a skill it charges every unrelated
reader and nobody updates it when that company's process changes.

The same decomposition found a STAR story written into a skill, four sections
along from where that was being looked for, and a spent one-off exception
occupying half of a gate rule that is read on every scoring run.

**Three
different wrong-file problems in one afternoon, each invisible until something
forced a read of the file as a whole.**

## 2026-10-20 — The maintenance skill outgrew its own size rule

Four ripple entries added in one day pushed the framework-maintenance skill from
392 lines to 492, past the advisory the linter applies to every skill: an agent
that loads this pays for all of it.

**The obvious split was the wrong one.** The ripple map is 183 of those lines
and the biggest single section, but the skill's `Load when` is dominated by
"changing the system itself" — which always needs the ripple map. Splitting it
out would have produced two files that are always loaded together plus a pointer
to follow, which is worse than one file.

**Size is not a concern boundary.**

The audits are. The same `Load when` has a third clause — "auditing whether the
docs still match reality" — and that is a different MOMENT: this file is read
WHILE changing something, the audits are read AFTER. Mid-edit lookups were
paying for seventy-seven lines they never used. 492 → 424, under the line, on a
boundary the file's own trigger already described.

**The moved section contains `Splitting a file safely`, so it governed its own
move**, which is as good a test as it will ever get. Line accounting balanced
(492 − 78 + 10 = 424). Destination verified live by distinctive phrase, where
one apparent miss turned out to be a grep spanning a line break rather than lost
content — the procedure's own warning that counting is not enough, demonstrated
on itself. Seams read, inbound references re-pointed, leak scan run per moved
section rather than once at the end.

Also fixed: a board skill whose `Load when` ran four lines because it carried
both a trigger AND a disambiguation ("not for this other company's reqs"). The
warning asks whether a long trigger is one concern or two; it was two. The
disambiguation moved to the body, where it is now longer and more useful than it
was when compressed into a trigger line.

## 2026-10-20 — Bootstrapping a brand-new instance found three defects in an hour-old build

Everything had been exercised against the working instance, which has
twenty-one contact records, sixty company briefs and a year of accumulated
state.

**Nothing had been run against an empty one**, and a public framework's
entire purpose is working for someone who has none of that. Three defects, all
invisible from inside a populated repo:

**The calendar was never written when no contact records existed.** Its four
sources are the Scheduled blocks of contact records AND company briefs, the
open-items hard dates, and the ritual stamps — only one of those needs a
contact file. But the generator returned early on "no contacts found" before
reaching the calendar, so an instance running a search purely through job
boards, or any instance on its first day, got no calendar at all.

**The conformance check told every new user that five things were missing.**
Most of what the contract documents is created ON DEMAND — an outreach queue
when there is outreach, a story bank when there are stories — and reporting
those as absent makes a correct installation look broken on first run. What a
fresh instance should contain is already defined by the bootstrap script's own
lists, so the check reads them rather than guessing; one source of truth, and
it follows automatically when bootstrap changes.

**The shipped session-init template had no `Load when:` header**, so the very
first generator run of a new instance emitted a warning about the only file
that loads every session. That is the first thing a new user sees.

And a fourth, caught while fixing the second: a loop variable named `d`
shadowed the data directory also named `d`, so the generator crashed on write.
**It was written, read back, and committed-ready before being run** — which is
the whole argument for the rule added earlier today, now paying for itself the
same afternoon.

## 2026-10-20 — Waiting is a decision, and the index called it indecision

Fixing `next_action: NONE` cleared one contact out of the to-do list and left
the larger version of the same mistake in place. Sixteen contacts sat under
NEEDS A DECISION OR AN ACTION; **six of them read "Wait — she owes the JD and a
band" or its equivalent.** Those are not undecided. The decision was made and it
was to wait, and the record already said so in a field the generator never
read: `owed_by: them`.

A to-do list that is two-thirds things you cannot act on is a list that gets
skimmed, which is the exact failure this index was built to prevent.

So it reports three states rather than two: **due** (a date is set), **needs a
decision** (nobody owes the next move and none is scheduled), and **waiting on
them** (their move, decided). Sixteen became six.

**The waiting section still shows elapsed days, and still judges nothing.** That
is deliberate and the script's own docstring already required it — pacing is a
fact about a relationship, not about a category. Waiting is a decision that goes
stale, so the threads age in view until a person looks at the number and
decides; what the index must not do is pick the interval.

The split immediately exposed a data problem it cannot fix: four contacts sit in
the waiting section at 78 to 91 days with a `next_action` reading "decide
whether to check in".

**The record says they owe the move while the action says
the candidate does.** At three months that is not waiting, it is a dropped
thread wearing the wrong label — and it was invisible while everything shared
one bucket.

## 2026-10-20 — The index printed the convention and then ignored it

Writing a real contact record found it. A community peer had delivered what he
offered, was thanked, and was owed nothing back, so his record said
`owed_by: nobody` and `next_action: NONE — he delivered what he offered`. The
index listed him under NEEDS A DECISION OR AN ACTION anyway.

**The same view prints the rule it was breaking**, three lines below the list:
"a contact with no next-action date is NOT at rest — it is undecided.
Deliberate inaction is recorded as `next_action: NONE` with its reason." The
generator treated any non-empty next-action without a date as undecided, so the
documented way to record a decision was reported as a failure to make one.

That is the worst shape a view can take: it teaches a convention, the person
follows it, and the view punishes them for it. A list that cries wolf about a
thread deliberately set down is a list that gets skimmed, and the whole reason
this index exists is that nine warm introductions once went unworked because
nobody could see the list as a list.

Found only by writing a record that used the convention — not by reading the
generator, which had looked correct through several passes over it the same day.

## 2026-10-20 — Fourteen commits, four features, ten repairs

A day's commit log, read back: four features shipped, and ten of the fourteen
commits were repairs to the commit immediately before. Every repair came from
RUNNING the thing. Not one came from re-reading the diff.

The three that cost most were invisible to review by construction. A template
shipped with a worked example still inside its schema block, so copying it the
way its own header instructs wrote a fabricated meeting into a real calendar
under a real person's name — **the one view built to be trusted about
commitments was the easiest place to inject one nobody made.** A conformance
check ran at every session close with its output captured and discarded, which
made it an assertion nobody read. A generator crashed the instant it was pointed
at a directory outside the repository.

So the ripple map gains a commit-ordering rule: **anything executable — a
script, a template that gets copied, a schema a parser reads — is exercised
BEFORE the commit, not after.** Run it against the real directory and a
throwaway one. Copy the template and look at what the copy produces. Feed the
parser a malformed line and confirm it reports rather than drops.

It also records a failure mode found the same day: **a test that exercises a
nearby path proves nothing.** One repair was first verified by invoking a
command that never calls the code under test, and it passed. The companion rule
is to prove a check works by breaking it on purpose — if deleting the thing it
guards produces no error, the check is decoration.

This is not an argument for fewer commits. The commit remains the recovery point
and the checkpoint still runs constantly. It is about which commit the dogfood
pass lands in: before it, the history records what was built; after it, the
history records what was nearly built and then fixed.

## 2026-10-20 — Annotate the record instead of exempting the directory

Twenty-six references in write-once records pointed at a file that had been
dissolved. Rewriting them was wrong — a dated stack rank saying it was scored
against a file that existed that day is telling the truth about that day — so
the two directories were exempted from the reference check wholesale.

**That fix was lazy in a way worth naming: a blanket exemption does not just
spare the old references, it hides every future one.** Those directories take
new files continuously, and a genuinely broken pointer written tomorrow would
have gone unreported forever.

The exemption is replaced by an annotation. A record that cites a path which has
since moved carries a block below its title:

    <!-- moved-refs
      skills/search_criteria.md -> skills/search-constraints.md (dissolved 2026-10-06)
    -->

**The body is never touched** — only metadata is appended, so the write-once
guarantee holds — and the check treats an annotated path as resolved. The record
stays honest about its own date AND remains checkable for anything new.

**The annotation is itself verified.** Its right-hand side must exist, or the
check reports that the annotation has rotted. A note claiming a file moved
somewhere it is not would be worse than the dead reference it was written to
explain, and this kit has removed enough rotted mirrors to assume that one left
unchecked would eventually become one.

Eleven records annotated; the linter is clean, and both the rot check and the
resolution were verified by breaking them on purpose.

## 2026-10-20 — The dissolved skill lost nothing, and the check said otherwise

A skill dissolved into five successors on 2026-10-06 left 38 dead references
behind. Following two of them suggested content had been dropped: a glyph
corruption that turned up intact under a new heading, and an alignment register
— an employer ethical-screening rating with an explicit avoid list — that
appeared to exist nowhere.

**That second conclusion was wrong, and the way it was reached is the lesson.**
The search used the words the REFERRING file chose — "Alignment register",
"avoid list" — rather than the words the content itself used. The whole section
had moved to the successor covering hard constraints, verbatim, and that
successor's own routing header says it handles "rating a company's alignment".
Searching for a pointer's vocabulary instead of a document's own vocabulary
finds nothing and looks like absence.

Recovered properly, from git rather than from a stray backup, the deleted file
ran 2168 lines across 34 sections. A phrase-level survival audit against the
successors found exactly one orphan: a fill-in template with no content in it.
**The decomposition was clean.** Every dead reference was a stale pointer, not a
hole.

Twelve live pointers — company briefs and a platform inventory — were repointed
individually, each to the successor verified to hold the content it cites:
constraints, gap scoring, two ATS cards, a board card, form mechanics. Guessing
a single destination for all twelve would have been wrong for five of them.

The remaining twenty-six sit in the two write-once directories, and those are
now exempt from the reference check for the reason CONTRACT already gives: they
are "written once and referenced later, never updated in place". A dated stack
rank that says it was scored against a file which existed that day is making a
true claim about that day. Repointing it would assert it had been scored against
something that did not yet exist.

## 2026-10-20 — The reference checker never looked at the data layer

A reference check was folded into the skill linter on 2026-10-06. It scans
`framework/skills/` and `private/skills/` and nothing else — and data files hold
as many cross-references as skills do.

**The check went in on the same day a
skill was dissolved into five successors, and could not see a single one of the
pointers that dissolution left behind.** They sat dead for fourteen days.

Reorganising two directory trees in one session made that gap expensive. Across
both moves, **thirty-seven references broke and were repaired**: twelve whose
`../` prefix was correct one level up and wrong after the move, and the rest
pointing at paths that no longer existed — in live company briefs, the
open-items file, the outreach queue, an assessment card, and the dashboard's own
predecessor path.

The linter now scans the data layer too, with two rules the first version
needed:

**Chronological records are exempt.** A dated log entry naming a path is a claim
about what was true that day; rewriting it to satisfy a checker makes the log
lie about its own history. Where such an entry should still be navigable, the
convention is a link whose TEXT is the historical path and whose TARGET is the
current one — forty-five were converted that way.

**Link text is not a reference.** That convention immediately broke the checker,
which read the backticked historical path inside the link and reported it dead.
A checker that flags the exact pattern introduced to satisfy it is worse than no
checker, because the noise buries the real findings.

**And the dead references turned out to be a probe for something worse than
dead links.** Two topics referenced through the dissolved skill — a
Private-Use-Area glyph corruption, and an alignment register with an explicit
employer avoid-list — were checked against every successor. The first survived
intact under a different heading.

**The second exists nowhere in the
repository.** A live company brief still says that register governs an open
ethical question and "has not been run against this company yet", pointing at a
mechanism that no longer exists. A broken link is cheap; a decomposition that
quietly dropped content is not, and nothing but following the links would have
found it.

## 2026-10-20 — A check whose result nobody sees

The data layer's conformance check ran at every session close and printed
nothing. Its output was captured along with the other index rebuilds, because
those are routine and a line per rebuild is noise — but this one is not a
rebuild, it is an assertion about whether the data layer matches its contract,
and **an assertion whose result is discarded is not a check.** It would have
found an undocumented file on the day it appeared and said nothing until someone
happened to open the generated README and read to the bottom.

It now prints only when there is a gap, and only the gap. Verified both
directions: a probe file produces the warning, and removing it produces silence.

**The first test of this was itself worthless and had to be redone.** It ran the
status command, which does not invoke the refresh at all, so it proved only that
nothing crashed. Testing the path that actually runs — rather than a nearby one
that is easier to invoke — is the difference between a passing test and a tested
behaviour.

## 2026-10-20 — The index that checks itself against the contract

The data layer's README was hand-written, and it was a second description of
what CONTRACT already defines: what each directory holds and what must exist.
Two descriptions of one fact is the mirror this kit keeps paying to remove, and
writing it by hand also made it a template problem — a fresh instance would
either ship a copy to edit or get nothing.

It is generated instead, and **the descriptions are EXTRACTED from CONTRACT's
own rows rather than re-encoded**, the same way the context map lifts the ripple
section verbatim. CONTRACT stays the single place a directory's purpose is
defined, and a framework-level script means a fresh instance gets the file
without a template to keep in sync.

**Generating it bought a conformance check a hand-written file could never
perform**, and the check found seven gaps on its first run: an archive directory
and five root files with no row in CONTRACT at all, plus the dashboard directory
itself — documented only through its children. All seven are now documented.

Two defects in the generator, both found by reading its first output rather than
trusting it.

**A directory with no row of its own silently inherited a child
file's description**: the dashboard was reported as "GENERATED from
job_tracker.csv", which is true of one file inside it and false of the
directory. A generated index that produces a plausible wrong answer is worse
than one that reports a gap, so a directory is now matched only by a row for the
directory. And the README reported ITSELF as missing from disk, because it was
excluded from the scan and then compared against it.

## 2026-10-20 — A data layer where generated output buries live state

Moving the rendered views into their own directory fixed the symptom and left
the cause. The data layer still held forty-odd loose files, and the ten that are
read most sessions — what is open, who is owed, the narrative log — sat
alphabetically among thirty that are written once and never touched again.

**A
directory nobody can browse is a directory nobody browses**, and this one gets
browsed from a phone in the evening, which is the least forgiving reading
environment there is.

The split is by LIFECYCLE rather than by topic, because topic does not predict
growth:

- **`sweeps/`** takes procedurally generated search output — per-sweep stack
  ranks, apply queues, the effort ledger and its archive. This pile grows
  without bound by process, every sweep, forever.
- **`analysis/`** takes dated one-off studies — comp analyses, lane
  explorations, runway math, interview-day records, proposals. These accumulate
  by decision rather than by process, but they accumulate.
- **The root keeps only live state**: read most sessions, few enough not to bury
  each other.

The directory gained a `README.md` that describes **the layout and not the
contents** — where a new file goes, never what is currently there. A file list
would mirror the filesystem, and `ls` already answers that.

**The skill linter found two stale references that three separate greps had
missed**, and then two more after the first fix. The greps missed them because
the same path appears with different prefixes and quoting across skills
(`../data/`, `../../data/`, backticked, templated with a placeholder), and a
pattern tuned to one form silently returns nothing for the others.

**A reference
checker that resolves paths finds what a text search cannot**, and the only
honest loop is to run it, fix, and run it again until it is clean rather than to
declare the scan complete.

## 2026-10-20 — Every view the candidate reads now lives in one directory

Committing a view makes it reachable. It does not make it findable. The
instance's data layer holds forty-odd loose files — a dozen dated stack-rank
analyses, lane explorations, superseded proposals — and the current rendered
views sat among them in alphabetical order, the calendar filed between a browser
proposal and a comp-band analysis. On a laptop that is untidy. On a phone, which
is where the search actually gets read in the evening, it is the difference
between a view existing and a view being used.

They move to `data/dashboard/`: calendar, contact index, funnel report,
application history.

**A web view renders `README.md` on opening a directory**,
so that folder now greets its reader with a menu rather than a listing — and
that README is GENERATED BY SCANNING THE DIRECTORY, never from a list. A
hand-kept index of generated files is a mirror of a filesystem, and this kit has
already paid for that mistake twice.

**The contact index moved from the ephemeral directory, which reverses a call
made earlier the same day.** It was built as the assistant's working reference —
the people equivalent of the skills map — and that framing was right about its
purpose and wrong about its audience. A thing can be a working reference and
also worth reading directly. Its header now names both readers.

Three defects surfaced while wiring it, two of them pre-existing:

**The installed copy of the daily-log tool had drifted ahead of its canonical
framework source** and nobody noticed, because edits had been going to the copy
that runs rather than the copy that is authoritative. The whole
contact-index-and-calendar wiring existed only downstream. Re-synced, and the
direction is now the documented one.

**A list of framework-only scripts in the instance manual was wrong in both
directions** — it named a script as having no local copy when one existed, and
omitted five that genuinely had none, including the one building the views the
startup checklist tells you to read. It is deleted rather than corrected:
where a script lives is derivable with one `ls`, and the ripple map already
forbids writing script lists into documents. This is the third such list this
kit has had to remove.

**And the new index generator crashed when pointed outside the repository**, on
a path-relativisation that assumed its output always lived inside. Found by
running it against a throwaway directory, which is also how the empty-directory
case got exercised at all.

## 2026-10-20 — Four generated views, and not one of them said who it was for

Every generated view in the kit carried a header explaining how it was built
and warning against editing it.

**Not one named its reader.** That omission is
what put a calendar built for phone-reading into a gitignored directory, and
then — once the mistake was visible — nearly moved a view that belongs there
out of it, on the reasoning that the two were the same kind of thing. They are
not, and nothing written down distinguished them.

The rule they imply, now stated in the contract and in the ripple map: **where a
generated view is written is decided by who reads it.** A view the assistant
reads to orient itself — what skills exist, who the search knows — belongs in
the ephemeral directory. It is rebuilt every session, worthless the moment it is
stale, and committing it buys a daily diff nobody opens. A view the candidate
reads belongs in the committed data layer, because the search gets checked from
a phone when the machine is off.

**Each view now states its audience in its own first line**, so the next one has
to answer the question before it can be written. "Put it with the other
generated files" is a decision about audience wearing the clothes of a decision
about tidiness, and it is only obvious in hindsight which one it was.

## 2026-10-20 — A view that exists only on the machine that rendered it

The calendar was written to the instance's `temp/` directory, alongside the
other generated views, because that is where generated views had always gone.
`temp/` is gitignored.

**So the one view built to answer "what is coming" was
the one view that could not be read anywhere except the machine that produced
it** — and the search it serves is checked from a phone, through a web view of
the repository, in the evening when that machine is off.

The precedent for the fix was already in the instance: the generated
application history is rendered from the tracker, carries a do-not-hand-edit
header, and is COMMITTED. The calendar now sits beside it in the data layer. It
changes on every render — the stamp moves, the overdue counts increment — which
produces a diff a day, and that is the intended behaviour for a dated snapshot
rather than noise to suppress.

**The move broke every internal link, and in the quietest possible way.** The
links were written as `../data/companies/<name>.md`, correct from `temp/` and
wrong from `data/`. A broken relative link does not fail — it renders as a link
that goes nowhere, which is worse in a web view than in a terminal because the
reader is one tap away and gets a 404 instead of a brief. Links are now computed
relative to the output file's own directory, and all nine were verified to
resolve before the move was committed.

**The general rule this exposes: where a generated file is WRITTEN is part of
its contract, not an implementation detail.** A view's location determines who
can read it, and "put it with the other generated files" is a decision about
audience disguised as a decision about tidiness.

## 2026-10-20 — A tool's chore is not a person's task, and the calendar conflated them

The calendar's first real render flagged a conflict between a 10:30 call and
"next weekly review" on the same Friday. The weekly review is run and stamped by
the daily-log tool at that day's close.

**It was never the candidate's task, it
occupies no time, and it cannot collide with anything** — but it sat in the same
list as a booked call, under a warning symbol.

Two separate defects, and the second was worse.

**The conflict flag counted every kind equally.** Only `SCREEN`, `PANEL`,
`CALL`, `INTERVIEW` and `ONSITE` represent a slot another person is holding; a
reminder, a published report, a deadline and a self-imposed follow-up all fit
around a day rather than competing for it. A flag that fires on those teaches
the reader to ignore it, which costs more than the flag was ever worth.

**And the ritual line was a hand-written mirror of arithmetic.** `rituals.yml`
already carries `anchor: friday` and a `last_run` stamp, and the tool computes
dueness from them. A prose line saying "next weekly review is Friday" restates a
computed fact and is wrong the first week nobody edits it — the exact mirror
this kit's rules forbid, introduced the same morning by reformatting that line
so the parser would read it instead of deleting it.

**Making a mirror
machine-readable is not the same as removing it.**

The calendar now computes ritual dates from the stamp file and renders them in a
trailing section marked as the tooling's own, so "where is every dated thing"
still has one answer while nothing a tool does appears as something owed.

**`next_contact` also reaches the calendar now.** A self-imposed follow-up is a
dated item the candidate owns, and splitting owned dates across two views
defeats the purpose of having one.

## 2026-10-20 — The checkpoint that runs constantly was the one that did not re-render

The fix for a stale rendered view was a line in a skill telling the assistant to
re-run the generator after editing a source. That is the weakest kind of
trigger: a rule someone has to remember in the middle of doing something else.

The daily-log tool already refreshed the generated views at `open` and when
picking up a cross-harness handoff — but not at `close`, which is the
checkpoint command run many times a day, immediately after the edits that would
have invalidated them. Moving the refresh there bounds the staleness window to
one checkpoint instead of one day, and it needed one line.

**Partial regeneration was considered and rejected on measurement.** A full
render across every contact record and company brief in a working instance
takes 30ms. Incremental update would have bought nothing and cost the one
property that makes a generated view trustworthy: a partly-updated calendar
mixes old and new state, which is worse than a wholly stale one because nothing
about it looks wrong.

## 2026-10-20 — A rendered view is only current until someone edits its source

The calendar renders at session start, which is correct for reading it and
wrong for the case it was built for. Someone moves a meeting, the block line is
corrected in the same edit as the log — and the view keeps showing the old day,
under a generation stamp that makes it look current, until the next open.

**A
stale view that announces its own freshness is worse than no view**, and
rescheduling is the single most likely thing to produce one.

The skill now says to re-run the generator after editing a block mid-session.
It costs under a second.

The same pass found the instance's screen-prep skill still sending every new
due-date to the open-items file, which stopped being true the moment thread
dates moved into blocks.

**That is the second stale pointer this narrowing has
produced**, after the completeness check, and both were found by grepping for
the old destination rather than by reading the diff — which is the argument for
the ripple map entry carrying a grep target rather than a file list.

## 2026-10-20 — The template shipped a fake meeting, and the calendar believed it

Dogfooding the schedule block the same day it landed: copying
`templates/contact_record.md` the way its own header says to produces a file
whose block already contains a worked example. The renderer read it and the
calendar showed a commitment named "Full Name" with a stage-three assessment
against a company that has no thread.

**The one view built to be trusted about
what is committed was the easiest place in the system to inject something that
was never agreed.**

Both templates now keep their examples INSIDE the HTML comment and ship the
block empty. Verified by copying each template into the live data directories
and confirming zero calendar rows, which is the only form of this check that
proves anything.

Three smaller corrections from the same pass. The CONTRACT row described the
open-items source as "the undated-items section" when the parser reads lines
that LEAD with a bold date from the hard-dates section — wrong in both the name
and the direction. The completeness check still asked whether that section was
right after a date changed, which stopped being true the moment thread dates
moved into blocks. And the routing table's "both" for a recruiter about a
requisition is a rule for READING; applied to the block it would put one date in
two files, so the block section now says where the single copy goes.

**`NOTE` is documented as synthesized rather than authored.** The renderer emits
it for the handful of dates that belong to no person and no company; a reader
finding one in the calendar and no `NOTE` in the grammar would reasonably
conclude the grammar was incomplete.

## 2026-10-20 — A hiring loop is a list, and the schedule field was a scalar

A contact record carried one `next_contact` date. That is enough for a thread
where the next event is a single call, and it silently fails the moment a real
process starts: a four-stage interview round with an assessment deadline running
beside it has no honest representation in one field. The soonest date hides the
rest, rescheduling one leg rewrites the field another leg owns, and a deadline
has no counterparty slot at all.

**Three different kinds of date — a commitment
someone else is holding, a deadline that expires, and a follow-up you imposed on
yourself — were collapsed into one, and the collapse is what lost them.**

**The obvious fix was to nest a list in the frontmatter, and it does not work.**
The parsers here are hand-rolled on purpose, splitting each line on its first
colon so that a public framework does not acquire a dependency for fifteen lines
of parsing. Probing one with a list showed three failures in four lines: the
undated item vanished (no colon to split on), a `08:30` timestamp became a key
named `- 2026-11-04 08`, and the list key itself read as present-but-empty —
which several readers treat as MEANINGFUL.

**A fully booked schedule parsed as
nothing scheduled**, which is the worst available direction to fail in, and all
of it silent.

So the schedule became a `## Scheduled` body block with a line grammar
(`- <WHEN> | <KIND> | <WHO> | <NOTE>`) on whichever file is primary — the
company brief when a loop spans several people, the contact record for a
one-to-one. `next_contact` narrowed to mean only the self-imposed follow-up.
**`<WHEN>` accepts `TBD`**, because a stage that is real but unscheduled is the
one most likely to be forgotten and a scalar cannot represent it at all.

`build_contact_index.py` gained a second output, `calendar.md`: overdue first,
then this week, then upcoming, then the undated-but-sequenced stages that a
chronological view has nowhere to put.

**A line that does not match the grammar
is printed under `DIDN'T PARSE` rather than dropped** — the property the
frontmatter could not offer, and the whole reason the schedule is a body block.
One script with two outputs rather than two scripts, because two parsers reading
one schema is a mirror waiting to disagree.

**The ripple check found a collision before the schema landed, which is the part
worth recording.** The communication skill's fan-out table already assigned "a
date created or killed" to the open-items file's hard-dates section. A
`## Scheduled` block holding the same fact would have created a second owner for
it — the one-owner rule violated by the change meant to strengthen it. That
section narrowed in the same batch to dates belonging to no person and no
company, and the company-brief template's claim that the open-items file owns
"what is owed and when" narrowed with it.

That collision was only found by grepping for it, because **the ripple map had
no entry for a data-file schema** — it covered tracker columns and the resume
content keys, but nothing for frontmatter keys or body blocks in the
hand-written markdown records. That entry now exists, and it says to grep the
ownership tables for THE FACT rather than the filename, since a filename search
finds nothing when the conflict is about meaning.

## 2026-10-20 — Three ways to get a message wrong by not reading the file first

The skill for logging a communication had a fan-out, an ownership rule and a
follow-up rule, and assumed the thing being logged was already understood. One
day produced three failures that all came from writing before reading.

**A contact offered roles on her own project, unposted.** The reply discussed a
different, posted role found on the company's site. She corrected it politely
and repeated the offer — and that second offer then sat unanswered for six days.
Re-reading her actual message before replying would have cost ten seconds.

**An existing record had a contact's employer right.** A later session
researched him from scratch, found stale third-party profiles that disagreed,
and overwrote the correct entry with a wrong one. It was corrected by the person
who knew. The existing file was the better source and was never opened.

**And a thread closed by someone who had already been thanked**, whose stated
etiquette is no follow-up push, very nearly acquired a logged action owed to
him. That is the mirror image of the failure that cost a six-month contract
earlier the same month: one direction invents a wait, the other invents a debt,
and both come from writing without reading.

So the skill now opens by saying which file is primary for a given
communication and to load it **before replying and before logging**. The
frontmatter is the cheap read — who owed whom, when they were last spoken to,
what was supposed to happen next — and is usually enough. The log is for when
the message is ambiguous, cold, or surprising.

It also says what writing in light of that means.

**If the new entry agrees with
the file, do not restate it.** If it contradicts, say so explicitly and date the
thing being superseded, because a silent overwrite destroys the provenance that
makes a record worth trusting and leaves the next reader unable to tell a
correction from a disagreement. And if the direction of who-owes-whom changed,
the summary changes in the same edit as the log — **a file whose log says one
thing while its header says another is arguing with itself, and the header is
what gets read.**


## 2026-10-20 — The index nobody was told to read

The project's own three closing audits, run end to end against the whole
repository rather than against the day's diff.

**Audit 2 passed clean.** Every script is named in at least one task-time
skill, which is the check that stops tooling from being discoverable only in
setup documentation.

**Audit 1 found two directories that existed, held real content, and appeared
in no contract.** Both had been created the same week — one for per-contact
records, one for per-platform assessment cards. The coarse directory trees in
the human-readable docs were fine, because they draw `data/` as a single line;
the gap was in the file-by-file table that is supposed to say what each thing is
for, and in the bootstrap script, which would not have created either directory
for anyone cloning the kit.

**Audit 3 found the one that matters, and it is the audit that asks about
readers rather than files.** A contact index had been built, wired into session
start, documented in a contract, described in a template and written up in a
changelog entry. It is generated every morning and prints a line saying where it
is.

**And no skill told anyone to read it** — including the always-loaded
session manual, which is the one file whose entire job is saying what happens at
the start of a session.

That is the repository's own documented failure mode, reproduced exactly: a
session generates an index, prints one line, and forgets it exists. The skill
map has a counter-measure for this, a deliberate "READ IT" in the session
banner, written after that failure was measured once.

**The new index was given
the generator and not the instruction.**

The session manual now says to read it, and says why in the terms that make it
expensive to skip: the funnel shows the people channel is where advances come
from, so a stale contact list is a cost rather than an untidiness. It also
carries the distinction the index is built on — a contact with no next date is
**undecided, not at rest**, and deliberate inaction is recorded as such.

**Three audits, three different kinds of finding: a file that was wrong, files
that were undocumented, and an artifact with no reader.** Only the first kind is
visible to tooling.


## 2026-10-20 — The audit found two names where no name may ever appear

A day of structural work ended with the owner asking whether any of it upheld
the project's own standards. Running the checks found that it mostly did, and
that the two most serious rules had both been broken quietly.

**A personal name had reached two framework files.** The public half of this
repository exists on one promise: that someone could clone it without ever
seeing a name, a salary figure, or a company from the original search. Both
breaches were in worked examples — a line of narrative in a skill and a sentence
in a template — written while explaining how something should be recorded.

**The
boundary does not bend for illustrations.** Both were replaced with "the
candidate", and a scan of every framework file and root document now comes back
clean.

**And the ripple map had been ignored on three counts.** It says a new directory
touches the contract and the bootstrap script, and that a new script must be
named in the skill that governs its moment. A directory had been created, filled
with twenty files, indexed by a new generator, wired into session start,
documented in a template, described in a changelog entry — and the contract did
not mention it, the bootstrap script would not have created it for anyone
cloning the kit, and the skill that depends on the index never named the script
that builds it.

**Every structural check had passed throughout.** The skill linter was clean,
the changelog check reported no uncovered commits, and the new tooling ran
correctly.

**None of them can see a missing entry in a contract, and none of
them can see a name inside a sentence about something else.** This is the same
shape as the earlier finding that a correct rule behind the wrong trigger is
invisible to tooling: the automated checks verify what is written, not what is
absent.

The cheap lesson is to run the audit. The expensive one is that the audit only
works if it is run against the standards rather than against the diff — the diff
looked fine.


## 2026-10-20 — Nine warm introductions, three months, nobody could see the list

A funnel review found the shape of the search had been misread for months.
Nine advances, seven of them sourced by a person, against roughly 180 board
applications producing two. The people channel was not a supplement. It was the
channel.

Then the owner asked whether contacts should be tracked separately from
companies, and the answer turned out to be sitting in the record already. A
recruiter had handed over **nine personal introductions** on a single day in
July, each vouched for by name. Three months later: one had produced an
application, and the thread that followed became one of those nine advances.
The other eight had not been touched.

**One of them had held a call, offered to
send roles weekly whether or not they fit, and said to text him directly** —
and that invitation had gone eighty-five days unanswered.

**Nothing about this was a discipline failure. The list had never been
visible as a list.** The names lived in a row of a queue file, inside a table,
inside a section about something else. Nobody could ask "who do I know, and who
has gone quiet" without grepping, so nobody asked.

So contacts get their own records, and the rule for where one lives is a single
question: **does this person's value survive if the company goes away?** A
hiring manager is the company and belongs in its brief. An agency recruiter
spans employers. A college friend has no company at all. The first stays put;
the other two were homeless and now are not.

**Referral provenance is recorded at both ends**, so a hub's yield is visible
without anyone maintaining a tally — the difference between "I met nine
recruiters once" and "this person is personally responsible for two of my nine
advances."

An index is generated from the files at session start, and two decisions in it
matter more than the rest.

**Elapsed time is computed, never stored.** The first draft of these records
wrote "85 days ago" into the file. That number is wrong tomorrow and misleading
next month. Files carry a date; the index does the arithmetic.

**And a date mentioned in prose is not a schedule.** An early version read
"retirement recommended 2026-10-02" and reported it as a deadline, inventing
three due dates nobody had set. A next-action date must open the field or it is
history, not a plan.

**The records carry YAML frontmatter, and the reason is narrower than
convention.** These files are parsed more often than they are read — an index
walks every one of them at session start, while a person opens one occasionally
before a call. That is the shape frontmatter suits. Skills deliberately do not
get it: an agent loads a skill in full, mid-task, and metadata at the top is
noise it pays for every time.

**It is parsed with fifteen lines of standard library rather than a YAML
dependency.** The frontmatter is flat key/value scalars by contract, and a
public framework someone clones should not acquire a package to read it.

**A key present with an empty value is meaningful and is not the same as a
missing key.** `next_contact:` with nothing after it means no date has been
set, which is reported as undecided.

**Each record also carries a contact log, newest first**, so the current state
sits beside the frontmatter that summarises it. This deliberately contradicts
the company-brief rule that forbids dated sections, and the exception is
narrow: a company brief is state because its history lives in the session log,
but **a contact's history IS their state** — that someone offered a weekly
cadence in July is not background, it is the live fact — and the session log
is indexed by date, not by person. The guard is that the frontmatter and the
top log entry are updated in the same edit, because a summary drifting from its
own log is the same failure as a mirror drifting from its source, and the
mirror is what gets believed.

The index leads with what needs a decision rather than what is oldest, and
treats a contact with no next-action date as **undecided rather than at rest** —
because those look identical from the outside and are opposite in meaning.
Deliberate inaction is recorded with its reason, which is what stops a later
session inventing a chase nobody wanted.


## 2026-10-20 — The rule was right, and it was behind a trigger that never fired

Two threads went wrong in one week in the same way. A recruiter answered every
outstanding question in a single message, which moved the ball squarely back to
the candidate — and the file whose entire job is tracking who owes whom still
read "awaiting his answer, nothing owed." It stayed that way for three weeks.
Every review that consulted it saw a thread correctly waiting on someone else.
The role was filled before anyone looked again. Separately, two applications
advanced to live interview stages, got full tracker entries and company briefs,
and were never added to the file that is read first at every session. Nobody
noticed until the owner asked whether the index was complete.

**Neither was a missing rule.** The procedure — update the brief, the open-items
file, any new date, and the tracker, in the same edit — was already written
down, correctly, and had been for months.

**It was written in the skill for preparing and debriefing a CALL.** And almost
nothing that changes the state of a search is a call. The week's state changes
arrived as rejection emails, a recruiter's text, a scheduling invite, four
LinkedIn messages and a message sent outbound. None of them load a skill whose
trigger is "a phone screen or recruiter call is scheduled or might happen." The
guidance was correct, current, and sitting behind a door that the relevant
events never knock on.

So the fan-out moved into a skill of its own, triggered by the thing that
actually happens: **a communication lands or goes out.** That is also the
sentence the owner says out loud at the start of half these sessions — "I have
some comms to log" — which had no procedure attached to it at all.

The skill carries one rule that is worth more than the checklist.

**After every
communication, say which of three things is now true: they owe us, we owe them,
or nobody owes anybody.** The third has to be written down, because a thread at
rest that is not recorded as at rest reads as waiting on the other party
forever. The inverse error is equally real — a contact who already replied is
owed nothing, and recording that is what stops a future session surfacing them
as overdue.

It also says that **outbound counts**. A message sent is a state change, and it
is the transition most often lost, because sending feels like the end of the
task.

**It also names one owner per fact, because a five-file fan-out is five chances
to write the same paragraph five times.** The files hold different SLICES of one
event, not the same slice repeated: the role facts belong to the application
record, the relationship facts to the contact record, and the fast-scanned state
files get a line and a link rather than a story.

**The test is one question —
would deleting this sentence from here lose anything that cannot be recovered
from its owner?** If not, it is a second competing source rather than a mirror,
and the stale copy is the one that gets believed, because it lives in the file
everyone opens first.

The common hard case is a single communication that is both — a recruiter
relaying a decline is news about a requisition and news about a person at the
same time.

**Split it rather than telling it twice**, and have each half link to
the other. This was written after the author produced exactly that duplication
on the day the rule was drafted, with the same decline narrative appearing in
four files; three of them were trimmed to pointers afterwards.

It also requires that anything left pending gets a **date, a condition, and a
stated action if nothing arrives** — written where dated things are already read
at the start of every session, not only in a record that is opened one row at a
time. An unfinished thread with no date on it is indistinguishable, a month
later, from one that is over.

**What it deliberately does not do is set the interval.** There is no table of
how long to wait by contact type, because the correct interval is a fact about
the relationship rather than the category. A recruiter who asked not to be
chased, a contact who is travelling, a hiring manager who named their own
timeline, and a thread where the other party has already done more than their
share are identical to a rule and completely different to a person. A rule
firing on all of them produces nagging, which costs more than the thing it was
protecting. The requirement is only that the decision is made and written, not
that it is made a particular way.

And **choosing not to follow up is itself a decision that gets recorded**, with
its reason — otherwise a later session reads the silence as an oversight and
schedules a chase nobody wanted. That protects the relationship from the system.

The tracking skill, whose trigger does fire on a status change, now points at
it. The call skill keeps the call-specific half and defers the general rule,
with a line saying why: a call is one kind of communication, and most are not
calls.


## 2026-10-19 — Same shape, different executor, different home

Two automated coding assessments had failed on two platforms, and both results
had been filed under one heading: timed assessments are the weak point. That
heading was hiding the useful part.

**The failures had nothing in common.** On one platform a step that did not
compile scored zero rather than partial credit, so the work never reached the
tests at all, while time went into polishing an earlier step that was already
passing half its cases. On the other, the code compiled, ran, and returned the
right answer on everything the candidate had thought of — and scored badly on
hidden edge cases, with time left on the clock and a corner-case checklist
unspent.

**The two platforms reward opposite behaviour.** One says ship something that
builds for every step and let the later steps subsume the earlier ones. The
other says do not submit when it works, submit when the checklist is spent. A
single "timed assessments" section can hold one of those rules and is actively
wrong on the other platform. So they were split per platform — and only for
platforms with measured history. A third appeared in the record but had never
produced a graded result, only a scheduling link; writing guidance for it would
have meant inventing advice and giving it the standing of advice paid for in
failed assessments.

**Then the split was filed in the wrong half of the repository, and that is the
part worth recording.** The per-platform notes went into skills, beside the
directories for job boards and ATS vendors. They had a clean loading trigger,
they were addressed by name exactly as those are, they carried real measured
findings, and they passed every structural check. The owner read them and said
they felt like data.

**He was right, and the test that catches it is not "does this have a trigger"
but "who executes it."** A skill is something the assistant does — an agent
loads it mid-task and acts. Data is something the person reads. The board and
ATS directories really are skills: an agent loads a board file while sweeping
and an ATS file while filling a form. An assessment file is shaped identically
and is read by a human on their way into a room the assistant cannot enter.
**Nobody but the candidate ever opens it, because no agent sits a coding
assessment.**

The maintenance skill now carries that test, because every structural check the
repository owns had passed. Lint was clean, the header contract held, the
routing resolved.

**Nothing mechanical can distinguish a file an agent loads
from a file a human loads; only the question of who acts can.**

There is a practical cost to getting it wrong, which is the reason to ask early:
a misfiled file drags routing machinery behind it. This one had already been
added to the context map's collapse list, and that had to be reverted.


## 2026-10-06 — Line accounting says content moved; it does not say anyone can read it

A file split balanced perfectly. What left the source matched what arrived,
section by section, and the check passed. Hours later, at end of day, three
blocks of real methodology turned up in a scratch directory — extracted during
the split and never routed anywhere a reader loads.

**They had counted as accounted-for because they had moved somewhere.** That is
the flaw: an arithmetic check confirms content is not lost, and says nothing
about whether it is reachable. Somewhere is not somewhere a reader will ever
load.

The maintenance skill now carries a split procedure rather than a single
arithmetic step: account for the lines, **then grep a distinctive phrase from
each moved block and confirm it resolves to a file a role actually loads**, then
read the seams, because a mechanical split cuts paragraphs in half and leaves
orphaned sentences whose antecedent is now in another file — that happened twice
in one day and no line count can see it. Re-point inbound references in the same
batch, and re-run the leak scan per moved section rather than once at the end.

The guidance had existed, which is the second half of the lesson. It was written
in a dated planning document that will be archived, not in the skill that
governs splits — so it was correct, current, and in the wrong place to ever be
read again.


## 2026-10-06 — A field that reads back correctly and still fails to submit

Verifying a background form fill by reading the value back is the rule, because
a screenshot cannot be trusted and a tool reporting success cannot either. A run
of eight real applications found the case where reading back is not enough.

On one ATS, four of four forms accepted a programmatic value into a custom
select widget. The widget displayed the chosen option. Reading the field back
returned the correct value. The form still flagged it as required and empty at
submit, until the human re-selected it by hand.

**Nothing available to the agent
could detect this** — only an actual submit attempt reveals it, and the agent
never submits.

So the rule gains its exception: where a vendor is known to behave this way,
fill the field anyway, because it saves the human the choosing, and report it as
needing re-selection **regardless of what it reads back**. Treat it as unfilled.

The contrast is the useful part, and it is why vendor behaviour lives in
per-vendor files rather than in the cross-vendor rules. On a different ATS the
same session filled two forms entirely from hidden tabs — button pairs,
typeaheads, text — with nothing flagged at submit. Same technique, opposite
outcome, and the only difference is the vendor.

The same run set a limit on pipelining. A browser handles one interaction at a
time, so a fill agent works one step ahead of the human and no further: prepare
one tab, start the next only when they take over the prepared one. Three
parallel fill agents happened to complete cleanly on the day the rule was set,
which is a near miss rather than a licence. Agents holding no browser — fetching,
scoring — still fan out freely.


## 2026-10-06 — A third closing audit, for readers rather than files

Two audits closed every maintenance batch: do the docs match the filesystem,
and is every script named at the moment it runs. Both passed on a day when
three roles could not have done their jobs.

They passed because both ask whether the FILES are right. Neither asks what any
particular reader ends up holding, and that turns out to be a different
question — the failures all looked the same, a rule present in the repo and
absent from the one role that performs it.

The third audit traces a role instead: write down what it must produce, list
what it loads, close that list transitively against each skill's declared
dependencies, and then answer the question no parser can — given only this,
could this reader produce that? Two further checks ride along, because closing
a list transitively surfaces them: documents that disagree about who does a
step, and roles that are expensive by accident rather than for a reason.

**It is deliberately not a script.** The mechanical half could be automated and
would have caught the worst defect, but the load lists are prose in a table and
making them machine-readable means either fragile parsing or a second source of
truth about the same thing. The note says to build the check the day those
lists become structured for some other reason, and not before — the half that
matters is the judgment, and automating around it would produce a check that
passes while a reader still cannot work.


## 2026-10-06 — A role inherits its skills' dependencies, or the declaration is decoration

Tracing every role's load list, not just one, found that the contract table was
naming skills without naming what those skills declare they need.

The worst case was scoring. Its skill opens by naming an experience record as
its verified backbone, **and documents a real under-scoring caused by that
record's absence** — agents marked genuine, already-written-down experience as
unmatched because the evidence pack handed to them was short. The load list said
"contracts and the scoring skill" and named none of the six things that skill
declares. It rebuilt the documented failure structurally, in the one place that
failure is written down.

So the rule is now stated outright: **a role that loads a skill loads that
skill's `Depends on:` set too.** Otherwise the header is decoration.

Closing the list transitively immediately exposed a disagreement the two
documents had been hiding from each other. The scoring skill's first step is to
deduplicate against the application tracker. The delegated flow deduplicates in
the coordinator, before any scoring agent is launched. Following the dependency
honestly meant every scoring agent loading 700+ lines of tracker to repeat work
already done — so the skill now scopes that step to the case it was written for,
scoring without a sweep in front of it, and the flow's coordinator keeps the
job.

Two more gaps from the same trace. The check comparing a posting as the board
showed it against the same posting on the employer's own system lived in the
coordinator's file, while the agent that performs it loads a different one — it
was being asked to return a verdict whose rule it could not read. And the role
that fills application forms had no access to the skill deciding which resume
variant to attach.

**What generalises: every other check here asks whether the FILES are correct.
Tracing a role asks whether a READER can work, and those are different
questions.** All the structural checks passed while three roles were missing
inputs they could not function without.


## 2026-10-06 — Trace a role's load list before trusting the decomposition

Structural checks all passed — every skill had a valid header, every reference
resolved, every file was the planned size. Then tracing what one ROLE actually
loads found a defect none of them could see.

The harvest role's load list named the contracts, the browser rules, the
constraints and the board's own file. It did not name the skill holding the
rule that a board's title vocabulary must be mapped before a query is narrowed
— that rule lived with board PRIORITY, which is the coordinator's question, not
the harvester's.

**The first real sweep would have queried a board with a single
keyword against titles that may not use that word**, which is the exact failure
the vocabulary rule exists to prevent, reintroduced by filing the rule under the
wrong reader.

So that file split again, by reader: which board to sweep and in what order
stays with the coordinator; how to construct the query for whichever board was
chosen goes to the agent running the sweep. The load table names it, with the
reason, so the next person does not quietly drop it as redundant.

A second gap in the same trace: the board's own file carried its filters and its
fetch capability but not its scale or its marginal yield — that a shallow
re-sweep of page one is mostly re-reading rows already tracked, measured at 18
of 26 companies on one pass. An agent deciding how deep to go needs that, and it
was sitting in an archive.

**The lesson is about the checks, not the files.** Structure, references, size
and headers can all be correct while a role is unable to do its job, because
every one of those asks whether the FILES are right and none of them asks
whether the READER has what it needs. Tracing one role end to end costs a few
minutes and is the only check here that found anything.


## 2026-10-06 — Codify the changelog rule, and name who it is written for

The rule had been enforced by intention, which is how nine of fourteen
framework-touching commits came to carry no entry. It is now written down in
the maintenance skill and checked by a script that runs at close.

**Trivial changes are exempt, but the exemption has to be claimed.** A rename, a
typo, a path fix: `[no-changelog: <reason>]` in the commit message. Claimed
exemptions are counted and printed rather than hidden, because an exemption
nobody has to state becomes the default excuse. If the mechanism changed it is
not trivial, however small the diff.

**The audience is now stated, because it changes what an entry should contain.**
This repo is a portfolio piece as much as a working system, and the reader of
this file is someone who was not there, does not have it checked out, and is
reading this page on its own. A commit message is not a substitute and neither
is a diff they do not have.

Which gives three rules the entries here now follow. Name the problem and what
it cost, not only the fix — "nine of fourteen commits had no entry, and the
misses skewed toward fixes" teaches more than "improved changelog coverage."
Keep the numbers, because they are what make an entry credible rather than
decorative, and they survive anonymisation: one of twenty-one requisitions, 2.2K
tokens against 149K, 0 for 12. And do not polish the failures out — **a record
containing only successes reads as marketing and teaches nobody anything.** The
entries above that say a first attempt was wrong, and why, are the ones worth
having.

The same section records how to rebuild an entry when one is missing: the full
commit body first, the session log second — that is the recovery people reach
for last and it is where the missing measurement usually is — and the diff last,
because it says what changed and never why. If none of them yield a reason,
write a short honest entry or none at all, since a thin entry stops the next
person looking further.


## 2026-10-06 — A late entry should be visible as late

Backfilling six missing changelog entries left the audit unable to tell the
difference between a commit that shipped with its entry and one patched up
afterwards — it asked only "did this commit touch the changelog", so every
backfilled commit still read as a miss while the content was in fact present.

A backfilled entry now cites the commits it covers, in an HTML comment:
invisible in rendered Markdown, greppable in source. The checker treats a
commit as covered if it touched the changelog OR if an entry cites its hash,
and it verifies the hash resolves — two ways to be covered is also a second way
to be wrong, and a typo would otherwise read as covered forever.

**The two kinds are counted separately on purpose, but the reason took two
wrong guesses to pin down, and the correction is the useful part.**

First guess: a backfilled entry necessarily loses the reasoning. Wrong — some
of them lost nothing. Second guess: the lossy one came from another author's
commit. Also wrong, or at least not the cause. Measuring the commit bodies
settled it: the entries that survived backfilling came from bodies of 200–425
words, and the one that came out thin came from a body of **41**.

**An entry inherits its commit body's richness.** Authorship was a coincidence
of which commit happened to be terse. So the lever is not when the entry gets
written — it is whether the commit body carries the mechanism and the numbers,
because that is what anyone writing the entry later will have.

And when a body IS thin, the recovery is the session log rather than the diff.
The thin entry here was missing the measurement that gave the change its whole
point, and that measurement was sitting in the day's log the whole time.

Running it also found four more uncovered commits, including one whose change
was already described in a neighbouring entry but never cited — mentioned in
prose is not the same as claimed, and the citation is what makes the difference
checkable.

**The check has a start date, because chasing history is the wrong instinct.**
Widening the window showed gaps running back weeks. Filling them would mean
reconstructing dozens of entries from diffs alone, producing text that LOOKS
like a record while carrying none of the reasoning that makes one worth
keeping — and a thin entry is worse than an honest absence, because it stops
anyone looking further. Commits before the rule was written are reported as
predating it and do not fail the check.


## 2026-10-06 — The changelog rule was too narrow, and skipped the changes that mattered most

An audit found nine of fourteen framework-touching commits carried no entry
here. The ripple map was the cause: it said *a new skill owes a changelog line
if public*, and most of those commits added no skill at all. It now says any
public change owes one, in the same commit.

The selection pattern underneath is worth recording, because it will recur. The
entries that got written were for changes that felt architecturally large — a
new measurement, a new column, a file reorganisation. The ones skipped were the
fixes and follow-ups: a recorder that claimed rows it had not found, a tactic
measured and found not to work, a tool that fails silently in a background tab.

**Those are the entries with the most transferable content.** A reorganisation
is visible in the tree; a silent failure mode is not, and it is exactly what
someone rebuilds this from scratch to rediscover. The filter should be "would
someone otherwise relearn this the hard way", not "is this a big change".

Backfilling them was possible but strictly worse than writing at the time. An
entry reconstructed from a diff carries what changed; an entry written at the
decision carries why the alternative was rejected, and that half does not
survive the week.


## 2026-10-06 — Split by reader, not by topic

Two skills had grown past the point where a reader could load only what they
needed, and the cut that works is not the obvious one.

The sweep runbook carried the browser-delegation mechanics: how to read a page
without screenshotting it, how to fill a form in a background tab, what to
batch. Splitting that out by TOPIC would have taken the whole section with it
and left the runbook without its trigger — a coordinator would read the steps
and never learn to delegate at all, which is precisely how an earlier
delegation rule sat unread in a long file for two months. Splitting by READER
keeps the decision where it is made and moves only the mechanics to the agent
that executes them.

The same file also carried the question of whether a board earns a place in the
rotation at all. That is a different moment with a different reader — asked
rarely, where the runbook is read constantly — so it is now its own skill, and
its deliverable is that board's own file rather than a section appended to a
growing one.

A size warning is a prompt to look, not an order to split. One file reviewed
this way is staying as it is: its content half moved out, what remains is a
single coherent method, and the warning's reasoning is agent-centric while that
file is read by a human before a phone call. The reason is recorded in the file
so the next reviewer does not re-open the question.


## 2026-10-06 — A moved file breaks links silently
<!-- covers: c94f708 00aee4e · backfilled 2026-10-06 -->

Splitting an oversized skill left four relative links one level short. Nothing
reported them: a dangling reference in prose produces no error, no failed
build, and no symptom until a reader follows one and finds nothing. The same
pass turned up a wrong data path that had been wrong for an unknown length of
time.

So the skill linter now resolves every backticked file reference and treats an
unresolvable one as an error. It lives in the existing linter rather than a
second script, which keeps it on a check that already runs and adds no
documentation ripple.

The rule that makes it usable is that a reference WITHOUT a slash is prose, not
a path. Skills say "run `the-tool.py`" and "the `state-file.md`" constantly, and
resolving those against a directory is wrong. A bare name passes if such a file
exists anywhere; only a spelled-out path, or a name that exists nowhere, can be
broken. The first version ignored that and produced fifty-one errors, none of
them real — the second time in one day a too-strict first draft would have
caused churn instead of catching a defect.


## 2026-10-06 — One file per surface, because agents pay for every line

A single search-criteria file had reached 2,207 lines. Under one context that
was awkward; under a sub-agent flow it is a repeated cost, because an agent
sweeping one board loads the whole file to reach the hundred lines that concern
it, and pays again on every agent and every sweep.

It also carried two faults that size alone does not explain. Twenty-one dated
table rows sat in a methodology file, which the contract forbids outright. And
knowledge about a single application vendor was spread across five separate
places in it, because the file was organised by when things were learned rather
than by who needs them.

So it dissolved. Per-board detail became one file per board; application-vendor
detail became one file per vendor, on a separate axis, since finding a job and
applying for one are different questions asked by different readers. A vendor
that is both a job board and an application target gets a file on each axis,
which is deliberate and is written down so a later cleanup does not merge them.
Constraints, lane definitions, board strategy and cross-vendor form rules each
became their own file. The dated rows moved to the data directory.

Files in those per-surface directories are addressed BY NAME, not by routing: a
coordinator hands an agent a surface name and the agent derives the path.
Nothing scans an index to choose one, and the directory listing is the
inventory. The context map collapses each such directory to a single line,
because a dozen near-identical routing entries would drown the skills that are
genuinely routed.

Two new skills support the flow. An agent-contracts skill defines what crosses
the boundary in both directions — the literal return shape per role, errors
inside the object rather than as prose, which skills each role loads, and what
an agent must never do: submit anything, choose what to apply to, or edit a
skill file. A capability change is reported as data and written up later by a
context that knows the repository's standards, because an agent mid-sweep is
not that context and neither is a coordinator in the middle of getting
applications out.

Finally, the header contract is now checked by a script rather than by eye, and
it runs at close rather than on request. Its first version errored on a literal
title prefix and on any routing header over three lines, and would have forced
churn across fifteen files for two things that were not problems. It now errors
only on what breaks the mechanism — a missing routing header, or one below the
scan budget — and warns on the rest, including file size, which is how the next
oversized file announces itself early.

## 2026-10-06 — Screenshots are an architecture problem, not a discipline problem
<!-- covers: fb9366b · backfilled 2026-10-06 -->

Browser automation produces screenshots, screenshots accumulate in the
conversation that drives them, and a long session dies of it. The instinct is
to take fewer. That is the wrong lever: the form-filling rules prescribe a
screenshot per field for a real reason, and removing them reintroduces a bug
that scrambled a work-history section once already.

The right lever is where the screenshots land. A sub-agent's working context is
discarded when it returns, so delegating browser work converts a hundred images
into one text report. Measured on a real setup: an agent that drove a browser
through 45 tool calls and 4 screenshots moved its parent by 2.2K tokens against
~149K spent inside it.

The corollary is the part that gets missed, so it is stated outright: routing
content through the parent to hand it to another agent defeats the whole
design. Harvested text goes to disk and the parent passes paths.

Four findings here were paid for in testing rather than reasoned out, and every
one of them fails silently. A file-write tool that does not create parent
directories lets a whole batch of agents work and then lose everything at the
write. A summarising fetch tool erases exactly what scoring depends on while
still returning something that reads like a posting. In a background tab,
simulated clicking and typing fails unreliably rather than cleanly, with the
tool output still reporting success, while a DOM-level set works and survives a
framework re-render. And a sub-agent costs a large fixed amount simply to
start, so batching work per agent matters more than parallelism.

The apply ritual gains the step it never had: decide where the browser work
happens. The agent fills and stops; the human reviews on the live form rather
than on screenshots in a transcript, which is why delegating costs the review
nothing.

## 2026-10-05 — Map a board's title vocabulary before narrowing a query
<!-- covers: 1d81216 · backfilled 2026-10-06 -->

**A single keyword can hide almost all of an employer's inventory.** The case
that prompted this: an employer who titles software engineers "Systems
Engineer", where searching *software* returned roughly **one of twenty-one open
requisitions**. The market was not thin; the query was wrong, and nothing about
a short result list says which.

So a first look at a new board or careers site starts with **no keyword at all,
or the full title family — engineer, developer, software, application,
architect, systems, platform — recording the per-term counts** before narrowing
anything. Those counts are what reveal which words that surface actually uses,
and they can only be collected on the first pass: once the query is narrowed,
the terms it excluded are invisible by construction.

## 2026-10-01 — Delete the mirror, keep the reference

Scripts were enumerated by hand in seven places: a Scripts block in the private
session-init, a transcribed `cp` list in the quickstart, prose lists inside four
directory trees, and a row in the contract. Every one of them was a copy of
something the files already said about themselves, and three were measurably
stale — the session-init block went out of date the day two scripts were added,
the quickstart list still said "the three scripts" when there were five, and the
contract row named two of four.

Skills never had this problem, because nothing enumerates them: a skill's
`Load when:` header is its routing and the generated context map indexes every
one from the files themselves. Scripts now work the same way, keyed on each
script's first docstring line, so the lists had nothing left to justify them
and were removed rather than corrected.

What replaced them is not nothing. The quickstart points at `bootstrap.py`'s
COPIES, which is the authoritative set of files an instance starts with and is
executable rather than descriptive. The trees say that scripts are indexed
rather than listed. The private session-init keeps only what a docstring cannot
carry — the order things run in, and what is non-obvious locally — and dropped
from 63 lines to 38.

The ripple map shrank as a direct result: a script added or changed now names
three obligations instead of six, and it carries the rule explicitly, so the
deleted mirrors are not helpfully recreated later. The general form is worth
stating, because this repo now has three failures of exactly this shape in one
day: **a list inside a document is a mirror, and a mirror rots. Describe what a
generated view contains, never how many things are in it or what they are.**

## 2026-10-01 — The always-loaded file was one directory too low
<!-- covers: 570fd4c · cited 2026-10-06; its change is described in this entry -->

The instance's `CLAUDE.md` lived inside `private/`. Harnesses that auto-load a
`CLAUDE.md` scan the working directory and its PARENTS, so a session opened at
the repo root never reached it — the file whose entire job is "read this first"
was silently skipped for any session that did not start inside `private/`.
Nothing announced it, and the gap was only visible by noticing that a documented
rule had never been mentioned.

There is now a `CLAUDE.md` at the repo root, and it is deliberately a ROUTER
rather than a manual: the public/private boundary, the one command that starts a
session, how skills and scripts are discovered, and a table of which file owns
what. It carries no skill list, no script list, no counts and no methodology,
because every one of those would be a mirror of something generated or owned
elsewhere. Being public-safe, it ships with the framework, so a fresh clone gets
an agent that can orient itself.

Two related fixes.

**Scripts are now discovered the way skills are** — the
generated context map indexes them from each script's first docstring line,
exactly as skills are indexed from their `Load when:` headers, replacing a
hand-maintained list that went stale the day two scripts were added.

**And always-loaded instance files were added to the ripple map**, which had
covered READMEs, trees, the contract, the quickstart and the bootstrap script
but not the one document guaranteed to be read every session. It had gone stale
twice as a result: a hard-coded skill count, and a description of the generated
map that predated the map indexing scripts. The entry says to prefer deleting
the mirror over adding an obligation — describe what a generated view contains,
never how many things are in it.

## 2026-10-01 — Rules that argue with an absent file
<!-- covers: f6da664 · backfilled 2026-10-06 -->

The instance's always-loaded file opened by arguing against a file in an
ancestor directory: it named that file, described what it was for, and framed
this project's own rules as exceptions to it. That file belongs to unrelated
work, is not guaranteed to exist in future, and will not exist at all for
anyone else who clones the framework.

Rules written as rebuttals degrade badly when the thing they rebut disappears:
what remains is a reader being argued out of a position nobody holds, with the
actual rule never stated plainly. So the rules are now stated positively and
unconditionally, and the ancestor case is a short clause underneath. The clause
keeps the one thing worth knowing — a rule that is correct in another project
can be actively harmful here, since a blanket "do not commit" would disable
this framework's entire recovery path.

## 2026-10-01 — Check for a connection at vet time, and rank it by who would vouch
<!-- covers: 935a6d2 383b7c8 · backfilled 2026-10-06 -->

Whether anyone you know works at a company is cheap to check and changes what
you do next, but it had been checked twice in several hundred logged roles,
both on the same day, and never again. It is now a step in the vetting ritual
with a fixed note convention, so the answer is recorded either way — recording
"none" matters as much as recording a hit, or nothing distinguishes a company
that was checked from one nobody looked at.

The guardrail is the part worth stating, because it is counterintuitive and it
comes from outcomes rather than instinct.

**Degree of connection is not the
signal.** On one real search, every human-sourced interview came from someone
who knew the candidate BEFORE the search began — a community they belonged to,
a former manager, a recruiter who had placed them — and no connection made
during the search produced an interview across two cohorts and two months.
Meanwhile a nominal second-degree link turned out to be hollow: the mutual had
no idea who the person was.

The cold half of the tactic has a measured record, and it is 0 for 12. Thirteen
applications went out with a message attached to someone at the company; one
advanced, and that one was not cold — the recipient already knew the candidate
and had sent him the posting. Nine of the twelve failures were messages to
recruiters rather than to engineers on the team, which is the one variant that
remains untested rather than disproven. Negative results are the ones that get
lost and re-tried, which is why this is recorded with its denominator.

## 2026-10-01 — A sweep that claims rows it did not find
<!-- covers: 7ee963c · backfilled 2026-10-06 -->

The sweep recorder matched rows on board name with no bound, so closing a sweep
claimed every previously-unattributed row for that board rather than the ones
the sweep actually produced. On one real tracker the next close would have
claimed 44 old rows, inflating that sweep's yield eightfold and mis-dating the
rest — corrupting the one measurement the ledger exists to produce, silently,
on first use.

`start` now snapshots the existing rows and `end` claims only the difference. A
row that was already present belongs to whatever found it first; this sweep
re-encountering it is a collision, and collisions belong in the already-known
count rather than in yield.

Rows whose board is known but whose sweep is not carry a reserved
`<board>-unknown` label instead of a blank, and readers exclude it from
per-sweep rates — counting it would attribute rows to a sweep that has no
screened count, which is the same error as judging a board on volume.

## 2026-10-01 — A rejection erased the interview that preceded it

The funnel computed `advance` from a row's current status. So the moment an
advance ended in a rejection the row became `declined_by_them` and the advance
disappeared — every screen and interview that did not become an offer erased
itself, and the metric decayed toward zero exactly as a search progressed,
deepest results first. On one real tracker it reported two advances where six
had happened. The defect was documented in the morning and fired the same
afternoon: a completed five-round final was declined, and the only
direct-to-employer advance on record vanished from the measurement on the day
it concluded.

The same gap made rejections unreadable. A rejection at the résumé screen and
a rejection after a full interview loop carried the same status and diagnose
opposite problems — one says the resume is not getting you into the room, the
other says the room is not converting. 92% versus 8% of rejections, pooled
into one number.

`peak_stage` records the furthest stage an application ever reached. Outcome
and depth are orthogonal, which is why it is a column rather than a new status
value: a `declined_after_interview` enum entry would conflate them and force a
migration of every existing rejection. It ratchets upward automatically from
`application_status` at `close`, so nothing is hand-maintained — edit the
status exactly as before. Lowering it takes a deliberate hand edit, because
silently losing a high-water mark is the bug it exists to prevent.

**Deriving it on read was tried first and does not work**, which is worth
recording so it is not retried. Notes prose says "interview" about automated
video screeners, scheduling mail, interview prep, and negations like "never
interviewed" — on one tracker that heuristic produced two false positives out
of three hits, both of them automated submission-time video screens. A walk of
version-control history has better precision but keys on company plus title,
which changes when a row is retitled mid-process, and then counts one
application as two. Both sources were run and reconciled by hand for the
backfill; neither is sound as a standing derivation.

The report now also prints the share of submissions that ever produced a
conversation at all — 4% against a 45% response rate, since a rejection counts
as a response.

## 2026-09-30 — A handoff is a baton, and the person is the trigger
<!-- covers: d692e5e 8392caf 5dbe94a · backfilled 2026-10-06 -->

The first version surfaced a waiting handoff when a session opened, which
assumed one session per task. That is not how two harnesses get used: one
long-lived session on each side, alternating many times a day to pick up
whichever capability the next piece of work needs. A trigger tied to startup
fires once and misses every switch after it. The reliable trigger is the person
doing the switching, so the handoff became a command.

Picking one up now also re-indexes the skill map. Reading a handoff means the
other side has been working, and what it worked on may well have been the shared
repo — adding a skill, editing a trigger, moving a file. A session running all
day holds an index built whenever it opened, which by then can be hours and many
commits stale. Pickup is the one moment both sides know the repo moved
underneath them.

A third change came from the same week's failure. One harness discovers skills
from the repo, so those stay current on their own; it takes its STARTUP
instructions from a copy held outside the repo, which does not. The two look
identical from inside a session and only one is drift-free. Nothing surfaced the
difference, so the copy fell three commits behind — including the split between
a mid-session checkpoint and an end-of-day close. The tool now compares the
file's commit date against the refresh stamp and says so.

## 2026-10-01 — Measure the cost of a search, not just its output

The tracker recorded what every sweep produced and never what it cost, so a
board could only be judged on raw volume. "167 listings from LinkedIn" could
be three sweeps or thirty, and nothing distinguished them.

Two things forced the issue. First, the hand-maintained sweep log had died
twice — by the end of September it showed two boards last swept in July that
had both been swept that week, so the one question it existed to answer could
not be answered from it. Second, an audit found that the downstream metrics
being used to rank boards could not carry the weight: per-board submission
counts sit around twenty, where a single reply moves a response rate five
points, and the strongest-looking channel in one real tracker turned out to be
thirteen applications to one employer whose ATS answers everything. Strip that
company out and the channel fell from 86% to 62% on a sample of eight.

So the metrics got reassigned to the questions they can actually answer.
**Boards are judged on yield and precision per sweep. Response and advance
rates measure the resume and the positioning, and only hold up globally.**

`scripts/sweep.py` makes a sweep a first-class record — `start` before the
board opens, `end` in the same sitting — and writes `data/sweeps.csv`. It
captures three numbers that do not survive closing the browser tab: how many
listings were screened (the tracker keeps only survivors), how many of those
were already tracked, and roughly how long it took. The second one matters
more than it looks: without it, whichever board gets swept first banks all the
overlap between boards and looks strongest for reasons unrelated to its
quality.

Four tracker columns were added. `sweep_id` ties a row to the effort that
found it. `tech_fit` holds the match score, and `hard_reqs` /
`tech_named_reqs` hold the requirement count that makes the score readable — a
vague posting scores high precisely because it asks for little that can be
missed, so the score and its denominator travel together or a raw sort floats
artifacts to the top.

`scripts/backlog.py` answers the question those columns exist for: what
cleared the scoring bar and never got applied to. These are not rejections.
A stack rank gets worked top-down, the day ends, and whatever sat below the
waterline stays `researching` indefinitely. The daily-log tool prints the
count at `open`, alongside a warning for a sweep left open overnight — a
forgotten sweep is a permanent data loss, not an untidiness.

**One defect is documented rather than fixed.** The funnel report computes
`advance` from a row's current status, so an advance that ends in a rejection
erases itself and the metric decays toward zero as a search progresses. On one
real tracker, git history recovered six advances where the report showed two —
and inverted the conclusion, since four of the six came from warm channels
that were 5% of submissions. Fixing it needs a monotonic high-water-mark
column; until then the skill says not to read per-source advance rates off the
report.

## 2026-09-18 — Separate the checkpoint from the end of the day

The daily-log tool's `close` carried two meanings at once: "save a recovery
point" and "the day is over." That was fine until the checkpoint discipline
started asking for frequent mid-session closes, and the weekly review became
anchored to a weekday's close. Then the two meanings collided. On any due
Friday the FIRST mid-session checkpoint would run the funnel report and stamp
the weekly review — but the review is only half script. Its sweeps (outreach
age, snapshot as-of dates, passed open-thread dates) are in-session judgment
work, and those hadn't happened. Worse than a merely premature stamp: a stamped
ritual stops announcing itself at `open`, so the skipped half goes silent
instead of resurfacing.

Added `close --mid-day`, which does the same fold, archive, regenerate and
amend but never runs a dated ritual, and prints what it skipped and why. Bare
`close` is unchanged and remains the only form that can run and stamp the
weekly review. The flag is named for its intent rather than for the feature it
suppresses, because it is typed far more often than the bare command.

The general rule, now in `session-continuity.md`: if one verb means both
"checkpoint" and "end of day," every end-of-day-only step riding on that verb
fires on the first checkpoint instead. Give the checkpoint its own command.

## 2026-09-16 — A ritual for the stage after submission

The runbook covered finding roles, applying to them, and the weekly pass over
everything at once. It had nothing for the moment an application actually
moves, which is the moment the per-company brief stops being a record and
starts being the document someone reads minutes before a call. Two costs came
out of that gap. Briefs written before a template revision stayed on the old
shape indefinitely, because "migrate it on touch" was advice sitting inside the
call-prep skill rather than a step in an ordered list, and the touch that would
have triggered it was always the touch that was in a hurry. And a templated
recruiting email describing a loop one way was liable to quietly overwrite a
more specific account a person had given earlier.

Added a continuation ritual: migrate the brief to the current template first
and in full, fold new facts into the sections that own them, update the tracker
row, record what is owed in the open-threads file, and reconcile rather than
overwrite when a generic message contradicts a specific one. The call-prep
skills now point at it instead of carrying the migration rule as a footnote.

## 2026-09-14 — A status for the most common outcome, which had none

Sweeping every submitted-but-silent application for whether its posting was
still up turned a pile of silence into information: a meaningful share of the
reqs were simply gone, some within a week of the application going in. None of
the existing statuses could say that. Leaving those rows at `applied`
overstated how much was genuinely pending, which is the number a search is
steered by; moving them to `skipped` would have erased real submissions from
the funnel's denominator and flattered every rate in the report; and
`declined_by_them` would have invented rejections that never happened.

Added `closed_no_response` — applied, posting later came down, no reply ever
arrived. It counts as a submission, not as a response, not as an advance, and
it moves the row out of the active list where it was misrepresenting the
pipeline. The readers were updated together so neither silently mis-bucketed
it, and the full status vocabulary was written into the application-tracking
skill, because it had been re-derived from memory more than once and come back
short — once badly enough that a live interview sat at `applied` while the
weekly funnel reported zero advances.

One guard rail came with it: set the status only on positive evidence that a
posting is gone (a 404, an explicit closure message, an ATS error redirect, an
HTTP 410). A page that was merely unreachable, robots-blocked, or rendered as a
JavaScript shell proves nothing, and treating those as closures would erase the
very distinction the status was added to draw.

The same sweep exposed the opposite failure and the guard rail grew a second
half. A stored requisition URL was fetched, returned HTTP 200 with a page full
of real job listings, and was recorded live — but the ATS had silently
redirected a dead requisition to the company's board index with an error flag
in the query string, and the role was gone. Status codes and page content both
said live; only the landing URL said otherwise. So the rule is now to read the
URL you ended up on: if the requisition ID has fallen out of it, or it resolves
to a board index or search page, the requisition is closed. Its mirror image is
recorded alongside it, because a repost gives a live role a new ID and a dead
stored URL, which fails in the other direction.

## 2026-08-19 — Define the checkpoint trigger, or it never fires

The continuity rule said to take a local commit "after each meaningful batch of
edits." The mechanism was right — amend one commit through the day, push once at
close, so every checkpoint is a recovery point — but the trigger was a judgment
call, and this one resolves the same way every time. A session ran four discrete
units of work (a record logged, a new channel evaluated, a decomposition of an
oversized methodology file, a change to this framework) and took exactly one
checkpoint, at the very end. None of the four was individually easy to call
"meaningful," so hours of edits sat unrecoverable while a defined rule sat in the
file saying otherwise.

The replacement trigger is reporting. When you are about to tell the person what
you found or did, the edits behind that statement are a finished unit — so
checkpoint first, then report. That boundary needs no interpretation, and it
cannot be quietly deferred the way "meaningful" can, because reporting is
unavoidable. Two secondary triggers cover the rest: something expensive to
reproduce has landed, or the next thing is a different concern entirely.

One exception, stated as the only one, because a vague rule invites new ones:
never checkpoint a knowingly inconsistent state. A half-mirrored change — content
moved out of one file but not yet into its counterpart, a component added before
its ripple is walked, a data edit whose generated view is stale — commits a
contradiction, and that recovery point is worse than none, since reverting to it
restores something broken. Finish the pair first.

The general shape is worth naming beyond this rule: a process step whose trigger
is an adjective will be skipped by anyone who has a reason to keep working, and
they will always have one. Triggers should be events, not thresholds.

## 2026-08-19 — Evaluating a board is a go/no-go, not a sweep

A new board got a first-pass evaluation that ran 55 minutes across 122 tool
calls: ~238 result cards read, ~35 individual job-detail pages opened. The
verdict it produced was correct and the work was competent. It was also mostly
waste — the decision had been determined by four facts visible in the first few
minutes, and not one of those 35 detail pages contributed to it.

The cause was not a missing checklist. It was one task asked to answer two
different questions: "is this channel worth returning to" and "what is in it
right now." The first is answered by a handful of aggregate, card-level
measurements — how big the relevant pool actually is, how much of it is one
poster, how far back the tail runs, how often comp is posted, and whether the
listings are original or mirrored from somewhere already in the rotation. The
second is answered per-listing and costs an order of magnitude more. With no
gate between them, the expensive one runs unconditionally.

So the ritual file now opens with a board-evaluation runbook: the five
measurements, an explicit NO-GO / CONDITIONAL / GO gate that must be passed
before any per-listing work, and a rough quarter-hour budget for reaching it.
CONDITIONAL is there because an unqualified "keep" silently becomes a weekly
obligation, and a documented no is a real deliverable — it stops the same board
being re-evaluated from scratch two months later.

Two smaller notes came out of the same session. The sweep step already said
"sweep and vet are different modes, and mixing them makes both worse"; this is
that rule one level up, which is a fair sign that a principle stated at one
scale is worth checking at the next. And when the work is delegated, the gate
has to be written into the brief — a competent worker handed a three-part brief
completes all three parts well, so the judgment about whether to spend an hour
belongs to whoever writes the brief, not to whoever executes it.

## 2026-08-18 — Init ends by reporting, and does not start the work

The session entry point had a final step that read "ask which thread," and in
practice that turned into a multiple-choice prompt at the end of every startup:
here are four things I think you might want, pick one. It reads as helpful and
isn't. It makes the assistant's guess at the shape of the day the frame the
person has to answer inside, and the thread they actually wanted is usually the
one that wasn't listed. So step 8 is now "report what init found, then wait" —
options offered as sentences, and the person answers in their own words.

The same session surfaced the sharper version of the problem. A `data/` file
described a board watch as a "daily, session-start" check, so init ran it: a
browser connect check, a full board render, and a page of findings, all before
the person had said what the day was for. The finding happened to be real, which
is exactly what makes the habit hard to see as a cost. Init is read-only
orientation now, explicitly: sweeps, scoring, submissions, outreach, and standing
watches wait to be asked for, and a "daily" cadence in a data file means "due the
next time the process runs," not "run on arrival." Surfacing that something is due
is the deliverable.

Also added to the checklist: read the persistent context store at startup when
the assistant has access to it. It had been treated as a delivery mechanism that
hands over the map file and nothing more, which is the same underestimation the
8/13 entry below corrected for writes.

## 2026-08-13 — Refreshing the persistent copy is the assistant's job, and it goes last

The session-init file is designed to be loaded once into a persistent context
store rather than re-read every session, which is what makes it cheap. The cost
is a second copy that goes stale the moment the file changes, so the ripple map
has long said to refresh it. What it didn't say is who does it, and the default
assumption — that a human re-uploads it — turned out to be wrong in at least one
setup, where the store was writable through a tool that had been available the
whole time. Months of handing back a manual step that never needed to be manual.

So the entry now says the assistant does it whenever the store is writable, and
only falls back to asking when it genuinely isn't — in which case it has to be
named as an outstanding step rather than quietly assumed.

The more interesting half is ordering. Refreshing the copy as soon as the file
is saved feels right and is wrong: any later edit in the same batch can
invalidate a line in it, including an edit to a completely different file. That
happened here — a `.gitignore` change falsified a sentence in the map minutes
after a correct copy had been uploaded. The ripple therefore fires at the end of
the batch, after the last change that could touch the file, and any
"copy refreshed" stamp waits for that final verified upload. Verified meaning
read back, like any other write.

## 2026-08-13 — One log heading per day, because checkpoint closes fragment it

The close step is deliberately not just an end-of-day ritual: running it at
every meaningful batch of edits is what makes each checkpoint a recovery point,
and because it amends, doing so costs nothing in commit noise. The fold didn't
match that design. It inserted a fresh `## Session Notes (date)` heading above
the newest entry every time it ran, so a day with four checkpoints produced
four headings carrying the same date.

That isn't only untidy. Session start is contracted to read the top entry of
the log for recent context, and with the day split across several headings the
top one holds whatever happened in the last twenty minutes rather than the
day's arc. Worse, the fragments read as separate days to anyone scanning, which
is exactly the confusion the newest-first ordering exists to prevent.

The fold now checks whether the newest entry already carries today's date and,
if so, appends into it rather than repeating the heading. Within a day that
leaves entries in the order they were recorded; across days the log stays
newest-first. Existing runs of repeated same-date headings collapse cleanly,
since the old behaviour always prepended and therefore always left them
contiguous — the redundant heading is removable without moving any content, so
no note that refers to something "earlier today" can be invalidated by the
cleanup.

## 2026-08-13 — Name the working file's full path, because a decoy swallows days

Every tool here resolves its paths from its own location, so they all read and
write under `private/` regardless of the directory you invoke them from. The
docs, though, wrote the day's working file as `temp/today.md`. Read from the
repo root that names a different directory — and if one exists there, notes
written to it are accepted in silence. Both are gitignored, so there is no
error, no dirty status, nothing missing. The close step folds nothing and the
day is simply absent from the log, discoverable only when someone later
notices a gap.

That happened twice before it was traced. The second time it also produced a
confident wrong diagnosis: the close step does skip folding a working file
that holds nothing but its header, so that looked like the cause, and the
conclusion drawn was that the notes had gone into other files. They hadn't.
They were sitting intact at a path no tool reads. The header-only file was the
downstream symptom.

Four fixes, in increasing order of how much they actually help. Every path
reference in the docs and templates now reads `private/temp/...`, with a
warning that a root-level `temp/` is a trap and an instruction to check the
working file has content beyond its header before closing. The daily-log tool's
own output stopped printing the ambiguous form: it was rendering the path
relative to `private/`, so every open, status, and close taught the wrong path
to whoever read it — documentation that contradicts tool output loses, because
the tool is what people copy.

Those two only help someone who reads. The other two fail loudly instead. The
daily-log tool now checks for a root-level `temp/today.md` at open, status, and
close, and says plainly that nothing reads it and the work will be missing from
the log — the close check runs before the fold, which is the last moment the
notes can be rescued. And `/temp/` came out of the root `.gitignore`. It was
ignored for symmetry with `/private/` and `/output/`, but bootstrap creates
`temp/` under `private/`, so a root-level one is never legitimate. Ignoring it
was the reason a stray directory full of a day's work never appeared in `git
status`.

The general shape is worth stating. When a wrong path silently succeeds, the
failure is invisible by construction, and writing the correct path in prose
does not fix it — that was tried, and the second occurrence followed the first
by a month. Delete the decoy if it isn't sanctioned, make the tool print the
unambiguous path every time it runs, and add a check that names the mistake out
loud. Prose is the weakest of the four.

## 2026-08-13 — Two kinds of resume mirror, and each check where it fires

The platform-copies idea started from a file problem: an ATS auto-attached a
cached stale PDF to live applications. So the rule became "a release walks the
inventory of every platform storing a copy." Two things were wrong with that.

It missed the copies most people actually read. A professional-network
profile's own experience section and a personal site listed on applications are
retyped prose, not uploaded files, so they drift differently: not merely stale,
but contradictory on facts. A release that re-dates an employment range, and
then walks only the stored files, ships a profile that disagrees with the
resume about where the candidate works and when. Nothing will prompt that fix,
because there's no submit event to hang a check on.

And for the stored files it was the wrong moment. A stale stored file can only
do damage when something is submitted through that system, so the release now
just marks those stale in the inventory and the refresh lands in the apply
ritual, at submit time, for the one system in play. Walking every ATS on
release day spends effort on systems the search may never touch again, and the
effort expires the next time the resume changes.

So the release section of the search-apply ritual splits the inventory in two
and sends each half to the moment where its check actually fires, apply-ritual
step 2 refreshes the stored copy rather than only verifying it, and the ripple
map records the distinction. One addition from practice: check the field's
character limit before drafting a content mirror. A capped field makes a
release a selection problem rather than an append, and finding that out after
the copy is written wastes the draft.

## 2026-08-13 — The tracker's column-shift bug fails loudly now

A single unquoted comma inside a tracker field shifts every column after it,
and the last columns are the analysis ones — `source`, `lane`,
`resume_version`, `notes`, `found_via`. The row still parses, the views still
render, and the funnel report still prints a resume-version split built from
fields reading their neighbors' values. This was found, repaired by hand, and
then found again weeks later on eight fresh rows, because the repair shipped
without a guard: the history generator reported "0 unrecognized" the whole
time, since it tolerated the shape rather than validating it.

`build_history.py` now counts fields against the header on every row and
exits without generating anything if any row disagrees, naming the line
number, the field count, and the organization and role so the row is findable
without a diff. `funnel_report.py` imports the same loader instead of doing
its own `DictReader` pass — a guard that only one of two readers honors is a
guard that gets routed around. The application-tracking skill gained the
reasoning, so the failure is legible at the moment it fires rather than only
in the script.

## 2026-07-17 — A skills ledger under the resume, so match/gap stops guessing

Match/gap reads kept getting a candidate's own stack wrong — a language flagged
as a gap when it was a decade of tooling, a database counted as a match when the
real engine was a different one under a shared brand name. The facts were correct
in the experience summary; the judgment step just wasn't consulting them, running
off recall instead.

So the resume content file now carries a two-layer skills ledger. `skills` became
a group → item → children tree where each node can hold `depth`, `years`, and the
`canonical` spelling listings use; a sibling `context_ledger` records off-resume
technologies as evaluated-not-adopted, honest-gap, or tooling-only. The renderer
prints names only and drops every tag, so the resume is unchanged (verified
byte-for-byte across both lanes before the swap). The match/gap step in the search
ritual now resolves every JD term against both layers rather than from memory, and
the maintenance ripple map gained an entry so a future schema change touches the
renderer, template, CONTRACT, the resume-strategy skill, and the vetting rule
together.

## 2026-07-17 — The weekly review, anchored to Friday's close

The weekly pipeline review used to ride a rolling seven-day timer, so it drifted
to whatever weekday it last happened to run. It's now weekday-anchored: a ritual
in the stamps file can carry `anchor: <weekday>`, and the weekly review uses
`anchor: friday`. It comes due every Friday and stays due if a Friday is missed,
so a skipped week surfaces at the next `open` instead of resetting the clock.

Running `close` on a due Friday now performs the measurable half of the review:
it runs the funnel report, writes it to `data/funnel_report.md`, stamps the
ritual, and makes its own `weekly-review: <date>` commit — kept separate from
the daily `log:` commit so the week's measurement is its own event in history.
The judgment steps (staleness sweeps, the passed-date scan) stay in-session,
done before the close.

## 2026-07-16 — Public-to-private handoff prompt, and a template close ritual

Two follow-ons to the first-session parity work. The template's end-of-session
guidance was one thin sentence while the mature private map has a full close
ritual, so the template now carries it: rewrite the open-threads file so the
next startup reads truth, promote durable learnings into a skill file, and run
the daily-log `close` (or update the log by hand). It stops short of
prescribing optional files (`companies/`, outreach queues, rituals) a new user
may not have. And the public-to-private transition is now prompted explicitly:
`SESSION_INIT.md` spells out that the private map is generated from the
template by bootstrap, must be personalized, and supersedes the generic
checklist permanently from the next session on; `bootstrap.py`'s next-steps
names personalizing it.

## 2026-07-16 — First-session parity with long-term usage

The context-map/ripple discipline — and, further back, reading current state
at startup — had landed in the mature private session-init checklist but not
in the two first-time entry points: the public `SESSION_INIT.md` generic
fallback and the `templates/session_init.md` a new instance inherits. A
first-time user would have silently skipped checks that long-term usage
treats as mandatory. Both were brought to parity with the mature checklist:
read current state (open threads + session log) before acting; regenerate and
read the context map, and consult its ripple section before editing any
framework or root-doc file; and route skills through `framework/README.md`.
The generic fallback calls `build_context_map.py` directly (it assumes no
installed tooling); the template uses the daily-log tool's `open` when present
and falls back to the script otherwise.

## 2026-07-16 — The context map: routing generated at load, not remembered

The template-honesty change below shipped without its documentation ripples
— the CHANGELOG, QUICKSTART, and bootstrap updates got caught only when
asked about explicitly. The cause wasn't a bad skill header; it was trigger
timing. The Load-when scan that routes tasks to skills is a session-start
ritual, but framework edits arrive mid-session as a pivot, and nothing
re-invoked the scan at the moment of the edit. The map existed; nobody
opened it.

Fix: stop relying on remembering to scan. `build_context_map.py` now runs
from `daily_log.py open` at every session start and materializes
`private/temp/context_map.md` — every skill's Load-when header (routing)
plus the ripple map, lifted verbatim from `framework-maintenance.md`. It's
generated, gitignored, and rebuilt each session, so it can't drift: a view,
never a source. The point is that "what to touch when" sits in context from
the first moment, so a mid-session pivot into a framework edit already has
the ripple obligations in front of it. The generator extracts rather than
re-encodes — skill headers and the ripple-map section stay the single
sources of truth — so the only new coupling is the section heading the
extractor keys off, which fails loudly (empty section) if renamed.

Per the ripple map, adding the script also touched the scripts lines in the
README, SESSION_INIT, and framework/README trees; the private session-init
map's checklist and scripts block; CONTRACT's generated-files table; and
session-continuity. Dogfooded: the map was run against its own change.

## 2026-07-16 — Template honesty, and a shape for feedback docs

A documentation audit caught the root README claiming `templates/` held
"blank versions of every file private/ needs." The framework deliberately
templates only files with a canonical *shape*: state files (session log,
open threads) start empty, and generated views (application history, build
record) come from scripts — three buckets, not one. `CONTRACT.md` already
sorted the files correctly; only the summary had drifted. Two fixes:

- **Wording aligned to the design.** The root README's templates line now
  names the three buckets instead of implying a template per file, and
  `framework/README.md`'s templates entry reads "every file type that has
  one."
- **A feedback template, optional by design.** `framework/templates/feedback.md`
  gives feedback docs a canonical shape — a free-text record of the feedback
  plus an actionable takeaways list — without requiring any to exist. Like
  the per-company brief, it's an on-demand template: created when feedback
  actually arrives, not instantiated at bootstrap, so `bootstrap.py`'s COPIES
  list is deliberately left untouched. QUICKSTART and CONTRACT note where the
  shape lives.

## 2026-07-10 — Discovery-point tracking in the funnel

The tracker's `source` column answers "which channel"; it can't answer
"which specific place keeps turning up roles worth applying to" — a board
listing URL, a saved search, a person. New `found_via` column (URL
preferred, short text allowed, blank when it would only repeat `source`),
added per the standing schema rule: columns are added, never renamed, and
readers treat absent as blank. The funnel report gains a discovery-point
split, grouping URL values by domain so the report measures places rather
than fragmenting into one-row groups. The application-tracking skill now
lists four analysis columns to fill at log time.

## 2026-07-10 — The public half got its own index

Earned by a real failure: a per-company call brief was regenerated without
its template because nothing at task time routed to `framework/templates/`
— the directory existed only as a path inside one grep command, and the
skills that govern brief-writing never named it. Three fixes, each at the
layer that failed:

- **`framework/README.md`** — a small routing index of the public half
  (skills, templates, scripts, contract; what each is and when to read
  it). A private instance's session init points here once; new skills and
  templates announce themselves by adding a README line in the same commit
  that adds them, so the always-loaded private map never needs editing to
  keep discovery working.
- **Templates rule** stated where it's discoverable: before creating any
  new file, check `templates/` — if a template exists, the file is created
  from it and keeps its sections through later edits. The screen-prep
  skill now names `templates/company_brief.md` directly, and the
  session-init template routes new instances through the README.
- **Ripple map updated** in the maintenance skill: layout changes, new
  templates, and script changes now list `framework/README.md` among the
  mirrors to touch.

## 2026-07-09 — Drift prevention, the data layer, and working tooling

A full-system review found the framework's own instance violating several of
its own rules: a canonical config file that had drifted behind a decided
policy, a scrubbed claim surviving inside a skill file's example, dated
market data embedded in a methodology file, and a hand-maintained mirror of
the application tracker that had already broken once and needed
reconstruction. Every fix became a rule, and most rules became structure:

- **Data layer.** The private contract now separates working state
  (`data/`: session log, an open-threads file read first every session,
  dated snapshots, per-company call briefs) from methodology (`skills/`),
  with the rule that a methodology file never carries an "as of" fact.
- **Generated views.** The tracker CSV is the single hand-edited
  application record; the human-readable history is rendered from it by
  script. Mirror drift is now structurally impossible rather than
  procedurally discouraged.
- **Drift-prevention rules** added to the session-continuity skill: policy
  changes land in canonical files the same session they're decided;
  scrubbing an overclaim means searching the entire private instance,
  including examples inside skill files; dated content lives only in the
  data layer.
- **One commit per day.** A daily-log tool folds the day's working notes
  into the log, archives old entries, regenerates views, and amends a
  single dated commit until it's pushed.
- **Communications skills.** Warm outreach (sequencing, queue pattern,
  raising gates in conversation rather than on forms) and screen-call prep
  (the per-company brief) — the post-application half of the funnel the
  framework previously didn't cover, added as the instance's own pipeline
  reached that stage.
- **A measured funnel.** New tracker columns (source, lane, resume version)
  and a report script turning them into response and advance rates, split
  by each.
- **Generalized resume builder.** The two per-lane build scripts turned out
  to be identical layout code with different content baked in; they became
  one layout-only renderer driven by a YAML content file, verified
  output-identical before the swap. A positioning-strategy change is now a
  data edit. This closed the framework's oldest known limitation.
- **Onboarding and display.** QUICKSTART rewritten for the new layout with
  a tooling copy step; README gained the state-vs-methodology and
  measured-funnel design ideas, an explicit two-stage session-init
  lifecycle, and a work-sample section; the private instance documented a
  full run-it-by-hand fallback.
- **Maintenance became a skill.** The framework describes itself in seven
  places, and self-description drifts like any other mirror — so the
  ripple map (when X changes, also touch Y, including the bootstrap
  script's deliberate layout duplication), the change workflow (fidelity
  gates, migration backups, boundary checks), and two closing audits now
  live in `framework/skills/framework-maintenance.md`. It also sets the
  skill header contract: complete routing information in the first 8 lines
  of every skill, Load-when at most 3 lines, so one grep scans every
  skill's purpose in a single call.
- **The pipeline's rituals got runbooks.** Session boundaries (init and
  end-of-day) live in the private session map; the search and apply
  sequences live in a new ordered runbook skill that sequences the other
  skills by pointer rather than copying their content — including the
  verify-what-the-ATS-actually-attached step, earned when a platform
  auto-attached a cached stale resume. Non-daily rituals get machine-
  checked stamps: the daily-log tool records last-run dates and warns at
  session start when a cadence has elapsed, and the resume renderer
  writes a build record (timestamp plus content hash) so platform-copy
  staleness is a mechanical compare instead of an act of memory.

## 2026-07-06 — Published

Pre-publication audit of every public file for personal-data leakage
(nothing found; the config-separation rule did its job), then announced
publicly with the repository linked. No code changes — the boundary held
without needing any.

## 2026-07-01 — Extraction

The framework's first public form, extracted from a private methodology that
had grown across several weeks of real search sessions: repository layout
and the public/private split, the session-init startup sequence, the single
methodology file decomposed into small on-demand skills, blank templates for
every private file, the quickstart including the adversarial
experience-summary generation process, the two-lane search reframing, and
the stable-map versus dynamic-log separation with the public init checking
for and loading a private counterpart. Ten commits in one day because the
patterns already existed — the work was separating the reusable system from
one person's data.
