#!/usr/bin/env python3
"""Check every skill file against the header contract, and warn on size.

The header contract is what makes `grep -rA2 '^\\*\\*Load when'` list every
skill's routing in one call, and what makes the generated context map complete.
It has been enforced by eye until now, which is the same arrangement that let a
2,207-line file accumulate and let a delegation rule go unfollowed for two
months because nobody could find it.

Checks, in order of how much damage they prevent:

  ERROR   no title line, or no `**Load when:**` block
  ERROR   the Load-when does not start within the first 8 lines
  WARN    the Load-when itself runs longer than 3 lines
  WARN    the file is longer than SIZE_WARN lines, or than its own DECLARED budget
  ERROR   a size budget declared without a reason
  WARN    a board or ATS skill's `Capability — as of <date>` table is over
          CAP_STALE_DAYS old (the skills say to re-probe once per sweep)
  ERROR   a backticked file reference that resolves to nothing, unless an
          `absent-refs` annotation says it is deliberately missing, or a
          public file names an instance file that CONTRACT.md or bootstrap.py
          declares (optional ones do not exist on a new instance)
  ERROR   a public board skill with no `**Site terms:**` line
  ERROR   an `absent-refs` annotation naming a file that now exists
  ERROR   an agent record naming a skill or read that does not exist, using
          a key the schema does not define, writing a list other than inline,
          or holding resident files over its own `budget_tokens`
  ERROR   a skill, agent record or root doc pointing at a concrete run/ entry
          (data files doing so are only counted, as a warning)

`python3 framework/scripts/lint_skills.py --report` prints a history-density view
(dated markers per 100 lines, by skill). It never warns and never changes the exit
code: a date on a learning is allowed, so a raw count is a prompt to look, not a verdict.

The reference check exists because a file MOVE breaks links silently and in a
way no reader notices until they follow one. Splitting an oversized skill into
a per-surface directory on 2026-10-06 left four `../data/...` links one level
short, and turned up a wrong tracker path that had been wrong for an unknown
time. Nothing reported any of it.

ERROR is reserved for what actually BREAKS the mechanism: a Load-when below the
budget is invisible to the head-scan, and a missing one cannot be routed at all.
Everything else warns. The first version of this script errored on a literal
`# Skill:` prefix and on any Load-when over three lines, and would have forced
churn across fifteen files for two things that were not problems — the private
instance titles its skills `# <Name>` by house style, and a Load-when's fourth
line is usually a disambiguation clause ("distinct from X"), which is routing
information worth having rather than a second concern.

The 8-line budget is not aesthetic: a scan reads the head of each file, so a
header below the budget is invisible to it. The 3-line cap is a smell test — a
Load-when that outgrows it is usually a skill covering two concerns, and the
fix is to split it rather than to pad the budget.

The size warning is advisory on purpose. A big reference file is sometimes the
right answer; a big file nobody can load selectively is not, and under the
sub-agent flow every extra line is paid again by every agent that reads it.

Exit 1 on any ERROR, 0 otherwise. Run it from the repo root; `daily_log.py
close` runs it so the check happens at a ritual rather than on request.
"""
import functools
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SKILL_DIRS = [ROOT / "framework" / "skills", ROOT / "private" / "skills"]
# The reference check also runs over the DATA layer, which skills alone never
# covered. That gap was invisible for fourteen days: the check was added on
# 2026-10-06, the same day a skill was dissolved into five successors, and every
# stale pointer left behind sat in data files the linter did not scan. A
# directory reorganisation is exactly when references break, and data files hold
# as many as skills do.
DATA_DIRS = [ROOT / "private" / "data"]
# The root-level docs are where a renamed skill goes unnoticed longest: nothing else
# scans them, and private/README.md kept pointing at a skill dissolved weeks earlier.
# CHANGELOG.md is deliberately NOT here: it is a dated record of what was true then.
ROOT_DOCS = ["README.md", "ARCHITECTURE.md", "QUICKSTART.md", "SESSION_INIT.md",
             "framework/README.md", "private/README.md"]
# Chronological records are EXEMPT. A dated log entry naming a path is a claim
# about what was true that day; rewriting it to satisfy a checker makes the log
# lie about its own history. Where such an entry should still be navigable, the
# convention is a link whose TEXT is the historical path and whose TARGET is the
# current one -- which is why link text is stripped before matching below.
# `research/` holds research files and job descriptions kept as they arrived.
DATA_SKIP = ("archive/", "session_log.md", "research/")

# `run/` is swept, so a pointer into it is expected to die. The reference check
# leaves such pointers to check_run_refs: an ERROR where something is told to
# read the file, a warning where a record only says where its evidence was.
RUN_PREFIX = r"(?:(?:\.\./)+|\./|private/)?run/"
RUN_REF = re.compile(r"(?<![^\s`\"'(\[*=])" + RUN_PREFIX + r"([A-Za-z0-9_][A-Za-z0-9_.-]*)")
# Ignored working folders: nothing may resolve only because a file sits in one.
# What a sweep writes, named bare in skills. Listed so that naming one never
# depends on a run folder happening to hold it.
RUN_OUTPUTS = ("harvest.json", "harvest_dropped.json", "harvest_report.json", "screened_out.json")
UNINDEXED = {".git", "run", ".cache", "temp"}

# MOVED-REFS ANNOTATION. A write-once record -- a dated stack rank, a one-off
# study -- states what was true the day it was written, and repointing it at a
# successor would assert it had cited something that did not yet exist. But
# exempting whole directories hides genuinely NEW breakage in them, so instead
# such a file carries an annotation block naming each path that has since moved:
#
#   <!-- moved-refs
#     skills/search_criteria.md -> skills/search-constraints.md (dissolved 2026-10-06)
#   -->
#
# The body text is never touched; only metadata is appended. A reference listed
# there resolves, so the record stays honest AND checkable.
#
# THE ANNOTATION IS ITSELF CHECKED. Its right-hand side must exist, or the
# annotation is a mirror that rots -- a note claiming a file moved somewhere it
# is not, which is worse than the dead reference it was meant to explain.
MOVED = re.compile(r"<!--\s*moved-refs\s*\n(.*?)-->", re.S)
MOVED_LINE = re.compile(r"^\s*(\S+)\s*->\s*(\S+)(?:\s*\((.*?)\))?\s*$", re.M)


def moved_refs(text, root):
    """-> (resolved_paths, [error]) from a file's moved-refs annotation."""
    resolved, bad = set(), []
    m = MOVED.search(text)
    if not m:
        return resolved, bad
    for old_p, new_p, _note in MOVED_LINE.findall(m.group(1)):
        resolved.add(old_p)
        if not ((root / new_p).exists() or (root / "private" / new_p).exists()):
            bad.append(f"moved-refs annotation points at `{new_p}`,"
                       f" which does not exist — the annotation has rotted")
    return resolved, bad

# ABSENT-REFS ANNOTATION. A file that says a path does NOT exist ("there is no
# Phenom skill yet") is a true statement the reference check cannot tell from a
# broken link. Declare it:
#
#   <!-- absent-refs
#     skills/ats/phenom.md (not written yet; the ATS is JS-rendered)
#   -->
#
# The mirror image of moved-refs, with the same guard: the annotation is itself
# checked, and ERRORS once the file exists, so it cannot go stale and keep hiding
# a reference that is now real.
ABSENT = re.compile(r"<!--\s*absent-refs\s*\n(.*?)-->", re.S)
ABSENT_LINE = re.compile(r"^\s*(\S+)\s*(?:\((.*?)\))?\s*$", re.M)

# SIZE BUDGET. A skill that is legitimately large declares its own budget and the
# reason in its header, so the warning fires when it passes THAT number instead of
# the global one, and the owner is asked rather than the file silently growing:
#   **Size budget:** 520 lines — one concern, parsed grammar that cannot be split
SIZE_BUDGET = re.compile(r"^\*\*Size budget:\*\*\s*(\d+)\s+lines?\s*(?:[—-]+\s*(.+))?$", re.M)
CAP_DATE = re.compile(r"^## Capability — as of (\d{4}-\d{2}-\d{2})", re.M)
CAP_STALE_DAYS = 60

HEADER_BUDGET = 8      # Load-when must START within this many lines
LOADWHEN_MAX = 3       # ...and SHOULD run no longer than this (warning)
SIZE_WARN = 450        # advisory only

REF = re.compile(r"`([A-Za-z0-9_\-./]+\.(?:md|py|csv|yml|json))`")
# Paths that legitimately do not exist at rest. `today.md` is created by the
# daily-log tool at `open` and folded away at `close`, so it is absent far more
# often than present; a template's relative links resolve from the directory it
# is copied INTO, not from the template itself.
# `sweep_open.json` is the in-flight sweep marker: written by `sweep.py start`
# and deleted by `sweep.py end`, so at rest it is correctly absent.
# `builtin_cursor.json` is the same kind of per-sweep state. A bare
# `today.md` is the same file as temp/today.md named without its directory.
TRANSIENT = ("temp/today.md", ".cache/context_map.md", "today.md",
             "sweep_open.json", "builtin_cursor.json")


def absent_refs(text, root):
    """-> (declared_absent_paths, [error]) from a file's absent-refs annotation."""
    declared, bad = set(), []
    m = ABSENT.search(text)
    if not m:
        return declared, bad
    for path, _note in ABSENT_LINE.findall(m.group(1)):
        declared.add(path)
        if (root / path).exists() or (root / "private" / path).exists():
            bad.append(f"absent-refs annotation says `{path}` is absent, but it exists"
                       " — the annotation has rotted; delete it and let the reference check cover the path")
    return declared, bad


def check_installed_copies():
    """-> [error] for every installed script that has drifted from canonical.

    bootstrap.py COPIES several framework scripts into the instance, and the
    INSTALLED copy is the one that runs. The ripple map has always said to
    re-copy after an upstream change; on 2026-10-20 that step was missed twice
    in one day. The first left the whole calendar wiring downstream-only. The
    second left a sweep tool pointing at a ledger that had been moved, so the
    next sweep would have written to a path nothing reads.

    Both were invisible: nothing errors, both files exist, and the divergence
    only shows if someone thinks to diff them. A rule that is missed twice in a
    day by the person who wrote it is a rule that needs a check.
    """
    fw = ROOT / "framework" / "scripts"
    priv = ROOT / "private" / "scripts"
    if not fw.is_dir() or not priv.is_dir():
        return []
    bad = []
    # The resume builder is installed under resume/, not scripts/, so the glob
    # below never saw it: its instance copy drifted by 247 lines unnoticed.
    rb_src, rb_dst = fw / "build_resume.py", ROOT / "private" / "resume" / "build_resume.py"
    if rb_src.exists() and rb_dst.exists() and rb_src.read_bytes() != rb_dst.read_bytes():
        bad.append("private/resume/build_resume.py has DRIFTED from the canonical"
                   " framework/scripts/build_resume.py — the installed copy is the"
                   " one that runs; re-copy it")
    for src in sorted(fw.glob("*.py")):
        dst = priv / src.name
        if not dst.exists():
            continue        # not installed for this instance, which is fine
        if src.read_bytes() != dst.read_bytes():
            bad.append(f"private/scripts/{src.name} has DRIFTED from the canonical"
                       f" framework/scripts/{src.name} — the installed copy is the"
                       f" one that runs; re-copy it")
    return bad


def _index(root):
    """(relative paths, basenames) of every real file in the repo."""
    paths, names = set(), set()
    for p in root.rglob("*"):
        if p.is_file() and not UNINDEXED.intersection(p.relative_to(root).parts[:-1]):
            paths.add(p.relative_to(root).as_posix())
            names.add(p.name)
    return paths, names


CONTRACT_PATH = re.compile(r"`(?:private/)?((?:(?:data|skills|resume|scripts|feedback)/)?"
                           r"[A-Za-z0-9_\-./]+\.(?:md|py|csv|yml|json))`")


@functools.lru_cache(maxsize=None)
def instance_files(root):
    """-> paths, relative to private/, that an instance MAY hold: what CONTRACT.md
    names and what bootstrap.py installs. A public file may name one of these
    whether or not this instance has it; a path declared nowhere is still an error."""
    declared = set()
    contract = root / "framework" / "CONTRACT.md"
    if contract.is_file():
        for ref in CONTRACT_PATH.findall(contract.read_text(encoding="utf-8")):
            if "/" in ref and not ref.startswith("framework/"):
                declared.add(ref)
        declared |= {r for r in re.findall(r"`private/([A-Za-z0-9_\-]+\.(?:md|csv|yml))`",
                                           contract.read_text(encoding="utf-8"))}
    import bootstrap
    declared |= {dst for _, dst in bootstrap.COPIES} | set(bootstrap.SEEDS)
    return declared


def allowed_from_public(ref, root, declared):
    """True for a reference to an instance file that is optional or not made yet."""
    ref = ref[len("private/"):] if ref.startswith("private/") else ref
    overlay = re.fullmatch(r"skills/(?:boards|ats)/([\w-]+\.md)", ref)
    if overlay:     # an overlay is optional; the public skill it overlays is not
        return any((root / "framework/skills" / d / overlay.group(1)).is_file() for d in ("boards", "ats"))
    if "/" in ref:
        return ref in declared
    return ref in {d.rsplit("/", 1)[-1] for d in declared}


def check_refs(path, root, index):
    """-> [error] for every backticked file reference that resolves to nothing.

    **A bare basename is prose, not a path.** Skills say "run `backlog.py`" and
    "the `open_threads.md` file" constantly, and resolving those against a
    directory would be wrong. So a reference WITHOUT a slash is accepted as long
    as a file of that name exists somewhere in the repo; only a reference that
    SPELLS OUT a path, or names a file that exists nowhere, can be broken. The
    first version of this check ignored that and produced 51 errors, none of
    them real -- the same over-strictness that nearly forced fifteen files of
    churn when the header rules were first written."""
    bad = []
    text = path.read_text(encoding="utf-8", errors="replace")
    annotated, ann_errors = moved_refs(text, root)
    bad += ann_errors
    absent, abs_errors = absent_refs(text, root)
    bad += abs_errors
    annotated = annotated | absent
    rel = path.relative_to(root)
    # private/data/README.md is generated from CONTRACT.md's own words
    public = rel.parts[0] != "private" or rel.as_posix() == "private/data/README.md"
    declared = instance_files(root) if public else set()
    # `[`old/path.md`](new/path.md)` -- the backticked text is DISPLAY, showing
    # where a file used to live; only the target is a reference. Matching the
    # text would flag every deliberately-preserved historical pointer.
    text = re.sub(r"\[`[^`]+`\]\(([^)]*)\)", r"`\1`", text)
    for m in REF.finditer(text):
        ref = m.group(1)
        # A reference starting with an ellipsis is elided prose -- a long
        # filename shortened mid-sentence, not a path anyone can follow.
        if ref.startswith("...") or ref.startswith(".._"):
            continue
        if ref in annotated or ref.lstrip("./") in annotated:
            continue    # declared moved, and the destination was verified above
        if any(k in ref for k in ("<", "*", "example", "your", "YYYY")):
            continue
        if re.match(RUN_PREFIX, ref):
            continue
        if ref in RUN_OUTPUTS or any(ref.endswith(t) for t in TRANSIENT):
            continue
        if (path.parent / ref).exists() or (root / ref).exists():
            continue
        paths, names = index
        if ref.lstrip("./") in paths or (root / "private" / ref).exists():
            continue
        if "/" not in ref and ref in names:
            continue        # bare basename, and such a file exists: prose
        if public and allowed_from_public(ref, root, declared):
            continue
        line = text[:m.start()].count("\n") + 1
        bad.append(f"line {line}: `{ref}` resolves to nothing"
                   " — a move or rename probably left it behind")
    return bad


def run_refs(path):
    """-> [(line, name)] for each concrete run/ entry a file names. A
    placeholder such as run/<sweep_id>/ says where output goes and is not one."""
    text = path.read_text(encoding="utf-8", errors="replace")
    for block in (MOVED, ABSENT):    # an annotation names old paths; keep the line count
        text = block.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    text = re.sub(r"\[`[^`]+`\]\(([^)]*)\)", r"`\1`", text)    # link text is display
    found = []
    for m in RUN_REF.finditer(text):
        name, after = m.group(1).rstrip("."), text[m.end():m.end() + 2]
        if after[:1] in ("<", "{") or (after[:1] == "*" and after != "**"):
            continue
        if "YYYY" in name or re.fullmatch(r"[A-Z_]+", name):
            continue
        found.append((text[:m.start()].count("\n") + 1, name))
    return found


def check_run_refs(root):
    """-> (errors, warnings)."""
    errors, warns = [], []
    must = [root / d for d in ROOT_DOCS + ["CLAUDE.md", "private/CLAUDE.md"]]
    must += [root / "framework/CONTRACT.md", root / "framework/ats_boards/README.md"]
    for d in ("framework/skills", "private/skills", "framework/agents", "private/agents",
              "framework/templates"):
        must += sorted((root / d).rglob("*.md")) + sorted((root / d).rglob("*.yml"))
    for path in must:
        if path.is_file():
            errors += [f"{path.relative_to(root).as_posix()}: line {n}: points at run/{name},"
                       " which gets swept — move the file to data/ first"
                       for n, name in run_refs(path)]
    data = root / "private" / "data"
    hits = [p for p in sorted(data.rglob("*.md"))
            if not any(k in p.relative_to(data).as_posix() for k in DATA_SKIP)
            for _ in run_refs(p)]
    if hits:
        warns.append(f"private/data: {len(hits)} pointer(s) into run/ in {len(set(hits))}"
                     " file(s); they stop resolving when run/ is swept")
    return errors, warns


def _record(path):
    """-> dict for one agent record: flat `key: value`, inline lists, # comments."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (s.strip() for s in line.split(":", 1))
        if value.startswith("[") and value.endswith("]"):
            value = [v.strip().strip("\"'") for v in value[1:-1].split(",") if v.strip()]
        out[key] = value
    return out


RECORD_KEYS = ("name", "model", "effort", "partition", "batch_size", "max_parallel",
               "skills", "derived", "reads", "capabilities", "commands",
               "timeout_minutes", "returns", "budget_tokens")
LIST_KEYS = ("skills", "reads", "capabilities", "commands")


def load_agents(root):
    """-> {name: merged record}. An overlay's lists add; other keys replace."""
    agents = {}
    for d in ("framework/agents", "private/agents"):
        for path in sorted((root / d).glob("*.yml")):
            rec = agents.setdefault(path.stem, {})
            for key, value in _record(path).items():
                if key in LIST_KEYS and not isinstance(value, list):
                    rec.setdefault("_bad", []).append(key)
                elif isinstance(value, list):
                    rec[key] = rec.get(key, []) + [v for v in value if v not in rec.get(key, [])]
                else:
                    rec[key] = value
    return agents


def resident_tokens(root, rec):
    """Estimated tokens (bytes / 4) of the files resident at an agent's start."""
    files = rec.get("skills", []) + rec.get("reads", [])
    return sum((root / f).stat().st_size for f in files if (root / f).is_file()) // 4


def check_agents(root):
    """-> [error]. A record with no skills is legitimate."""
    errors = []
    for name, rec in sorted(load_agents(root).items()):
        errors += [f"agent {name}: unknown key `{k}`" for k in rec
                   if k not in RECORD_KEYS and k != "_bad"]
        for key in rec.get("_bad", []):
            errors.append(f"agent {name}: `{key}` must be an inline list, [a, b]")
        for key in ("skills", "reads"):
            errors += [f"agent {name}: {key} file `{f}` does not exist"
                       for f in rec.get(key, []) if not (root / f).is_file()]
        budget = rec.get("budget_tokens")
        if budget is None:
            continue
        if not re.fullmatch("[0-9]+", str(budget)):
            errors.append(f"agent {name}: budget_tokens `{budget}` is not a whole number")
        elif resident_tokens(root, rec) > int(budget):
            errors.append(f"agent {name}: about {resident_tokens(root, rec)} tokens resident,"
                          f" over its budget_tokens of {budget}")
    return errors


def agent_report(root):
    agents = load_agents(root)
    if not agents:
        return
    print("\nresident at start per agent (estimate, bytes / 4):")
    for name, rec in sorted(agents.items(), key=lambda a: -resident_tokens(root, a[1])):
        print(f"  {resident_tokens(root, rec):7d} tokens  {name}"
              f"  (budget {rec.get('budget_tokens', 'none')})")
    named = {s for rec in agents.values() for s in rec.get("skills", [])}
    loose = [p.relative_to(root).as_posix() for d in SKILL_DIRS if d.is_dir()
             for p in sorted(d.rglob("*.md"))]
    loose = [p for p in loose if p not in named]
    print(f"\nskills no agent record names ({len(loose)}); the main session or a"
          " `derived` surface may still load them:")
    for p in loose:
        print(f"  {p}")


# A shared skill names the capability; framework/adapters/ names the tool.
HARNESS_TOOLS = re.compile(
    r"\b(javascript_tool|get_page_text|read_page|tabs_context\w*|tabs_create\w*|tabs_close\w*|form_input|"
    r"browser_batch|read_network_requests|read_console_messages|start_process|web_search|TodoWrite|DesktopCommander|"
    r"mcp__\w+|WebSearch|WebFetch|AskUserQuestion|Desktop Commander)(?!\w)")


def check_tool_names(root):
    errors = []
    for folder in ("skills", "templates", "agents"):
        for path in sorted((root / "framework" / folder).rglob("*")):
            if path.suffix not in (".md", ".yml"):
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for name in HARNESS_TOOLS.findall(line):
                    errors.append(f"{path.relative_to(root).as_posix()}:{n}: names the harness tool "
                                  f"`{name}`; name the capability (framework/adapters/)")
    return errors


def check(path: Path):
    """-> (errors, warnings) for one skill file."""
    errors, warns = [], []
    lines = path.read_text(encoding="utf-8").splitlines()

    if not any(l.startswith("# ") for l in lines[:4]):
        errors.append("no title line in the first 4 lines")

    start = next((i for i, l in enumerate(lines) if l.startswith("**Load when:**")), None)
    if start is None:
        errors.append("no `**Load when:**` block")
    else:
        if start + 1 > HEADER_BUDGET:
            errors.append(f"Load-when starts at line {start + 1}, budget is {HEADER_BUDGET}"
                          " — a scan reads only the head, so this one is invisible to it")
        # the block runs until the first blank line
        end = next((i for i in range(start + 1, len(lines)) if not lines[i].strip()), len(lines))
        span = end - start
        if span > LOADWHEN_MAX:
            warns.append(f"Load-when runs {span} lines, over the {LOADWHEN_MAX}-line"
                         " guide — check it is one concern and not two")

    limit, budget, reason = SIZE_WARN, None, ""
    mb = SIZE_BUDGET.search("\n".join(lines[:14]))
    if mb:
        budget, reason = int(mb.group(1)), (mb.group(2) or "").strip()
        if not reason:
            errors.append("**Size budget:** declared without a reason — say why this file is large")
        elif budget <= SIZE_WARN:
            warns.append(f"size budget {budget} is not above the global {SIZE_WARN}; remove the declaration")
        else:
            limit = budget
    if len(lines) > limit:
        if budget and limit == budget:
            warns.append(f"{len(lines)} lines exceeds its declared size budget of {budget}"
                         f" ({reason}) — ask the owner whether to trim it or raise the budget")
        else:
            warns.append(f"{len(lines)} lines (>{SIZE_WARN}) — every agent that loads this"
                         " pays for all of it; consider splitting by surface or concern")
    if path.parts[-4:-1] == ("framework", "skills", "boards") and not any(
            l.startswith("**Site terms:**") for l in lines):
        errors.append("no `**Site terms:**` line — `sweep.py start` prints it so the user is told")
    if {"boards", "ats"} & set(path.parts):
        mc = CAP_DATE.search("\n".join(lines))
        if mc:
            import datetime as _dt
            age = (_dt.date.today() - _dt.date.fromisoformat(mc.group(1))).days
            if age > CAP_STALE_DAYS:
                warns.append(f"capability table is dated {mc.group(1)}, {age} days old"
                             f" (>{CAP_STALE_DAYS}) — re-probe at the next sweep of this surface")
    return errors, warns


def history_report():
    """Print dated-marker density by skill. Never warns; see the module docstring."""
    stamp = re.compile(r"\b20\d\d-\d\d-\d\d\b")
    rows = []
    for d in SKILL_DIRS:
        if not d.is_dir():
            continue
        for path in sorted(d.rglob("*.md")):
            text = path.read_text(encoding="utf-8", errors="replace")
            n = len(text.splitlines())
            c = len(stamp.findall(text))
            rows.append((c * 100.0 / max(n, 1), c, n, path.relative_to(ROOT).as_posix()))
    rows.sort(reverse=True)
    print("dated markers per 100 lines (a prompt to look, not a verdict):")
    for dens, c, n, rel in rows[:15]:
        print(f"  {dens:5.1f}  {c:4d} dates in {n:4d} lines  {rel}")
    agent_report(ROOT)
    return 0


def main():
    if "--report" in sys.argv:
        return history_report()
    n = fails = 0
    out = []
    index = _index(ROOT)
    for e in check_installed_copies():
        out.append(f"  ERROR  {e}")
        fails += 1
    run_errors, run_warns = check_run_refs(ROOT)
    for e in check_agents(ROOT) + run_errors + check_tool_names(ROOT):
        out.append(f"  ERROR  {e}")
        fails += 1
    out += [f"  warn   {w}" for w in run_warns]
    for d in SKILL_DIRS + DATA_DIRS:
        if not d.is_dir():
            continue
        is_data = d in DATA_DIRS
        for path in sorted(d.rglob("*.md")):
            rel_in = path.relative_to(d).as_posix()
            if is_data and any(k in rel_in for k in DATA_SKIP):
                continue
            # Data files are not skills: only their references are checked.
            if is_data:
                errors, warns = [], []
            else:
                n += 1
                errors, warns = check(path)
            errors += check_refs(path, ROOT, index)
            rel = path.relative_to(ROOT).as_posix()
            for e in errors:
                out.append(f"  ERROR  {rel}: {e}")
                fails += 1
            for w in warns:
                out.append(f"  warn   {rel}: {w}")
    for rel_doc in ROOT_DOCS:
        doc = ROOT / rel_doc
        if doc.is_file():
            for e in check_refs(doc, ROOT, index):
                out.append(f"  ERROR  {rel_doc}: {e}")
                fails += 1
    if out:
        print("\n".join(out))
    print(f"lint_skills: {n} skills checked, {fails} error(s)"
          + ("" if fails else " — OK"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
