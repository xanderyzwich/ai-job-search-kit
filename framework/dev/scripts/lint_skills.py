#!/usr/bin/env python3
"""Check the shared half's skills, documents and records, and the instance's if there is one.

Runs everything `framework/scripts/check_skills.py` does (header contract,
references, agent records, installed copies: its docstring lists them) over
framework/, framework/dev/, the root documents and private/, plus the rules that
bind only the shared half:

  ERROR   a harness tool named in a shared skill, template or agent record
  ERROR   a public board skill with no `**Site terms:**` line
  ERROR   a file outside a dev/ folder that depends on something inside one,
          except the few POINTERS that tell a reader where upkeep starts

A public file may name an instance file that CONTRACT.md or bootstrap.py
declares: optional ones do not exist on a new instance.

`--report` prints a history-density view (dated markers per 100 lines, by skill)
and each agent's resident size. It never changes the exit code: a date on a
learning is allowed, so a count is a prompt to look, not a verdict.

Exit 1 on any ERROR.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "framework" / "scripts"))
from check_skills import (AGENT_DIRS, DATA_DIRS, _index, check, check_agents, check_installed_copies,  # noqa: E402,F401
                          check_refs, check_run_refs, load_agents, resident_tokens, run_refs, scan)

SKILL_DIRS = [ROOT / "framework" / "skills", ROOT / "framework" / "dev" / "skills", ROOT / "private" / "skills",
              ROOT / "private" / "dev" / "skills"]
ALL_AGENTS = AGENT_DIRS + ("framework/dev/agents", "private/dev/agents")
# CHANGELOG.md is deliberately NOT here: it is a dated record of what was true then.
ROOT_DOCS = ["README.md", "ARCHITECTURE.md", "QUICKSTART.md", "SESSION_INIT.md", "CONTRIBUTING.md",
             "TERMS_AND_PRIVACY.md", "CLAUDE.md", "framework/README.md",
             "framework/dev/CLAUDE.md", "framework/dev/BACKLOG.md", "private/README.md", "private/CLAUDE.md"]
RUN_DOCS = ROOT_DOCS + ["framework/CONTRACT.md", "framework/ats_boards/README.md"]
RUN_FOLDERS = ("framework/skills", "framework/dev/skills", "private/skills", "framework/agents",
               "framework/dev/agents", "private/agents", "framework/templates")

# Where a file outside dev/ may name something inside it: the two that route a
# reader there, the one that runs its daily hook, the one that prints its
# pointer, and the board map's instructions for adding a system.
POINTERS = {"framework/README.md", "framework/CONTRACT.md", "framework/scripts/daily_log.py",
            "framework/scripts/build_context_map.py", "framework/ats_boards/README.md"}


def check_separation(root):
    """-> [error]. framework/ must work with framework/dev/ deleted."""
    dev = root / "framework" / "dev"
    names = {p.name for p in dev.rglob("*") if p.suffix in (".md", ".py")
             and p.parent.name in ("skills", "reviews", "scripts", "tests")}
    stems = {n.removesuffix(".md") for n in names if n.startswith("framework-")}
    modules = {n[:-3] for n in names if n.endswith(".py")}
    word = re.compile("|".join(
        [r"framework/dev\b", r"private/dev\b", r"(?<![\w-])dev/(?:BACKLOG|CLAUDE|agents|evals|scripts|skills|tests)\b"]
        + [rf"(?<![\w-]){re.escape(n)}" for n in sorted(names)]
        + [rf"(?<![\w-]){re.escape(n)}\b" for n in sorted(stems)]
        + [rf"\b(?:import|from)\s+{re.escape(n)}\b" for n in sorted(modules)]))
    errors = []
    for path in sorted((root / "framework").rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.suffix not in (".md", ".py", ".yml") or rel.startswith("framework/dev/") or rel in POINTERS:
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            errors += [f"{rel}:{n}: names `{hit}`, which is upkeep; nothing outside dev/ may depend on it"
                       for hit in sorted(set(word.findall(line)))]
    return errors


def check_site_terms(root):
    return [f"{p.relative_to(root).as_posix()}: no `**Site terms:**` line; `sweep.py start` prints it so the user is told"
            for p in sorted((root / "framework/skills/boards").glob("*.md"))
            if not re.search(r"^\*\*Site terms:\*\*", p.read_text(encoding="utf-8"), re.M)]


def agent_report(root):
    agents = load_agents(root, ALL_AGENTS)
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
        for path in sorted((root / "framework" / folder).rglob("*")) + sorted((root / "framework/dev" / folder).rglob("*")):
            if path.suffix not in (".md", ".yml"):
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for name in HARNESS_TOOLS.findall(line):
                    errors.append(f"{path.relative_to(root).as_posix()}:{n}: names the harness tool "
                                  f"`{name}`; name the capability (framework/adapters/)")
    return errors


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
    run_errors, run_warns = check_run_refs(ROOT, RUN_DOCS, RUN_FOLDERS)
    copy_errors, copy_warns = check_installed_copies()
    found = (copy_errors + check_agents(ROOT, ALL_AGENTS) + run_errors + check_tool_names(ROOT)
             + check_site_terms(ROOT) + check_separation(ROOT))
    n, out, fails = scan(SKILL_DIRS, DATA_DIRS + [ROOT / "private" / "dev"], ROOT_DOCS)
    out = [f"  ERROR  {e}" for e in found] + [f"  warn   {w}" for w in run_warns + copy_warns] + out
    fails += len(found)
    if out:
        print("\n".join(out))
    print(f"lint_skills: {n} skills checked, {fails} error(s)" + ("" if fails else " — OK"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
