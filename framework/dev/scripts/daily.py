#!/usr/bin/env python3
"""What upkeep adds to the day: the dev map at open, the shared half's checks at close.

daily_log.py calls this, and it is the only thing outside dev/ that runs anything
inside it. `kit.role` in private/profile.yml decides what is printed: a user gets
only the personal-data scan at close, and only when it finds something. Advisory:
it never stops the day.

Usage: daily.py {open|close} {user|contributor|admin}
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(name, *args):
    r = subprocess.run([sys.executable, str(HERE / name), *args], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("open", "close"):
        sys.exit(__doc__)
    step, role = sys.argv[1:]
    if step == "open":
        print(run("build_dev_map.py")[1])
        return
    if role == "user":
        code, out = run("leak_scan.py")
        if code:
            print("\n" + out + "\nThe public half must hold nothing about you. Move it under private/.")
        return
    code, out = run("lint_skills.py")
    if code or "warn" in out:
        print("\n" + out)
    if role == "admin":     # a contributor describes the problem; the admin writes the entry
        code, out = run("check_changelog.py", "10")
        if code:
            print("\n" + out)
    code, out = run("leak_scan.py")
    for line in out.splitlines():
        if code or "control" in line.lower():
            print(line)


if __name__ == "__main__":
    main()
