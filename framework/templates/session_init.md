# Skill: Session Init

**Load when:** every session, first, before any other task. This is the one
exception to "load on demand" that applies to every other file in `skills/`.

**Depends on:** `profile.yml`, `experience_summary.md`, `data/open_threads.md`
and `data/session_log.md`.

<!-- Copied from framework/templates/session_init.md. It works as it stands; the
     one section to fill in is Tool notes. Keep it stable: anything that needs a
     date to make sense goes in data/session_log.md, not here. The reasoning is
     in framework/skills/session-continuity.md. -->

---

## Startup checklist

1. Run `python3 private/scripts/daily_log.py open` from the kit's root. It
   creates the day's notes file, `private/temp/today.md`, and builds
   `private/.cache/context_map.md`. Write the day's notes to that exact path:
   notes put in a `temp/` at the kit's root are never saved.
2. Read `private/.cache/context_map.md`. It lists every skill with its trigger
   and every script with its job. Check it before inventing either.
3. Read `profile.yml`, then `data/open_threads.md`, then the top entry of
   `data/session_log.md`.
4. **If `data/open_threads.md` has a "Setting up" section, that is the work.**
   Offer the first unfinished line and do it with the owner. Ask for facts one
   group at a time and write down the answers. Never fill in a fact, a figure
   or a preference the owner has not given.
5. Read `experience_summary.md` if the task writes anything about the owner,
   and `job_tracker.csv` if it touches applications.
6. Read `framework/README.md`, the index of the shared half: templates, skills
   and scripts. Then load only the `framework/skills/` files the task needs.
7. **Before you first read a job site with any tool in a session**, a single
   posting or profile included, tell the owner it may restrict automated tools
   and that the account at risk is theirs, and give them its current terms: the
   `**Site terms:**` line in `framework/skills/boards/<site>.md`, or the page
   you find. Then let them choose.
8. Say what is open and due, then wait for the owner to choose.

## Directory map

The default layout, described in `framework/CONTRACT.md`. Note any difference
here.

## Where current state lives

| for | read |
|---|---|
| what is open and due | `data/open_threads.md` |
| recent history | `data/session_log.md`, newest first |
| verified facts | `experience_summary.md` |
| salary floor, constraints, lanes | `profile.yml` |
| applications | `job_tracker.csv` |

## Tool notes (your environment)

To fill in: which assistant and which browser tools are in use, and anything
about this machine a session must know before it starts.

## What to update each session

Log events as they happen, in `private/temp/today.md`, not from memory at the
end. Save a recovery point with `python3 private/scripts/daily_log.py close
--mid-day` as often as you like.

At the end, in this order:

1. Rewrite `data/open_threads.md` to match reality. The next session reads it
   first.
2. Move any lasting rule into the skill it belongs to.
3. Run `python3 private/scripts/daily_log.py close`. It saves the notes into the
   log, regenerates the views and makes the day's commit.
