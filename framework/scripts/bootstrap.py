#!/usr/bin/env python3
"""Bootstrap a private instance: QUICKSTART steps 1 and 2 in one command.

Creates the private/ directory layout, copies every template and tool into
place, seeds the empty state files, and initializes private/ as its own git
repository. Safe to re-run: existing files are never overwritten.

Run from anywhere inside the framework repo:
  python3 framework/scripts/bootstrap.py

What it does NOT do: fill in profile.yml, generate experience_summary.md
(that's an adversarial interview, not a form — see
framework/skills/verified-experience-interview.md), or decide your lanes.
It prints those next steps when it finishes.
"""
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
FRAMEWORK = REPO / "framework"
PRIVATE = REPO / "private"

DIRS = [
    # private skills/boards and skills/ats start EMPTY on purpose: the
    # MECHANICS of each surface ship in framework/skills/boards and /ats, and a
    # private file of the same name is created on demand, from
    # templates/skill_surface.md, only when the search has something of its own
    # to say about that surface (an OVERLAY). The directories exist so the shape
    # is visible before the first one is written. Which folder an overlay sits
    # in (normally the like-named one; one written before its framework skill
    # changed folder stays valid where it is) is stated once, in CONTRACT.md's
    # layout block.
    "skills/communications", "skills/boards", "skills/ats",
    # data/contacts and data/assessments start EMPTY for the same reason as
    # boards/ and ats/: one file per person, one per assessment platform,
    # created when the person or the platform exists. An assessment card in
    # particular is written AFTER a real sitting -- a card for a platform
    # nobody has used is invented guidance wearing the authority of measured
    # guidance.
    "data/companies", "data/contacts", "data/assessments", "data/archive",
    # Every human-readable rendered view lands here, so the candidate has one
    # place to look instead of hunting them among the data layer's one-off
    # analyses. A web view renders its README on arrival, which is the whole
    # point on a phone.
    "data/dashboard",
    # sweeps/ takes the procedurally generated search output and analysis/ the
    # dated one-off studies, because both accumulate without bound and burying
    # the handful of live-state files under forty of them is how a data layer
    # stops being browsable.
    "data/sweeps", "data/analysis",
    # probe_logs/ keeps the dated probe history behind each board or ATS skill,
    # which a skill no longer carries (a skill holds learnings, not history).
    "data/probe_logs",
    # data/answers/ is deliberately NOT created here: it is optional and holds
    # contact details, so it appears only when the owner starts using it.
    # data/ats_boards/ is deliberately NOT created here either: it is optional
    # (CONTRACT.md), its terms and vocabulary files are one person's search and
    # have no template, and ats_harvest.py creates board_notes.csv with its
    # header on the first real sweep of the board map.
    # agents/ starts EMPTY: an overlay is written only when this search adds
    # something to a public sub-agent record (CONTRACT.md, "Agent records").
    "agents", "scripts", "feedback", "resume",
    # Ignored working folders (CONTRACT.md, "Working folders").
    "temp", "run", ".cache",
]

COPIES = [  # (source relative to framework/, destination relative to private/)
    # On-demand templates (company_brief.md, contact_record.md, feedback.md)
    # are intentionally
    # NOT listed here: they're canonical shapes created when the need arises,
    # not files that must exist at setup. Don't "fix" their absence by adding
    # them — see the 2026-07-16 CHANGELOG entry.
    ("templates/profile.yml", "profile.yml"),
    ("templates/experience_summary.md", "experience_summary.md"),
    ("templates/tracker_schema.csv", "job_tracker.csv"),
    ("templates/session_init.md", "skills/session_init.md"),
    # skill_surface.md is NOT copied: it is a shape to create FROM, on demand,
    # not a file every instance must start with.
    ("templates/resume_content.yml", "resume/resume_content.yml"),
    ("scripts/build_resume.py", "resume/build_resume.py"),
    ("scripts/build_history.py", "scripts/build_history.py"),
    ("scripts/daily_log.py", "scripts/daily_log.py"),
    ("scripts/sweep.py", "scripts/sweep.py"),
    ("scripts/backlog.py", "scripts/backlog.py"),
    ("scripts/fit_score.py", "scripts/fit_score.py"),
    ("scripts/funnel_report.py", "scripts/funnel_report.py"),
    ("scripts/fetch_jds.py", "scripts/fetch_jds.py"),
    ("scripts/build_contact_index.py", "scripts/build_contact_index.py"),
]

# KEEP THIS LIST IN STEP WITH framework/scripts/. A script that three skills
# reference and bootstrap never copies is a dangling reference on every fresh
# instance and on none of the developed ones -- which is why `funnel_report.py`
# sat missing here while working fine in the instance it was written in. The
# check that finds it is comparing this list against the directory, and it is
# worth running whenever a script is added.


SEEDS = {
    ".gitignore":
        "# hand scratch, run folders (swept) and regenerated views\ntemp/\nrun/\n.cache/\n"
        "*.pyc\n__pycache__/\ndata/ats_boards/.lock\ndata/ats_boards/ats/.lock\n"
        "data/ats_boards/*.tmp\n",
    "data/session_log.md":
        "# Session Log\n\nChronological session notes, newest first. The"
        " daily-log tool (scripts/daily_log.py) folds each day's working"
        " notes in above this line's first entry.\n",
    "data/open_threads.md":
        "# Open Threads\n\n> Small, mutable, read FIRST at every session"
        " start. Overwritten (not appended to) at every session close:"
        " what's open, what's due, who's owed a follow-up — and nothing"
        " else. History lives in session_log.md; this file is only ever"
        " the current state.\n",
    "data/pending_outreach.md":
        "# Pending Outreach Queue\n\n> State only: connection requests"
        " sent, messages queued for acceptance, threads awaiting a reply."
        " The how-to lives in skills/communications/.\n",
    "data/rituals.yml":
        "# Last-run stamps for non-daily rituals (machine-managed).\n"
        "# daily_log.py open/status warn when cadence_days has elapsed;\n"
        "# stamp with: daily_log.py ritual <name>."
        " cadence_days null = on demand.\n"
        "weekly_review:\n  cadence_days: 7\n  last_run: null\n"
        "  note: funnel report + staleness sweeps — see the"
        " search-apply-ritual skill\n",
}


def main():
    made = skipped = 0
    for d in DIRS:
        (PRIVATE / d).mkdir(parents=True, exist_ok=True)

    for src, dst in COPIES:
        source, dest = FRAMEWORK / src, PRIVATE / dst
        if dest.exists():
            print(f"  skip (exists): private/{dst}")
            skipped += 1
        else:
            shutil.copy2(source, dest)
            print(f"  created:       private/{dst}")
            made += 1

    for rel, text in SEEDS.items():
        dest = PRIVATE / rel
        if dest.exists():
            print(f"  skip (exists): private/{rel}")
            skipped += 1
        else:
            dest.write_text(text, encoding="utf-8")
            print(f"  created:       private/{rel}")
            made += 1

    if not (PRIVATE / ".git").exists():
        result = subprocess.run(["git", "init", "-q"], cwd=PRIVATE)
        print("  git:           initialized private/ as its own repository"
              if result.returncode == 0 else
              "  git:           init failed — run 'git init' in private/ yourself")
    else:
        print("  git:           private/ is already a repository")

    print(f"\nBootstrap complete: {made} created, {skipped} left alone.")
    print("""
Next steps (QUICKSTART.md has the detail):
  3. Fill in private/profile.yml — every field is a fact about you.
  4. Generate private/experience_summary.md via the adversarial interview —
     load framework/skills/verified-experience-interview.md for the method.
  5. Fill in skills as you need them, not as a batch.
  6. Personalize private/skills/session_init.md — it starts as the generic
     template; fill in your directory map, where your state lives, tool notes.
  7. Point an assistant at the repo root; SESSION_INIT.md does the rest.""")


if __name__ == "__main__":
    if not FRAMEWORK.is_dir():
        sys.exit("Run this from inside the framework repository.")
    main()
