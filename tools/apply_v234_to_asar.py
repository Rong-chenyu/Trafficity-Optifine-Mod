# -*- coding: utf-8 -*-
"""Apply the v2.34 asar patches to an already-modded app.asar (in place).

Usage:
  python tools/apply_v234_to_asar.py <app.asar.modded> [--check-only]

Same safety procedure as apply_v233_to_asar.py: anchors must match exactly
once, `node --check` on both patched files, SHA256 integrity recomputed via
rebuild_asar, atomic replace, timestamped backup kept.
"""

import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_modded_asar import rebuild_asar  # noqa: E402
from v234_patch import v234_pairs  # noqa: E402
from apply_v233_to_asar import read_file, apply_pairs  # noqa: E402


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    asar_path = sys.argv[1]
    check_only = "--check-only" in sys.argv
    pairs_map = v234_pairs()

    changed = {}
    check_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_v234_check")
    os.makedirs(check_dir, exist_ok=True)
    for target, pairs in pairs_map.items():
        raw = read_file(asar_path, target)
        out = apply_pairs(raw, pairs, os.path.basename(target))
        out_path = os.path.join(check_dir, os.path.basename(target))
        with open(out_path, "wb") as f:
            f.write(out)
        rc = subprocess.run(["node", "--check", out_path]).returncode
        if rc != 0:
            raise SystemExit("node --check failed on " + target)
        print("  node --check OK (%d bytes)" % len(out))
        changed[target] = out

    if check_only:
        print("--check-only: nothing written")
        return

    bak = asar_path + ".bak_v234_pre"
    if not os.path.exists(bak):
        shutil.copy2(asar_path, bak)
        print("backup ->", bak)
    tmp_out = asar_path + ".v234.tmp"
    size = rebuild_asar(asar_path, tmp_out, changed)
    print("rebuilt %d bytes" % size)
    for target in pairs_map:
        data = read_file(tmp_out, target)
        if data != changed[target]:
            raise SystemExit("post-rebuild byte mismatch on " + target)
    os.replace(tmp_out, asar_path)
    print("replaced in place:", asar_path)


if __name__ == "__main__":
    main()
