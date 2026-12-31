#!/usr/bin/env python3
"""Fail if a silence alert claims more than it was measured from.

F-2026-12-31-01. Every alert that was not an igate's read "possible outage" in
red, on the map and in the operator's messages. On 2026-12-31 all five live
alerts were made mostly of stations linked over the internet.

What must hold:

  1. silence_reading.reading() names the evidence of six built cells, and each
     kind has a text in both languages, on the server and in the page
  2. no message, status reply or page text calls an alert an outage
  3. an operator with one radio quiet and another on the air is still counted
     by the rule, and `sites_on_air` says so
  4. the journal: an hour without a scan is None and not 0, an hour with a
     scan and no alert is 0, an episode the newest scans still contain is not
     "ended", one that is over is, once, with the names it ended with
  5. a scan that found nothing is recorded; a deaf one is not
  6. the page draws the journal from the server's `reading`, shows when the
     cells were read, and marks a reading older than 15 minutes

Usage:  python tools/check_silence_reading.py
Exit code 1 on failure.
"""
from __future__ import annotations

import inspect
import json
import re
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import station_db as S  # noqa: E402

try:
    import silence_reading as R
except ImportError:
    print("  FAIL  there is no silence_reading module")
    sys.exit(1)

fails: "list[str]" = []


def check(what: str, ok: bool, got: object = "") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'}  {what}" + ("" if ok else f": {got!r}"))
    if not ok:
        fails.append(what)


H = 3600
BASE = {"cause": "outage", "silent": 10, "backbone_gated": 2, "self_gated": 1,
        "independent_gates": 3, "onset": {"spread_s": 1800}}
for want, over in (("many", {}), ("igate", {"cause": "igate"}),
                   ("gate", {"cause": "shared_gate"}),
                   ("net", {"backbone_gated": 4}),
                   ("spread", {"onset": {"spread_s": 4 * H}}),
                   ("few", {"independent_gates": 1})):
    got = R.reading({**BASE, **over})
    check(f"1. {want}", got == want, got)
page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
for k in R.KINDS:
    for tr in (False, True):
        check(f"1. text of {k} ({'tr' if tr else 'en'}) is the same on the page",
              bool(R.text(k, tr)) and f'rd_{k}:"{R.text(k, tr)}"' in page)

import web_gui  # noqa: E402
from extensions.ai_gateway_ext import _status_text  # noqa: E402

claim = re.compile(r"(possible|likely|olas[ıi])[^.]{0,30}(outage|kesinti)", re.I)
cell = {**BASE, "cell": "KM38", "baseline": 20, "ratio": .5, "alert": True,
        "silent_calls": ["N0CALL-1"], "since": time.time() - H}
for k, over in (("many", {}), ("net", {"backbone_gated": 9})):
    c = {**cell, **over}
    c["reading"] = R.reading(c)
    for name, msg in (
            ("alert", web_gui.AgentManager._format_silence_msg(c, "")),
            ("digest", web_gui.AgentManager._format_silence_digest(
                [(time.time(), c, "")], 60)),
            ("status en", _status_text("KM38", {"cell": c}, False)),
            ("status tr", _status_text("KM38", {"cell": c}, True))):
        check(f"2. {name}, {k}: no outage claimed", not claim.search(msg), msg)
        if name in ("alert", "digest"):
            check(f"2. {name}, {k}: says what it rests on", R.text(k) in msg, msg)
for key in ("sil_outage", "rd_many", "cap_map"):
    for v in re.findall(key + r':"([^"]*)"', page):
        check(f"2. {key}: no outage claimed", not claim.search(v), v)

now = time.time()
db = S.StationDB()


def put(call: str, ago: float) -> None:
    r = S.StationRecord(call)
    r.lat, r.lon, r.locator = 38.4, 27.1, "KM38"
    r.packet_count, r.ema_interval_s = 50, 600.0
    r.last_seen, r.first_seen = now - ago, now - 9 * 86400
    r.last_gate = "EXAMPLE"
    db._stations[call] = r


db.last_ingest_ts = now
db.started_ts = now - 86400
for call, ago in (("N0CALL-1", 2 * H), ("N0CALL-2", 60), ("EXAMPLE1", 2 * H),
                  ("EXAMPLE2", 2 * H), ("EXAMPLE3", 60)):
    put(call, ago)
c = next(iter(db.silence_cells()), {})
check("3. three operators counted silent", c.get("sites") == 3, c.get("sites"))
check("3. one of them is still on the air", c.get("sites_on_air") == 1,
      c.get("sites_on_air"))

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    p = str(Path(d) / "h.db")
    empty = S.StationDB()
    empty.started_ts, empty.last_ingest_ts = now - 86400, now
    empty.record_silence_history(p)

    def runs() -> int:
        con = sqlite3.connect(p)
        try:
            return con.execute("SELECT COUNT(*) FROM silence_runs").fetchone()[0]
        finally:
            con.close()
    check("5. a scan with no alert is recorded", runs() == 1)
    con = sqlite3.connect(p)
    con.execute("DELETE FROM silence_runs")
    con.commit()
    con.close()
    empty.last_ingest_ts = now - 2 * H
    empty.record_silence_history(p)
    check("5. a deaf scan is not", runs() == 0)

    con = sqlite3.connect(p)
    t0 = int(now) - 24 * H

    def scan(h: float, *cells: str) -> None:
        ts = int(t0 + h * H)
        con.execute("INSERT INTO silence_runs VALUES (?,?)", (ts, len(cells)))
        for x in cells:
            con.execute("INSERT INTO silence_history (ts,cell,baseline,silent,"
                        "ratio,alert,cause,silent_calls,since) VALUES "
                        "(?,?,10,5,.5,1,'outage',?,0)",
                        (ts, x, json.dumps(["N0CALL-1"])))
    for h in (1.1, 1.3, 1.5):
        scan(h, "KM38")
    scan(3.5)
    for h in (23.2, 23.4, 23.6):
        scan(h, "KN41")
    con.commit()
    con.close()
    j = S.silence_journal(p, int(now))
    s = j["strips"].get("KM38") or [0] * 24
    check("4. the alerting hour is drawn", s[1] == .5, s)
    check("4. scanned and quiet is 0", s[3] == 0 and s[3] is not None, s)
    check("4. not scanned is None", s[10] is None, s)
    e = [(x["cell"], x["calls"]) for x in j["ended"]]
    check("4. only the finished one has ended", e == [("KM38", ["N0CALL-1"])], e)


def body_of(name: str) -> str:
    m = re.search(r"^function " + name + r"\(.*?^\}", page, re.S | re.M)
    return m.group(0) if m else ""


ra = body_of("renderAlerts")
check("6. the page uses the server's reading", "rdOf(c)" in ra
      and "c.reading" in page and "silence_reading" in page)
check("6. the reading time and its age are shown",
      "read_at" in ra and "900" in ra and "j_stale" in ra)
check("6. the limit is stated in the journal and the popup",
      "j_limit" in ra and "j_limit" in body_of("silPopup"))
src = (ROOT / "web_gui.py").read_text(encoding="utf-8")
check("6. /api/silence says when it was read", '"read_at"' in src)
check("6. the journal is on the public side too",
      src.count("get_silence_journal") >= 2)

# v3.4.0 put a helper between a route's decorator and its handler: the admin
# address answered 500 and the public one, bound by name, did not.
bad = [(r.path, r.handler.__name__) for r in web_gui.routes
       if isinstance(r, web_gui.web.RouteDef)
       and not (inspect.iscoroutinefunction(r.handler)
                and len(inspect.signature(r.handler).parameters) == 1)]
check("7. every admin route is bound to a request handler", not bad, bad)

print(f"\n{len(fails)} failure(s)" if fails else "\nall clear")
sys.exit(1 if fails else 0)
