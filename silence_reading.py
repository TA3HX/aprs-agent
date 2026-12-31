"""What an alerting square was measured from, in one word and one sentence.

The alert rule says that enough operators in a square went quiet. It does not
say who had been hearing them, or whether they stopped together, and the page
drew every such square as "possible outage" (F-2026-12-31-01). This names the
evidence from facts the cell already carries. It decides nothing: which cells
alert is untouched.
"""
from __future__ import annotations

from typing import Any

# Last packets spread wider than this did not stop together. Backup power
# staggers a real outage too, by minutes to hours, so it is said, not judged.
SPREAD_S = 3 * 3600


def reading(c: "dict[str, Any]") -> str:
    """igate   one receiver carried them all, and it went quiet as well
    gate    one receiver carried them all, its own state is not known
    net     at least half reached the network over their own internet link
    spread  they stopped over more than SPREAD_S, not together
    few     fewer than two independent receivers had heard them
    many    several independent receivers had, and they stopped together
    """
    cause = c.get("cause")
    if cause == "igate":
        return "igate"
    if cause == "shared_gate":
        return "gate"
    silent = c.get("silent") or 0
    own = (c.get("backbone_gated") or 0) + (c.get("self_gated") or 0)
    if cause == "backbone" or (silent and own * 2 >= silent):
        return "net"
    if ((c.get("onset") or {}).get("spread_s") or 0) > SPREAD_S:
        return "spread"
    return "many" if (c.get("independent_gates") or 0) >= 2 else "few"


_TEXT = {
    "en": {
        "igate": "All came through one receiver, and it went quiet too",
        "gate": "All came through one receiver whose own state is unknown",
        "net": "Most were linked over the internet, not heard by a local receiver",
        "spread": "They stopped one after another, not together",
        "few": "Too few independent receivers to say much about the area",
        "many": "Heard by several receivers, stopped close together; cause unknown",
    },
    "tr": {
        "igate": "Hepsi tek alıcıdan geliyordu, o alıcı da sustu",
        "gate": "Hepsi tek alıcıdan geliyordu, alıcının durumu bilinmiyor",
        "net": "Çoğu internetten bağlıydı, yerel bir alıcı duymuyordu",
        "spread": "Birlikte değil, art arda sustular",
        "few": "Bölge için söz söyleyecek kadar bağımsız alıcı yok",
        "many": "Birden çok alıcı duyuyordu, yakın zamanda sustular; nedeni bilinmiyor",
    },
}
KINDS = tuple(_TEXT["en"])


def text(kind: str, tr: bool = False) -> str:
    return _TEXT["tr" if tr else "en"].get(kind, "")
