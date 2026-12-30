#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Patch one file inside an Electron asar archive and rebuild it.

Usage:
  python asar_patch.py <app.asar> <path-in-asar> <old-bytes-file> <new-bytes-file>

Reads every file from the original archive, replaces <path-in-asar>'s content
(old bytes -> new bytes), recomputes all offsets and rewrites the whole asar.
The original file is left untouched; output is written to <app.asar>.patched.
"""

import json
import hashlib
import struct
import sys


def read_header(path):
    with open(path, "rb") as f:
        _const = struct.unpack("<I", f.read(4))[0]
        header_size = struct.unpack("<I", f.read(4))[0]
        payload_size = struct.unpack("<I", f.read(4))[0]
        string_size = struct.unpack("<I", f.read(4))[0]
        header_json = f.read(string_size)
        # remaining bytes of the header block are padding
    header = json.loads(header_json)
    base = 8 + header_size
    return header, base


def walk(node, prefix=""):
    for name, info in node.get("files", {}).items():
        p = prefix + "/" + name if prefix else name
        if "files" in info:
            yield from walk(info, p)
        else:
            yield (p, info)


def set_file_info(node, path_parts, size, offset, data):
    """Update size (number), offset (string) and integrity for the file."""
    cur = node
    for part in path_parts[:-1]:
        cur = cur["files"][part]
    cur = cur["files"][path_parts[-1]]
    cur["size"] = size  # number, matching the original asar format
    cur["offset"] = str(offset)
    # Recompute SHA256 integrity (whole file + per-block hashes).
    block_size = 4194304
    blocks = []
    for i in range(0, len(data), block_size):
        blocks.append(hashlib.sha256(data[i:i + block_size]).hexdigest())
    cur["integrity"] = {
        "algorithm": "SHA256",
        "hash": hashlib.sha256(data).hexdigest(),
        "blockSize": block_size,
        "blocks": blocks,
    }


def main():
    if len(sys.argv) < 5:
        print(__doc__)
        sys.exit(1)
    asar_path = sys.argv[1]
    target = sys.argv[2]
    with open(sys.argv[3], "rb") as f:
        old_bytes = f.read()
    with open(sys.argv[4], "rb") as f:
        new_bytes = f.read()

    header, base = read_header(asar_path)

    # Collect all files, ordered by their original offset (data layout order).
    files = []
    for p, info in walk(header):
        if "offset" not in info:
            # unpacked file: data lives in app.asar.unpacked, not in the archive
            continue
        files.append((p, int(info["size"]), int(info["offset"]), info))
    files.sort(key=lambda x: x[2])

    target_parts = target.split("/")
    replaced = 0
    out_data = bytearray()
    with open(asar_path, "rb") as f:
        for p, size, offset, info in files:
            f.seek(base + offset)
            data = f.read(size)
            if p == target:
                idx = data.find(old_bytes)
                if idx == -1:
                    print(f"ERROR: old bytes not found in {target}")
                    sys.exit(2)
                count = data.count(old_bytes)
                data = data.replace(old_bytes, new_bytes)
                replaced = count
                print(f"Replaced {count} occurrence(s) of pattern in {target}")
            new_offset = len(out_data)
            set_file_info(header, p.split("/"), len(data), new_offset, data)
            out_data += data

    if replaced == 0:
        print("ERROR: nothing replaced, aborting")
        sys.exit(3)

    # Serialize the header JSON.
    header_json = json.dumps(header, separators=(",", ":")).encode("utf-8")
    string_size = len(header_json)
    pad = (4 - (string_size % 4)) % 4
    header_size = 8 + string_size + pad

    out = bytearray()
    out += struct.pack("<I", 4)
    out += struct.pack("<I", header_size)
    out += struct.pack("<I", header_size - 4)
    out += struct.pack("<I", string_size)
    out += header_json
    out += b"\x00" * pad
    out += out_data

    out_path = asar_path + ".patched"
    with open(out_path, "wb") as f:
        f.write(out)
    print(f"Wrote {out_path} ({len(out)} bytes, header_size={header_size})")


if __name__ == "__main__":
    main()
