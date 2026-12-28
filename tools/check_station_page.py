#!/usr/bin/env python3
"""Fail if the public station page breaks, leaks a station that asked not to
be looked up, or runs what a packet carries.

/station/N0CALL-7 (2026-12-28) gives one station an address to send to
somebody. Everything on it comes off the air, and it is public.

What must hold (the public app, driven in process):

  1. a known station answers 200 with its callsign, locator and packet count;
     a lower-case address finds it; ?lang=tr is Turkish
  2. a station that sent NOLOOKUP gets the 404 an unheard one gets, is not
     in another station's nearby list, and is not named as its last igate
  3. markup in a comment or an object name is escaped, in text and attributes
  4. the page is noindex (tag and header) and its share address is
     public_base_url's
  5. nearby: nearest first, within the radius and 24 h, no objects, and it
     works across the 180th meridian
  6. the map's detail panel links to it on the public page only, and
     /?s=CALL opens the map on the station through /api/search

Usage:  python tools/check_station_page.py
Exit code 1 on failure.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

import web_gui  # noqa: E402
from extensions.ai_gateway_ext import _OPTOUT_FILE  # noqa: E402
from station_db import StationDB, StationRecord  # noqa: E402

EVIL = '<img src=x onerror=alert(1)>"\''


class _Mgr:
    def __init__(self, db, path):
        self._station_db, self.config_path = db, path

    def get_config(self):
        return {"public_base_url": "https://map.example.org"}


def rec(db, call, lat, lon, ago=60.0, **kw):
    r = StationRecord(call)
    r.lat, r.lon, r.last_seen = lat, lon, time.time() - ago
    r.first_seen, r.packet_count = r.last_seen - 5000, 4321
    for k, v in kw.items():
        setattr(r, k, v)
    db._stations[call] = r


async def run(tmp: Path) -> "list[str]":
    p: "list[str]" = []
    (tmp / _OPTOUT_FILE).write_text("N9QUIET\n", encoding="ascii")
    db = StationDB()
    rec(db, "N0CALL-7", 38.40, 27.10, comment=EVIL,
        station_type="gateway", last_gate="N9QUIET-10")
    rec(db, "N0CALL-11", 38.50, 27.10, last_gate="T2EXAMPLE")
    rec(db, "N0CALL-12", 38.42, 27.10)
    rec(db, "N0CALL-13", 38.41, 27.10, ago=90000)      # a day and an hour
    rec(db, "N0CALL-14", 40.40, 27.10)                 # 222 km away
    rec(db, "N9QUIET-10", 38.41, 27.11)
    rec(db, 'OB<b>"J', 38.41, 27.12, is_object=True)
    rec(db, "N0CALL-21", -17.0, 179.9)
    rec(db, "N0CALL-22", -17.0, -179.9)
    app = web_gui._build_public_app(_Mgr(db, str(tmp / "aprsconfig.toml")))
    async with TestClient(TestServer(app)) as c:
        async def get(path):
            r = await c.get(path)
            return r.status, await r.text(), r.headers
        st, t, h = await get("/station/N0CALL-7")
        if st != 200:
            return [f"1: /station/N0CALL-7 answers {st}"]
        for want in ("N0CALL-7", "4321", "Gateway", 'data-lat="38.4"'):
            if want not in t:
                p.append(f"1: {want!r} is not on the page")
        if (await get("/station/n0call-7"))[0] != 200:
            p.append("1: a lower-case address does not find the station")
        if "Son duyulma" not in (await get("/station/N0CALL-7?lang=tr"))[1]:
            p.append("1: ?lang=tr is not Turkish")
        gone, unheard = await get("/station/N9QUIET-10"), await get("/station/N8NONE")
        if gone[0] != 404 or gone[1] != unheard[1] or unheard[0] != 404:
            p.append("2: a NOLOOKUP station is told apart from an unheard one")
        if "N9QUIET" in t:
            p.append("2: a NOLOOKUP station is named on another's page")
        g = (await get("/station/N0CALL-11"))[1]
        if "T2EXAMPLE" not in g or "/station/T2EXAMPLE" in g:
            p.append("2: an igate with no record is linked to a 404, or missing")
        o = await get("/station/OB%3Cb%3E%22J")
        if o[0] != 200:
            p.append(f"3: an object's page answers {o[0]}")
        if "<img src=x" in t or "&lt;img src=x" not in t \
                or "OB<b>" in o[1] or 'OB&lt;b&gt;&quot;J' not in o[1]:
            p.append("3: packet text reaches the page unescaped")
        if 'name="robots" content="noindex"' not in t \
                or "noindex" not in h.get("X-Robots-Tag", ""):
            p.append("4: the page is not noindex")
        if 'data-url="https://map.example.org/station/N0CALL-7"' not in t:
            p.append("4: the share link is not public_base_url's")
        a, b = t.find(">N0CALL-12<"), t.find(">N0CALL-11<")
        if not 0 < a < b:
            p.append("5: nearby stations missing or not nearest first")
        for bad, why in (("N0CALL-13", "older than 24 h"), ("N0CALL-14", "222 km away"),
                         ("OB&lt;", "an object")):
            if bad in t:
                p.append(f"5: nearby lists {bad}, {why}")
        if ">N0CALL-22<" not in (await get("/station/N0CALL-21"))[1]:
            p.append("5: nearby does not cross the 180th meridian")
    page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    if "if(window.PUBLIC)html+='<div class=\"sil-ev\"><a href=\"/station/'" not in page:
        p.append("6: the detail panel has no public-only link to the page")
    i = page.find("get('s')")
    if i < 0 or "/api/search?q=" not in page[i:i + 700]:
        p.append("6: ?s= is not read, or does not go through the search")
    return p


def main() -> int:
    if not hasattr(web_gui, "station_page"):
        print("  FAIL  the public app has no station page")
        return 1
    with tempfile.TemporaryDirectory() as d:
        problems = asyncio.run(run(Path(d)))
    for x in problems:
        print("  FAIL  " + x)
    if not problems:
        print("  ok    station page: found, escaped, noindex, NOLOOKUP kept out, "
              "nearby right, linked both ways")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
