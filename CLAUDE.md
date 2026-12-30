# CLAUDE.md — ai-job-search-kit

**This file auto-loads. It is a ROUTER, not a manual.** Everything it points at
is longer and more current than anything restated here would be, so it names
where things live and how to find them, and nothing else. It carries no counts,
no skill list, no script list, and no methodology — those are generated or owned
elsewhere, and a copy here would rot.

This repo is a public-safe framework for running a job search as a structured,
multi-session collaboration with an AI assistant.

---

## Two repos, one directory

```
ai-job-search-kit/          ← PUBLIC repo. The reusable framework.
├── framework/              canonical skills, scripts, templates, CONTRACT.md
├── README.md  ARCHITECTURE.md  QUICKSTART.md  CHANGELOG.md  SESSION_INIT.md
└── private/                ← SEPARATE, PRIVATE repo. Gitignored from the public one.
                              The actual search: data, tracker, resume, instance skills.
```

They are committed and pushed **independently**. `private/` is listed in the
public `.gitignore` — it is not a submodule and its contents never appear in the
public repo.

**THE BOUNDARY, which is the one mistake here that cannot be undone:** nothing
under `framework/` or at the public root may contain a real dollar figure, a
real company name from the search, a real person's name or contact, or anything
else specific to one person rather than to the general method. When a framework
file needs a personal value it names the variable ("the candidate's salary
floor") and reads the number from `private/profile.yml` at runtime.

**Anything about the person running the search goes under `private/`, always.**
Before any `git add` in the public repo, run `git status` and read it.

---

## Start here, every session

```bash
python3 private/scripts/daily_log.py open
```

Run it from the kit's root. **No `private/` yet?** To run a job search, read
`SESSION_INIT.md`, which sets it up. To work on the kit for everyone, skip the
setup and follow `CONTRIBUTING.md`.

That one command creates the day's working file, prints anything waiting (an
open cross-harness handoff, a sweep left open, the count of scored roles never
applied to), and **regenerates `private/.cache/context_map.md`.**

---

## How to find a skill or a script — do this before inventing either

**`private/.cache/context_map.md` is the index.** It is generated fresh at every
`open` from the files themselves, never hand-maintained, and it contains:

- **every skill** in `framework/skills/` and `private/skills/`, each with the
  trigger for when to load it, and
- **every script** in `framework/scripts/` and `private/scripts/`, each with the
  one-line job it does.

**Read it before you design a process, score something, write a document, or
write a one-off query. The answer is usually already a skill or already a
command.** The failure mode is not that the map is missing; it is that a session
generates it, prints one line, and forgets it exists while context compaction
drops the older output. In Claude Code, hooks in `.claude/settings.json` put a
short routing list back at start, after compaction and on each message; other
harnesses have no such delivery and rely on the map.

If the map is absent, both halves are discoverable directly — skills by their
`Load when:` header, scripts by their first docstring line:

```bash
grep -rA2 --include='*.md' '^\*\*Load when' framework/skills private/skills
```

---

## The files that own what this one deliberately does not

| for | read |
|---|---|
| full layout, startup checklist, public/private rules | `SESSION_INIT.md` |
| this instance's scope, overrides and footguns | `private/CLAUDE.md` |
| the instance's own manual — loads first, every session | `private/skills/session_init.md` |
| what `private/` must contain, and every schema | `framework/CONTRACT.md` |
| why it is built this way | `README.md`, `ARCHITECTURE.md` |
| job sites' terms, privacy, liability | `TERMS_AND_PRIVACY.md` |
| changing the kit for everyone: the roles and the pull-request path | `CONTRIBUTING.md`, then `framework/dev/CLAUDE.md` |

---

## Standing rules

These are the rules here. If a `CLAUDE.md` in any parent directory is also
loaded, it belongs to different work and **does not govern this repo** — where
the two disagree about this kit, this file and `private/CLAUDE.md` win. Do not
assume such a file exists; usually none does.

- **Never push.** No `git push`, no remote writes, no `gh` write commands. The
  owner pushes both repos themselves.
- **Commit freely.** In this kit the commit IS the safety mechanism — the
  daily-log tool makes or amends one commit per day and every checkpoint is a
  `git checkout --` recovery point. A rule from elsewhere that forbids
  committing would disable recovery entirely; it does not apply here.
- **Both repos stay on `main`.** No branching, no checkouts. The exception is a
  contributor's own fork, where the work goes on a branch (`CONTRIBUTING.md`),
  and an admin checking out a pull request after reading its diff.
- **Before you first read a job site with any tool in a session, tell the user**
  that the site may restrict automated tools, that the account at risk is
  theirs, and where its current terms are. Then let them choose. The link is the
  `**Site terms:**` line in `framework/skills/boards/<site>.md`; if there is
  none, find the page. This covers profiles and single postings, not only sweeps. A sweep
  of many employers' own boards is one notice for the run
  (`framework/skills/ats-board-sweep.md`).
- **If you clobber a file, recover it from git. Never reconstruct it from
  memory.** `git show <commit>:<path>` or `git checkout -- <path>`. Only work
  since the last checkpoint is unrecoverable.
- **Never submit an application or send a message without the owner reviewing
  it first**, and
  never choose which roles to apply to unilaterally — present the list and let
  them pick.
- **Running a search owes the public half nothing**: no changelog entry, no
  reviews. A contributor or an admin (`kit.role` in `private/profile.yml`) reads
  `framework/dev/CLAUDE.md` before changing `framework/`, a root document, any
  skill, or how a data file is used. Nobody else needs that folder.
- **Generated files are never hand-edited.** Fix the source and regenerate.
  `private/data/dashboard/` holds every rendered view (calendar, contact index,
  funnel, application history) and its README is generated by scanning it;
  `private/.cache/context_map.md` comes from the skill and script headers.
