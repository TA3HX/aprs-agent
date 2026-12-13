#!/usr/bin/env python3
"""Fail if LICENSE stops being plain MIT or the credits lose an author.

Until 2026-12-13 the three contribution paragraphs sat in LICENSE above the
MIT text. GitHub's licence detection compares the file with the MIT template
and gave up on the extra prose: the repository showed `NOASSERTION` instead
of MIT. The paragraphs moved, word for word, to CREDITS.md.

What must hold:

  1. LICENSE, copyright lines aside, is the MIT text and nothing else, so
     GitHub can recognise it
  2. CREDITS.md exists and names all three authors: TA3PKS, TA3EKM, TA3HX.
     A credit file naming two of three is a missing credit
  3. the release instructions zip CREDITS.md beside LICENSE, so the Windows
     archive keeps the credits it carried while they were inside LICENSE

Usage:  python tools/check_license_credits.py
Exit code 1 on failure.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MIT = """MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

AUTHORS = ("TA3PKS", "TA3EKM", "TA3HX")


def words(text: str) -> list[str]:
    return text.split()


def main() -> int:
    fails = []

    lic = (ROOT / "LICENSE").read_text(encoding="utf-8")
    body = "\n".join(l for l in lic.splitlines()
                     if not re.match(r"\s*copyright\b", l, re.I))
    if words(body) != words(MIT):
        extra = len(words(body)) - len(words(MIT))
        fails.append("LICENSE is not the plain MIT text (%+d words beyond the "
                     "copyright line) - GitHub will not detect it" % extra)

    cred = ROOT / "CREDITS.md"
    if not cred.exists():
        fails.append("CREDITS.md is missing")
    else:
        text = cred.read_text(encoding="utf-8")
        for a in AUTHORS:
            if not re.search(r"\b%s\b" % a, text):
                fails.append("CREDITS.md does not name %s" % a)

    howto = (ROOT / "docs" / "RELEASE-HOWTO.md").read_text(encoding="utf-8")
    if not re.search(r"^.*\bLICENSE\b.*\bCREDITS\.md\b.*$|^.*\bCREDITS\.md\b.*\bLICENSE\b.*$",
                     howto, re.M):
        fails.append("docs/RELEASE-HOWTO.md: the archive file list does not "
                     "carry CREDITS.md beside LICENSE")

    for f in fails:
        print("  FAIL  " + f)
    if fails:
        print("\n%d failure(s)" % len(fails))
        return 1
    print("  ok    LICENSE is plain MIT; CREDITS.md names %s; the archive carries it"
          % ", ".join(AUTHORS))
    print("\nall clear")
    return 0


if __name__ == "__main__":
    sys.exit(main())
