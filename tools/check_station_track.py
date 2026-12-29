#!/usr/bin/env python3
"""Fail if a station's movement track is kept longer, more widely or for more
stations than the privacy notice says, or draws a line nobody travelled.

What must hold (packets through StationDB.ingest, the page driven in process):

  1. off (track_hours = 0, the default) records nothing, makes no file and
     deletes one that is there
  2. a station that moves gets its start and its later points; one that
     stands still, jitters under 100 m or repeats inside 30 s adds none
  3. points older than track_hours are not shown, and are gone after a prune
  4. NOLOOKUP: nothing is recorded for any SSID, existing points are deleted,
     an object it sends is not recorded, and a call that only starts the same
     keeps its own
  5. one impossible position is left out; a station that stays where it
     could not have got to starts a new line; neither adds distance
  6. the page draws the line; the address is still 404 for NOLOOKUP
  7. the file is not the station database, and nothing but station_db.py and
     web_gui.py reads it: not the gateway, not the station AI

Usage:  python tools/check_station_track.py
Exit code 1 on failure.
"""
from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

import config  # noqa: E402
import station_db  # noqa: E402
import web_gui  # noqa: E402
from extensions.ai_gateway_ext import _OPTOUT_FILE  # noqa: E402

NOW = int(time.time())


class _Mgr:
    def __init__(self, db, path):
        self._station_db, self.config_path, self.hours = db, path, 24

    def get_config(self):
        return {"track_hours": self.hours}


def lat(minutes: float) -> str:
    return "38%05.2fN" % minutes


def hear(db, call: str, ago: int, minutes: float, obj: str = "") -> None:
    """One packet, heard `ago` seconds back, `minutes` past 38 N."""
    body = (";%-9s*111111z" % obj if obj else "!") + lat(minutes) + "/02706.00E>"
    real = station_db.time.time
    station_db.time.time = lambda: NOW - ago
    try:
        db.ingest(f"{call}>APRS,TCPIP*,qAC,T2TEST:{body}")
    finally:
        station_db.time.time = real


def rows(path: str, call: str = "%") -> list:
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT callsign, ts FROM tracks WHERE callsign "
                           "LIKE ? ORDER BY ts", (call,)).fetchall()
    finally:
        con.close()


async def run(tmp: Path) -> "list[str]":
    p: "list[str]" = []
    db = station_db.StationDB()
    path = str(tmp / "aprs_tracks.db")
    if config.DEFAULTS.get("track_hours") != 0:
        p.append("1: tracks are not off by default")
    hear(db, "N0CALL-1", 600, 0.0)
    hear(db, "N0CALL-1", 300, 5.0)
    db.flush_tracks(path)
    if Path(path).exists():
        p.append("1: a file is written with tracks off")

    db.track_hours = 24
    for ago, m in ((4000, 10.0), (3400, 12.0), (3390, 13.0), (2800, 14.0),
                   (2200, 14.02), (1600, 14.0)):
        hear(db, "N0CALL-7", ago, m)            # start, move, 10 s, move, jitter
    for ago in (3000, 2000, 1000):
        hear(db, "N0CALL-8", ago, 20.0)         # stands still
    for ago, m in ((90000, 1.0), (88000, 3.0), (3000, 5.0), (2000, 7.0)):
        hear(db, "N0CALL-9", ago, m)            # two points over a day old
    for ago, m in ((3000, 1.0), (2400, 3.0), (2300, 59.9), (1800, 4.0), (1200, 6.0)):
        hear(db, "N0CALL-5", ago, m)            # one fix 100 km off
    for ago, m in ((3000, 1.0), (2400, 3.0), (2300, 55.0), (2200, 57.0)):
        hear(db, "N0CALL-6", ago, m)            # 96 km in 100 s, and stays
    for call in ("N9QUIET-9", "N9QUIET", "N9QUIETX-9"):
        hear(db, call, 3000, 1.0)
        hear(db, call, 2000, 3.0)
    db.flush_tracks(path, prune=True)
    ago = lambda c: [NOW - t for _, t in rows(path, c)]  # noqa: E731
    if ago("N0CALL-7") != [4000, 3400, 2800]:
        p.append(f"2: a moving station's points are {ago('N0CALL-7')}")
    if rows(path, "N0CALL-8"):
        p.append("2: a station that stands still has a track")
    if any(a > 86400 for a in ago("N0CALL-9")) or 2000 not in ago("N0CALL-9"):
        p.append(f"3: kept points after a prune: {ago('N0CALL-9')}")
    con = sqlite3.connect(path)
    con.execute("INSERT INTO tracks VALUES ('N0CALL-7', ?, 38.1, 27.1)", (NOW - 90000,))
    con.commit()
    con.close()
    if min(x[0] for x in db.track(path, "N0CALL-7")[0][0]) < NOW - 86400:
        p.append("3: a point over a day old is shown before the prune")
    db.flush_tracks(path, prune=True)
    if any(a > 86400 for a in ago("N0CALL-7")):
        p.append("3: the prune left a point over a day old")

    if not rows(path, "N9QUIET-9"):
        p.append("4: the station to be opted out had no track to delete")
    (tmp / _OPTOUT_FILE).write_text("N9QUIET\n", encoding="ascii")
    mgr = _Mgr(db, str(tmp / "aprsconfig.toml"))
    await web_gui._flush_tracks(mgr)
    if rows(path, "N9QUIET") or rows(path, "N9QUIET-%"):
        p.append("4: a NOLOOKUP station's points were not deleted")
    if not rows(path, "N9QUIETX-9"):
        p.append("4: another station's points went with a NOLOOKUP one's")
    hear(db, "N9QUIET-9", 900, 9.0)
    hear(db, "N9QUIET-9", 600, 12.0)
    hear(db, "N9QUIET-9", 500, 1.0, obj="THING")
    hear(db, "N9QUIET-9", 300, 3.0, obj="THING")
    if db._track_buf:
        p.append("4: a NOLOOKUP station, or its object, is still recorded")

    lines, km = db.track(path, "N0CALL-5")
    if len(lines) != 1 or not 9.0 < km < 9.6:
        p.append(f"5: one bad position gives {len(lines)} lines, {km:.1f} km")
    lines, km = db.track(path, "N0CALL-6")
    if len(lines) != 2 or not 7.0 < km < 7.7:
        p.append(f"5: an impossible jump gives {len(lines)} lines, {km:.1f} km")

    async with TestClient(TestServer(web_gui._build_public_app(mgr))) as c:
        t = await (await c.get("/station/N0CALL-7")).text()
        m = re.search(r'id="track">(.*?)</script>', t)
        if not m or len(json.loads(m[1])[0]) < 3 or "last 24 h" not in t:
            p.append("6: the page does not draw the track")
        if 'id="track"' in await (await c.get("/station/N0CALL-8")).text():
            p.append("6: a station that did not move has a track element")
        if (await c.get("/station/N9QUIET-9")).status != 404:
            p.append("6: a NOLOOKUP station has a page")

    if Path(web_gui._track_path(mgr)).name.startswith("aprs_stations"):
        p.append("7: the track file would be taken by the database backup")
    for f in [*ROOT.glob("*.py"), *(ROOT / "extensions").glob("*.py")]:
        if f.name in ("station_db.py", "web_gui.py"):
            continue
        if re.search(r"aprs_tracks|_track_buf|track_ref|\.track\(",
                     f.read_text(encoding="utf-8")):
            p.append(f"7: {f.name} reads the tracks")
    mgr.hours = 0
    await web_gui._flush_tracks(mgr)
    if Path(path).exists():
        p.append("1: switching tracks off leaves the file")
    return p


def main() -> int:
    if not hasattr(station_db.StationDB, "flush_tracks"):
        print("  FAIL  no movement track is kept")
        return 1
    with tempfile.TemporaryDirectory() as d:
        problems = asyncio.run(run(Path(d)))
    for x in problems:
        print("  FAIL  " + x)
    if not problems:
        print("  ok    track: off by default, 24 h and no more, NOLOOKUP kept "
              "out, jumps not drawn, read by the station page only")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
