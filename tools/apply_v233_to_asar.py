# -*- coding: utf-8 -*-
"""Apply the v2.33 patches to an already-modded app.asar (in place, safely).

Usage:
  python tools/apply_v233_to_asar.py <app.asar.modded> [--check-only]

Steps:
  1. Read dist/car-worker.bc2585ab.js and dist/Router.2fbef894.js from the asar.
  2. Apply the v233 pairs (each anchor must match exactly once, and must not
     already be applied unless --force).
  3. Write the patched JS files to <asar dir>/../..-mod/_check-like temp files
     under tools/_v233_check/ and run `node --check` on them.
  4. Rebuild the asar into <asar>.v233.tmp (recomputing SHA256 integrity) and
     atomically replace the original (keeping a .bak_v233_pre backup).
"""

import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_modded_asar import read_header, walk, rebuild_asar  # noqa: E402
from v233_patch import v233_pairs  # noqa: E402


def read_file(asar_path, target):
    header, base = read_header(asar_path)
    for p, info in walk(header):
        if p == target and "offset" in info:
            with open(asar_path, "rb") as f:
                f.seek(base + int(info["offset"]))
                return f.read(int(info["size"]))
    raise SystemExit("ERROR: %s not found in %s" % (target, asar_path))


def apply_pairs(data, pairs, label):
    for old, new in pairs:
        old_b, new_b = old.encode("utf-8"), new.encode("utf-8")
        cnt = data.count(old_b)
        if cnt == 0 and data.count(new_b) == 1:
            print("  [%s] already applied (skip): %s..." % (label, old[:40]))
            continue
        if cnt != 1:
            raise SystemExit(
                "ERROR: anchor not unique in %s: %r count=%d" % (label, old[:80], cnt)
            )
        data = data.replace(old_b, new_b, 1)
        print("  [%s] patched: %s..." % (label, old[:48]))
    return data


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    asar_path = sys.argv[1]
    check_only = "--check-only" in sys.argv

    pairs_map = v233_pairs()
    changed = {}
    check_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_v233_check")
    os.makedirs(check_dir, exist_ok=True)

    for target, pairs in pairs_map.items():
        raw = read_file(asar_path, target)
        print("Patching %s (%d bytes)..." % (target, len(raw)))
        out = apply_pairs(raw, pairs, os.path.basename(target))
        out_path = os.path.join(check_dir, os.path.basename(target))
        with open(out_path, "wb") as f:
            f.write(out)
        rc = subprocess.run(["node", "--check", out_path]).returncode
        if rc != 0:
            raise SystemExit("ERROR: node --check failed for " + target)
        print("  node --check OK (%d bytes)" % len(out))
        changed[target] = out

    if check_only:
        print("--check-only: not writing asar")
        return

    bak = asar_path + ".bak_v233_pre"
    if not os.path.exists(bak):
        print("Backing up -> %s" % bak)
        shutil.copy2(asar_path, bak)

    tmp_out = asar_path + ".v233.tmp"
    size = rebuild_asar(asar_path, tmp_out, changed)
    print("Rebuilt %s (%d bytes)" % (tmp_out, size))

    # Verify the rebuilt archive is readable and contains our patch.
    for target, pairs in pairs_map.items():
        data = read_file(tmp_out, target)
        for old, new in pairs:
            if data.count(new.encode("utf-8")) < 1:
                raise SystemExit("ERROR: post-rebuild verification failed on " + target)
    os.replace(tmp_out, asar_path)
    print("Replaced %s in place (original backup: %s)" % (asar_path, bak))


if __name__ == "__main__":
    main()
