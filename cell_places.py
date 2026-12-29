"""A place name for a Maidenhead square, for readers who do not know locators.

static/cell_places.tsv is made by tools/build_cell_places.py from GeoNames
(https://www.geonames.org/, CC BY 4.0). Nothing is looked up over the network.
"""
from __future__ import annotations

from pathlib import Path

_FILE = "cell_places.tsv"
_places: "dict[str, tuple[str, str, int]] | None" = None


def _load() -> "dict[str, tuple[str, str, int]]":
    here = Path(__file__).resolve().parent / "static" / _FILE
    path = here if here.exists() else Path("static") / _FILE
    out: "dict[str, tuple[str, str, int]]" = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line and not line.startswith("#"):
                cell, km, cc, name = line.split("\t")
                out[cell] = (name, cc, int(km))
    except (OSError, ValueError):
        return {}               # no names; the square is still shown
    return out


def place(cell: str) -> "list | None":
    """[city, country code, km]. km is 0 for the square's largest city, else
    the distance from its centre to the nearest one. None: none in 500 km."""
    global _places
    if _places is None:
        _places = _load()
    p = _places.get((cell or "")[:4].upper())
    return list(p) if p else None


def label(cell: str, tr: bool = False) -> str:
    """'İzmir area, TR (KM38)', or the bare square where there is no name."""
    p = place(cell)
    if not p:
        return cell
    name, cc, km = p
    if km:
        text = (f"en yakın şehir {name}, {cc}, {km} km" if tr
                else f"nearest city {name}, {cc}, {km} km")
    else:
        text = f"{name} çevresi, {cc}" if tr else f"{name} area, {cc}"
    return f"{text} ({cell})"
