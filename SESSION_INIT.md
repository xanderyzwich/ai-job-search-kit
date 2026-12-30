# Session Initialization — ai-job-search-kit

The startup checklist for any session with Claude in this workspace. This file is
generic and safe to be public: it describes the pattern, not any person's data.

**Repo purpose:** a public-safe framework for running a job search as a structured,
multi-session collaboration with an AI assistant. `framework/` is the reusable system
(portfolio-visible, tracked in git). `private/` is the user's actual data (its own
gitignored repo, never committed here). See `README.md`, `ARCHITECTURE.md`, and
`framework/CONTRACT.md` for the full pitch, design rationale, and the exact file
contract `private/` is expected to satisfy.

**`CLAUDE.md` at this repo's root auto-loads and routes to this file.** It
exists because nothing loaded this one automatically: a session opened at the
kit root never reached `private/CLAUDE.md`, which sits one level DOWN and so is
never picked up by a parent-directory scan. Keep `CLAUDE.md` thin — it is a
router, and anything restated there becomes a mirror of this file.

**This file, and its private counterpart, are meant to be stable.** If you're
using this framework with a persistent context feature (Claude Projects or
similar), these are the files to load there once, they should rarely need
editing. Neither one carries current, dated state, that lives in the private
instance's session log, read fresh from the live repository each session
rather than baked into static context.

---

## First step: check for a private session-init skill

Before anything else, check whether `private/skills/session_init.md` exists.

- **If it exists**, load it. It's self-sufficient, directory map, startup
  checklist, and tool notes for this person's actual setup, and it supersedes
  the generic checklist below. Follow it instead.
- **If it doesn't exist and the user wants to change the kit for everyone**, skip
  the setup and follow `CONTRIBUTING.md`.
- **If it doesn't exist**, there's no private instance set up yet — this is a
  fresh clone, and setting one up is your first task, before anything else.
  Run `python3 framework/scripts/bootstrap.py` (`QUICKSTART.md` explains it).
  It checks the machine first; if it stops, give the user the command it
  prints and wait, rather than installing anything unasked. It then
  generates `private/skills/session_init.md` from
  `framework/templates/session_init.md` and writes the remaining setup steps
  into `private/data/open_threads.md`. Go through those with the user. The first is to show
  them the notice the script prints, in your own reply, because they may not see
  the output of a command you ran. From the next
  session on it supersedes this generic checklist permanently; you won't run
  the steps below again. Until it exists, the generic checklist below is the
  fallback and assumes `private/` has at least been scaffolded.

---

## Directory Location

```
ai-job-search-kit/
├── CLAUDE.md              — auto-loaded router: the boundary, the start command,
│                         and how to find any skill or script. Points here.
├── README.md              — portfolio pitch: what this is, why it exists
├── ARCHITECTURE.md        — how the pieces fit together, design decisions
├── CHANGELOG.md           — the framework's public history
├── SESSION_INIT.md        — this file (generic, public)
├── QUICKSTART.md          — step-by-step setup for a fresh clone
├── requirements.txt       — the two Python packages the scripts need
├── TERMS_AND_PRIVACY.md   — job sites' terms, where your data goes, no warranty
├── CONTRIBUTING.md        — the three roles, and how to propose a change
├── LICENSE                — MIT
├── .gitignore             — excludes private/ (which holds private/temp/, run/ and
│                           .cache/) and output/; a repo-ROOT temp/ is deliberately
│                           NOT ignored, so a misplaced scratch file shows in git status
├── site/                 — the project site (Eleventy); reads README, QUICKSTART,
│                           ARCHITECTURE, CHANGELOG and TERMS by name, never private/ or output/
├── .claude/settings.json  — hooks that put the skill routing back into context
├── .github/              — builds and deploys site/, runs the checks on pull
│                           requests, and holds the issue and pull-request forms
│
├── framework/             — the reusable system (tracked in git, no personal data)
│   ├── README.md            the public half's index — routes to skills,
│   │                        templates, and scripts; read at session start
│   ├── BACKLOG.md           framework work still open
│   ├── skills/              small, focused methodology files, loaded on demand
│   ├── agents/              sub-agent records: model class, effort, skills
│   ├── evals/                  routing cases: does a session load the right skill
│   ├── adapters/               per harness: which tool provides each capability
│   ├── scripts/              working tooling — not listed here; each script's
│   │                         first docstring line is its header and the
│   │                         generated context map indexes them all
│   ├── ats_boards/           public reference data: employer → job-board system →
│   │                         searchable-without-a-browser, with a last-checked date
│   └── templates/            blank versions of profile.yml, session_init.md, etc.
│
├── private/               — the user's actual data (GITIGNORED — its own git repo)
│   ├── CLAUDE.md            scope and git rules, for a session opened in here
│   ├── profile.yml          structured personal data: comp floor, constraints, lanes
│   ├── experience_summary.md   verified source of truth
│   ├── job_tracker.csv               application log — the only hand-edited
│   │                                  application record; other views are generated
│   ├── skills/                        filled methodology, one file per concern,
│   │                                  plus conventioned subdirectories addressed
│   │                                  by name (one file per board, per vendor).
│   │                                  Includes session_init.md (the stable map,
│   │                                  loaded first). Methodology only — no state.
│   ├── data/                          working state: session_log.md (the dynamic
│   │                                  log), open_threads.md (read at startup),
│   │                                  dated snapshots, per-company briefs,
│   │                                  per-contact records, assessment cards,
│   │                                  sweeps/ (generated search output) and
│   │                                  analysis/ (dated one-off studies),
│   │                                  research/ (kept research files and job descriptions),
│   │                                  watches/ (what watch scripts have seen),
│   │                                  probe_logs/ (the dated probe history behind each
│   │                                  board or ATS skill), answers/ (copy-and-paste
│   │                                  application answers, one file per company),
│   │                                  ats_boards/ (optional: this search's terms.txt,
│   │                                  vocab.txt and per-board notes for sweeping the
│   │                                  public board map),
│   │                                  and dashboard/ — every rendered view the
│   │                                  candidate reads (calendar, contact index,
│   │                                  funnel, application history), committed so
│   │                                  the search reads with the machine off
│   ├── evals/                         routing cases that need this instance's data
│   ├── agents/                        this search's additions to the sub-agent records
│   ├── scripts/                       installed tooling (see the context map)
│   ├── feedback/                      external input received along the way
│   ├── resume/                        generated resumes and their build scripts
│   ├── run/                           sweep and review run folders; ignored, swept
│   ├── .cache/                        regenerated views (the context map); ignored
│   └── temp/                          hand scratch and today.md; ignored
│
└── output/                — generated deliverables (GITIGNORED)
```

---

## Generic Session Startup Checklist

Only relevant if `private/skills/session_init.md` doesn't exist yet, meaning
there's no private instance to load its own checklist from. Once one exists,
it supersedes this section.

1. **Read `private/profile.yml`** — the structured facts (comp floor, constraints,
   lane definitions, title lists). Framework skills reference these as variables;
   never hardcode a personal figure into anything that could end up in `framework/`
   or the public repo root.
2. **Read `private/data/open_threads.md` and the top entry of
   `private/data/session_log.md`** if they exist — what's open and due, plus recent
   context. A brand-new instance won't have these yet; that's expected.
3. **Regenerate and read the context map**: run
   `python3 framework/scripts/build_context_map.py`, then read
   `private/.cache/context_map.md` — skill routing plus the ripple map. Before editing
   any `framework/` or root-doc file, consult its ripple section and touch every
   mirror it names in the same batch. (Once your private instance has the daily-log
   tool, its `open` step does this for you automatically.)
4. **Read `private/experience_summary.md`** — the verified backbone, if the task
   produces any content about the candidate.
5. **Read `framework/README.md`** — the index of the public half; it routes to
   skills, templates, and scripts. Then load only the `framework/skills/` files
   relevant to the task at hand. One call scans every skill's routing:
   `grep -rA2 --include='*.md' '^\*\*Load when' framework/skills private/skills`.
6. **Read `private/job_tracker.csv`** if the task touches applications.
7. **Read the persistent context store**, if the setup has one (a Claude
   Project's knowledge base or similar) and the assistant has read access to it.
   It's a live store, not merely the mechanism that delivered the map file as
   static context, so read what it carries at startup like any other state file.
8. **Then stop, and hand off in prose.** Report what init found: what the scripts
   said, any overdue rituals, what's at the top of the open-threads file, and
   anything that changed since the last log entry. Close by naming a few options
   worth doing, written as sentences. Don't put a multiple-choice question in
   front of the user to pick a thread — they'll say what they want in their own
   words. Init's job is to arrive oriented, then wait.

**Init is read-only orientation.** Doing the actual work of the search — board
sweeps, scoring, submissions, outreach sends, standing board watches — waits for
the user to ask, even for a check some file describes as "daily" or
"session-start"; that cadence means "due when the search next runs," not "run
before the user has said a word." Surface what's due; don't do it unasked. Same
for the browser: confirm a connection when the session's real task needs one, not
on arrival.

---

## The public/private boundary (read this before writing to any file)

Before writing content into anything under `framework/`, `README.md`,
`ARCHITECTURE.md`, or this file: if it contains a real dollar figure, a real company
name from the user's search, a real person's name or contact info, or any other
data specific to one person's search rather than the general method, it belongs in
`private/`, not here. When a framework skill needs a personal value, reference it as
a variable (e.g. "the candidate's salary floor") and pull the actual number from
`private/profile.yml` at runtime — never inline it.

Before any `git add` or `git commit` in this (public) repo: run `git status` and
read the output. Don't assume the `.gitignore` caught everything, especially right
after creating a new file or file type.

---

## What to Update Each Session

End-of-session, update the private instance's session log (a new dated entry:
open threads, positioning changes, what happened). Leave `private/skills/session_init.md`
alone unless the directory structure or tool environment itself changed, that file
is meant to be stable. If a change is generally useful — a better search pattern, a
refined triage rule — consider whether it belongs in `framework/skills/` too,
generalized and stripped of personal specifics, so the public side of the repo
stays current.
