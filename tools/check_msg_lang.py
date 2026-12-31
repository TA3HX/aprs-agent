#!/usr/bin/env python3
"""Fail if the Messages table loses its country and language, or guesses wildly.

The language is guessed in the page from a short word list. A wrong language is
worse than none, so what matters most is what stays blank: commands, numbers,
ham shorthand and ties. The text must not leave the browser for it.

  1. renderMsgs draws the flag of both calls, the licence country and the language
  2. msgLang names plain sentences, with and without their accents
  3. msgLang leaves shorthand, commands and mixed text blank
  4. msgLang makes no request

Runs the page's own functions in node; without node it fails rather than pass.

Usage:  python tools/check_msg_lang.py
Exit code 1 on failure.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "static" / "index.html"
WANT = [
    ("Merhaba, APRS deneme, 73", "tr"), ("HERKESE İYİ AKŞAMLAR", "tr"),
    ("Mesajiniz alindi, tesekkurler.", "tr"),
    ("N:HOTG Greetings from the coast and a Merry Christmas to all", "en"),
    ("N:HOTG Saludos desde Costa Rica", "es"), ("Boa noite para todos", "pt"),
    ("Selamat pagi semua", "id"), ("Guten Morgen, schöne Grüße", "de"),
    ("Bonjour à tous, bonne journée", "fr"), ("Ciao a tutti, buona giornata", "it"),
    ("Dzień dobry, pozdrawiam", "pl"), ("Goedemorgen, groeten", "nl"),
    ("Привет из дома", "ru"), ("こんにちは", "ja"), ("你好", "zh"),
    ("CQ HOTG 73", ""), ("CQ CQ CQ de", ""), ("QUEUED #1 KM98oq 729km", ""),
    ("-124dBm / -10.50dB / 2334Hz", ""), ("LEFT 35", ""), ("test", ""),
    ("https://example.org/the/and/from", ""), ("Hola bonjour", ""), ("", ""),
]


def main() -> int:
    src = PAGE.read_text(encoding="utf-8")
    p = []
    i = src.find("function renderMsgs(")
    r = src[i:src.find("\n}\n", i)]
    for need in ("callFlag(m.from)", "callFlag(m.to)", "regName(cc)", "msgLang(m.text)"):
        if need not in r:
            p.append(f"1: renderMsgs does not use {need}")
    m = re.search(r"const LANG_WORDS=.*?\nfunction msgLang\(.*?\n\}\n", src, re.S)
    if not m:
        p.append("2: msgLang not found")
    else:
        if re.search(r"fetch\(|api\(|XMLHttpRequest|sendBeacon|WebSocket", m.group(0)):
            p.append("4: msgLang makes a request")
        node = shutil.which("node")
        if not node:
            p.append("node is needed to run msgLang")
        else:
            js = m.group(0) + "console.log(JSON.stringify(%s.map(msgLang)))" % json.dumps([w[0] for w in WANT])
            out = subprocess.run([node, "-"], input=js, capture_output=True,
                                 text=True, encoding="utf-8", timeout=30)
            if out.returncode:
                p.append("msgLang failed: " + out.stderr[-300:])
            else:
                for (text, want), got in zip(WANT, json.loads(out.stdout)):
                    if got != want:
                        p.append(f"{2 if want else 3}: {text!r}: {got or 'blank'}, expected {want or 'blank'}")
    for x in p:
        print("  FAIL", x)
    if p:
        print(f"FAIL: {len(p)} problem(s)")
        return 1
    print("OK: messages carry their country, and a language only when it can be told")
    return 0


if __name__ == "__main__":
    sys.exit(main())
