#!/usr/bin/env python3
"""Bootstrap a private instance: QUICKSTART steps 1 and 2 in one command.

Creates the private/ directory layout, copies every template and tool into
place, seeds the empty state files, and initializes private/ as its own git
repository. Safe to re-run: existing files are never overwritten.

Run from anywhere inside the framework repo:
  python3 framework/scripts/bootstrap.py            check this machine, then set up
  python3 framework/scripts/bootstrap.py --check    check only; writes nothing
  python3 framework/scripts/bootstrap.py --update   after a git pull: refresh the
                                                    installed scripts, nothing else

--update replaces a script in private/ only when it is a version this kit put
there or once shipped: private/.cache/installed.json and git's history are the
evidence. One you changed is left alone and named.

THE CHECK COMES FIRST. A missing Python version, git or PyYAML stops the run
before anything is created, with the command that fixes it. It never installs
anything itself. Once private/ exists, --check also lists the files still
holding their template, which is the setup left to do.

What it does NOT do: fill in profile.yml, generate experience_summary.md
(that's an adversarial interview, not a form — see
framework/skills/verified-experience-interview.md), or decide your lanes.
It prints those next steps when it finishes.
"""
import hashlib
import importlib
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
FRAMEWORK = REPO / "framework"
PRIVATE = REPO / "private"
MIN_PYTHON = (3, 10)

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
    ("templates/private_CLAUDE.md", "CLAUDE.md"),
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
        " the current state.\n\n"
        "## Setting up\n\n"
        "`python3 framework/scripts/bootstrap.py --check` says which files are"
        " still blank. Delete each line when it is done, and this section at the end.\n\n"
        "- [ ] Before asking for anything personal: show the owner, in the reply"
        " itself, that many job sites restrict automated tools and the account at"
        " risk is theirs; that what the assistant reads goes to the company that"
        " runs it; that an online copy of `private/` must be private; and that"
        " there is no warranty. Link `TERMS_AND_PRIVACY.md`.\n"
        "- [ ] `profile.yml`: the assistant asks for each blank field; the owner"
        " answers.\n"
        "- [ ] `experience_summary.md`: the claim-by-claim interview"
        " (`framework/skills/verified-experience-interview.md`). Takes more than"
        " one sitting.\n"
        "- [ ] `resume/resume_content.yml`: built only from the finished"
        " experience summary, then `python3 private/resume/build_resume.py`.\n"
        "- [ ] `skills/session_init.md`: the tool notes for this machine.\n"
        "- [ ] Choose the first job board"
        " (`framework/skills/board-evaluation.md`).\n",
    "data/pending_outreach.md":
        "# Pending Outreach Queue\n\n> State only: connection requests"
        " sent, messages queued for acceptance, threads awaiting a reply."
        " The how-to lives in skills/communications/.\n",
    "data/rituals.yml":
        "# Last-run stamps for non-daily rituals (machine-managed).\n"
        "# daily_log.py open/status warn when cadence_days has elapsed;\n"
        "# stamp with: daily_log.py ritual <name>."
        " cadence_days null = on demand.\n"
        "weekly_review:\n  cadence_days: 7\n  anchor: friday\n"
        f"  last_run: '{date.today().isoformat()}'\n"
        "  note: funnel report + staleness sweeps — see the"
        " search-apply-ritual skill\n",
}


def install_command():
    """The command that installs the packages on this machine."""
    in_venv = sys.prefix != sys.base_prefix
    if Path("/etc/debian_version").exists() and not in_venv:
        return "sudo apt install python3-yaml python3-docx"     # pip is refused there (PEP 668)
    return f"{sys.executable} -m pip install -r {REPO / 'requirements.txt'}"


def importable(module):
    try:
        importlib.import_module(module)
        return True
    except ImportError:
        return False


def check_environment():
    """-> (blocking, advisory): what is wrong with this machine, each with its fix."""
    blocking, advisory = [], []
    if sys.version_info < MIN_PYTHON:
        blocking.append(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is needed; this is "
                        f"{sys.version_info[0]}.{sys.version_info[1]}. Install a newer one from python.org"
                        " or your package manager.")
    if not shutil.which("git"):
        blocking.append("git is not installed. Every day's work is saved as a git commit. "
                        "Install it: https://git-scm.com/downloads")
    elif subprocess.run(["git", "var", "GIT_COMMITTER_IDENT"], cwd=REPO, capture_output=True).returncode:
        advisory.append("git does not know who you are, so the daily commit will fail. Set both:\n"
                        '      git config --global user.name "Your Name"\n'
                        '      git config --global user.email "you@example.com"')
    if not importable("yaml"):
        blocking.append(f"PyYAML is not installed. Every session needs it. Run:\n      {install_command()}")
    if not importable("docx"):
        advisory.append("python-docx is not installed. The resume builder needs it. Run:\n"
                        f"      {install_command()}")
    return blocking, advisory


def setup_left():
    """-> the files whose content is still the template's, or whose needed fields are blank."""
    left = []
    for src, dst in COPIES:
        if src.startswith("scripts/") or dst in ("job_tracker.csv", "CLAUDE.md", "profile.yml"):
            continue
        mine = PRIVATE / dst
        if not mine.exists():
            left.append(f"private/{dst} is missing; run bootstrap.py again")
        elif mine.read_bytes() == (FRAMEWORK / src).read_bytes():
            left.append(f"private/{dst} is still the blank template")
    profile = PRIVATE / "profile.yml"
    if not profile.exists():
        return ["private/profile.yml is missing; run bootstrap.py again"] + left
    import yaml
    try:
        data = yaml.safe_load(profile.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        return [f"private/profile.yml does not parse: {str(e).splitlines()[0]}"] + left
    for key in ("identity.name", "identity.email", "identity.location", "constraints.remote",
                "constraints.base_salary_floor_usd", "role_criteria.seniority", "role_criteria.domain",
                "application_defaults.authorized_to_work_us", "application_defaults.requires_sponsorship"):
        section, name = key.split(".")
        value = (data.get(section) or {}).get(name)
        if not value and value is not False:    # false is an answer to a yes/no field
            left.append(f"private/profile.yml: {key} is blank")
    return left


def outdated_scripts():
    """-> [(source, installed copy)] for every installed script that is not the kit's current one."""
    pairs = [(FRAMEWORK / s, PRIVATE / d) for s, d in COPIES if s.startswith("scripts/")]
    return [(s, d) for s, d in pairs if not d.exists() or s.read_bytes() != d.read_bytes()]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def installed_record():
    try:
        return json.loads((PRIVATE / ".cache" / "installed.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def record_installed():
    """Note each copy that is the kit's current version, so it is still known as the
    kit's own when the commit it came from is amended or was never made."""
    record = installed_record()
    for src, dst in COPIES:
        source, installed = FRAMEWORK / src, PRIVATE / dst
        if src.startswith("scripts/") and installed.is_file() and digest(source) == digest(installed):
            record[dst] = digest(installed)
    out = PRIVATE / ".cache" / "installed.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def script_state():
    """-> (old, edited): installed scripts --update would refresh, and ones holding the owner's changes."""
    old, edited = [], []
    for source, installed in outdated_scripts():
        ours = not installed.exists() or shipped_before(source, installed)
        (old if ours else edited).append((source, installed))
    return old, edited


def shipped_before(source, installed):
    """Did this exact file come from the kit? With no record and no git history, no."""
    if installed_record().get(installed.relative_to(PRIVATE).as_posix()) == digest(installed):
        return True

    def git(*args):
        r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else ""
    blob = git("hash-object", str(installed)).strip()
    rel = source.relative_to(REPO).as_posix()
    history = git("log", "--format=", "--raw", "--no-abbrev", "--no-renames", "--", rel)
    return bool(blob) and blob in history.split()


def update():
    if not PRIVATE.is_dir():
        sys.exit("private/ does not exist yet; run bootstrap.py to create it")
    old, edited = script_state()
    for source, installed in edited:
        name = installed.relative_to(REPO).as_posix()
        print(f"  LEFT ALONE: {name} is not a version this kit shipped, so it may hold your changes.\n"
              f"      Compare:  git diff --no-index {name} {source.relative_to(REPO).as_posix()}\n"
              "      To take the kit's version, move yours out of the way and run this again.")
    for source, installed in old:
        verb = "updated" if installed.exists() else "installed"
        installed.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, installed)
        print(f"  {verb}: {installed.relative_to(REPO).as_posix()}")
    record_installed()
    kept = len(edited)
    print("  installed scripts: " + (f"{kept} left alone, the rest current" if kept else "all current"))
    return 1 if kept else 0


def report_environment():
    """Print the machine check. -> True when setup can go on."""
    blocking, advisory = check_environment()
    for item in blocking:
        print(f"  NEEDED:   {item}")
    for item in advisory:
        print(f"  advised:  {item}")
    if not blocking and not advisory:
        print("  machine check: Python, git and both packages are ready")
    return not blocking


def check():
    ok = report_environment()
    if not PRIVATE.is_dir():
        print("  private/ does not exist yet; run bootstrap.py to create it")
    elif ok:
        left = setup_left()
        for item in left:
            print(f"  to do:    {item}")
        print(f"  setup: {len(left)} item(s) left" if left else "  setup: complete")
    return 0 if ok else 1


def main():
    if not report_environment():
        sys.exit("\nNothing was created. Fix what is NEEDED above, then run this again.")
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

    record_installed()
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
Before you use it (TERMS_AND_PRIVACY.md has the whole of it):
  - Many job sites restrict automated tools and can restrict your account.
    Your assistant tells you before it reads one.
  - What the assistant reads, your resume and salary included, goes to the
    company that runs it. Check its privacy settings first.
  - If you back up private/ online, that copy must be private.
  - Check everything before you send it. There is no warranty.

Next: open your assistant in this folder and say "help me finish setting up".
The steps are already listed in private/data/open_threads.md, which it reads
first. QUICKSTART.md explains them. To see what is left:
  python3 framework/scripts/bootstrap.py --check""")


if __name__ == "__main__":
    if not FRAMEWORK.is_dir():
        sys.exit("Run this from inside the framework repository.")
    if sys.argv[1:] == ["--check"]:
        sys.exit(check())
    if sys.argv[1:] == ["--update"]:
        sys.exit(update())
    if sys.argv[1:]:
        sys.exit("usage: bootstrap.py [--check | --update]")
    main()
