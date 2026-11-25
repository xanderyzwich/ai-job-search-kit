#!/usr/bin/env python3
"""Record what someone SAW about one job board: gone, moved, back, confirmed, or refusing scripts.

The probe only ever says whether a search answers today. It cannot say a board has been
replaced, and a sweep or a person looking at the site can. This writes that observation
into the board's row and adds a line to the append-only log, so a board that disappears is
marked rather than deleted and the history of every row can be read back.

Usage:
  ats_mark.py <data/ats dir> <system> "<Company>" <action> --detail "<what was seen>" [options]

Actions:
  retired            the board no longer exists or no longer serves postings. The row stays,
                     marked `retired`; sweeps and the probe skip it
  moved              the employer now uses another board. Give --to-host (and --to-board-id,
                     --to-site) for the same system, or --to-system to move the row to
                     another system's file; the old board is logged, the row carries the new one
  live               the board was seen working again (undoes `retired`)
  confirmed          someone checked this board belongs to this employer (--by says how)
  recorded           a verdict the probe did not produce: --verdict blocked|needs-browser|unknown
                     (a board that refused a script, or one deliberately not probed). The
                     probe then leaves the row alone

Options:
  --detail  what was seen, as a fact about the site (required). No search terms, no names
  --by      who or what saw it: sweep, browser, person (default person)
  --host    pick the row when the employer has more than one board on that system
  --on      the date it was seen, YYYY-MM-DD (default today)

A `moved` or `retired` board keeps its identity columns for the record; a board that moves
gets its verdict cleared (`untested` or `unknown`) because the old verdict was about the old board.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_common as common  # noqa: E402

ACTIONS = ("retired", "moved", "live", "confirmed", "recorded")
ADAPTERS = {"workday", "oracle", "eightfold", "amazon-jobs"}  # leak-scan: allow
PERSONAL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\b(I|my|me)\b")


def parse(argv):
    args, opts, pos = list(argv[1:]), {}, []
    k = 0
    while k < len(args):
        a = args[k]
        if a.startswith("--"):
            name, eq, val = a.partition("=")
            if not eq:
                if k + 1 >= len(args):
                    raise SystemExit(f"ats_mark: {name} needs a value")
                val = args[k + 1]
                k += 1
            opts[name] = val
        else:
            pos.append(a)
        k += 1
    return pos, opts


def mark(ats_dir, system, company, action, detail, by="person", host=None, on=None,
         verdict=None, to_host=None, to_board_id=None, to_site=None, to_system=None):
    """Apply one observation. Returns a one-line description; raises ValueError on bad input."""
    ats_dir = Path(ats_dir)
    on = on or common.today()
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}; one of {', '.join(ACTIONS)}")
    if not detail or PERSONAL.search(detail):
        raise ValueError("--detail is required and holds a fact about the site: no addresses, no first person")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", on):
        raise ValueError("--on must be YYYY-MM-DD")
    path = ats_dir / f"{system}.csv"
    if not path.exists():
        raise ValueError(f"no file for system {system!r} in {ats_dir}")
    _, rows = common.read_rows(path)
    hits = [r for r in rows if r["company"].lower() == company.lower() and (not host or r["host"].lower() == host.lower())]
    if len(hits) != 1:
        raise ValueError(f"{len(hits)} rows match {company!r} in {system}.csv" + ("; give --host" if len(hits) > 1 else ""))
    row = hits[0]
    entry = {"date": on, "company": row["company"], "system": system, "host": row["host"], "by": by, "detail": detail}
    if action == "retired":
        row.update(board_status="retired", status_on=on)
        entry["event"] = "retired"
    elif action == "live":
        row.update(board_status="live", status_on=on)
        entry["event"] = "revived"
    elif action == "confirmed":
        row.update(confirmed_on=on, confirmed_by=by + ": " + detail[:120])
        entry["event"] = "confirmed"
    elif action == "recorded":
        if verdict not in ("blocked", "needs-browser", "unknown"):
            raise ValueError("--verdict must be blocked, needs-browser or unknown")
        row.update(browserless=verdict, verdict_source="recorded", open_jobs="", job_fetch_ok="",
                   last_checked=on, method=f"recorded {on} by {by}, not by the probe: {detail[:200]}")
        entry["event"] = "recorded"
        entry["detail"] = f"{verdict}: {detail}"
    elif action == "moved":
        target = to_system or system
        if not (to_host or to_system):
            raise ValueError("moved needs --to-host (same system) or --to-system")
        entry["event"] = "moved"
        entry["detail"] = f"{detail} | was {system} {row['host']} {row['board_id']} {row['site']}".strip()
        row.update(host=to_host or "", board_id=to_board_id or "", site=to_site or "",
                   board_status="unverified", status_on=on, confirmed_on="", confirmed_by="",
                   identified_on=on, identified_by=f"{by}: board moved",
                   browserless="untested" if target in ADAPTERS else "unknown", verdict_source="",
                   open_jobs="", job_fetch_ok="", last_checked="", method="")
        if target != system:
            rows.remove(row)
            tpath = ats_dir / f"{target}.csv"
            trows = common.read_rows(tpath)[1] if tpath.exists() else []
            if any(r["company"].lower() == row["company"].lower() and r["host"].lower() == row["host"].lower() for r in trows):
                raise ValueError(f"{row['company']} already has that board in {target}.csv")
            trows.append(row)
            trows.sort(key=lambda r: (r["company"].lower(), r["host"]))
            common.write_rows(tpath, trows)
    rows.sort(key=lambda r: (r["company"].lower(), r["host"]))
    common.write_rows(path, rows)
    common.append_log(ats_dir, [entry])
    return f"{row['company']} ({system}): {entry['event']} on {on}"


def main(argv):
    pos, opts = parse(argv)
    if len(pos) != 4:
        print(__doc__)
        return 2
    known = {"--detail", "--by", "--host", "--on", "--verdict", "--to-host", "--to-board-id", "--to-site", "--to-system"}
    bad = set(opts) - known
    if bad:
        print(f"ats_mark: unknown option(s) {sorted(bad)}")
        return 2
    try:
        print("ats_mark: " + mark(pos[0], pos[1], pos[2], pos[3], opts.get("--detail", ""), opts.get("--by", "person"),
                                  opts.get("--host"), opts.get("--on"), opts.get("--verdict"), opts.get("--to-host"),
                                  opts.get("--to-board-id"), opts.get("--to-site"), opts.get("--to-system")))
    except ValueError as e:
        print(f"ats_mark: {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
