#!/usr/bin/env python3
"""Tests for the routing payload that build_context_map.py hands to the hooks."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import build_context_map as B


def run(kind, **env):
    return subprocess.run([sys.executable, str(B.__file__), "--tier0", kind], capture_output=True,
                          text=True, env=dict(os.environ, **env))


def main():
    failures = []

    def check(label, ok):
        if not ok:
            failures.append(label)

    skills = [(f"framework/skills/s{n}.md", "a long condition " * 30) for n in range(80)]
    text = B.session_payload(skills, {"score": "Judges postings."})
    check("payload stays under the cap", len(text) <= B.TIER0_MAX_CHARS)
    check("no skill is dropped to fit", all(rel + ":" in text for rel, _ in skills))
    check("the roster is included", "score: Judges postings." in text)
    check("an overlay does not replace a record's purpose",
          B.roster(B.FRAMEWORK / "agents", B.PRIVATE / "agents")["harvest"]
          == B.first_line_of_comment(B.FRAMEWORK / "agents" / "harvest.yml"))
    reminder = B.prompt_payload([("framework/skills/a.md", "x"), ("framework/skills/c/b.md", "y")])
    check("reminder names skills by path under skills/", "framework/skills/ a, c/b" in reminder)
    for kind in ("session", "prompt"):
        live = run(kind, CONTEXT_HOOKS="on")
        check(f"{kind} prints for this tree", live.returncode == 0 and "framework/skills/" in live.stdout)
        check(f"{kind} is under the cap", len(live.stdout) <= B.TIER0_MAX_CHARS + 1)
        check(f"{kind} is silent when off", run(kind, CONTEXT_HOOKS="off").stdout == "")
    hooks = json.loads((B.ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    check("compaction re-delivers", "compact" in hooks["SessionStart"][0]["matcher"])
    check("both events are wired", set(hooks) == {"SessionStart", "UserPromptSubmit"})
    for event, groups in hooks.items():
        command = groups[0]["hooks"][0]["command"]
        with tempfile.TemporaryDirectory() as elsewhere:
            ran = subprocess.run(command, shell=True, cwd=elsewhere, capture_output=True, text=True,
                                 env=dict(os.environ, CLAUDE_PROJECT_DIR=str(B.ROOT), CONTEXT_HOOKS="on",
                                          PYTHONIOENCODING="ascii"))
        check(f"the {event} command delivers from any directory", "framework/skills/" in ran.stdout)
    check("an on-request-only skill is not listed bare",
          "gone" not in B.prompt_payload([("framework/skills/gone.md", "the owner asks; otherwise never.")]))
    for f in failures:
        print("FAIL", f)
    print("test_context_map:", "OK" if not failures else f"{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
