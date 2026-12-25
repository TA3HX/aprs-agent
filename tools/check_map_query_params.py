#!/usr/bin/env python3
"""Fail if the public map ignores ?lang=, holds ?q= back for the silence
cells, or cannot put its tab title in Turkish.

2026-12-24: aprsagent.com links to the map with ?q=KM38. Faults in that
path (3 found 2026-12-25):

  1. The map chose its language from the browser alone. A visitor who
     picked Turkish on aprsagent.com with an English browser landed on an
     English map. aprsagent.com now passes ?lang=tr|en; the map must take
     it before the browser's preference, and accept only those two values.
  2. ?q= framed the square only after the silence cells had arrived, or
     after 25 polls of 300 ms. With no silence cells - the usual case -
     the map sat on its default view for ~7.5 s. The square must be framed
     as soon as the map has a size; the cell's popup may follow later.
  3. The tab title stayed English under Turkish. The server writes it
     (web_gui._gzipped_index, for search engines); applyLang swaps the
     English phrase for a Turkish one by exact text, so the page's copy
     of the phrase must match the server's.

Both pages are the same static/index.html, so this reads that file.

Usage:  python tools/check_map_query_params.py
Exit code 1 on failure.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "static" / "index.html"


def main() -> int:
    src = PAGE.read_text(encoding="utf-8")
    fails: list[str] = []

    # 1. ?lang= read, limited to tr/en, and applied before navigator.language
    m_param = re.search(r"get\('lang'\)", src)
    m_nav = src.find("navigator.language")
    if not m_param:
        fails.append("the public map does not read ?lang=")
    elif m_nav != -1 and m_param.start() > m_nav:
        fails.append("?lang= is read after navigator.language - the browser wins")
    if m_param and not re.search(r"ql==='tr'\|\|ql==='en'", src):
        fails.append("?lang= is not limited to tr|en")

    # 2. the ?q= block frames the square without waiting for silRects
    i = src.find("// ?q=KM38 opens the map on that square")
    if i == -1:
        fails.append("?q= block not found (comment marker moved?)")
    else:
        block = src[i:src.find("})();", i)]
        first = block[block.find("setInterval"):]
        first = first[:first.find("mapLocGo(")]
        if "silRects" in first:
            fails.append("?q= waits for the silence cells before framing the square")
        if "mapFitted=true" not in block:
            fails.append("?q= no longer claims the first fit (mapFitted)")

    # 3. the title phrase the page replaces is the one the server writes
    gui = (ROOT / "web_gui.py").read_text(encoding="utf-8")
    m = re.search(r'\("<title>(.*?)"\s*"(.*?) · %s</title>"', gui, re.S)
    if not m:
        fails.append("server <title> template not found in web_gui.py")
    else:
        phrase = m.group(1) + m.group(2)
        if "titleEn.replace('" + phrase + "'" not in src:
            fails.append("applyLang does not replace the server's title phrase: " + phrase)

    for f in fails:
        print("FAIL:", f)
    if fails:
        return 1
    print("ok: ?lang= honoured before the browser; ?q= frames without waiting; "
          "title phrase matches the server")
    return 0


if __name__ == "__main__":
    sys.exit(main())
