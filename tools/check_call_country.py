"""Licence country from the callsign, and the flags the pages ask for.

  1. known callsigns give the country that licenses them; object names, CWOP
     ids and weather codes give none (a flag there would be made up);
  2. every country in the prefix table and in cell_places.tsv has a flag;
  3. the last hour's tally counts only stations heard since then;
  4. both apps serve the flags and the table, and the spec ships the folder.

No network.  Usage:  python tools/check_call_country.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import call_country  # noqa: E402

# prefix and digit; the suffix is added below
PREFIXES = {"TA3": "TR", "YM1": "TR", "DL1": "DE", "M0": "GB", "2M0": "GB",
            "9A1": "HR", "S55": "SI", "BX1": "TW", "BG1": "CN", "VR2": "HK",
            "R1": "RU", "U5": "RU", "UR5": "UA", "UN7": "KZ", "HB9": "CH",
            "HB0": "LI", "OX3": "GL", "E21": "TH", "K1": "US", "KP4": "US",
            "VP2": "", "VP9": "BM"}
KNOWN = {p + "ZZ-7": cc for p, cc in PREFIXES.items()}
KNOWN.update(dict.fromkeys(("CW" + "1234", "DW" + "5678", "LTFG", "WINTOH",
                            "ISS", "KAI485_NS", "QRX", ""), ""))


def run() -> int:
    bad = [f"{c or '(empty)'}: {call_country.country(c)!r}, expected {cc!r}"
           for c, cc in KNOWN.items() if call_country.country(c) != cc]
    table = json.loads((ROOT / "static" / call_country.FILE).read_text(encoding="utf-8"))
    need = (set(table.values()) - {""}) | {
        l.split("\t")[2] for l in (ROOT / "static" / "cell_places.tsv")
        .read_text(encoding="utf-8").splitlines() if l and l[0] != "#"}
    bad += [f"no flag for {cc}" for cc in sorted(need)
            if not (ROOT / "static" / "flags" / f"{cc.lower()}.webp").exists()]
    got = call_country.tally([{"callsign": "TA3HX-5", "last_seen": 100},
                              {"callsign": "DL1" + "ZZ", "last_seen": 90},
                              {"callsign": "DL2" + "ZZ", "last_seen": 80},
                              {"callsign": "K1" + "ZZ", "last_seen": 10}], 50)
    if got != {"n": 2, "top": [["DE", 2], ["TR", 1]]}:
        bad.append(f"tally: {got}")
    gui = (ROOT / "web_gui.py").read_text(encoding="utf-8")
    public = gui.split('papp["public"] = True', 1)[1]
    for h in ("flag_image", "call_country_table"):
        if f"async def {h}" not in gui or h not in public:
            bad.append(f"{h} is not served by both apps")
    if "'static/flags'" not in (ROOT / "aprs_agent.spec").read_text(encoding="utf-8"):
        bad.append("the Windows build does not carry static/flags")
    for b in bad:
        print("FAIL: " + b)
    print(f"{len(KNOWN)} callsigns, {len(need)} countries - {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(run())
