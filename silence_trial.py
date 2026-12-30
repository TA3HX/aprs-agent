"""A second regional-silence rule, run beside the live one and only recorded.

F-2026-12-30-01: the live rule (half of the operators heard in 24 h are silent)
alerts as often on shuffled days as on real ones. This one asks how many of the
operators on the air three hours ago are silent now, against how many usually
are. It changes no alert, no map and no message; its hits go to a file of its
own, to be compared with silence_history after two weeks.

It runs only where `aprs_silence_trial.db` lies beside the station database.
Without that file nothing is computed and nothing is written; deleting it and
restarting ends the trial.
"""
from __future__ import annotations

import json
import math
import sqlite3
import zlib
from pathlib import Path
from typing import Optional

FILE = "aprs_silence_trial.db"

STEP_S = 600                 # one step per silence snapshot
LAG = 18                     # "on the air three hours ago"
APART = 36                   # the last 6 h do not count as an operator's habit
KEEP = 8 * 144               # steps of history kept, trimmed a day at a time
DAY = 144
PRIOR = 36                   # weight, in steps, of the common drop rate
MIN_DROPPED = 3
MIN_SHARE = 0.30
MAX_TAIL = 1e-4              # the rule under trial
NOTE_TAIL = 1e-2             # recorded from here, so a threshold can be moved
SAVE_EVERY = 3               # steps between two saves of the state
CALLS_KEPT_S = 14 * 86400    # callsigns leave a row with the silence history


def poisson_tail(k: int, mean: float) -> float:
    """P(X >= k), summed from k up so that a tiny tail stays exact."""
    if k <= 0:
        return 1.0
    if mean <= 0:
        return 0.0
    term = math.exp(-mean + k * math.log(mean) - math.lgamma(k + 1))
    total, i = 0.0, k
    while i < k + 400 and term > 0.0:
        total += term
        i += 1
        term *= mean / i
        if i > mean and term < total * 1e-12:
            break
    return min(1.0, total)


def _zone(cell: str) -> int:
    """Whole hours from UTC by the sun, from the square's longitude."""
    lon = (ord(cell[0]) - 65) * 20 - 180 + int(cell[2]) * 2 + 1
    return round(lon / 15)


class SilenceTrial:
    def __init__(self, path: str) -> None:
        self.path = path
        self.base = 0            # the step bit 0 of every mask stands for
        self.last = -1
        self.learnt = -1         # the day the hours were last learnt
        self.taken = 0           # steps actually taken
        # cell -> operator -> [on the air, silent], one bit per step
        self.cells: "dict[str, dict[str, list[int]]]" = {}
        self.common = 0.02
        self.hour = [1.0] * 24
        self._unsaved = 0
        self._load()

    # ── one step ────────────────────────────────────────────────────────────
    def step(self, now: float, seen: dict, alerting=()) -> int:
        """`seen`: cell -> operator -> [on, silent, silent behind a local gate]
        as the live walk judged them. Returns the number of rows recorded."""
        tick = int(now // STEP_S)
        if not seen or tick <= self.last:
            return 0
        if self.last < 0 or tick - self.last > KEEP:
            self.cells, self.base, self.taken = {}, tick, 0
        elif tick - self.base >= KEEP + DAY:
            self._trim(tick)
        self.last = tick
        t = tick - self.base
        bit = 1 << t
        self.taken |= bit
        for cell, owners in seen.items():
            mine = self.cells.setdefault(cell, {})
            for own, (on, silent, _) in owners.items():
                m = mine.get(own)
                if m is None:
                    m = mine[own] = [0, 0]
                if on:
                    m[0] |= bit
                elif silent:
                    m[1] |= bit
        if tick // DAY != self.learnt:      # once a day, about half a second
            self.learnt = tick // DAY
            self._learn_hours()
        hits = self._judge(t, tick, seen)
        self._unsaved += 1
        self._write(int(now), hits, set(alerting))
        return len(hits)

    def _judge(self, t: int, tick: int, seen: dict) -> list:
        # The snapshot loop runs a little over ten minutes, so a step is
        # skipped now and then; its neighbour stands in for it.
        then = next((t - d for d in (LAG, LAG + 1, LAG - 1)
                     if t >= d and self.taken >> (t - d) & 1), None)
        if then is None:
            return []
        past = (1 << max(0, t - APART + 1)) - 1
        utc = tick * STEP_S // 3600
        out = []
        for cell, owners in seen.items():
            mine = self.cells[cell]
            before = [o for o, s in owners.items()
                      if (s[0] or s[1]) and mine[o][0] >> then & 1]
            gone = [o for o in before if not owners[o][0]]
            # As for a live alert: at least one of them was heard by
            # somebody else's gate, not only over the internet.
            if len(gone) < MIN_DROPPED or not any(owners[o][2] for o in gone):
                continue
            usual = 0.0
            for o in before:
                on, silent = mine[o]
                was = (on << LAG) & past
                a = (was & (on | silent)).bit_count()
                d = (was & silent).bit_count()
                usual += (d + PRIOR * self.common) / (a + PRIOR)
            usual *= self.hour[(utc + _zone(cell)) % 24]
            p = poisson_tail(len(gone), usual)
            if p <= NOTE_TAIL:
                out.append((cell, len(gone), len(before), usual, p,
                            int(p <= MAX_TAIL
                                and len(gone) / len(before) >= MIN_SHARE),
                            sorted(gone)))
        return out

    # ── habits ──────────────────────────────────────────────────────────────
    def _trim(self, tick: int) -> None:
        """Drop whole days from the old end, and operators with nothing left."""
        cut = (tick - self.base - KEEP) // DAY * DAY
        self.base += cut
        self.taken >>= cut
        for cell in list(self.cells):
            mine = self.cells[cell]
            for own in list(mine):
                m = mine[own]
                m[0] >>= cut
                m[1] >>= cut
                if not (m[0] or m[1]):
                    del mine[own]
            if not mine:
                del self.cells[cell]

    def _learn_hours(self) -> None:
        """The common drop rate and its course over the local day."""
        span = max(self.last - self.base + 1, 0)
        if span < 2 * DAY:
            return
        masks = [0] * 24
        for t in range(span):
            masks[(self.base + t) * STEP_S // 3600 % 24] |= 1 << t
        was, went = [0] * 24, [0] * 24
        for cell, mine in self.cells.items():
            if len(mine) < MIN_DROPPED:
                continue
            z = _zone(cell)
            for on, silent in mine.values():
                a = (on << LAG) & (on | silent)
                d = a & silent
                for h in range(24):
                    lh = (h + z) % 24
                    was[lh] += (a & masks[h]).bit_count()
                    if d:
                        went[lh] += (d & masks[h]).bit_count()
        if sum(went) and all(was):
            self.common = sum(went) / sum(was)
            self.hour = [went[h] / was[h] / self.common for h in range(24)]

    # ── the file ────────────────────────────────────────────────────────────
    def _write(self, now: int, hits: list, alerting: set) -> None:
        con = sqlite3.connect(self.path, timeout=30)
        try:
            self._tables(con)
            con.executemany(
                "INSERT OR REPLACE INTO hits VALUES (?,?,?,?,?,?,?,?,?)",
                [(now, cell, k, n, round(usual, 3), p, rule,
                  int(cell in alerting), json.dumps(calls))
                 for cell, k, n, usual, p, rule, calls in hits])
            con.execute("INSERT OR REPLACE INTO steps VALUES (?,?,?,?)",
                        (now, sum(h[5] for h in hits), len(alerting),
                         self.taken.bit_count()))
            con.execute("UPDATE hits SET calls='' WHERE ts < ? AND calls<>''",
                        (now - CALLS_KEPT_S,))
            if self._unsaved >= SAVE_EVERY:
                con.execute("INSERT OR REPLACE INTO state VALUES (1, ?)",
                            (self._pack(),))
                self._unsaved = 0
            con.commit()
        finally:
            con.close()

    @staticmethod
    def _tables(con: sqlite3.Connection) -> None:
        # rule: the candidate would alert; live: the live rule does.
        con.execute("CREATE TABLE IF NOT EXISTS hits (ts INTEGER, cell TEXT,"
                    " dropped INTEGER, on_air INTEGER, usual REAL, tail REAL,"
                    " rule INTEGER, live INTEGER, calls TEXT,"
                    " PRIMARY KEY (ts, cell))")
        con.execute("CREATE TABLE IF NOT EXISTS steps (ts INTEGER PRIMARY KEY,"
                    " rule INTEGER, live INTEGER, history INTEGER)")
        con.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY,"
                    " data BLOB)")

    def _pack(self) -> bytes:
        width = (KEEP + 2 * DAY) // 8
        index = {c: list(m) for c, m in self.cells.items()}
        head = json.dumps({"base": self.base, "last": self.last,
                           "taken": hex(self.taken), "width": width,
                           "cells": index})
        body = b"".join(x.to_bytes(width, "little")
                        for m in self.cells.values()
                        for pair in m.values() for x in pair)
        return zlib.compress(head.encode() + b"\n" + body, 1)

    def _load(self) -> None:
        con = sqlite3.connect(self.path, timeout=30)
        try:
            self._tables(con)
            con.commit()
            row = con.execute("SELECT data FROM state WHERE id=1").fetchone()
        finally:
            con.close()
        if not row:
            return
        head, body = zlib.decompress(row[0]).split(b"\n", 1)
        h = json.loads(head)
        w, i = h["width"], 0
        for cell, owners in h["cells"].items():
            mine = self.cells[cell] = {}
            for own in owners:
                mine[own] = [int.from_bytes(body[i:i + w], "little"),
                             int.from_bytes(body[i + w:i + 2 * w], "little")]
                i += 2 * w
        self.base, self.last = h["base"], h["last"]
        self.taken = int(h["taken"], 16)
        self._learn_hours()


def beside(station_db_path: str) -> Optional[SilenceTrial]:
    """The trial, if its file lies beside the station database."""
    p = Path(station_db_path).with_name(FILE)
    return SilenceTrial(str(p)) if p.is_file() else None
