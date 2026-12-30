# framework/ — map of the public half

The index to everything below. A private instance's session init points
here once; new skills, templates, and scripts announce themselves by
adding a line to this file in the same commit that adds them, so the
always-loaded private map never needs editing to make new pieces
discoverable. Read it at session start — it's small on purpose.

No personal data lives anywhere in `framework/`.

- **`agents/`** — one record per kind of sub-agent: model class, effort, how its
  work is split, the skills it loads and what it returns. Schema in
  `CONTRACT.md`; an instance adds to a record in `private/agents/`.
- **`skills/`** — generic methodology, one file per concern (including
  `communications/`, `boards/` (one file per job board) and `ats/` (one file per ATS vendor, every per-system skill in the one folder) — mechanics of reading each, addressed by name — `sweep-pipeline.md`, `match-gap-scoring.md`, `stack-rank-presentation.md` (the sweep method), and `reviews/` — the three post-change review-agent skills). Routing lives in each file's first 8 lines
  (`**Load when:**` — see the header contract in
  `skills/framework-maintenance.md`). Scan alongside the private
  instance's `skills/` at task time:
  `grep -rA2 --include='*.md' '^\*\*Load when' framework/skills private/skills`
- **`evals/`** — routing cases: whether a session loads the governing skill. Run by
  `scripts/run_evals.py`; schema in its README. Instance cases go in `private/evals/`.
- **`adapters/`** — per harness, the tool behind each capability a skill names.
- **`ats_boards/`** — reference data, not method: CSVs mapping large US
  employers to the job-board system behind their careers site, with whether a
  script can search it without a browser and the date that was last checked.
  Rows are written only by scripts: `scripts/ats_identify.py` (a whole list), `scripts/ats_mark.py`
  (anything a person, a browser pass or a sweep learns about one board: filed, corrected, moved, retired,
  live, confirmed, recorded, removed) and `scripts/ats_probe.py` (verdicts; it skips a verdict recorded
  through the marker). A board seen gone is marked `retired`, not deleted; only `removed`, for a row that
  was never that employer's board, deletes one, and it is logged. Every change adds a line to an
  append-only log, `scripts/validate_ats_boards.py` checks the whole map at each close, and the overviews (one per published list) by `scripts/build_ats_index.py`; read its README before editing. `scripts/ats_harvest.py` sweeps the map
  for the employers an owner picks (by name, or by rule: `--oldest N` takes the N boards whose turn was longest ago; its `--vocab` pass reads what a board calls its jobs before that board's first sweep) and `scripts/ats_fetch_postings.py` fetches the postings that survive dedup
  (both read the map's adapters and neither writes the map; how each system is asked lives once, in the
  `scripts/ats_adapters/` package, one module per system), and `skills/ats-board-sweep.md` is the method. The probe is not run before every sweep: the harvester's first search of a board is the check that it still answers. An instance may keep
  its own smaller boards privately in the same shape; nothing reads that automatically (the harvester does when given `--data`).
- **`templates/`** — the canonical shape of every file type that has one
  (company brief, profile, experience summary, tracker schema, resume
  content, session init, the private `CLAUDE.md`, feedback, and the per-surface skill shape used for
  one-file-per-board and one-file-per-ATS-vendor). State files (session log, open threads)
  are seeded by `bootstrap.py`; generated views come from `scripts/`. **Rule: before creating any new file, check
  here — if a template exists, the file is created from it and keeps its
  sections.** Structural edits to an existing instance preserve the
  template's sections too.
- **`scripts/`** — canonical tooling. **Deliberately not listed here:** each
  script's first docstring line is its routing header, and the generated
  context map indexes them all from there, so a list in this file would be a
  mirror that rots. Installed copies live in the private instance's
  `scripts/`; `bootstrap.py`'s COPIES names which ones get installed, and
  after upstream changes, re-copy.
- **`CONTRACT.md`** — the exact file contract a private instance must
  satisfy for the framework to function.
- **`BACKLOG.md`** — framework work that is open, blocked or deferred.
