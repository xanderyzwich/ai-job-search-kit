#!/usr/bin/env python3
"""Daily session-log tool: split/assemble plus one commit per day.

Workflow:
  open    create private/temp/today.md, a cheap working file for the day's entries —
          append session notes there during the day instead of editing the
          full log. Also refreshes private/.cache/context_map.md (skill routing + the
          ripple map) so "what to touch when" is in context from the start.
  handoff print an open cross-harness handoff (--clear marks it consumed).
          Protocol: framework/skills/cross-harness-handoff.md
  close   fold private/temp/today.md into the top of data/session_log.md, archive
          entries older than ARCHIVE_DAYS into data/archive/YYYY-MM.md,
          regenerate data/dashboard/application_history.md, then stage everything and
          commit as the single daily commit "log: YYYY-MM-DD" — amending
          today's commit if it exists and hasn't been pushed yet
  close --mid-day
          the same fold/regenerate/amend, but NEVER runs the weekly review.
          This is the mid-session checkpoint: run it as often as you like to
          keep an amended recovery point current. Bare `close` is end-of-day
          and is the only form that can run and stamp the weekly review.
  sweep [--delete]
          list run/ folders untouched for RUN_KEEP_DAYS; --delete removes them.
          close lists them too and never deletes
  status  show whether a working file and/or today's commit exist
  ritual NAME
          stamp a non-daily ritual as run today in data/rituals.yml —
          e.g. `daily_log.py ritual weekly_review`

`open` and `status` also print overdue warnings for any ritual in
data/rituals.yml whose cadence_days has elapsed since its last_run, so a
skipped weekly ritual announces itself at session start instead of waiting
to be discovered.

Weekly review — anchored to Friday's close (not a rolling 7-day timer):
  A ritual carrying `anchor: <weekday>` in rituals.yml (weekly_review =
  friday) is "due" whenever its last_run predates the most recent occurrence
  of that weekday. So the weekly review comes due every Friday and STAYS due
  until it runs — a skipped Friday simply carries forward. When a bare `close`
  runs and the weekly review is due, close first runs the funnel report, writes
  data/dashboard/funnel_report.md, stamps weekly_review, and makes its OWN commit
  ("weekly-review: YYYY-MM-DD") — separate from the daily "log:" commit that
  follows. `open` flags the weekly review when it's due so the next session
  picks up a missed Friday and closes it out.

  `close --mid-day` never runs it, and says so when it skips. The reason is
  that the review is only half script: the funnel report is automated, but the
  staleness sweeps and the passed-date scan are in-session judgment work. Since
  the checkpoint discipline asks for frequent mid-session closes, without this
  flag the FIRST checkpoint of any due Friday would stamp a weekly review whose
  judgment half never ran. A skip carries forward harmlessly; a false stamp does
  not, because the ritual stops announcing itself.

Notes:
  - close stages the whole working tree (git add -A), on purpose: the daily
    commit carries the day's tracker edits and regenerated views together.
    The weekly-review commit is made first and stages only its own two
    artifacts (data/dashboard/funnel_report.md, data/rituals.yml) so it stays distinct.
  - Remote pushes still happen through your own git client; this script only makes
    local commits. Amending stops automatically once today's commit has
    been pushed (a pushed commit gets an addendum commit instead).

Usage: python3 scripts/daily_log.py {open|close [--mid-day]|status|sweep [--delete]}
"""
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "session_log.md"
TODAY_FILE = ROOT / "temp" / "today.md"
# A repo-root temp/today.md is NOT read by anything here — every path in this
# file resolves under ROOT (private/). It has silently swallowed a day's notes
# twice, because both directories are gitignored and writing to the wrong one
# raises nothing. Detected and reported rather than left to fail quietly.
DECOY_FILE = ROOT.parent / "temp" / "today.md"
ARCHIVE_DIR = ROOT / "data" / "archive"
# Sweep and review run folders. Anything here may be deleted once stale; a file
# that acquires a reader graduates to data/ (CONTRACT, "Working folders").
RUN_DIR = ROOT / "run"
OPEN_SWEEP = ROOT / "data" / "sweep_open.json"
RUN_KEEP_DAYS = 60
RITUALS = ROOT / "data" / "rituals.yml"
FUNNEL_MD = ROOT / "data" / "dashboard" / "funnel_report.md"
ARCHIVE_DAYS = 21

HEADER_RE = re.compile(r"^## Session Notes \((\w{3} \d{1,2} \d{4})", re.M)

ANCHOR_WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
                   "friday": 4, "saturday": 5, "sunday": 6}

RITUAL_HEADER = (
    "# Last-run stamps for non-daily rituals (machine-managed).\n"
    "# daily_log.py open/status warn when cadence_days has elapsed;\n"
    "# stamp with: daily_log.py ritual <name>. cadence_days null = on demand.\n"
    "# anchor: <weekday> makes a ritual due-by-weekday (weekly_review = friday);\n"
    "# it runs and is committed separately at that day's `close`.\n")


ROLES = ("user", "contributor", "admin")


def require_yaml():
    """Stop with an instruction, before anything is written, when PyYAML is missing."""
    try:
        import yaml  # noqa: F401
    except ImportError:
        sys.exit("PyYAML is not installed, and this tool needs it. Nothing was changed.\n"
                 "See what is missing and the command that installs it:\n"
                 f"  python3 {ROOT.parent / 'framework' / 'scripts' / 'bootstrap.py'} --check")


def require_git_identity():
    """Stop before the notes are folded when git cannot make the commit."""
    if git("var", "GIT_COMMITTER_IDENT", check=False).returncode != 0:
        sys.exit("git does not know who you are, so the daily commit cannot be made."
                 " Nothing was changed. Set both, then run this again:\n"
                 '  git config --global user.name "Your Name"\n'
                 '  git config --global user.email "you@example.com"')


def kit_role():
    """`kit.role` in profile.yml: user (the default), contributor or admin.

    It decides which checks on the PUBLIC half are printed. Someone running a
    job search owes the framework's history nothing, so they never see them."""
    try:
        import yaml
        data = yaml.safe_load((ROOT / "profile.yml").read_text(encoding="utf-8"))
        role = str(((data or {}).get("kit") or {}).get("role") or "user").lower()
    except Exception:
        return "user"
    return role if role in ROLES else "user"


def load_rituals():
    if not RITUALS.exists():
        return {}
    import yaml
    return yaml.safe_load(RITUALS.read_text(encoding="utf-8")) or {}


def write_rituals(data):
    import yaml
    RITUALS.write_text(RITUAL_HEADER + yaml.safe_dump(data, sort_keys=False),
                       encoding="utf-8")


def stamp_ritual(name):
    """Set a ritual's last_run to today. Returns True if the name existed."""
    data = load_rituals()
    if name not in data or not isinstance(data[name], dict):
        return False
    data[name]["last_run"] = date.today().isoformat()
    write_rituals(data)
    return True


def most_recent_weekday(weekday, ref=None):
    """Date of the most recent given weekday (Mon=0..Sun=6) on or before ref."""
    ref = ref or date.today()
    return ref - timedelta(days=(ref.weekday() - weekday) % 7)


def anchored_due(info, ref=None):
    """True if a weekday-anchored ritual's last_run predates the most recent
    occurrence of its anchor weekday (i.e. this week's — or a missed earlier
    week's — instance hasn't run yet)."""
    weekday = ANCHOR_WEEKDAYS.get(str(info.get("anchor", "")).lower())
    if weekday is None:
        return False
    anchor_date = most_recent_weekday(weekday, ref)
    last = info.get("last_run")
    return last is None or date.fromisoformat(str(last)) < anchor_date


def weekly_review_due(ref=None):
    info = load_rituals().get("weekly_review")
    return (isinstance(info, dict) and bool(info.get("anchor"))
            and anchored_due(info, ref))


def ritual_warnings():
    lines = []
    for name, info in load_rituals().items():
        if not isinstance(info, dict):
            continue
        if info.get("anchor"):
            if anchored_due(info):
                weekday = ANCHOR_WEEKDAYS[str(info["anchor"]).lower()]
                anchor_date = most_recent_weekday(weekday)
                last = info.get("last_run") or "never"
                lines.append(
                    f"!! ritual '{name}' due (anchored to {info['anchor']}):"
                    f" last run {last}; anchor {anchor_date}."
                    f" Runs + commits at the next `close`.")
            continue
        cadence = info.get("cadence_days")
        if not cadence:
            continue  # on-demand rituals are stamped for reference only
        last = info.get("last_run")
        if last is None:
            lines.append(f"!! ritual '{name}' has never run"
                         f" (cadence: every {cadence}d)")
            continue
        days = (date.today() - date.fromisoformat(str(last))).days
        if days > cadence:
            lines.append(f"!! ritual '{name}' overdue: last run {last}"
                         f" ({days}d ago, cadence {cadence}d)")
    return lines


def print_ritual_warnings():
    for line in ritual_warnings():
        print(line)


def cmd_ritual(name):
    data = load_rituals()
    if name not in data:
        known = ", ".join(data) or "(none — seed data/rituals.yml first)"
        sys.exit(f"Unknown ritual '{name}'. Known: {known}")
    stamp_ritual(name)
    print(f"Stamped '{name}': {date.today().isoformat()}")


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, check=check,
                          capture_output=True, text=True)


def today_header_date():
    return date.today().strftime("%b ") + str(date.today().day) \
        + date.today().strftime(" %Y")


def day_headings():
    """The ### / #### headings from today's section of the session log.

    They are written as the work happens, one per unit of work, so they
    already read as the day's table of contents — which is exactly what a
    commit body should say. Read AFTER fold_today(), so a day whose single
    commit is amended across several checkpoints accumulates rather than
    losing earlier entries.
    """
    if not LOG.exists():
        return []
    text = LOG.read_text(encoding="utf-8")
    header = f"## Session Notes ({today_header_date()})"
    start = text.find(header)
    if start == -1:
        return []
    rest = text[start + len(header):]
    # stop at the PREVIOUS day, not at any h2 — an END OF DAY block is still today
    nxt = re.search(r"^## Session Notes", rest, re.M)
    section = rest[:nxt.start()] if nxt else rest
    seen, out = set(), []
    for h in re.findall(r"^#{3,4} (.+?)\s*$", section, re.M):
        h = re.sub(r"\*\*|`|__", "", h).strip()
        if h and h not in seen:
            seen.add(h)
            out.append(h)
    return out


def commit_subject(suffix=""):
    """The subject line ALONE. head_is_todays_log_commit() compares against
    this, not against commit_message() — which carries a body, would never
    equal `git log -1 --pretty=%s`, and would therefore make every close
    create a fresh commit instead of amending the day's."""
    return f"log: {date.today().isoformat()}{suffix}"


def commit_message(suffix=""):
    """Subject stays `log: YYYY-MM-DD` so the one-commit-per-day index is
    unchanged; the body lists what was actually done."""
    subject = commit_subject(suffix)
    heads = day_headings()
    if not heads:
        return subject
    shown, extra = heads[:20], len(heads) - 20
    body = "\n".join(f"- {h}" for h in shown)
    if extra > 0:
        body += f"\n- (+{extra} more — see data/session_log.md)"
    return f"{subject}\n\n{body}"


def parse_header_date(text):
    return datetime.strptime(text, "%b %d %Y").date()


def refresh_context_map():
    """Best-effort: rebuild private/.cache/context_map.md (skill routing + ripple map)
    via the framework script, so the 'when to do what' reference is current in
    context from the first moment of the session. Never blocks session start."""
    script = ROOT.parent / "framework" / "scripts" / "build_context_map.py"
    if not script.exists():
        return
    try:
        result = subprocess.run([sys.executable, str(script)], check=False,
                                capture_output=True, text=True)
        first = (result.stdout or "").strip().splitlines()
        if first:
            print(first[0])
        # Generating the map is not the same as reading it. Cowork builds its
        # skill list INTO the session; a Code session only gets a file on disk,
        # and an index nobody opens is an index nobody has. Say so plainly.
        print("  -> READ IT. It is the index of every skill in framework/skills/"
              " and private/skills/\n     with the trigger for each, plus the"
              " ripple map. Check it BEFORE searching for\n     a skill or"
              " editing anything under framework/.")
    except Exception:
        pass


def refresh_contact_index():
    """Best-effort: rebuild the dashboard views.

    Separate from the context map because it answers a different question. The
    map says what the assistant can DO; these say who the search knows, how
    cold each thread is, who brought whom, and what is committed when.

    ONE SCRIPT, TWO VIEWS, on purpose: both parse the same record files, and
    two scripts reading one schema is a mirror waiting to disagree.

    It prints the count of contacts awaiting a decision rather than the whole
    index, because a number in the session banner is read and a table is
    scrolled past. The cost of not surfacing it is measured: nine warm
    recruiter introductions went untouched for three months, including one who
    had volunteered a weekly cadence and a direct phone channel, and one of the
    nine had already produced an interview."""
    script = ROOT.parent / "framework" / "scripts" / "build_contact_index.py"
    if not script.exists():
        return
    try:
        r = subprocess.run([sys.executable, str(script)], check=False,
                           capture_output=True, text=True)
        lines = [l for l in (r.stdout or "").strip().splitlines() if l.strip()]
        for l in lines:
            print(l)
        if lines:
            for name in ("build_dashboard.py", "build_data_index.py"):
                extra = ROOT.parent / "framework" / "scripts" / name
                if not extra.exists():
                    continue
                e = subprocess.run([sys.executable, str(extra)], check=False,
                                   capture_output=True, text=True)
                # Normally silent -- these just rewrite an index. But the data
                # index also checks the data layer against CONTRACT, and a
                # conformance gap found and never shown is a check that does
                # nothing. Surface it, and only it.
                line = (e.stdout or "").strip()
                if "undocumented" in line and ", 0 undocumented" not in line:
                    print("  !! " + line + " — see data/README.md Conformance.")
            print("  -> data/dashboard/ — calendar, contact index, funnel, history."
                  " All committed, so they read from a phone.")
    except Exception:
        pass


def run_weekly_review():
    """Friday-anchored weekly review, run as part of `close` but committed on
    its own. Refreshes the funnel report into data/dashboard/funnel_report.md, stamps
    weekly_review, and commits just those two artifacts as
    "weekly-review: YYYY-MM-DD" — separate from the daily "log:" commit.

    The judgment steps of the review (staleness sweeps, open-thread date scan;
    see framework/skills/search-apply-ritual.md) are done in-session before
    close; this formalizes the measurable, stampable part."""
    funnel = ROOT.parent / "framework" / "scripts" / "funnel_report.py"
    output = ""
    if funnel.exists():
        try:
            result = subprocess.run([sys.executable, str(funnel)], check=False,
                                    capture_output=True, text=True)
            output = (result.stdout or "").strip()
        except Exception:
            output = ""
    header = (f"# Weekly Funnel Report\n\n"
              f"> **READ BY: the candidate.** Rendered"
              f" {date.today().isoformat()} at the Friday weekly close, and"
              f" committed so it reads from a phone with the machine off.\n>\n"
              f"> **GENERATED FILE — do not hand-edit**; it is rewritten each"
              f" time `close` runs on/after a due Friday.\n\n")
    FUNNEL_MD.parent.mkdir(parents=True, exist_ok=True)
    FUNNEL_MD.write_text(header + "```\n" + output + "\n```\n", encoding="utf-8")
    stamp_ritual("weekly_review")

    git("add", str(FUNNEL_MD), str(RITUALS))
    if git("diff", "--cached", "--quiet", check=False).returncode != 0:
        git("commit", "-m", f"weekly-review: {date.today().isoformat()}")
        print(f"Weekly review: funnel refreshed + stamped; committed"
              f" (weekly-review: {date.today().isoformat()}).")
    else:
        print("Weekly review ran; no artifact changes to commit.")
    if output:
        print("\n" + output)


def warn_decoy():
    """Report a repo-root temp/today.md. Nothing reads it, so a day's notes
    written there are lost at close with no error anywhere."""
    if not DECOY_FILE.exists():
        return
    print(f"WARNING: {DECOY_FILE} exists and is NOT the working file — no"
          f" tool reads it.\n         Move its contents into"
          f" {TODAY_FILE.relative_to(ROOT.parent)} before close, or that"
          f" work will be missing from the log.")



def warn_stranded_log_entries():
    """Report any `## ` heading above the log's first `## Session Notes`.

    THE SILENT LOSS THIS EXISTS FOR, measured 2026-11-04. `fold_today()` inserts
    before the first `^## Session Notes` and `archive_old()` scans the same
    HEADER_RE, so ANYTHING ABOVE THAT FIRST CONFORMING HEADER IS INVISIBLE TO
    BOTH -- permanently, and with no error anywhere. Two blocks had been sitting
    in that dead zone: a 97-line entry stranded for three weeks by a
    non-conforming `## 2026-10-13 - ...` heading, and 540 lines of content across
    eleven sections dropped there while a correctly-placed version of the same
    day existed further down.

    Both were written BY HAND, not by `fold_today()` -- which is why no amount of
    care inside the folding path would have caught them, and why the check has to
    look at the file rather than at the writer.

    Same class as the repo-root `temp/today.md` decoy warning: work lands
    somewhere nothing reads, and the absence of an error reads as success. This
    one would have fired every day for three weeks.
    """
    if not LOG.exists():
        return
    text = LOG.read_text(encoding="utf-8")
    first = re.search(r"^## Session Notes", text, re.M)
    head = text[:first.start()] if first else text
    stranded = [m.group(0).strip()
                for m in re.finditer(r"^## .*$", head, re.M)]
    if not stranded:
        return
    where = "above the first `## Session Notes`" if first else (
        "in a log with NO `## Session Notes` header at all")
    print(f"WARNING: {len(stranded)} heading(s) {where} in"
          f" {LOG.relative_to(ROOT.parent)} — UNREACHABLE.")
    for h in stranded[:5]:
        print(f"         {h[:88]}")
    if len(stranded) > 5:
        print(f"         ... and {len(stranded) - 5} more")
    print("         Neither the folder nor the archiver can see them, so that")
    print("         content is silently excluded from every session and from")
    print("         archiving. Move it under a conforming")
    print("         `## Session Notes (Mon D YYYY)` header, or into data/archive/.")


HANDOFF = ROOT / "data" / "handoff.md"


def show_handoff():
    """Print an unconsumed cross-harness handoff at session start.

    The two harnesses have complementary gaps (Code has no browser, Cowork has
    no compaction), so work splits mid-task. A handoff nobody reads is the same
    as no handoff, so `open` surfaces it rather than trusting either session to
    go looking."""
    if not HANDOFF.exists():
        return
    text = HANDOFF.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.strip().upper().startswith("STATUS:"):
            if "OPEN" not in line.upper():
                return
            break
    else:
        return
    print("\n" + "=" * 68)
    print("OPEN HANDOFF in data/handoff.md — read it before doing anything else.")
    print("Act on it, then set STATUS: CLEAR.")
    print("=" * 68)
    marker = "**FROM:**"
    if marker in text:
        print(text[text.index(marker):].rstrip())
    else:
        print("(no FROM: block found — read data/handoff.md directly)")
    print("=" * 68 + "\n")


RECOVERY_LINE = (
    "IF YOU CLOBBER A FILE: recover from git, never reconstruct from memory.\n"
    "  git show <last-commit>:<path>   |   git checkout -- <path>\n"
    "  Only work since the last `close --mid-day` is unrecoverable.")


def warn_project_copy_stale():
    """Cowork runs its INIT from a copy of skills/session_init.md loaded into the
    Cowork project, not from the repo — so that copy drifts silently while the
    repo moves. Skills are discovered from disk and do not have this problem;
    init does. Compare the file's last commit date against the
    project_copy_refresh stamp and say so, because nobody notices otherwise: on
    2026-09-30 the copy was found three commits stale, and one of the three was
    the write_file recovery rule added the same day the footgun fired."""
    init = ROOT / "skills" / "session_init.md"
    if not init.exists() or not RITUALS.exists():
        return
    try:
        stamp = load_rituals().get("project_copy_refresh", {}).get("last_run")
        edited = git("log", "-1", "--format=%ad", "--date=short", "--",
                     str(init), check=False).stdout.strip()
    except Exception:
        return
    if not stamp or not edited:
        return
    if str(edited) > str(stamp):
        # --since is inclusive, and the stamp day's commit is the one that WAS
        # synced — count only commits strictly after it.
        dates = git("log", "--format=%ad", "--date=short", "--", str(init),
                    check=False).stdout.split()
        n = [d for d in dates if d > str(stamp)]
        print(f"\n!! skills/session_init.md edited {edited}; Cowork project copy"
              f" last refreshed {stamp}"
              f"\n   {len(n)} commit(s) behind. Cowork runs INIT from that copy,"
              f" so those edits have NOT reached it."
              f"\n   A COWORK session can fix it (project_write), then:"
              f" daily_log.py ritual project_copy_refresh")


def cmd_handoff(clear=False):
    """Read or clear the cross-harness baton.

    Deliberately a COMMAND rather than something bolted to session start: both
    harnesses may run as single long-lived sessions that cross the boundary many
    times a day, so a trigger tied to init fires once and misses every switch
    after it. The reliable trigger is the person performing the switch, and this
    is the one thing they tell the receiving session to run.
    Protocol: framework/skills/cross-harness-handoff.md"""
    if not HANDOFF.exists():
        print("No handoff file at data/handoff.md.")
        return
    text = HANDOFF.read_text(encoding="utf-8")
    is_open = any(l.strip().upper().startswith("STATUS:") and "OPEN" in l.upper()
                  for l in text.splitlines())
    if clear:
        if not is_open:
            print("Handoff is already CLEAR — nothing to consume.")
            return
        HANDOFF.write_text(text.replace("STATUS: OPEN", "STATUS: CLEAR", 1),
                           encoding="utf-8")
        print("Handoff consumed; STATUS: CLEAR. Commit it with `close --mid-day`.")
        return
    if not is_open:
        print("No open handoff (STATUS: CLEAR).")
        return
    # Picking up a handoff means the OTHER harness has been working, possibly
    # adding or editing skills. A long-lived session's map is from whenever it
    # opened, which may be hours and many commits ago — so re-index here, at the
    # one moment we know the repo has moved underneath us.
    refresh_context_map()
    refresh_contact_index()
    marker = "**FROM:**"
    print("=" * 68)
    print("OPEN HANDOFF — act on it, then: daily_log.py handoff --clear")
    print("=" * 68)
    print(text[text.index(marker):].rstrip() if marker in text
          else "(no FROM: block — read data/handoff.md directly)")
    print("=" * 68)


def show_backlog_summary():
    """One line: how many SCORED roles are sitting at `researching`, unapplied.

    These are not rejections. They are roles that cleared the scoring bar and
    then ran out of daylight at the bottom of a stack rank. Nothing has ever
    surfaced them except someone deciding to comb the tracker by hand, which
    is the same failure as the sweep log, the LinkedIn character cap, the
    context map and the git-recovery rule: the artifact existed and nothing
    pointed at it. So it prints at open, where it cannot be missed."""
    tracker = ROOT / "job_tracker.csv"
    if not tracker.exists():
        return
    try:
        import csv as _csv
        rows = list(_csv.DictReader(tracker.open()))
        if rows and "tech_fit" not in (rows[0].keys()):
            return
        # The bar is DEFINED in backlog.py. Repeating the number here is how
        # two thresholds drift apart with nothing announcing it.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        try:
            import backlog
            from backlog import DEFAULT_MIN, DEFAULT_MARGIN
        except ImportError:
            print("BACKLOG: backlog.py or fit_score.py is missing from scripts/ (re-run bootstrap.py): "
                  "the backlog count was not made.")
            return
        hits = []
        for r in rows:
            if r.get("application_status", "").strip() != "researching":
                continue
            score, _dims = backlog.row_score(r)
            if score is None:
                continue
            # The floor, the no-preferred allowance and the scale a row is on are decided in
            # backlog.py (`row_floor`), so the count at `open` agrees with the list it points at.
            floor, _no_pref = backlog.row_floor(r)
            if score >= floor or max(_dims.values()) >= floor:
                hits.append(r)
        if not hits:
            return
        dates = [m.group(1) for r in hits
                 if (m := re.search(r"(\d{4}-\d{2}-\d{2})", r.get("sweep_id", "") or ""))]
        oldest = f", oldest found {min(dates)}" if dates else ""
        print(f"BACKLOG: {len(hits)} scored roles (clearing the bar: legacy rows {DEFAULT_MIN:.0f},"
              f" or {DEFAULT_MIN-DEFAULT_MARGIN:.0f} with no preferred list; rows scored by the"
              f" labelled method {backlog.fit_score.BAR:.0f})"
              f" still at `researching`{oldest}.")
        print("  python3 scripts/backlog.py   -- read the requirement count,"
              " not just the score")
    except Exception:
        return


ADVANCING = ("phone_screen", "interview", "offer")
STAGE_RANK = {"": 0, "phone_screen": 1, "interview": 2, "offer": 3}


def ratchet_peak_stage():
    """Raise `peak_stage` to match `application_status`, never lower it.

    `application_status` is CURRENT state. The funnel also needs FURTHEST
    state, and one field cannot hold both: the terminal values overwrite the
    advancing ones, so every screen and interview that ends in a rejection
    erases itself and the advance count decays toward zero exactly as a search
    progresses. On one real tracker six advances were reported as one, and the
    deepest of them -- a completed five-round final -- vanished on the day it
    was declined.

    Deriving it on read was tried and does not hold: notes prose says
    'interview' about automated video screeners, scheduling mail, prep and
    negations ('never interviewed'), and a git walk keys on company+role,
    which changes when a row is retitled mid-process. So it is stored, and
    the ratchet keeps it correct without anyone maintaining a second field:
    edit `application_status` exactly as before and this follows.

    It only ever goes up. A status set to `interview` by mistake sticks until
    someone edits the column by hand -- deliberate, because silently lowering
    a high-water mark is the bug this exists to prevent."""
    tracker = ROOT / "job_tracker.csv"
    if not tracker.exists():
        return
    try:
        import csv as _csv
        rdr = _csv.DictReader(tracker.open())
        rows, hdr = list(rdr), list(rdr.fieldnames or [])
        if "peak_stage" not in hdr:
            return
        raised = []
        for r in rows:
            cur = (r.get("application_status") or "").strip()
            if cur not in ADVANCING:
                continue
            if STAGE_RANK[cur] > STAGE_RANK.get((r.get("peak_stage") or "").strip(), 0):
                r["peak_stage"] = cur
                raised.append(f"{r.get('company','')[:28]} -> {cur}")
        if raised:
            with tracker.open("w", newline="") as f:
                w = _csv.DictWriter(f, fieldnames=hdr)
                w.writeheader()
                w.writerows(rows)
            print(f"peak_stage raised on {len(raised)} row(s): " + "; ".join(raised))
    except Exception:
        return


def warn_unswept_rows():
    """Catch a sweep that was never STARTED.

    `open` warns about a sweep left open; nothing caught the opposite and more
    likely mistake — opening a board, scrolling, logging rows, and never
    running `sweep.py start`. Those rows get no sweep_id, no screened count
    and no minutes, which is exactly the state the sweep ledger was built to
    end. So `close` compares the tracker against its last committed version
    and names any row added since that carries no sweep_id.

    A blank sweep_id is legitimate for a referral or an inbound recruiter;
    those never came from a sweep. This only complains about rows whose
    source looks like a board."""
    tracker = ROOT / "job_tracker.csv"
    if not tracker.exists():
        return
    try:
        import csv as _csv
        import io
        old = git("show", f"HEAD:{tracker.relative_to(ROOT)}", check=False).stdout
        if not old:
            return
        before = {(r.get("company", ""), r.get("role", ""))
                  for r in _csv.DictReader(io.StringIO(old))}
        nonsweep = re.compile(r"^(referral|recruiter|spouse|network recruiter)")
        bad = []
        for r in _csv.DictReader(tracker.open()):
            key = (r.get("company", ""), r.get("role", ""))
            if key in before or r.get("sweep_id", "").strip():
                continue
            if nonsweep.match((r.get("source", "") or "").strip().lower()):
                continue
            bad.append(r)
        if not bad:
            return
        print(f"\nUNSWEPT ROWS: {len(bad)} new row(s) have no sweep_id.")
        print("  A sweep ran without `sweep.py start`, so its screened count,")
        print("  already-known count and minutes are gone. Nothing can rebuild them.")
        for r in bad[:6]:
            print(f"    {r.get('source','?')[:18]:18s} {r.get('company','')[:34]}")
        print("  Label them `<board>-unknown` if the sweep itself can't be"
              " reconstructed.")
    except Exception:
        return


def run_changelog_check():
    """Admin only. Advisory: did a public change ship without its CHANGELOG entry?

    The rule is that any change to the public framework owes an entry in the
    same commit, because the changelog is the record of WHY the framework looks
    this way and a commit message is not a substitute. An audit on 2026-10-06
    found nine of fourteen framework commits had none. The misses were not
    random: entries got written for changes that felt large and skipped for
    fixes, which are the ones carrying the most transferable content."""
    chk = ROOT.parent / "framework" / "scripts" / "check_changelog.py"
    if kit_role() != "admin" or not chk.exists():
        return
    try:
        r = subprocess.run([sys.executable, str(chk), "10"], capture_output=True,
                           text=True, check=False)
        if r.returncode != 0:
            print("\n" + (r.stdout or "").strip())
    except Exception:
        return


def run_skill_lint():
    """Advisory skill-header check at close, not on request.

    The header contract is what makes one grep list every skill's routing and
    what makes the generated context map complete. It was enforced by eye until
    2026-10-06, which is the same arrangement that let a 2,207-line file
    accumulate and a delegation rule go unfollowed for two months because nobody
    could find it. Errors here break the scan; warnings are design smells, and
    the size warning is how the next oversized file announces itself early."""
    lint = ROOT.parent / "framework" / "scripts" / "lint_skills.py"
    if not lint.exists():
        return
    try:
        r = subprocess.run([sys.executable, str(lint)], capture_output=True,
                           text=True, check=False)
        out = (r.stdout or "").strip()
        if kit_role() == "user":    # warnings are upkeep of the framework; errors are not
            out = "\n".join(l for l in out.splitlines() if l.startswith("  ERROR"))
        if out and (r.returncode != 0 or "warn" in out):
            print("\n" + out)
    except Exception:
        return


def warn_sweep_left_open():
    """A sweep left open overnight silently mis-attributes the next day's rows.

    `sweep.py end` is what captures `screened`, `already_known` and `minutes`
    — the three numbers that do not survive closing the browser tab. A sweep
    that is never ended loses all three permanently, so a forgotten one is a
    data loss, not an untidiness."""
    open_file = ROOT / "data" / "sweep_open.json"
    if not open_file.exists():
        return
    try:
        import json as _json
        cur = _json.loads(open_file.read_text())
        started = (cur.get("started") or "")[:10]
        stale = started and started != date.today().isoformat()
        print(f"SWEEP STILL OPEN: {cur.get('sweep_id')} (started {started})"
              + ("  <- from a PREVIOUS DAY" if stale else ""))
        print("  Close it: python3 scripts/sweep.py end --screened N --known N"
              " --minutes N")
        if stale:
            print("  Its screened/known/minutes counts are already unrecoverable;"
                  " close it with what you know and say so in --note.")
    except Exception:
        return


def cmd_open():
    TODAY_FILE.parent.mkdir(exist_ok=True)
    refresh_context_map()
    refresh_contact_index()  # always refresh, even on re-open
    warn_decoy()
    warn_stranded_log_entries()
    # Printed rather than left to session_init.md because Cowork takes its init
    # from a PROJECT-LOADED copy of that file, which drifts from the repo. The
    # tool output reaches both harnesses; the skill file does not.
    print(RECOVERY_LINE)
    warn_project_copy_stale()
    show_backlog_summary()
    warn_sweep_left_open()
    show_handoff()
    if TODAY_FILE.exists():
        print(f"{TODAY_FILE.relative_to(ROOT.parent)} already exists; append to it.")
    else:
        TODAY_FILE.write_text(
            f"## Session Notes ({today_header_date()})\n\n", encoding="utf-8")
        print(f"Created {TODAY_FILE.relative_to(ROOT.parent)}")
    if weekly_review_due():
        print("NOTE: weekly review is due (Friday-anchored). Do the staleness"
              " sweeps in-session, then run `close` — it will run the funnel,"
              " stamp the ritual, and make its own weekly-review commit.")


def fold_today():
    """Fold private/temp/today.md into the log. True if folded.

    One heading per day. `close` is meant to be run at every checkpoint, not
    only at end of day, so a heading per fold would give an active day three
    or four headings for the same date — which reads as three separate days
    and breaks the "top entry is the most recent context" assumption every
    session start relies on. If the newest entry is already today's, the
    notes are appended to the END of it: within a day that keeps entries in
    the order they were recorded, and across days the log stays newest-first.
    """
    if not TODAY_FILE.exists():
        return False
    body = TODAY_FILE.read_text(encoding="utf-8").strip()
    header = f"## Session Notes ({today_header_date()})"
    if not body or body == header:
        TODAY_FILE.unlink()
        return False

    log_text = LOG.read_text(encoding="utf-8")
    match = re.search(r"^## Session Notes", log_text, re.M)

    if match and log_text[match.start():].startswith(header):
        # Today already has a heading — append into it rather than repeat it.
        following = re.search(r"^## Session Notes", log_text[match.end():], re.M)
        insert_at = (match.end() + following.start() if following
                     else len(log_text))
        addition = body[len(header):] if body.startswith(header) else body
        addition = addition.strip()
        LOG.write_text(
            log_text[:insert_at].rstrip("\n") + "\n\n" + addition + "\n\n"
            + log_text[insert_at:], encoding="utf-8")
    else:
        idx = match.start() if match else len(log_text)
        LOG.write_text(log_text[:idx] + body + "\n\n" + log_text[idx:],
                       encoding="utf-8")

    TODAY_FILE.unlink()
    return True


def archive_old():
    """Move whole entries older than ARCHIVE_DAYS to monthly archive files.

    Entries are newest-first, so everything from the first too-old header to
    the end of the file gets moved. Returns the number of entries archived.
    """
    cutoff = date.today() - timedelta(days=ARCHIVE_DAYS)
    text = LOG.read_text(encoding="utf-8")
    split_at = None
    for match in HEADER_RE.finditer(text):
        try:
            if parse_header_date(match.group(1)) < cutoff:
                split_at = match.start()
                break
        except ValueError:
            continue
    if split_at is None:
        return 0

    old, kept = text[split_at:], text[:split_at].rstrip() + "\n"
    LOG.write_text(kept, encoding="utf-8")
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    headers = list(HEADER_RE.finditer(old))
    count = 0
    for i, match in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(old)
        try:
            entry_date = parse_header_date(match.group(1))
        except ValueError:
            entry_date = cutoff
        dest = ARCHIVE_DIR / f"{entry_date:%Y-%m}.md"
        with open(dest, "a", encoding="utf-8") as f:
            f.write(old[match.start():end].rstrip() + "\n\n")
        count += 1
    return count


def head_is_todays_log_commit():
    result = git("log", "-1", "--pretty=%s", check=False)
    return result.stdout.strip() == commit_subject()


def head_is_pushed():
    upstream = git("rev-parse", "--abbrev-ref", "@{u}", check=False)
    if upstream.returncode != 0:
        return False  # no upstream configured — safe to amend
    contained = git("merge-base", "--is-ancestor", "HEAD",
                    upstream.stdout.strip(), check=False)
    return contained.returncode == 0


def run_leak_scan():
    """Best-effort: scan the PUBLIC half for private data before a commit.

    The one mistake in this kit that cannot be undone. It ran for months as an
    ad-hoc grep typed fresh each time, which meant its pattern list was whatever
    the author remembered -- and a company added last week was not in it. The
    script derives its patterns from the private half instead, and refuses to
    report clean unless a known-positive control matched first.
    """
    scan = ROOT.parent / "framework" / "scripts" / "leak_scan.py"
    if not scan.exists():
        return
    try:
        r = subprocess.run([sys.executable, str(scan)], check=False,
                           capture_output=True, text=True)
        if r.returncode == 0 and kit_role() == "user":
            return    # clean, and a user is not about to publish anything
        for line in (r.stdout or "").strip().splitlines():
            if line.startswith("  !!") or "POSSIBLE LEAK" in line or "control" in line.lower():
                print(line)
    except Exception:
        pass


def run_ats_boards_check():
    """Best-effort: validate the public ATS board map when there is one.

    The map is written by several scripts (the identifier, the marker, the
    probe, the index builder) and never by hand; a row typed into a file is one
    of the things this check reports. A one-off fold once deleted a verified
    board and truncated two hundred notes without anything noticing until a
    reviewer recomputed it. This prints only when something is wrong, so a
    clean map costs one quiet line of nothing."""
    check = ROOT.parent / "framework" / "scripts" / "validate_ats_boards.py"
    if not check.exists():
        return
    try:
        r = subprocess.run([sys.executable, str(check)], capture_output=True,
                           text=True, check=False)
        if r.returncode != 0:
            print("\n" + (r.stdout or "").strip())
    except Exception:
        return


def open_sweep_id():
    """-> the open sweep's id, "" when none is open, None when it cannot be read."""
    if not OPEN_SWEEP.exists() and not OPEN_SWEEP.is_symlink():
        return ""
    try:
        sweep = json.loads(OPEN_SWEEP.read_text(encoding="utf-8"))["sweep_id"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return sweep if isinstance(sweep, str) and sweep.strip() else None


def _walk(entry):
    """Every path inside entry, links not followed; raises if one is unreadable."""
    def fail(err):
        raise err
    for top, dirs, files in os.walk(entry, onerror=fail):
        for name in dirs + files:
            yield Path(top) / name


def stale_runs(now=None):
    """-> [(path, age_days)] of run/ entries untouched for RUN_KEEP_DAYS.

    Age is the NEWEST modification time anywhere inside the entry. An entry
    with the open sweep's id in any name inside it is never listed, nor is one
    that cannot be read, and nothing at all is listed when the open sweep
    cannot be read. Symlinks and dot files are neither followed nor listed.
    """
    sweep = open_sweep_id()
    if sweep is None or RUN_DIR.is_symlink() or not RUN_DIR.is_dir():
        return []
    now = now or datetime.now().timestamp()
    found = []
    for entry in sorted(RUN_DIR.iterdir()):
        if entry.is_symlink() or entry.name.startswith("."):
            continue
        try:
            paths = [entry, *(_walk(entry) if entry.is_dir() else [])]
            newest = max(p.lstat().st_mtime for p in paths)
        except OSError:
            continue
        if sweep and any(sweep in p.name for p in paths):
            continue
        age = int((now - newest) // 86400)
        if age >= RUN_KEEP_DAYS:
            found.append((entry, age))
    return found


def cmd_sweep(delete=False):
    """List stale run/ entries; delete them only when asked with --delete."""
    if open_sweep_id() is None:
        print("run/: data/sweep_open.json cannot be read, so nothing was listed"
              " or deleted.")
        return
    found = stale_runs()
    if not found:
        print(f"run/: nothing older than {RUN_KEEP_DAYS} days.")
        return
    for entry, age in found:
        if delete:
            shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
        print(f"  {'deleted' if delete else 'stale  '}  run/{entry.name}  ({age} days)")
    if not delete:
        print(f"{len(found)} stale run/ entr{'y' if len(found) == 1 else 'ies'}."
              " Nothing was deleted: move out anything wanted, then run"
              " `daily_log.py sweep --delete`.")


def cmd_close(mid_day=False):
    require_git_identity()
    warn_decoy()  # before folding — this is the last moment to rescue it
    warn_stranded_log_entries()  # same moment, same class of silent loss
    # Closing a sweep happens after applying, when moving to another board, or
    # at the end of the day — and the end of the day is the one that gets
    # forgotten, so both sweep checks run here as well as at open.
    warn_sweep_left_open()
    warn_unswept_rows()
    run_skill_lint()
    run_changelog_check()
    run_leak_scan()
    run_ats_boards_check()
    if open_sweep_id() is None or stale_runs():
        cmd_sweep()  # lists only; deleting is its own command
    # A record edited this session may have changed a Scheduled block, and the
    # calendar renders at open. Between a reschedule logged at midday and the
    # next open it would show the date that was just changed, stamped as if
    # current -- and `close --mid-day` is the checkpoint that runs constantly,
    # so re-rendering here bounds the staleness window to one checkpoint
    # instead of one day. It costs ~30ms across every record in the kit, which
    # is far below the cost of thinking about whether to skip it.
    refresh_contact_index()
    # Before the history view regenerates, so the generated tables and the
    # funnel both read a tracker whose high-water marks are already current.
    ratchet_peak_stage()
    if weekly_review_due():
        if mid_day:
            # --mid-day is the checkpoint, not the end of the day. The weekly
            # review's judgment half (staleness sweeps, the passed-date scan)
            # is in-session work, so stamping it from a mid-session checkpoint
            # would record a review that only ran its automated half.
            print("NOTE: weekly review is due but SKIPPED (--mid-day)."
                  " Do the staleness sweeps in-session, then run a bare"
                  " `close` at end of day to run + stamp it.")
        else:
            run_weekly_review()  # its own commit, before the daily commit

    folded = fold_today()
    archived = archive_old()
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_history.py")],
        check=True)

    git("add", "-A")
    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        print("Nothing to commit.")
        return
    if head_is_todays_log_commit() and not head_is_pushed():
        git("commit", "--amend", "-m", commit_message())
        print(f"Amended today's commit ({commit_message()}).")
    elif head_is_todays_log_commit():
        git("commit", "-m",
            commit_message(" (addendum — earlier commit already pushed)"))
        print("Today's commit was already pushed; created an addendum.")
    else:
        git("commit", "-m", commit_message())
        print(f"Created commit ({commit_message()}).")
    if folded:
        print("Folded private/temp/today.md into the log.")
    if archived:
        print(f"Archived {archived} old log entries to data/archive/.")


def cmd_status():
    if TODAY_FILE.exists():
        lines = TODAY_FILE.read_text(encoding="utf-8").count("\n")
        print(f"Working file: {TODAY_FILE.relative_to(ROOT.parent)} ({lines} lines)")
    else:
        print("No working file (run 'open' to create one).")
    warn_decoy()
    if head_is_todays_log_commit():
        pushed = "pushed" if head_is_pushed() else "not pushed (will amend)"
        print(f"Today's commit exists: {commit_message()} — {pushed}")
    else:
        print("No commit for today yet.")
    print_ritual_warnings()


def main():
    args = sys.argv[1:]
    require_yaml()
    if args and args[0] == "ritual":
        if len(args) != 2:
            sys.exit("usage: daily_log.py ritual <name>")
        cmd_ritual(args[1])
        return
    mid_day = False
    if args and args[0] == "close":
        flags = [a for a in args[1:] if a.startswith("-")]
        unknown = [f for f in flags if f != "--mid-day"]
        if unknown:
            sys.exit(f"unknown flag(s) for close: {' '.join(unknown)}"
                     " (only --mid-day is supported)")
        mid_day = "--mid-day" in flags
        args = [args[0]]
    if args and args[0] == "sweep":
        if args[1:] not in ([], ["--delete"]):
            sys.exit("usage: daily_log.py sweep [--delete]")
        cmd_sweep(delete=bool(args[1:]))
        return
    if args and args[0] == "handoff":
        flags = [a for a in args[1:] if a.startswith("-")]
        unknown = [f for f in flags if f != "--clear"]
        if unknown:
            sys.exit(f"unknown flag(s) for handoff: {' '.join(unknown)}"
                     " (only --clear is supported)")
        cmd_handoff(clear="--clear" in flags)
        return
    commands = {"open": cmd_open, "close": cmd_close, "status": cmd_status}
    if len(args) != 1 or args[0] not in commands:
        print(__doc__)
        sys.exit(1)
    if args[0] == "close":
        cmd_close(mid_day=mid_day)
    else:
        commands[args[0]]()
    if args[0] == "open":
        print_ritual_warnings()


if __name__ == "__main__":
    main()
