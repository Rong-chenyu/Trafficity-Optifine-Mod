#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Print source around a search term (context window) for reverse engineering.

Usage:
  python extract_around.py <file> <search-term> [before] [after]
"""

import sys


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    path = sys.argv[1]
    term = sys.argv[2]
    before = int(sys.argv[3]) if len(sys.argv) > 3 else 200
    after = int(sys.argv[4]) if len(sys.argv) > 4 else 1200
    src = open(path, encoding="utf-8", errors="replace").read()
    i = src.find(term)
    if i < 0:
        print(f"not found: {term}")
        sys.exit(1)
    print(f"# found at {i} in {path}")
    print(src[max(0, i - before) : i + after])


if __name__ == "__main__":
    main()
