#!/usr/bin/env python3
"""Fail if a reader of the silence cells waits for a rebuild it does not need.

F-2026-12-29-01: a map opened while the cells were being rebuilt had no alert
row and no squares for 25 s, and the page asked for the missing list only after
that answer.

Usage:  python tools/check_cells_stale.py
Exit code 1 on failure.
"""
from __future__ import annotations

import asyncio
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import web_gui  # noqa: E402

FAIL = 0
BUILD_S = 0.6
OLD, NEW = [{"cell": "OLD"}], [{"cell": "NEW"}]


def check(label: str, good: bool, why: str = "") -> None:
    global FAIL
    FAIL += not good
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ': ' + why}")


class DB:
    builds = 0
    deaf = 0.0

    def deaf_since(self):
        return self.deaf

    def silence_cells(self, history_path=""):
        self.builds += 1
        time.sleep(BUILD_S)
        return NEW


async def timed(db, **kw):
    t0 = time.monotonic()
    got = await web_gui.silence_cells_cached(db, **kw)
    return got, time.monotonic() - t0


async def main() -> None:
    def age(s):
        web_gui._cells_cache = (time.time() - s, 0.1, OLD)

    db = DB()
    age(60)
    answers = await asyncio.gather(*(timed(db) for _ in range(5)))
    slow = max(d for _, d in answers)
    check("five readers past the window are answered at once",
          slow < BUILD_S / 2 and all(g is OLD for g, _ in answers),
          f"the slowest waited {slow:.2f} s")
    await asyncio.sleep(BUILD_S * 2)
    check("the rebuild ran behind them", web_gui._cells_cache[2] is NEW,
          "the cache still holds the old reading")
    check("once, not once per reader", db.builds == 1, f"{db.builds} builds")

    age(3600)
    got, _ = await timed(DB())
    check("an hour-old reading is not handed out", got is NEW, "it was")

    age(60)
    try:
        got, _ = await timed(DB(), fresh=True)
        check("the alert scan waits for a current reading", got is NEW,
              "it judged the old one")
    except TypeError as e:
        check("the alert scan waits for a current reading", False, str(e))

    deaf = DB()
    deaf.deaf = time.time() - 900
    age(60)
    got, _ = await timed(deaf)
    check("while deaf the last reading is kept", got is OLD and not deaf.builds,
          "it was rebuilt")


asyncio.run(main())

gui = (ROOT / "web_gui.py").read_text(encoding="utf-8")
check("the silence scan asks for a current reading", bool(re.search(
    r"cells = await silence_cells_cached\(\s*self\._station_db,"
    r"\s*self\._sta_db_path,\s*fresh=True\)", gui)), "fresh=True is missing")

html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
poll = html.split("async function pollSilence(){", 1)[1].split("\n}", 1)[0]
check("the page asks for both lists side by side",
      "Promise.all" in poll and "await api(" not in poll,
      "one waits for the other")
check("the row says it is checking until the first answer",
      "t('al_wait')" in poll and html.count("al_wait:") == 2,
      "an unanswered page looks like one without alerts")

if FAIL:
    print(f"\n{FAIL} failure(s)")
    sys.exit(1)
print("\nall clear")
