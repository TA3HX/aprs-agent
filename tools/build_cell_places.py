#!/usr/bin/env python3
"""Build static/cell_places.tsv from GeoNames' cities15000.zip.

Usage:  python tools/build_cell_places.py path/to/cities15000.zip
Source: https://download.geonames.org/export/dump/cities15000.zip (CC BY 4.0)

A square is named after its most populous city. A square without one gets the
city nearest its centre, up to 500 km, with the distance.
"""
from __future__ import annotations

import io
import math
import sys
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "cell_places.tsv"
MAX_KM = 500.0
# GeoNames spells the other Turkish cities in Turkish
RENAME = {("TR", "Istanbul"): "İstanbul"}


def code(x: int, y: int) -> str:
    return chr(65 + x // 10) + chr(65 + y // 10) + str(x % 10) + str(y % 10)


def km(la1, lo1, la2, lo2) -> float:
    a, b = math.radians(la1), math.radians(la2)
    h = (math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b)
         * math.sin(math.radians(lo2 - lo1) / 2) ** 2)
    return 12742 * math.asin(min(1.0, math.sqrt(h)))


def main() -> None:
    inside: dict = {}
    near: dict = {}
    with zipfile.ZipFile(sys.argv[1]) as z, z.open("cities15000.txt") as f:
        for line in io.TextIOWrapper(f, encoding="utf-8"):
            c = line.rstrip("\n").split("\t")
            # PPLX is a part of a city, PPLH and PPLQ no longer exist
            if c[7] in ("PPLX", "PPLH", "PPLQ", "PPLW"):
                continue
            name, la, lo, cc, pop = c[1], float(c[4]), float(c[5]), c[8], int(c[14])
            name = RENAME.get((cc, name), name)
            x, y = int((lo + 180) // 2) % 180, min(179, int(la + 90))
            if pop > inside.get((x, y), (-1,))[0]:
                inside[x, y] = (pop, name, cc)
            for yy in range(max(0, y - 5), min(180, y + 6)):
                edge = max(math.cos(math.radians(yy - 89.5)), 0.02)
                span = min(90, int(MAX_KM / (222 * edge)) + 1)
                for dx in range(-span, span + 1):
                    xx = (x + dx) % 180
                    d = km(yy - 89.5, xx * 2 - 179, la, lo)
                    if d <= MAX_KM and d < near.get((xx, yy), (1e9,))[0]:
                        near[xx, yy] = (d, name, cc)
    rows = []
    for xy in sorted(set(inside) | set(near)):
        if xy in inside:
            _, name, cc = inside[xy]
            rows.append(f"{code(*xy)}\t0\t{cc}\t{name}")
        else:
            d, name, cc = near[xy]
            rows.append(f"{code(*xy)}\t{max(1, round(d, -1)):.0f}\t{cc}\t{name}")
    rows.sort()
    head = ("# Place names per Maidenhead square: square, km (0 = in it), country, city\n"
            "# Data: GeoNames, https://www.geonames.org/, CC BY 4.0; reduced to one\n"
            "# city per square by tools/build_cell_places.py\n")
    OUT.write_bytes((head + "\n".join(rows) + "\n").encode("utf-8"))
    print(len(rows), "squares,", len(inside), "with a city,", OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
