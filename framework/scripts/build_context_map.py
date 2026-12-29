#!/usr/bin/env python3
"""Build the session context map — a generated "when to do what" cheat-sheet.

Materializes two things the assistant needs in context from the first moment
of a session, so a mid-session pivot into a framework edit already has the
obligations in front of it instead of relying on a remembered header scan:

  1. Skill routing — every skill's `**Load when:**` header, so choosing what
     to load is a glance, not a grep.
  2. The ripple map — "when X changes, also touch Y", lifted from
     framework-maintenance.md.

WHY GENERATED, NOT VERSIONED:
A checked-in index of skills/ripples would be one more mirror to keep in sync
— the exact drift this framework fights. So this file is rebuilt every
session from the canonical sources and written to private/.cache/context_map.md
(gitignored). It is a VIEW, never a source: it never re-encodes the map, it
extracts it. Skill headers stay the source of truth for routing; the ripple
section of framework-ripple-map.md stays the source of truth for ripples.
Never hand-edit the output — fix the source and rerun.

Invoked automatically by daily_log.py open; safe to run standalone anytime.

`--tier0 session|prompt` prints the short routing payload that the hooks in
.claude/settings.json put back into context, and writes nothing. CONTEXT_HOOKS=off
silences it (the baseline arm of run_evals.py).
Paths resolve from this script's own location.
"""
import os
import re
import sys
from datetime import datetime
from pathlib import Path

FRAMEWORK = Path(__file__).resolve().parent.parent
ROOT = FRAMEWORK.parent
PRIVATE = ROOT / "private"
MAINT = FRAMEWORK / "skills" / "framework-ripple-map.md"   # the ripple map lives in its own skill file
OUT = PRIVATE / ".cache" / "context_map.md"
RIPPLE_HEADING = "## The ripple map"


# Directories whose files are addressed BY CONVENTION, not by routing. An agent
# is handed a surface name and derives the path; it never scans this map to pick
# one. Listing them individually would add a dozen near-identical entries and
# drown the skills that ARE routed, so each such directory collapses to a single
# line. `skills/communications/` is deliberately NOT here: those files are chosen
# by trigger like any other skill. The directory itself is the inventory --
# `ls skills/boards/` answers "which boards have files".
COLLAPSED_DIRS = {"boards", "ats", "reviews"}


def scan_load_when(*skill_dirs):
    """[(relpath, load_when_text)] for every skill file, from its first 8 lines.

    Files under a COLLAPSED_DIRS directory are summarised as one entry for that
    directory rather than listed individually."""
    entries = []
    collapsed = {}
    for d in skill_dirs:
        if not d.is_dir():
            continue
        for path in sorted(d.rglob("*.md")):
            if path.parent.name in COLLAPSED_DIRS and path.parent != d:
                key = path.parent.relative_to(ROOT).as_posix()
                collapsed.setdefault(key, []).append(path.stem)
                continue
            head = "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[:8])
            m = re.search(r"\*\*Load when:\*\*\s*(.+?)(?:\n\n|\Z)", head, re.S)
            lw = " ".join(m.group(1).split()) if m else "(!! no Load-when header)"
            mb = re.search(r"\*\*Size budget:\*\*\s*(\d+)", head)
            if mb:
                lw += f" [declared size budget {mb.group(1)} lines]"
            entries.append((path.relative_to(ROOT).as_posix(), lw))
    for key, names in sorted(collapsed.items()):
        entries.append((
            key + "/",
            f"addressed BY NAME, not by routing — {len(names)} file(s): "
            f"{', '.join(sorted(names))}. Derive the path from the surface name; "
            f"do not scan for one."))
    return sorted(entries)


def extract_ripple_section():
    """Lift the ripple-map section verbatim — extract, never re-encode."""
    if not MAINT.exists():
        return "(framework-ripple-map.md not found)"
    text = MAINT.read_text(encoding="utf-8")
    start = text.find(RIPPLE_HEADING)
    if start == -1:
        return (f"(!! {RIPPLE_HEADING!r} not found in framework-ripple-map.md "
                "— heading renamed? fix the extractor or the heading)")
    nxt = text.find("\n## ", start + len(RIPPLE_HEADING))
    return text[start:nxt if nxt != -1 else len(text)].strip()


def scan_scripts(*script_dirs):
    """Index the tooling the same way skills are indexed: from the files.

    Scripts were previously discoverable only through a hand-maintained
    "Scripts" block in session_init.md -- which is loaded into some harnesses
    as a STATIC PROJECT COPY and therefore goes stale the moment a script is
    added. That is not a hypothetical: the session that added two scripts
    staled the copy describing them, on the same day.

    So a script's first docstring line is its routing header, exactly as a
    skill's `Load when:` is. Keep it to one line that says when to run it.
    """
    found = {}
    for d in script_dirs:
        if not d.exists():
            continue
        # A PACKAGE (a folder with an __init__.py) is one entry, headed by that
        # file's first docstring line: `*.py` alone never saw it, so splitting a
        # module into a package would have dropped it from this index silently.
        # Its modules are not listed; the package's docstring says what is inside.
        packages = [(q, q / "__init__.py") for q in d.iterdir()
                    if q.is_dir() and not q.name.startswith(("_", ".")) and (q / "__init__.py").is_file()]
        for f, shown in sorted([(f, f) for f in d.glob("*.py")] + [(init, q) for q, init in packages]):
            if shown.name.startswith("_"):
                continue
            doc = ""
            try:
                import ast
                doc = (ast.get_docstring(ast.parse(f.read_text(encoding="utf-8")))
                       or "").strip().splitlines()
                doc = doc[0].strip() if doc else ""
            except Exception:
                doc = ""
            rel = str(shown.relative_to(ROOT)) + ("/" if shown.is_dir() else "")
            found.setdefault(shown.name, (rel, doc))
    return [v for _, v in sorted(found.items())]


# Claude Code replaces a hook's output with a file preview past 10,000 characters.
TIER0_MAX_CHARS = 9500


def first_line_of_comment(path):
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#"):
            return line.lstrip("# ").strip()
    return ""


def roster(*agent_dirs):
    """{name: what it is for}. An instance overlay adds to a public record, so the
    public record's purpose stands; an instance-only record supplies its own."""
    found = {}
    for d in agent_dirs:
        if d.is_dir():
            for f in sorted(d.glob("*.yml")):
                found.setdefault(f.stem, first_line_of_comment(f))
    return found


def clip(text, width):
    return text if len(text) <= width else text[:width].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def session_payload(skills, agents, limit=TIER0_MAX_CHARS):
    """Every routed skill with as much of its condition as fits; none is dropped."""
    def render(width):
        out = ["Skill routing for this repository. Each line is a file and when it applies;",
               "the file governs that task and is read before the task is acted on.", ""]
        # A folder line is not a condition to clip: what matters is how to use it.
        out += [f"{rel}: {'files addressed by name; derive one from the board or system, do not scan' if rel.endswith('/') else clip(lw, width)}"
                for rel, lw in skills]
        if agents:
            out += ["", "Sub-agent records (framework/agents, private/agents), spawned only when the owner, CLAUDE.md or a skill asks:"]
            out += [f"{name}: {clip(what, width)}" for name, what in sorted(agents.items())]
        return "\n".join(out)
    for width in range(240, 19, -5):
        text = render(width)
        if len(text) <= limit:
            return text
    print(f"routing payload is over {limit} characters even fully clipped", file=sys.stderr)
    return render(20)


def prompt_payload(skills):
    """A names-only reminder, small because it is added on every message."""
    groups = {}
    for rel, lw in skills:
        if "otherwise never" in lw:      # a bare name would drop the condition
            continue
        base, _, rest = rel.partition("skills/")
        groups.setdefault(base + "skills/", []).append(rest.removesuffix(".md"))
    listed = "; ".join(f"{base} {', '.join(names)}" for base, names in groups.items())
    return ("Skills in this repository govern their tasks. The one matching the current request "
            f"is read before acting on it, unless it is already in context. {listed}")


def tier0(kind):
    if os.environ.get("CONTEXT_HOOKS") == "off":
        return
    # A hook must not block the session, and must not go silent either.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        skills = scan_load_when(FRAMEWORK / "skills", PRIVATE / "skills")
        skills = [(r, re.sub(r" \[declared size budget \d+ lines\]$", "", lw)) for r, lw in skills]
        if kind == "prompt":
            print(prompt_payload(skills))
        else:
            print(session_payload(skills, roster(FRAMEWORK / "agents", PRIVATE / "agents")))
    except Exception as err:
        print(f"Skill routing could not be built ({type(err).__name__}: {err}); "
              "find skills by their `Load when:` headers.")


def ignore_working_folders(private=PRIVATE):
    """Make .cache/ and run/ ignore themselves, so an instance whose own
    .gitignore predates them never commits their contents."""
    for name in (".cache", "run"):
        marker = private / name / ".gitignore"
        marker.parent.mkdir(parents=True, exist_ok=True)
        if not marker.exists():
            marker.write_text("*\n", encoding="utf-8")


def main():
    if sys.argv[1:2] == ["--tier0"]:
        tier0(sys.argv[2] if len(sys.argv) > 2 else "session")
        return
    ignore_working_folders()
    skills = scan_load_when(FRAMEWORK / "skills", PRIVATE / "skills")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    out = [
        f"# Session Context Map (generated {now})",
        "",
        "> **READ BY: the assistant.** A working reference to what exists,",
        "> rebuilt every session and never committed — see CONTRACT on where a",
        "> generated view is written.",
        ">",
        "> GENERATED at session start by framework/scripts/build_context_map.py.",
        "> Do NOT edit — rebuilt every session from the skill headers and the",
        "> framework-ripple-map. A view, never a source.",
        "> **Before editing any framework/ or root-doc file, read the ripple",
        "> section below and touch every mirror it names in the same batch.**",
        "",
        "## Skill routing (load on demand, by task)",
        "",
    ]
    out += [f"- **{rel}** — {lw}" for rel, lw in skills]

    scripts = scan_scripts(PRIVATE / "scripts", FRAMEWORK / "scripts")
    out += [
        "",
        "## Tooling (run, don't reimplement)",
        "",
        "> Discovered from each script's first docstring line, so a new script"
        " is visible here",
        "> without anyone updating a list. **Check this before writing a script"
        " or a one-off",
        "> query — the answer is often already a command.**",
        "",
    ]
    out += [f"- **{rel}** — {doc}" for rel, doc in scripts]
    out += ["", extract_ripple_section(), ""]
    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(skills)} skills,"
          f" {len(scripts)} scripts + ripple map.")
    missing = [r for r, lw in skills if lw.startswith("(!!")]
    if missing:
        print("  WARNING: skills missing a Load-when header: " + ", ".join(missing))


if __name__ == "__main__":
    main()
