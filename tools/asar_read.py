#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Minimal Electron asar archive reader (list + extract, no deps).

Usage:
  python asar_read.py <file.asar> list [prefix]
  python asar_read.py <file.asar> extract <path-in-asar> [out-file]
"""

import json
import struct
import sys


def read_header(path):
    with open(path, "rb") as f:
        # asar header layout (electron/asar):
        #   offset 0: 4 (constant)
        #   offset 4: header block size
        #   offset 8: payload size
        #   offset 12: string size
        #   offset 16: JSON (string size bytes)
        _const = struct.unpack("<I", f.read(4))[0]
        header_size = struct.unpack("<I", f.read(4))[0]
        payload_size = struct.unpack("<I", f.read(4))[0]
        string_size = struct.unpack("<I", f.read(4))[0]
        header_json = f.read(string_size)
    header = json.loads(header_json)
    base = 8 + header_size
    return header, base


def walk(node, prefix=""):
    """Yield (path, is_dir, size, offset) tuples."""
    files = node.get("files", {})
    for name, info in files.items():
        p = prefix + "/" + name if prefix else name
        if "files" in info:
            yield from walk(info, p)
        else:
            yield (p, False, int(info.get("size", 0)), int(info.get("offset", 0)))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    path = sys.argv[1]
    op = sys.argv[2]
    header, base = read_header(path)

    if op == "list":
        prefix = sys.argv[3] if len(sys.argv) > 3 else ""
        n = 0
        for p, is_dir, size, off in walk(header):
            if prefix and not p.startswith(prefix):
                continue
            print(f"{'D' if is_dir else 'F'} {size:>12} {p}")
            n += 1
        print(f"--- {n} entries listed ---")

    elif op == "extract":
        if len(sys.argv) < 4:
            print("need path-in-asar")
            sys.exit(1)
        target = sys.argv[3]
        out = sys.argv[4] if len(sys.argv) > 4 else None
        for p, is_dir, size, off in walk(header):
            if p == target:
                with open(path, "rb") as f:
                    f.seek(base + off)
                    data = f.read(size)
                if out:
                    with open(out, "wb") as g:
                        g.write(data)
                    print(f"extracted {target} -> {out} ({len(data)} bytes)")
                else:
                    sys.stdout.buffer.write(data)
                return
        print(f"not found: {target}")
        sys.exit(1)


if __name__ == "__main__":
    main()
