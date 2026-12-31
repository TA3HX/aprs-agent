"""The country that licensed a callsign, from its prefix.

static/call_country.json is made by tools/build_call_country.py from the
ITU call sign series. It says who issued the licence, not where the station
is: a German on holiday in Spain is still DE.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from packet_parser import looks_like_callsign

FILE = "call_country.json"
_table: "dict[str, str] | None" = None


def _load() -> "dict[str, str]":
    here = Path(__file__).resolve().parent / "static" / FILE
    path = here if here.exists() else Path("static") / FILE
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}               # no countries; the callsign is still shown


def country(call: str) -> str:
    """ISO code, or '' for an object name, a CWOP id or an unknown prefix."""
    global _table
    if _table is None:
        _table = _load()
    base = (call or "").upper().split("-", 1)[0]
    if not looks_like_callsign(base):
        return ""
    return next((_table[base[:n]] for n in (4, 3, 2, 1) if base[:n] in _table), "")


def tally(rows: "Iterable[dict[str, Any]]", since: float, top: int = 6) -> dict:
    """Licence countries of the stations heard since `since`. `rows` newest
    first (the map rows): the walk ends at the first older one."""
    n: "dict[str, int]" = {}
    for r in rows:
        if (r.get("last_seen") or 0) < since:
            break
        cc = country(r.get("callsign") or "")
        if cc:
            n[cc] = n.get(cc, 0) + 1
    best = sorted(n.items(), key=lambda kv: (-kv[1], kv[0]))
    return {"n": len(n), "top": [list(kv) for kv in best[:top]]}
