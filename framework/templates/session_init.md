# Template: session_init.md
#
# KEEP THE `**Load when:**` LINE when you copy this. The skill linter and the
# context map both read it, and a copy without one warns on the very first
# generator run of a brand-new instance -- the first thing a new user sees.
#
# Copy this to private/skills/session_init.md. This is the one skill file
# that loads every session unconditionally, unlike everything else in
# skills/, which loads only on demand. See
# framework/skills/session-continuity.md for the full reasoning.

**Load when:** every session, first, before any other task. This is the one
exception to "load on demand" that applies to every other file in `skills/`.
#
# This file is meant to be stable enough to load once into a persistent
# context feature (a Claude Project's knowledge base, or similar) and mostly
# forget about. If you're about to add something to this file that needs a
# date attached to make sense ("as of," "currently," "this week"), that's
# the signal it belongs in your session log file instead, not here.

# Skill: Session Init

**Load when:** every session, first, before any other task.

**Depends on:** `profile.yml`, `experience_summary.md`, and whichever file
you use as your dynamic session log (see
`framework/skills/session-continuity.md` for why that should be a separate
file from this one).

---

## Directory map

Sketch your actual `private/` layout here if it differs from the default
(`skills/`, `feedback/`, `resume/` subdirectories described in
`framework/CONTRACT.md`). If you're using the default layout, this section
can just point back there instead of repeating it.

## Startup checklist

Adapt this to your actual file names, but the shape holds:

1. Read `profile.yml`, the structured facts.
2. Read your open-threads / current-state file and the top (most recent)
   entry of your session log — what's open and due, plus recent positioning.
3. If your instance has the daily-log tool, run its `open` step: it creates
   the day's working-notes file (`private/temp/today.md`) and regenerates a
   gitignored `private/.cache/context_map.md` — skill routing plus the ripple
   map. **Write the day's notes to that exact path.** Every script resolves
   its paths from its own location, so they all read and write under
   `private/` regardless of where you invoke them; if your repo also has a
   root-level `temp/`, notes written there are silently never folded, and
   both directories are gitignored so nothing warns you. Read that map;
   before editing any `framework/` or root-doc file, consult its ripple
   section and touch every mirror it names in the same batch. (No daily-log
   tool yet? Run `framework/scripts/build_context_map.py` directly.)
4. Read `experience_summary.md`, the verified backbone.
5. Read `framework/README.md` — the small index of the public half; it
   routes to skills, templates (canonical shapes for every generated file
   type — check before creating any file), and scripts. Then load only the
   `framework/skills/` files relevant to the task at hand.
6. Read your tracker file if the task touches applications.
7. Confirm any browser or tool state your workflow depends on.
8. Ask which thread you're picking up, if it's not already obvious.

## Where to find current state

Point to the actual files: which one has your current positioning and
strategy, which one has open threads and recent history, which one has
verified facts. Don't restate the content here, just say where it lives.

## Tool Notes (your environment specifics)

Whatever is specific to your actual setup: which tools you use for browser
automation or file access, environment quirks, usernames, anything a session
needs to know before touching your actual machine or accounts that isn't
captured elsewhere.

## What to update each session

During the session, log events as they happen — a submitted application, a
learned ATS quirk — to your working-notes file, not from memory at the end.

End of session, in order (the startup checklist reads these at the next
session start, so they must be true at close):

1. Rewrite your open-threads / current-state file to match reality — it's the
   first thing the next session reads.
2. Promote durable learnings into the relevant skill file — a rule that will
   hold across sessions, not a one-off (those stay in the log).
3. If you use the daily-log tool, run its `close` (folds the day's notes,
   regenerates any generated views, makes the single daily commit); otherwise
   update your session log by hand. Mid-session, checkpoint with
   `close --mid-day` instead — same fold and amended commit, but it never runs
   a dated ritual, so a checkpoint can't claim one that hasn't happened.

Leave THIS file alone unless the directory structure or your tool environment
itself changed — it's a stable map, not a log. The full end-of-session
reasoning lives in `framework/skills/session-continuity.md`.
