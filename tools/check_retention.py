"""One retention for what is kept about the air, and an alert rule that does
not move with it (F-2026-12-31-02).

The site said 30 days for station records and logs and 14 for messages and
history, and the Messages view stopped at 20,000 rows, about ten days, under
a "14 days" label. The store is 30 days since v3.4.2. "Always like this" and
"unusual here" used to read the whole store, so doubling it would have
changed which squares alert; they now read the last fourteen days.

  1. every history is pruned at 30 days, and the texts say 30;
  2. rows older than 14 days change neither rule input;
  3. a kept read says when it was cut, and `before` walks to the oldest row
     without losing or repeating one;
  4. the page offers the older rows, and shows a visitor the DMWGPT counters
     but not the error counter.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import station_db as S  # noqa: E402
import web_gui  # noqa: E402

fails: list = []


def check(name: str, ok: bool, got="") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok else f": {got}"))
    if not ok:
        fails.append(name)


DAY = 86400
now = int(time.time())
check("1. history is kept 30 days", S.StationDB._HISTORY_RETENTION_S == 30 * DAY,
      S.StationDB._HISTORY_RETENTION_S / DAY)
page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
texts = {"index.html": page,
         "HELP.html": (ROOT / "HELP.html").read_text(encoding="utf-8"),
         "README.md": (ROOT / "README.md").read_text(encoding="utf-8")}
old = [(f, m) for f, s in texts.items() for m in re.findall(
    r'(?:kept|last|for|son|\()\s*14\s+(?:days|gün)[^<",.]{0,30}', s)]
check("1. no text still says 14 days", not old, old)

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    path = str(Path(d) / "h.db")
    db = S.StationDB()
    db.record_silence_history(path)
    con = S._connect(path)
    cols = [c[1] for c in con.execute("PRAGMA table_info(silence_history)")]

    def add(age_days: float, cell: str, silent: int, calls: list) -> None:
        row = dict(ts=int(now - age_days * DAY), cell=cell, baseline=10,
                   silent=silent, ratio=.5, alert=1, cause="outage",
                   silent_calls=json.dumps(calls), since=0, ai_note="")
        con.execute("INSERT OR REPLACE INTO silence_history (%s) VALUES (%s)" % (
            ",".join(cols), ",".join("?" * len(cols))),
            [row.get(c) for c in cols])

    for i in range(4):
        add(1 + i, "KM38", 3, ["N0CALL"])
        add(5 + i, "JN28", 3, ["N0CALL"])
    con.commit()

    def inputs() -> tuple:
        db._persist_cache = (0.0, None)
        db._recur_cache = (0.0, None)
        return (db._persistence_stats(path),
                db._recurrence_stats(path, ["KM38", "JN28"]))

    before = inputs()
    for i in range(40):
        add(15 + i / 4, "KM38", 9, ["EXAMPLE"])
    con.commit()
    con.close()
    after = inputs()
    check("2. persistence reads the last 14 days", before[0] == after[0]
          and before[0], (before[0], after[0]))
    check("2. recurrence reads the last 14 days", before[1] == after[1]
          and before[1], (before[1], after[1]))

    S.record_messages(path, [
        {"ts": now - i * 3600, "dir": "rx", "from": "N0CALL", "to": "EXAMPLE",
         "text": f"m{i}", "msg_id": "", "channel": "APRS", "kind": "msg"}
        for i in range(25)])
    got, cut, steps = [], None, 0
    while steps < 20:
        rows = S.read_messages(path, 10, before=cut)
        steps += 1
        new = [r["text"] for r in rows if r["text"] not in got]
        got += new
        if len(rows) < 10 or not new:
            break
        cut = rows[0]["ts"]
    check("3. `before` walks to the oldest row", sorted(got) == sorted(
        f"m{i}" for i in range(25)), (steps, len(got)))

src = (ROOT / "web_gui.py").read_text(encoding="utf-8")
check("3. both message handlers say when they were cut",
      src.count('"kept": True, **info}') == 2)
check("4. the page asks for older rows", "&before='+msgBack.oldest" in page
      and 'id="msg-older"' in page)
bar = page[page.find('<div class="stat-bar">'):]
check("4. DMWGPT's counters are public", re.search(
    r'class="cell gw"[^>]*><div class="v" id="xRX"', bar)
    and re.search(r'class="cell gw"[^>]*><div class="v" id="xTX"', bar))
check("4. the error counter stays the operator's",
      'class="cell diag"><div class="v" id="xER"' in bar
      and "body.public .stat-bar .cell.diag{display:none!important}" in page)

print(f"\n{len(fails)} failure(s)" if fails else "\nall clear")
sys.exit(1 if fails else 0)
