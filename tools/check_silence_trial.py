#!/usr/bin/env python3
"""Fail if the silence rule on trial can change the live one, or misjudges.

Born from F-2026-12-30-01: the live rule alerts as often on shuffled days as
on real ones. The candidate runs beside it and is only recorded.

  1. without its file there is no trial, and none is created
  2. the walk returns the same cells whether or not the trial watches
  3. a fault in the trial costs neither the snapshot nor the caller
  4. six of eight steady operators gone at once is a hit
  5. the same six gone at the hour they leave every day is not
  6. a gap heard over the internet only is not a hit (no local witness)
  7. a stretch the agent did not hear counts neither as silent nor as habit
  8. the record of steps survives a restart, bit for bit
  9. callsigns leave the trial's rows after the 14 days of silence history
 10. no page and no API answer reads the trial

Usage:  python tools/check_silence_trial.py
Exit code 1 on failure.
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import station_db as sdb  # noqa: E402

try:
    import silence_trial as st
except ImportError:
    print("  FAIL  there is no silence_trial module")
    sys.exit(1)

failed = 0


def check(ok, what):
    global failed
    print(("  ok    " if ok else "  FAIL  ") + what)
    failed += not ok


tmp = Path(tempfile.mkdtemp())
main_db = str(tmp / "aprs_stations.db")
check(st.beside(main_db) is None and not (tmp / st.FILE).exists(),
      "no file, no trial, and none is created")


def registry():
    db = sdb.StationDB()
    now = time.time()
    for i in range(8):
        r = sdb.StationRecord(f"EXAMPLE{i}")
        r.lat, r.lon, r.locator = 39.1, 33.1, "KM69"
        r.packet_count, r.ema_interval_s = 50, 600.0
        r.last_gate = "N0CALL-10"
        r.last_seen = now - (7200 if i < 6 else 60)
        db._stations[r.callsign] = r
    # its own packets, so the feed counts as live
    db.last_ingest_ts = now
    return db


db = registry()
seen: dict = {}
strip = lambda cells: [{k: v for k, v in c.items()} for c in cells]
plain, watched = strip(db.silence_cells()), strip(db.silence_cells(seen=seen))
check(plain == watched and plain and plain[0]["alert"],
      "the walk returns the same cells with the trial watching")
own = seen.get("KM69", {})
check(own.get("EXAMPLE0") == [0, 1, 1] and own.get("EXAMPLE7") == [1, 0, 0],
      "silent, on the air and the local gate are reported per operator")
now = time.time()
for r in db._stations.values():
    r.last_seen = now - 7200
db.add_break(now - 7300, now - 60)
seen = {}
db.silence_cells(seen=seen)
check(all(v == [0, 0, 0] for v in seen.get("KM69", {"": 1}).values()),
      "unheard across a break is neither silent nor on the air")


class Broken:
    def step(self, *a):
        raise RuntimeError("deliberate")


db = registry()
db.silence_trial = Broken()
err, sys.stderr = sys.stderr, open(tmp / "err.txt", "w")
try:
    n = db.record_silence_history(main_db)
except Exception:
    n = -1
sys.stderr.close()
sys.stderr = err
check(n == 1, "a fault in the trial does not cost the snapshot")

# ── judgement ───────────────────────────────────────────────────────────────
T = 1_700_000_000 // 86400 * 86400


def run(days, state, name, gate=1, skip=()):
    """Steps of ten minutes; state(op, step) -> on the air. Last step's hits."""
    f = tmp / name
    sqlite3.connect(f).close()
    t = st.SilenceTrial(str(f))
    writer, t._write = t._write, lambda *a: None
    hits = []
    judge = t._judge
    t._judge = lambda *a: hits.append(judge(*a)) or hits[-1]
    for i in range(days * 144):
        if i in skip:
            continue
        s = {"KM69": {f"EXAMPLE{o}": ([1, 0, 0] if state(o, i)
                                    else [0, 1, gate]) for o in range(8)}}
        if i == days * 144 - 1:
            t._write = writer
        t.step(T + i * 600, s, ["KM69"])
    return t, [h for hs in hits for h in hs if h[5]]


END = 4 * 144
t, hits = run(4, lambda o, i: o >= 6 or i < END - 6, "a.db")
check(hits and hits[-1][1:3] == (6, 8), "six of eight gone at once is a hit")
con = sqlite3.connect(tmp / "a.db")
row = con.execute("SELECT dropped, on_air, rule, live FROM hits").fetchall()
con.close()
check(row == [(6, 8, 1, 1)], "and it is recorded, beside the live verdict")

_, hits = run(8, lambda o, i: o >= 6 or i % 144 < 130, "b.db")
late = [h for h in hits]
habit = run(8, lambda o, i: o >= 6 or i % 144 < 130, "b2.db")[0]
s = {"KM69": {f"EXAMPLE{o}": ([1, 0, 0] if o >= 6 else [0, 1, 1])
              for o in range(8)}}
check(habit.hour[(23 + 2) % 24] > 2 * habit.hour[12],
      "the hour they leave every day is learnt as a busy hour")
usual = habit._judge(habit.last - habit.base, habit.last, s)
steady = t._judge(t.last - t.base, t.last, s)
check(usual == [] or usual[0][4] > 1000 * steady[0][4],
      "the same six leaving at their usual hour weigh far less")

_, hits = run(4, lambda o, i: o >= 6 or i < END - 6, "c.db", gate=0)
check(not hits, "no local witness, no hit")

_, hits = run(4, lambda o, i: True, "d.db", skip=range(300, 420))
check(not hits, "a stretch without steps raises nothing after it")

# ── the file ────────────────────────────────────────────────────────────────
t._unsaved = 9
t._write(T, [], set())
u = st.SilenceTrial(t.path)
check((u.cells, u.base, u.last, u.taken) == (t.cells, t.base, t.last, t.taken),
      "the state survives a restart")
u._write(T + (END - 1) * 600 + st.CALLS_KEPT_S + 1, [], set())
con = sqlite3.connect(t.path)
left = con.execute("SELECT calls FROM hits").fetchall()
con.close()
check(left == [("",)], "callsigns leave after 14 days, the counts stay")
check(st.CALLS_KEPT_S == sdb.StationDB._HISTORY_RETENTION_S
      and (st.KEEP + st.DAY) * st.STEP_S <= st.CALLS_KEPT_S,
      "nothing per operator is kept longer than the silence history")

web = (ROOT / "web_gui.py").read_text(encoding="utf-8")
page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
check("silence_trial" not in page and web.count("silence_trial") == 4,
      "no page and no API answer reads it")

sys.exit(1 if failed else 0)
