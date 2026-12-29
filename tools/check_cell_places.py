#!/usr/bin/env python3
"""Fail if a silence alert names its square only by locator.

Since v3.3.56 the alert row, the lists, the popup, the messages and the feed
put a place name before the square. The names come from a table in static/.

Usage:  python tools/check_cell_places.py
Exit code 1 on failure.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FAIL = 0


def check(label: str, good: bool, why: str = "") -> None:
    global FAIL
    FAIL += not good
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ': ' + why}")


try:
    import cell_places as cp
except ImportError:
    print("  FAIL  there is no cell_places module")
    sys.exit(1)
import web_gui  # noqa: E402

lines = (ROOT / "static" / "cell_places.tsv").read_text(encoding="utf-8").splitlines()
rows = [x.split("\t") for x in lines if not x.startswith("#")]
check("every row is square, km, country, city",
      len(rows) > 10000 and all(
          len(r) == 4 and re.fullmatch(r"[A-R]{2}\d\d", r[0])
          and 0 <= int(r[1]) <= 500 and re.fullmatch(r"[A-Z]{2}", r[2]) and r[3]
          for r in rows), "a malformed row")
check("the source and its licence are named in the file",
      "GeoNames" in "".join(lines[:3]) and "CC BY 4.0" in "".join(lines[:3]))
check("a square is named after its largest city",
      cp.place("KM38") == ["İzmir", "TR", 0], repr(cp.place("KM38")))
check("lower case and six characters find the same square",
      cp.place("km38nk") == cp.place("KM38"))
check("a square far from any city has no invented name",
      cp.place("AA00") is None and cp.label("AA00") == "AA00")
far = next(r for r in rows if r[1] != "0")
check("a square without a city says how far the nearest one is",
      far[1] + " km" in cp.label(far[0]), cp.label(far[0]))

c = {"cell": "KM38", "cause": "outage", "silent": 3, "baseline": 4,
     "ratio": 0.75, "silent_calls": ["N0CALL"], "since": time.time()}
AM = web_gui.AgentManager
for what, msg in (("alert", AM._format_silence_msg(c, "")),
                  ("digest", AM._format_silence_digest([(time.time(), c, "")], 60))):
    check(f"the {what} message names place and square",
          "İzmir area, TR (KM38)" in msg, msg)

html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
n = len(re.findall(r"cellHtml\((?:c\.cell|m\.cell|lastCell),", html))
check("popup, alert row and both missing lists use the name", n == 4, f"{n} of 4")
check("the names are escaped", "esc(n)+' <span class=\"cell-code\">'+esc(cell)" in html)
check("both languages have the words",
      html.count("pl_area:") == 2 and html.count("pl_near:") == 2)
check("the map credits GeoNames", "geonames.org" in html)

if FAIL:
    print(f"\n{FAIL} failure(s)")
    sys.exit(1)
print("\nall clear")
