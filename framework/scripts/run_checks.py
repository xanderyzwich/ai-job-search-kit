#!/usr/bin/env python3
"""Run every check a change to the public half must pass: Python tests, skill lint, personal-data scan.

What a contributor runs before opening a pull request, and what GitHub runs on
it (.github/workflows/checks.yml). Exit 1 if anything failed. The changelog check
is not here: the entry is the admin's to write, at merge (CONTRIBUTING.md).

The checks do not depend on each other, so they run side by side, at most
WORKERS at once; each is its own process.
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
WORKERS = max(1, min(4, (os.cpu_count() or 2) // 2))


def run(name):
    start = time.monotonic()
    r = subprocess.run([sys.executable, str(SCRIPTS / name)], cwd=SCRIPTS.parent.parent,
                       capture_output=True, text=True)
    return name, r, time.monotonic() - start


def main():
    names = sorted(p.name for p in SCRIPTS.glob("test_*.py")) + ["lint_skills.py", "leak_scan.py"]
    failed = []
    with ThreadPoolExecutor(WORKERS) as pool:
        for name, r, seconds in pool.map(run, names):
            print(f"  {'ok    ' if r.returncode == 0 else 'FAILED'}  {seconds:5.1f}s  {name}", flush=True)
            if "NO name patterns" in r.stdout:
                print("          no private/ here: figures and addresses only, NAMES WERE NOT CHECKED")
            if r.returncode:
                failed.append(name)
                lines = (r.stdout + r.stderr).strip().splitlines()
                print("\n".join("      " + l for l in lines if not l.startswith("  warn")))
    print(f"run_checks: {len(names) - len(failed)} of {len(names)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
