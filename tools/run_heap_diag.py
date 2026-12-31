#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Renderer heap-snapshot diagnostic for the Trafficity OOM leak.

Launches the game with the .stg diagnostic build, loads the test save, lets the sim
run, then takes CDP HeapProfiler snapshots at intervals and aggregates the
biggest retained objects so we can see WHAT is leaking in the renderer.

Usage:
  python tools/run_heap_diag.py [--snaps 3] [--gap 30] [--out _build_tmp/heapdiag]
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

import psutil

sys.path.insert(0, os.path.dirname(__file__))
from cdp_diag import Cdp, list_targets

WS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GAME_DIR = os.environ.get("TRAFFICITY_GAME_DIR")
if not GAME_DIR:
    raise SystemExit("请先设置 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录")
RES = os.path.join(GAME_DIR, "resources")
STEAM_EXE = os.environ.get("TRAFFICITY_STEAM_EXE")
if not STEAM_EXE:
    raise SystemExit("请先设置 TRAFFICITY_STEAM_EXE 为 steam.exe 路径")
LOG = os.path.join(RES, "mod", "logs", "mod.log")
SAV = os.environ.get("TRAFFICITY_SAVE")
if not SAV:
    raise SystemExit("请先设置 TRAFFICITY_SAVE 为测试存档路径")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def kill_game():
    procs = [p for p in psutil.process_iter(["name"]) if p.info["name"] == "Trafficity.exe"]
    for p in procs:
        try:
            p.kill()
        except Exception:
            pass
    psutil.wait_procs(procs, timeout=10)
    time.sleep(2)


def take_snapshot(cdp, out_path):
    """Stream HeapProfiler.takeHeapSnapshot into out_path (JSON)."""
    chunks = []
    done = {"ok": False}

    def on_msg(msg):
        if msg.get("method") == "HeapProfiler.addHeapSnapshotChunk":
            chunks.append(msg["params"]["chunk"])
        elif msg.get("method") == "HeapProfiler.reportHeapSnapshotProgress":
            pass

    cdp.ws.settimeout(120)
    cdp._id += 1
    cid = cdp._id
    cdp.ws.send(json.dumps({"id": cid, "method": "HeapProfiler.takeHeapSnapshot", "params": {"reportProgress": False}}))
    deadline = time.time() + 300
    while time.time() < deadline:
        msg = json.loads(cdp.ws.recv())
        if msg.get("id") == cid:
            done["ok"] = "error" not in msg
            break
        on_msg(msg)
    if not done["ok"]:
        raise RuntimeError("takeHeapSnapshot failed")
    data = "".join(chunks)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(data)
    return os.path.getsize(out_path)


def analyze_snapshot(path, top_n=40):
    """Aggregate self_size by node name from a .heapsnapshot JSON."""
    with open(path, encoding="utf-8") as f:
        snap = json.load(f)
    nodes = snap["nodes"]
    strings = snap["strings"]
    # node fields: type, name, id, self_size, edge_count, trace_node_id, detachedness
    FIELDS = 7
    agg = {}
    count = {}
    n_nodes = len(nodes) // FIELDS
    for i in range(n_nodes):
        base = i * FIELDS
        typ = nodes[base]
        name = strings[nodes[base + 1]]
        self_size = nodes[base + 3]
        if self_size <= 0:
            continue
        key = f"{typ}:{name}"
        agg[key] = agg.get(key, 0) + self_size
        count[key] = count.get(key, 0) + 1
    ranked = sorted(agg.items(), key=lambda kv: -kv[1])[:top_n]
    total = sum(agg.values())
    out = []
    out.append(f"total self_size = {total/1048576:.1f} MB over {n_nodes} nodes")
    for key, sz in ranked:
        out.append(f"  {sz/1048576:9.1f} MB  x{count[key]:>7}  {key}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snaps", type=int, default=3)
    ap.add_argument("--gap", type=int, default=30, help="seconds between snapshots")
    ap.add_argument("--out", default=os.path.join(WS, "_build_tmp", "heapdiag"))
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    h0 = sha256(SAV)
    print(f"{os.path.basename(SAV)} hash before:", h0, flush=True)
    kill_game()

    orig = os.path.join(RES, "app.asar.original")
    asar_modded = os.path.join(RES, "app.asar.modded")
    asar_active = os.path.join(RES, "app.asar")
    d_asar = os.path.join(WS, "_build_tmp", "app.asar.modded.stg")
    shutil.copyfile(orig, asar_active)
    shutil.copyfile(d_asar, asar_modded)
    shutil.copyfile(d_asar, asar_active)
    for f in ("main-mod.js", "renderer-mod.js", "config.json", "VERSION"):
        shutil.copyfile(os.path.join(WS, "mod", f), os.path.join(RES, "mod", f))

    log_off = os.path.getsize(LOG)
    subprocess.Popen([STEAM_EXE, "-applaunch", "5185750"])
    page_c = None
    t0 = time.time()
    for i in range(120):
        time.sleep(1)
        try:
            pages = [x for x in list_targets(9333) if x.get("type") == "page"]
            if not pages:
                continue
            c = Cdp(pages[0]["webSocketDebuggerUrl"], timeout=5)
            r = c.call("Runtime.evaluate", {
                "expression": "Array.from(document.querySelectorAll('button')).map(e=>(e.innerText||'').trim()).join('|')",
                "returnByValue": True,
            }, timeout=5)
            val = r.get("result", {}).get("value", "")
            if "\u52a0\u8f7d\u6e38\u620f" in val:
                page_c = c
                print(f"menu ready in {time.time()-t0:.1f}s", flush=True)
                break
            c.close()
        except Exception:
            pass
    if page_c is None:
        print("menu timeout", flush=True)
        kill_game(); shutil.copyfile(orig, asar_active)
        return

    def ev(expr):
        r = page_c.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, timeout=20)
        return r.get("result", {}).get("value")

    def space():
        for t in ("keyDown", "keyUp"):
            page_c.call("Input.dispatchKeyEvent", {
                "type": t, "code": "Space", "key": " ",
                "windowsVirtualKeyCode": 32, "nativeVirtualKeyCode": 32,
            }, timeout=10)

    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d\\u6e38\\u620f'); if(b) b.click()})()")
    time.sleep(2)
    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim().startsWith('6\\n')); if(b) b.click()})()")
    time.sleep(0.5)
    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d'); if(b) b.click()})()")
    print("load clicked, waiting for saveState & unpausing via Space...", flush=True)

    for i in range(90):
        time.sleep(2)
        has_ss = ev("!!(window.__OPTIFINE_SAVE_STATE__ && window.__OPTIFINE_SAVE_STATE__.pauseStateBuffer)")
        if has_ss:
            ps = ev("window.__OPTIFINE_SAVE_STATE__.pauseStateBuffer[0]")
            if ps != 0:
                space()
                time.sleep(1)
            ps2 = ev("window.__OPTIFINE_SAVE_STATE__.pauseStateBuffer[0]")
            gt1 = ev("window.__OPTIFINE_SAVE_STATE__.gameTimeBuffer[0]")
            time.sleep(2)
            gt2 = ev("window.__OPTIFINE_SAVE_STATE__.gameTimeBuffer[0]")
            if ps2 == 0 and isinstance(gt1, (int, float)) and gt2 > gt1:
                print(f"sim running at t+{i*3+3}s (gt {gt1:.1f} -> {gt2:.1f}, pause={ps2})", flush=True)
                break

    ev("(()=>{let b=Array.from(document.querySelectorAll('.opf-btn')).find(x=>(x.innerText||'').trim()==='\\u8f66\\u6d41\\u4f18\\u5148'); if(b) b.click()})()")

    # baseline heap
    m = ev("performance.memory ? {u:performance.memory.usedJSHeapSize,t:performance.memory.totalJSHeapSize} : null")
    print("heap at sim start:", m, flush=True)

    for s in range(args.snaps):
        time.sleep(args.gap)
        m = ev("performance.memory ? {u:performance.memory.usedJSHeapSize,t:performance.memory.totalJSHeapSize} : null")
        print(f"[snap {s+1}] heap used={m['u']/1048576:.0f}MB total={m['t']/1048576:.0f}MB", flush=True)
        p = os.path.join(args.out, f"snap_{s+1}.heapsnapshot")
        try:
            sz = take_snapshot(page_c, p)
            print(f"  saved {p} ({sz/1048576:.1f} MB)", flush=True)
        except Exception as e:
            print("  snapshot failed:", e, flush=True)

    page_c.close()
    kill_game()
    shutil.copyfile(orig, asar_active)
    h1 = sha256(SAV)
    print(f"{os.path.basename(SAV)} hash after :", h1, "UNCHANGED=" + str(h0 == h1), flush=True)
    print("active app.asar restored to original", flush=True)

    # analyze
    for s in range(args.snaps):
        p = os.path.join(args.out, f"snap_{s+1}.heapsnapshot")
        if os.path.exists(p):
            print(f"\n===== snapshot {s+1} =====", flush=True)
            try:
                print(analyze_snapshot(p), flush=True)
            except Exception as e:
                print("analyze failed:", e, flush=True)


if __name__ == "__main__":
    main()
