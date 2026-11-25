#!/usr/bin/env python3
"""Record what was SEEN about one job board: filed, corrected, gone, moved, back, confirmed, refusing scripts, or removed.

The identifier files boards a script can find and the probe says whether a search answers
today. Everything else a person, a browser pass or a sweep learns goes through here, so a
hand-found board gets the same identity columns and log line as a scripted one, a board that
disappears is marked rather than deleted, and the history of every row can be read back.

Usage:
  ats_mark.py <data/ats dir> <system> "<Company>" <action> --detail "<what was seen>" [options]
  ats_mark.py -h | --help

The folder is the one that HOLDS the working files (framework/ats_boards/data/ats), not the
data folder above it, which is what validate_ats_boards.py and build_ats_index.py take. It
must exist, and every .csv in it must have the shared columns, or nothing is done.

Actions:
  filed       add a board found by hand: --source <list>, --to-host, and the ids its system
              needs (--to-board-id, --to-site), optionally --front-end and --careers-url.
              An employer waiting in unidentified.csv is taken out of it (logged `superseded`)
  corrected   the row's ids were wrong: give the right --to-host / --to-board-id / --to-site.
              The verdict and any confirmation are cleared, because they were about the wrong
              ids; how the board was identified is kept
  moved       the employer now uses another board: --to-host (and ids) on the same system, or
              --to-system with them to move the row to another system's file. Logged as `moved`
              for the old board and `identified` for the new one
  retired     the board no longer exists or serves no postings. The row stays, marked
              `retired`, with its verdict cleared; the probe and any sweep skip it
  live        a retired board was seen working again (undoes `retired`, and only that). The
              verdict starts over (`untested` where the probe has an adapter): re-run the
              probe with --only to earn a `yes`
  confirmed   someone checked this board belongs to this employer (--detail says how)
  recorded    a verdict the probe did not produce: --verdict blocked|needs-browser|unknown
              (a board that refused a script, or one deliberately not probed). Refused on a
              retired board: bring it back with `live` first
  removed     the row was never this employer's board (a wrong identification, or the same
              employer under a second name). The ONLY action that deletes a row; it is logged

Options:
  --detail  what was seen, as one fact about the public site (required). No addresses, no
            phone numbers, no pay figures, no first person, no search terms, nothing about
            who was looking. The tool refuses the shapes it can recognise; that is a net, not
            the rule, and the log it writes to is never edited. QUOTED TEXT IS CHECKED LIKE
            ANY OTHER: a label quoted from the site that reads as first person ('My
            applications') is refused, so describe it in other words ("the applications tab")
  --by      who saw it: browser, observed (default), script
  --host / --board-id / --site   pick the row when the employer has more than one board on
            that system
  --on      the date it was seen, YYYY-MM-DD, not in the future (default today)

Every action checks ALL its input first (the names, hosts, ids and URL as well as the detail;
that the board is not already filed under another employer; that the employer keeps one
source) and changes nothing if any of it is wrong. An option the action does not use is
refused, not ignored. Then, holding the folder's lock, it rewrites the affected file(s) and
appends to the log, all or nothing: if any write fails, every file is put back as it was.
"""
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ats_common as common  # noqa: E402

ACTIONS = ("filed", "corrected", "moved", "retired", "live", "confirmed", "recorded", "removed")
OPTIONS = {"--detail", "--by", "--host", "--board-id", "--site", "--on", "--verdict", "--source", "--to-host",
           "--to-board-id", "--to-site", "--to-system", "--front-end", "--careers-url"}
PICK = ("host", "board_id", "site")                 # which row, when the employer has several boards
USES = {"filed": ("source", "to_host", "to_board_id", "to_site", "front_end", "careers_url"),
        "corrected": PICK + ("to_host", "to_board_id", "to_site"),
        "moved": PICK + ("to_host", "to_board_id", "to_site", "to_system", "front_end"),
        "retired": PICK, "live": PICK, "confirmed": PICK, "removed": PICK,
        "recorded": PICK + ("verdict",)}
URL = re.compile(r"https?://\S+")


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


def _folder(ats_dir):
    """The folder must already be a folder of working files: a mistyped path, or the data
    folder one level up (which holds the overviews), is refused before anything is written."""
    if not ats_dir.is_dir():
        raise ValueError(f"{ats_dir} is not a folder; give the folder that holds the working files (.../data/ats)")
    for f in sorted(ats_dir.glob("*.csv")):
        with open(f, newline="", encoding="utf-8-sig") as fh:
            head = next(csv.reader(fh), [])
        if head != common.FIELDS:
            raise ValueError(f"{f.name} in {ats_dir} does not have the working files' columns; "
                             "give the folder that holds the working files (.../data/ats), not the one above it")


def _ids_ok(system, host, board_id, site):
    need = common.ADAPTER_IDS.get(system)
    if system not in common.NOT_A_SYSTEM and not host:
        raise ValueError("a board needs --to-host")
    if host and not common.bare_host(host):
        raise ValueError("--to-host is a bare host name (no scheme, path, port or space)")
    if need:
        got = {"host": host, "board_id": board_id, "site": site}
        missing = [k for k in need if not got[k]]
        if missing:
            raise ValueError(f"{system} needs {', '.join('--to-' + m.replace('_', '-') for m in missing)}")


def _seed_verdict(system, row=None):
    """The verdict of a board nobody has probed: `untested` where the probe has an adapter
    and the row has the ids it needs, `n/a` for an employer with no board, else `unknown`."""
    if system == "none":
        return "n/a"
    need = common.ADAPTER_IDS.get(system)
    if need is None or (row is not None and any(not row[k] for k in need)):
        return "unknown"
    return "untested"


def _cut(text, limit):
    return text[:limit].rstrip()                    # strip AFTER the cut: it can land on a space


def _board_is_free(files, system, company, host, board_id, site):
    """One board, one employer: the validator's rule, applied before the write."""
    if system in common.NOT_A_SYSTEM or not host or not (board_id or site):
        return
    board = (host.lower(), board_id.lower(), site.lower())
    for r in files.get(system, []):
        if (r["host"].lower(), r["board_id"].lower(), r["site"].lower()) == board and r["company"].lower() != company.lower():
            raise ValueError(f"that board is already filed under {r['company']} in {system}.csv")


def _commit(ats_dir, writes, log):
    """Write the changed working files, then the log, ALL OR NOTHING: the bytes of every file
    about to be touched are kept, and on any failure each is put back (or taken away, if it was
    not there) before the error is raised again. A row change with no log line, or a move that
    left the row in two files, is what this prevents."""
    paths = [ats_dir / f"{name}.csv" for name in writes] + [common.log_path(ats_dir)]
    before = {p: (p.read_bytes() if p.exists() else None) for p in paths}
    try:
        for name, rows in writes.items():
            rows.sort(key=common.board_key)
            common.write_rows(ats_dir / f"{name}.csv", rows)
        common.append_log(ats_dir, log)
    except BaseException:
        for p, raw in before.items():
            try:
                if raw is None:
                    p.unlink(missing_ok=True)
                else:
                    p.write_bytes(raw)
            except OSError:
                pass
        raise


def mark(ats_dir, system, company, action, detail, by="observed", host=None, board_id=None, site=None, on=None,
         verdict=None, source=None, to_host=None, to_board_id=None, to_site=None, to_system=None, front_end=None,
         careers_url=None):
    """Apply one observation. Returns a one-line description; raises ValueError (and changes
    nothing) on bad input."""
    ats_dir = Path(ats_dir)
    on = on or common.today()
    _system(system)
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}; one of {', '.join(ACTIONS)}")
    given = dict(host=host, board_id=board_id, site=site, verdict=verdict, source=source, to_host=to_host,
                 to_board_id=to_board_id, to_site=to_site, to_system=to_system, front_end=front_end, careers_url=careers_url)
    unused = sorted("--" + k.replace("_", "-") for k, v in given.items() if v is not None and k not in USES[action])
    if unused:
        raise ValueError(f"{action} does not use {', '.join(unused)}")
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
    if front_end and not common.bare_host(front_end):
        raise ValueError("--front-end is a bare host name (no scheme, path, port or space)")
    if careers_url and not URL.fullmatch(careers_url):
        raise ValueError("--careers-url is an http(s) URL with no spaces")
    for name, value in (("--to-board-id", to_board_id), ("--to-site", to_site), ("--careers-url", careers_url)):
        why = common.personal(value, kind="id")      # an id or a URL: digits shaped like a phone number are part of it
        if why:
            raise ValueError(f"{name} holds {why}")
    target = _system(to_system) if to_system else system
    if target in common.NOT_A_SYSTEM and action in ("moved",):
        raise ValueError(f"a board cannot move to {target}")
    _folder(ats_dir)

    with common.locked(ats_dir):
        files = {f.stem: common.read_rows(f)[1] for f in sorted(ats_dir.glob("*.csv"))}
        rows = files.setdefault(system, [])
        changed, log = set(), []

        def entry(event, text, sys_=system, host_=None):
            return {"date": on, "company": company_name, "system": sys_, "host": host_ if host_ is not None else row["host"],
                    "event": event, "by": by, "detail": text}

        if action == "filed":
            if not company or company != common.clean_text(company, 120):
                raise ValueError("the company name must be one clean line: no surrounding or doubled spaces, no line "
                                 "break, no leading = + - @, at most 120 characters")
            why = common.personal(company)
            if why:
                raise ValueError(f"the company name holds {why}")
            if not common.SOURCE_NAME.fullmatch(source or "") or source in common.RESERVED_SOURCES:
                raise ValueError("--source names the published list the employer came from (lowercase, digits, underscores)")
            _ids_ok(system, to_host, to_board_id, to_site)
            new = common.blank_row(company=company, source=source, careers_url=careers_url, host=to_host, board_id=to_board_id,
                                   site=to_site, front_end=front_end, identified_on=on, identified_by=f"{by}: {_cut(detail, 160)}")
            new["browserless"] = _seed_verdict(system, new)
            if any(common.board_key(r) == common.board_key(new) for r in rows):
                raise ValueError(f"{company} already has that board in {system}.csv")
            _board_is_free(files, system, company, to_host, to_board_id, to_site)
            for name, other in files.items():
                for r in other:
                    if r["company"].lower() == company.lower() and r["source"] != source:
                        raise ValueError(f"{r['company']} is already listed under source {r['source']} ({name}.csv); "
                                         "an employer has one source")
            company_name, row = company, new
            rows.append(new)
            changed.add(system)
            log.append(entry("identified", detail))
            waiting = files.get("unidentified", [])
            left = [r for r in waiting if r["company"].lower() != company.lower()]
            if system != "unidentified" and len(left) != len(waiting):
                # the waiting row ends here; without this line the log would still say it exists
                files["unidentified"] = left
                changed.add("unidentified")
                log.append(entry("superseded", f"placed under {system}: {detail}", "unidentified", ""))
        else:
            hits = [r for r in rows if r["company"].lower() == company.lower()
                    and (not host or r["host"].lower() == host.lower())
                    and (board_id is None or r["board_id"].lower() == board_id.lower())
                    and (site is None or r["site"].lower() == site.lower())]
            if len(hits) != 1:
                raise ValueError(f"{len(hits)} rows match {company!r} in {system}.csv"
                                 + ("; give --host, --board-id and/or --site to say which" if len(hits) > 1 else ""))
            row = hits[0]
            company_name = row["company"]
            was = f"{system} {row['host']} {row['board_id']} {row['site']}".strip()
            old_verdict = row["browserless"]
            cleared = dict(verdict_source="", open_jobs="", job_fetch_ok="", last_checked="", method="")
            changed.add(system)
            # In every log line the fact that cannot be recovered (the ids that were, the verdict
            # that was) comes BEFORE the detail, so a long detail cannot push it off the end.
            if action == "retired":
                log.append(entry("retired", f"last verdict {old_verdict} | {detail}"))
                row.update(board_status="retired", status_on=on, browserless="unknown", **cleared)
            elif action == "live":
                if row["board_status"] != "retired":
                    raise ValueError(f"live undoes a retirement, and this board is {row['board_status']}, not retired; "
                                     "a board becomes live when the probe sees a search answer")
                log.append(entry("revived", detail))
                row.update(board_status="live", status_on=on, browserless=_seed_verdict(system, row), **cleared)
            elif action == "confirmed":
                log.append(entry("confirmed", detail))
                row.update(confirmed_on=on, confirmed_by=f"{by}: {_cut(detail, 160)}")
            elif action == "recorded":
                if verdict not in ("blocked", "needs-browser", "unknown"):
                    raise ValueError("--verdict must be blocked, needs-browser or unknown")
                if row["board_status"] == "retired":
                    raise ValueError("a retired board carries no verdict; bring it back with `live` first")
                log.append(entry("recorded", f"{verdict}: {detail}"))
                row.update(browserless=verdict, verdict_source="recorded", open_jobs="", job_fetch_ok="",
                           last_checked=on, method=f"recorded {on} ({by}), not by the probe: {_cut(detail, 200)}")
            elif action == "removed":
                log.append(entry("removed", f"was {was} | {detail}"))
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
                trows = rows if target == system else files.setdefault(target, [])
                probe_key = (row["company"].lower(), nh.lower(), nb.lower(), ns.lower())
                if any(common.board_key(r) == probe_key and r is not row for r in trows):
                    raise ValueError(f"{company_name} already has that board in {target}.csv")
                _board_is_free(files, target, company_name, nh, nb, ns)
                log.append(entry(action, f"was {was} | {detail}"))
                row.update(host=nh, board_id=nb, site=ns, board_status="unverified", status_on="", **cleared)
                row["browserless"] = _seed_verdict(target, row)
                if action == "corrected":
                    # a confirmation was of the ids that were wrong; how the employer's board was
                    # found is still how it was found, so identified_on/by stay
                    row.update(confirmed_on="", confirmed_by="")
                else:
                    row.update(identified_on=on, identified_by=f"{by}: {_cut(detail, 160)}", confirmed_on="", confirmed_by="",
                               front_end=front_end,
                               notes=(row["notes"] + f" The board changed on {on}; anything above describes the earlier one.").strip())
                    if target != system:
                        rows.remove(row)
                        trows.append(row)
                        changed.add(target)
                    # the new board is a row that came to be: the log counts it under its system,
                    # whether or not that is the system the old one was on
                    log.append(entry("identified", f"moved here from {was}: {detail}", target, nh))
        _commit(ats_dir, {name: files[name] for name in sorted(changed)}, log)
    return f"{company_name} ({system}): {log[0]['event']} on {on}"


def main(argv):
    if any(a in ("-h", "--help") for a in argv[1:]):
        print(__doc__)
        return 0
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
