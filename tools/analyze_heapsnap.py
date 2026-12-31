#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parse a V8 .heapsnapshot (tolerating Chromium's empty-string-index quirk)
and aggregate retained/self size by node name. Optionally diff two snapshots.

Usage:
  python tools/analyze_heapsnap.py <snap1.heapsnapshot> [snap2.heapsnapshot]
"""

import json
import re
import sys


def load_snapshot(path):
    with open(path, encoding="utf-8") as f:
        data = f.read()
    # Chromium's snapshot writer occasionally drops the comma between a "0"
    # field and the next number, producing invalid leading-zero tokens like
    # ",072538007," (should be ",0,72538007,"). Fix every such glitch.
    data = re.sub(r",0([0-9]{2,}),", r",0,\1,", data)
    # Any remaining bare empty fields -> 0.
    data = re.sub(r",,", ",0,", data)
    data = re.sub(r"^,", "0,", data)
    data = re.sub(r",$", ",0", data)
    return json.loads(data)


def analyze(snap, top_n=45):
    nodes = snap["nodes"]
    strings = snap["strings"]
    node_fields = snap["snapshot"]["meta"]["node_fields"]
    nf = len(node_fields)
    name_i = node_fields.index("name")
    self_i = node_fields.index("self_size")
    type_i = node_fields.index("type")
    type_names = snap["snapshot"]["meta"]["node_types"][type_i]
    agg = {}
    cnt = {}
    n_nodes = len(nodes) // nf
    for i in range(n_nodes):
        base = i * nf
        sz = nodes[base + self_i]
        if sz <= 0:
            continue
        name = strings[nodes[base + name_i]] if nodes[base + name_i] < len(strings) else "?"
        t = type_names[nodes[base + type_i]] if nodes[base + type_i] < len(type_names) else "?"
        key = f"{t}:{name}"
        agg[key] = agg.get(key, 0) + sz
        cnt[key] = cnt.get(key, 0) + 1
    ranked = sorted(agg.items(), key=lambda kv: -kv[1])[:top_n]
    total = sum(agg.values())
    lines = [f"total self_size = {total/1048576:.1f} MB over {n_nodes} nodes"]
    for key, sz in ranked:
        lines.append(f"  {sz/1048576:9.1f} MB  x{cnt[key]:>8}  {key}")
    return "\n".join(lines)


def main():
    p1 = sys.argv[1]
    s1 = load_snapshot(p1)
    print(f"===== {p1} =====")
    print(analyze(s1))
    if len(sys.argv) > 2:
        p2 = sys.argv[2]
        s2 = load_snapshot(p2)
        print(f"\n===== {p2} =====")
        print(analyze(s2))
        # diff
        nodes1 = s1["nodes"]; nodes2 = s2["nodes"]
        strings1 = s1["strings"]; strings2 = s2["strings"]
        nf = len(s1["snapshot"]["meta"]["node_fields"])
        name_i = s1["snapshot"]["meta"]["node_fields"].index("name")
        self_i = s1["snapshot"]["meta"]["node_fields"].index("self_size")
        type_i = s1["snapshot"]["meta"]["node_fields"].index("type")
        tn1 = s1["snapshot"]["meta"]["node_types"][type_i]
        tn2 = s2["snapshot"]["meta"]["node_types"][type_i]
        agg1 = {}
        for i in range(len(nodes1) // nf):
            b = i * nf
            sz = nodes1[b + self_i]
            if sz <= 0: continue
            nm = strings1[nodes1[b + name_i]] if nodes1[b + name_i] < len(strings1) else "?"
            t = tn1[nodes1[b + type_i]] if nodes1[b + type_i] < len(tn1) else "?"
            agg1[f"{t}:{nm}"] = agg1.get(f"{t}:{nm}", 0) + sz
        agg2 = {}
        for i in range(len(nodes2) // nf):
            b = i * nf
            sz = nodes2[b + self_i]
            if sz <= 0: continue
            nm = strings2[nodes2[b + name_i]] if nodes2[b + name_i] < len(strings2) else "?"
            t = tn2[nodes2[b + type_i]] if nodes2[b + type_i] < len(tn2) else "?"
            agg2[f"{t}:{nm}"] = agg2.get(f"{t}:{nm}", 0) + sz
        keys = set(agg1) | set(agg2)
        diffs = [(k, agg2.get(k, 0) - agg1.get(k, 0)) for k in keys]
        diffs.sort(key=lambda kv: -abs(kv[1]))
        print(f"\n===== diff (snap2 - snap1), biggest changes =====")
        for k, d in diffs[:30]:
            print(f"  {d/1048576:+9.1f} MB  {k}")


if __name__ == "__main__":
    main()
