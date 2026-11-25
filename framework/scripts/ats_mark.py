#!/usr/bin/env python3
"""Record what was SEEN about one job board: filed, corrected, gone, moved, back, confirmed, or refusing scripts.

The identifier files boards a script can find and the probe says whether a search answers
today. Everything else a person, a browser pass or a sweep learns goes through here, so a
hand-found board gets the same identity columns and log line as a scripted one, a board that
disappears is marked rather than deleted, and the history of every row can be read back.

Usage:
  ats_mark.py <data/ats dir> <system> "<Company>" <action> --detail "<what was seen>" [options]

Actions:
  filed       add a board found by hand: --source <list>, --to-host, and the ids its system
              needs (--to-board-id, --to-site), optionally --front-end and --careers-url.
              An employer waiting in unidentified.csv is taken out of it
  corrected   the row's ids were wrong: give the right --to-host / --to-board-id / --to-site.
              The verdict is cleared, because it was about the wrong ids
  moved       the employer now uses another board: --to-host (and ids) on the same system, or
              --to-system with them to move the row to another system's file
  retired     the board no longer exists or serves no postings. The row stays, marked
              `retired`, with its verdict cleared; the probe and any sweep skip it
  live        the board was seen working again (undoes `retired`)
  confirmed   someone checked this board belongs to this employer (--detail says how)
  recorded    a verdict the probe did not produce: --verdict blocked|needs-browser|unknown
              (a board that refused a script, or one deliberately not probed)
  removed     the row was never this employer's board (a wrong identification, or the same
              employer under a second name). The ONLY action that deletes a row; it is logged

Options:
  --detail  what was seen, as one fact about the public site (required). No addresses, no
            phone numbers, no first person, no search terms, nothing about who was looking
  --by      who saw it: browser, observed (default), script
  --host / --site   pick the row when the employer has more than one board on that system
  --on      the date it was seen, YYYY-MM-DD, not in the future (default today)

Every action checks its input first and changes nothing if any of it is wrong; then, holding
the folder's lock, it rewrites the affected file(s) and appends to the log.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_common as common  # noqa: E402

ACTIONS = ("filed", "corrected", "moved", "retired", "live", "confirmed", "recorded", "removed")
OPTIONS = {"--detail", "--by", "--host", "--site", "--on", "--verdict", "--source", "--to-host", "--to-board-id",
           "--to-site", "--to-system", "--front-end", "--careers-url"}


def parse(argv):
    args, opts, pos = list(argv[1:]), {}, []
    k = 0
    while k < len(args):
        a = args[k]
        if a.startswith("--"):
            name, eq, val = a.partition("=")
            if not eq:
                if k + 1 >= len(args) or args[k + 1].startswith("--"):
                    raise ValueError(f"{name} needs a value")
                val = args[k + 1]
                k += 1
            opts[name] = val
        else:
            pos.append(a)
        k += 1
    return pos, opts


def _system(name):
    if not common.SYSTEM_NAME.fullmatch(name or ""):
        raise ValueError(f"{name!r} is not a system name (lowercase letters, digits and hyphens)")
    return name


def _ids_ok(system, host, board_id, site):
    need = common.ADAPTER_IDS.get(system)
    if system not in common.NOT_A_SYSTEM and not host:
        raise ValueError("a board needs --to-host")
    if host and (" " in host or "/" in host):
        raise ValueError("--to-host is a bare host name")
    if need:
        got = {"host": host, "board_id": board_id, "site": site}
        missing = [k for k in need if not got[k]]
        if missing:
            raise ValueError(f"{system} needs {', '.join('--to-' + m.replace('_', '-') for m in missing)}")


def _seed_verdict(system):
    return "untested" if system in common.ADAPTER_IDS else "unknown"


def mark(ats_dir, system, company, action, detail, by="observed", host=None, site=None, on=None, verdict=None,
         source=None, to_host=None, to_board_id=None, to_site=None, to_system=None, front_end=None, careers_url=None):
    """Apply one observation. Returns a one-line description; raises ValueError (and changes
    nothing) on bad input."""
    ats_dir = Path(ats_dir)
    on = on or common.today()
    _system(system)
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}; one of {', '.join(ACTIONS)}")
    detail = common.clean_text(detail or "")
    if not detail:
        raise ValueError("--detail is required: one fact about the public site")
    why = common.personal(detail)
    if why:
        raise ValueError(f"--detail holds {why}; it must be a fact about the public site")
    if by not in common.BY or by == "probe":
        raise ValueError(f"--by is one of {', '.join(b for b in common.BY if b != 'probe')}")
    if not common.valid_date(on):
        raise ValueError("--on must be a real date, YYYY-MM-DD, not in the future")
    to_host, to_board_id, to_site = (common.clean_text(v or "", 200) for v in (to_host, to_board_id, to_site))
    front_end, careers_url = common.clean_text(front_end or "", 200), common.clean_text(careers_url or "", 300)
    target = _system(to_system) if to_system else system
    if target in common.NOT_A_SYSTEM and action in ("moved",):
        raise ValueError(f"a board cannot move to {target}")
    path = ats_dir / f"{system}.csv"

    with common.locked(ats_dir):
        rows = common.read_rows(path)[1] if path.exists() else []
        log = []

        def entry(event, text, sys_=system, host_=None):
            return {"date": on, "company": company_name, "system": sys_, "host": host_ if host_ is not None else row["host"],
                    "event": event, "by": by, "detail": text}

        if action == "filed":
            if not common.SOURCE_NAME.fullmatch(source or "") or source in common.RESERVED_SOURCES:
                raise ValueError("--source names the published list the employer came from (lowercase, digits, underscores)")
            _ids_ok(system, to_host, to_board_id, to_site)
            new = common.blank_row(company=company, source=source, careers_url=careers_url, host=to_host, board_id=to_board_id,
                                   site=to_site, front_end=front_end, identified_on=on, identified_by=f"{by}: {detail[:160]}",
                                   browserless="n/a" if system == "none" else _seed_verdict(system))
            if any(common.board_key(r) == common.board_key(new) for r in rows):
                raise ValueError(f"{company} already has that board in {system}.csv")
            company_name, row = company, new
            rows.append(new)
            upath = ats_dir / "unidentified.csv"
            if system != "unidentified" and upath.exists():
                urows = common.read_rows(upath)[1]
                left = [r for r in urows if r["company"].lower() != company.lower()]
                if len(left) != len(urows):
                    common.write_rows(upath, left)
            log.append(entry("identified", detail))
        else:
            hits = [r for r in rows if r["company"].lower() == company.lower()
                    and (not host or r["host"].lower() == host.lower()) and (site is None or r["site"].lower() == site.lower())]
            if len(hits) != 1:
                raise ValueError(f"{len(hits)} rows match {company!r} in {system}.csv"
                                 + ("; give --host and/or --site" if len(hits) > 1 else ""))
            row = hits[0]
            company_name = row["company"]
            was = f"{system} {row['host']} {row['board_id']} {row['site']}".strip()
            old_verdict = row["browserless"]
            cleared = dict(verdict_source="", open_jobs="", job_fetch_ok="", last_checked="", method="")
            if action == "retired":
                log.append(entry("retired", f"{detail} | last verdict {old_verdict}"))
                row.update(board_status="retired", status_on=on, browserless="unknown", **cleared)
            elif action == "live":
                log.append(entry("revived", detail))
                row.update(board_status="live", status_on=on)
            elif action == "confirmed":
                log.append(entry("confirmed", detail))
                row.update(confirmed_on=on, confirmed_by=f"{by}: {detail[:160]}")
            elif action == "recorded":
                if verdict not in ("blocked", "needs-browser", "unknown"):
                    raise ValueError("--verdict must be blocked, needs-browser or unknown")
                log.append(entry("recorded", f"{verdict}: {detail}"))
                row.update(browserless=verdict, verdict_source="recorded", open_jobs="", job_fetch_ok="",
                           last_checked=on, method=f"recorded {on} ({by}), not by the probe: {detail[:200]}")
            elif action == "removed":
                log.append(entry("removed", f"{detail} | was {was}"))
                rows.remove(row)
            elif action in ("corrected", "moved"):
                if action == "corrected" and to_system:
                    raise ValueError("corrected fixes ids on the same system; use moved with --to-system")
                nh = to_host or row["host"]
                nb = to_board_id if (to_board_id or action == "moved") else row["board_id"]
                ns = to_site if (to_site or action == "moved") else row["site"]
                if action == "moved" and not to_host:
                    raise ValueError("moved needs --to-host (and the ids), with --to-system for another vendor")
                _ids_ok(target, nh, nb, ns)
                if target == system and (nh.lower(), nb.lower(), ns.lower()) == (row["host"].lower(), row["board_id"].lower(), row["site"].lower()):
                    raise ValueError("that is the board the row already has")
                trows = rows if target == system else (common.read_rows(ats_dir / f"{target}.csv")[1]
                                                       if (ats_dir / f"{target}.csv").exists() else [])
                probe_key = (row["company"].lower(), nh.lower(), nb.lower(), ns.lower())
                if any(common.board_key(r) == probe_key and r is not row for r in trows):
                    raise ValueError(f"{company_name} already has that board in {target}.csv")
                log.append(entry(action, f"{detail} | was {was}"))
                row.update(host=nh, board_id=nb, site=ns, board_status="unverified", status_on="",
                           browserless=_seed_verdict(target), **cleared)
                if action == "moved":
                    row.update(identified_on=on, identified_by=f"{by}: {detail[:160]}", confirmed_on="", confirmed_by="",
                               front_end=front_end,
                               notes=(row["notes"] + f" The board changed on {on}; anything above describes the earlier one.").strip())
                    if target != system:
                        rows.remove(row)
                        trows.append(row)
                        trows.sort(key=lambda r: common.board_key(r))
                        common.write_rows(ats_dir / f"{target}.csv", trows)
                        log.append(entry("identified", f"moved here from {system}: {detail}", target, nh))
        rows.sort(key=lambda r: common.board_key(r))
        common.write_rows(path, rows)
        common.append_log(ats_dir, log)
    return f"{company_name} ({system}): {log[0]['event']} on {on}"


def main(argv):
    try:
        pos, opts = parse(argv)
    except ValueError as e:
        print(f"ats_mark: {e}")
        return 2
    if len(pos) != 4:
        print(__doc__)
        return 2
    bad = set(opts) - OPTIONS
    if bad:
        print(f"ats_mark: unknown option(s) {sorted(bad)}")
        return 2
    kw = {k[2:].replace("-", "_"): v for k, v in opts.items() if k != "--detail"}
    try:
        print("ats_mark: " + mark(pos[0], pos[1], pos[2], pos[3], opts.get("--detail", ""), **kw))
    except ValueError as e:
        print(f"ats_mark: {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
