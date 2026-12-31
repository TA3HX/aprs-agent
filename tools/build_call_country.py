"""Build static/call_country.json: callsign prefix -> country that licenses it.

The ranges are the ITU's international call sign series (Radio Regulations,
Appendix 42), plus the administrations that license on their own inside
another country's series (Hong Kong, Greenland, Bermuda ...). The country is
the one that issued the licence, not where the station is.

Usage:  python tools/build_call_country.py [cty.csv]
With cty.csv (country-files.com) the table is compared with it, entity by
entity, and the disagreements are listed.
"""
from __future__ import annotations

import collections
import csv
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "call_country.json"

# "AA-AL US": AA to AL. "B CN": everything starting with B, unless a longer
# prefix says otherwise. VP2 is three territories told apart by the next
# letter: no country rather than a wrong one.
SERIES = """
AA-AL US;AM-AO ES;AP-AS PK;AT-AW IN;AX AU;AY-AZ AR;A2 BW;A3 TO;A4 OM;A5 BT
A6 AE;A7 QA;A8 LR;A9 BH;B CN;BM-BQ TW;BU-BX TW;CA-CE CL;CF-CK CA;CL-CM CU
CN MA;CO CU;CP BO;CQ-CU PT;CV-CX UY;CY-CZ CA;C2 NR;C3 AD;C4 CY;C5 GM;C6 BS
C8-C9 MZ;DA-DR DE;DS-DT KR;DU-DZ PH;D2-D3 AO;D4 CV;D5 LR;D6 KM;D7-D9 KR
EA-EH ES;EI-EJ IE;EK AM;EL LR;EM-EO UA;EP-EQ IR;ER MD;ES EE;ET ET;EU-EW BY
EX KG;EY TJ;EZ TM;E2 TH;E3 ER;E4 PS;E5 CK;E6 NU;E7 BA;F FR;G GB;HA HU;HB CH
HB0 LI;HC-HD EC;HE CH;HF PL;HG HU;HH HT;HI DO;HJ-HK CO;HL KR;HM KP;HN IQ
HO-HP PA;HQ-HR HN;HS TH;HT NI;HU SV;HV VA;HW-HY FR;HZ SA;H2 CY;H3 PA;H4 SB
H6-H7 NI;H8-H9 PA;I IT;JA-JS JP;JT-JV MN;JW-JX NO;JY JO;JZ ID;J2 DJ;J3 GD
J4 GR;J5 GW;J6 LC;J7 DM;J8 VC;K US;LA-LN NO;LO-LW AR;LX LU;LY LT;LZ BG
L2-L9 AR;M GB;N US;OA-OC PE;OD LB;OE AT;OF-OJ FI;OK-OL CZ;OM SK;ON-OT BE
OU-OZ DK;OX GL;OY FO;PA-PI NL;PJ2 CW;PJ4-PJ6 BQ;PJ7 SX;PK-PO ID;PP-PY BR
PZ SR;P2 PG;P3 CY;P4 AW;P5-P9 KP;R RU;SA-SM SE;SN-SR PL;ST SD;SU EG;SV-SZ GR
S2-S3 BD;S5 SI;S6 SG;S7 SC;S8 ZA;S9 ST;TA-TC TR;TD GT;TE CR;TF IS;TG GT;TH FR
TI CR;TJ CM;TK FR;TL CF;TM FR;TN CG;TO-TQ FR;TR GA;TS TN;TT TD;TU CI;TV-TX FR
TY BJ;TZ ML;T2 TV;T3 KI;T4 CU;T5 SO;T6 AF;T7 SM;T8 PW;U RU;UA-UI RU;UJ-UM UZ
UN-UQ KZ;UR-UZ UA;VA-VG CA;VH-VN AU;VO CA;VP-VQ GB;VP2 none;VP5 TC;VP6 PN;VP8 FK;VP9 BM
VR HK;VS GB;VT-VW IN;VX-VY CA;VZ AU;V2 AG;V3 BZ;V4 KN;V5 NA;V6 FM;V7 MH;V8 BN
W US;XA-XI MX;XJ-XO CA;XP GL;XQ-XR CL;XS CN;XT BF;XU KH;XV VN;XW LA;XX MO
XY-XZ MM;YA AF;YB-YH ID;YI IQ;YJ VU;YK SY;YL LV;YM TR;YN NI;YO-YR RO;YS SV
YT-YU RS;YV-YY VE;Y2-Y9 DE;ZA AL;ZB GI;ZC-ZJ GB;ZD7 SH;ZF KY;ZK-ZM NZ;ZN-ZO GB;ZP PY
ZQ GB;ZR-ZU ZA;ZV-ZZ BR;Z2 ZW;Z3 MK;Z6 XK;Z8 SS;2 GB;3A MC;3B MU;3C GQ;3D FJ;3DA-3DM SZ
3E-3F PA;3G CL;3H-3U CN;3V TN;3W VN;3X GN;3Y NO;3Z PL;4A-4C MX;4D-4I PH
4J-4K AZ;4L GE;4M VE;4O ME;4P-4S LK;4T PE;4U UN;4V HT;4W TL;4X IL;4Z IL;5A LY
5B CY;5C-5G MA;5H-5I TZ;5J-5K CO;5L-5M LR;5N-5O NG;5P-5Q DK;5R-5S MG;5T MR
5U NE;5V TG;5W WS;5X UG;5Y-5Z KE;6A-6B EG;6C SY;6D-6J MX;6K-6N KR;6O SO
6P-6S PK;6T-6U SD;6V-6W SN;6X MG;6Y JM;6Z LR;7A-7I ID;7J-7N JP;7O YE;7P LS
7Q MW;7R DZ;7S SE;7T-7Y DZ;7Z SA;8A-8I ID;8J-8N JP;8O BW;8P BB;8Q MV;8R GY
8S SE;8T-8Y IN;8Z SA;9A HR;9B-9D IR;9E-9F ET;9G GH;9H MT;9I-9J ZM;9K KW;9L SL
9M MY;9N NP;9O-9T CD;9U BI;9V SG;9W MY;9X RW;9Y-9Z TT
"""


def table() -> "dict[str, str]":
    out: "dict[str, str]" = {}
    for item in SERIES.replace("\n", ";").split(";"):
        if not item.strip():
            continue
        rng, cc = item.split()
        a, _, b = rng.partition("-")
        for c in range(ord(a[-1]), ord((b or a)[-1]) + 1):
            out[a[:-1] + chr(c)] = "" if cc == "none" else cc
    return dict(sorted(out.items()))


def compare(t: "dict[str, str]", path: str) -> None:
    for r in csv.reader(open(path, encoding="latin-1")):
        got: "collections.Counter[str]" = collections.Counter()
        for p in " ".join(r[9:]).rstrip(";").split():
            if p.startswith("="):
                continue
            p = p.split("(")[0].split("[")[0].split("/")[0]
            got[next((t[p[:n]] for n in (4, 3, 2, 1) if p[:n] in t), "?")] += 1
        print(f"{r[1]:28} {dict(got)}")


if __name__ == "__main__":
    data = table()
    OUT.write_text(json.dumps(data, separators=(",", ":")) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"{OUT.name}: {len(data)} prefixes, {len(set(data.values()) - {''})} countries")
    if len(sys.argv) > 1:
        compare(data, sys.argv[1])
