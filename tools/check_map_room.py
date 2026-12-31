#!/usr/bin/env python3
"""Fail if the map's furniture grows back over it, or the night is shaded in
the wrong place.

2026-12-28: at 1024 x 768 the public page left about 300 px of map: the
legend lay open over it, and the module row, the caption and two alert
summaries were rows of their own.

What must hold in static/index.html:

  1. the legend is closed until its button is used, at every width, and the
     button is shown at every width
  2. both alert summaries share one row; the module badges sit in the tab row
  3. sunPoint() is within 0.3 degree of the known sun at the 2026 solstices
     and at an equinox (equation of time included)
  4. every edge point nightRings() returns has the sun at the altitude asked
     for, and the shaded side is the dark one, in June, December and near an
     equinox, for sunset and the end of twilight
  5. the shading follows the timeline and has a remembered switch
  6. the map's source line is lifted by the timeline bar's measured height; a
     fixed 56 px left the bar covering half of it (2026-12-29)
  7. where there is room the region journal and the stations off the air are
     columns left and right of the map, which gives way to each; a screen too
     narrow for both shows one (2026-12-31)

3 and 4 run the page's own functions in node; without node they are skipped
and said so.

Usage:  python tools/check_map_room.py
Exit code 1 on failure.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

JS = r"""
const R=Math.PI/180,out=[];
const alt=(la,lo,s)=>Math.asin(Math.sin(la*R)*Math.sin(s[0]*R)+
  Math.cos(la*R)*Math.cos(s[0]*R)*Math.cos((lo-s[1])*R))/R;
// [UTC, declination, longitude under the sun]
for(const [d,dec,lon] of [['2026-06-21T12:00:00Z',23.44,0.45],
  ['2026-12-21T12:00:00Z',-23.44,-0.45],['2026-03-20T12:00:00Z',-0.05,1.85],
  ['2026-11-03T12:00:00Z',-15.1,-4.11]]){
  const s=sunPoint(Date.parse(d)/1000);
  if(Math.abs(s[0]-dec)>.3||Math.abs(s[1]-lon)>.3)
    out.push('3: sun on '+d+' at '+s.map(x=>x.toFixed(2))+', known '+[dec,lon]);
}
const inside=(la,lo,ring)=>{let c=false;
  for(let i=0,j=ring.length-1;i<ring.length;j=i++){const a=ring[i],b=ring[j];
    if((a[1]>lo)!==(b[1]>lo)&&la<(b[0]-a[0])*(lo-a[1])/(b[1]-a[1])+a[0])c=!c}
  return c};
for(const d of ['2026-06-21T03:00:00Z','2026-12-28T19:00:00Z','2026-03-28T09:00:00Z',
                '2026-02-10T22:00:00Z']){
  const ts=Date.parse(d)/1000,s=sunPoint(ts);
  for(const r of [90,72]){
    const rings=nightRings(ts,r).map(x=>x[0]);let worst=0;
    for(const g of rings)for(const q of g)if(Math.abs(q[0])<89.99)
      worst=Math.max(worst,Math.abs(alt(q[0],q[1],s)-(r-90)));
    if(worst>.2)out.push('4: '+d+' r='+r+': edge off by '+worst.toFixed(2)+' degrees');
    let wrong=0;
    for(let la=-80;la<=80;la+=8)for(let lo=-540;lo<=540;lo+=17){
      const a=alt(la,lo,s)-(r-90);if(Math.abs(a)<1.5)continue;
      if(rings.some(g=>inside(la,lo,g))!==(a<0))wrong++}
    if(wrong)out.push('4: '+d+' r='+r+': '+wrong+' points shaded wrongly');
  }
}
console.log(JSON.stringify(out));
"""


def body_of(src: str, name: str) -> str:
    m = re.search(r"function\s+%s\s*\([^)]*\)\s*\{" % re.escape(name), src)
    if not m:
        return ""
    i, depth = m.end(), 1
    while i < len(src) and depth:
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.start():i]


def main() -> int:
    page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    p: "list[str]" = []
    if not re.search(r"^\.map-legend\{display:none;", page, re.M) \
            or not re.search(r"^body\.leg-open \.map-legend\{display:flex", page, re.M):
        p.append("1: the legend is not closed by default at every width")
    if not re.search(r"^\.legend-toggle\{display:block", page, re.M):
        p.append("1: the legend's button is not shown at every width")
    row = re.search(r'<div class="sum-row">(.*?)\n  </div>', page, re.S)
    if not row or 'id="alert-sum"' not in row.group(1) or 'id="miss-sum"' not in row.group(1):
        p.append("2: the alert summaries do not share a row")
    bar = re.search(r'<div class="tab-bar">(.*?)\n  </div>', page, re.S)
    if not bar or 'id="mod-status"' not in bar.group(1):
        p.append("2: the module badges are not in the tab row")
    sun, rings = body_of(page, "sunPoint"), body_of(page, "nightRings")
    node = shutil.which("node")
    note = ""
    if not sun or not rings:
        p.append("3: no sunPoint()/nightRings() on the page")
    elif not node:
        note = " (3 and 4 skipped: no node here)"
    else:
        r = subprocess.run([node, "-"], input=sun + "\n" + rings + "\n" + JS,
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        p += json.loads(r.stdout) if r.returncode == 0 else ["3: " + r.stderr[-400:]]
    if "drawNight(ts)" not in body_of(page, "tlSetLabel"):
        p.append("5: the shading does not follow the timeline")
    if 'id="leg-night"' not in page or "aprs.night" not in page:
        p.append("5: no remembered switch for the shading")
    lift = re.search(r"^\.leaflet-bottom\.leaflet-right\{margin-bottom:([^}]*)\}", page, re.M)
    if not lift or "var(--tl-room" not in lift.group(1):
        p.append("6: the source line is not lifted by the bar's measured height")
    if not re.search(r"--tl-room',\s*tlBar\.offsetHeight", page) \
            or "new ResizeObserver(tlRoom).observe(tlBar)" not in page:
        p.append("6: nothing measures the timeline bar when it changes")
    place, one = body_of(page, "jPlace"), body_of(page, "jOne")
    if "append(p,m)" not in place or ".before(p,m)" not in place:
        p.append("7: the two lists do not move between column and row together")
    for css in (r"\.map-panel>\.miss-panel\{[^}]*right:0[^}]*width:240px",
                r"ms-open #map\.ms-room\{margin-right:240px\}",
                r"al-open #map\{margin-left:330px\}"):
        if not re.search(css, page):
            p.append("7: a column covers the map: " + css)
    if "jWide(1250)" not in one or page.count("  jOne('") < 4:
        p.append("7: two columns can squeeze the map on a narrow screen")
    for x in p:
        print("  FAIL  " + x)
    if not p:
        print("  ok    legend behind its button, one summary row, badges in the "
              "tab row, night where the sun is down" + note)
    return 1 if p else 0


if __name__ == "__main__":
    sys.exit(main())
