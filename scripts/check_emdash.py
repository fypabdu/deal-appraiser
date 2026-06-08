#!/usr/bin/env python3
"""Fail if any tracked file contains an em dash character."""

import sys
from pathlib import Path

EM_DASH = "\u2014"

errors: list[str] = []
for path_str in sys.argv[1:]:
    path = Path(path_str)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        continue
    lines = text.splitlines()
    for lineno, line in enumerate(lines, start=1):
        if EM_DASH in line:
            errors.append(f"{path}:{lineno}: em dash found")

if errors:
    for err in errors:
        print(err, file=sys.stderr)
    sys.exit(1)
