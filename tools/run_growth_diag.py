#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sample the size of key game data structures over time to find the leak.

Launches the game with the .stg diagnostic build, loads the test save, runs the sim,
then every N seconds evaluates JS that measures the size of the game's main
collections (lane sections, buildings, cars, render nodes, pathfinding caches,
etc). Anything that grows monotonically is the leak.

Usage:
  python tools/run_growth_diag.py [--samples 8] [--gap 15]
"""

import argparse
import hashlib
import json
import os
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=8)
    ap.add_argument("--gap", type=int, default=15)
    args = ap.parse_args()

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

    # Probe expression: measure sizes of key structures reachable from saveState
    # and from window-level mod state. Uses a recursive size estimator with a
    # WeakSet to handle cycles. Returns {name: bytes} for the big ones.
    probe = r"""
(()=>{
  function approxSize(root, maxDepth){
    var seen = new WeakSet(), total = 0, counts = {};
    function walk(o, d){
      if(o===null||o===undefined) return 0;
      var t = typeof o;
      if(t==='number') return 8;
      if(t==='boolean') return 4;
      if(t==='string') return o.length*2;
      if(t==='function') return 0;
      if(d>maxDepth) return 0;
      if(t==='object'){
        if(seen.has(o)) return 0;
        seen.add(o);
        var s = 0;
        if(ArrayBuffer.isView(o)){ s = o.byteLength||0; counts[o.constructor.name]=(counts[o.constructor.name]||0)+1; return s; }
        if(o instanceof ArrayBuffer){ return o.byteLength; }
        if(Array.isArray(o)){ s = o.length*8; for(var i=0;i<o.length;i++) s+=walk(o[i],d+1); return s; }
        if(o instanceof Map){ s = o.size*16; o.forEach(function(v,k){ s+=walk(v,d+1); }); return s; }
        if(o instanceof Set){ s = o.size*16; return s; }
        s = 16;
        for(var k in o){ try{ s += walk(o[k], d+1); }catch(e){} }
        return s;
      }
      return 0;
    }
    total = walk(root, 0);
    return {total: total, counts: counts};
  }
  var ss = window.__OPTIFINE_SAVE_STATE__;
  var out = {};
  var pm = ss && ss.parallelResidentMetadata;
  if(pm){
    var n=0, road=0;
    for(var i=0;i<=pm.getMaxResidentId();i++){ if(pm.getExists(i)){ n++; if(pm.getParkedInGarageBuildingId(i)===null&&pm.getParkedInParkingSpaceLocator(i)===null) road++; } }
    out.cars = n; out.carsOnRoad = road;
  }
  if(ss && ss.laneSections){ var ls=0; for(var k in ss.laneSections) ls++; out.laneSections = ls; }
  if(ss && ss.buildings){ var bd=0; for(var k in ss.buildings) bd++; out.buildings = bd; }
  if(ss && ss.intersections){ var it=0; for(var k in ss.intersections) it++; out.intersections = it; }
  out.heapMB = Math.round((performance.memory?performance.memory.usedJSHeapSize:0)/1048576);
  // mod-level accumulators
  out.hwMarks = (window.__OPTIFINE_HIGHWAY_MARKS__)?Object.keys(window.__OPTIFINE_HIGHWAY_MARKS__).length:0;
  // game state objects reachable from window
  var gs = window.__OPTIFINE_GAME_STATE__ || null;
  out.hasGameState = !!gs;
  return out;
})()
"""

    for s in range(args.samples):
        time.sleep(args.gap)
        try:
            st = ev(probe)
            print(f"[s{s+1}] {json.dumps(st, ensure_ascii=False)}", flush=True)
        except Exception as e:
            print(f"[s{s+1}] probe failed: {e}", flush=True)

    page_c.close()
    kill_game()
    shutil.copyfile(orig, asar_active)
    h1 = sha256(SAV)
    print(f"{os.path.basename(SAV)} hash after :", h1, "UNCHANGED=" + str(h0 == h1), flush=True)
    print("active app.asar restored to original", flush=True)


if __name__ == "__main__":
    main()
