#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import time

import psutil

sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from cdp_diag import Cdp, list_targets

WS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GAME_DIR = os.environ.get("TRAFFICITY_GAME_DIR")
if not GAME_DIR:
    raise SystemExit("请先设置 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录")
RES = os.path.join(GAME_DIR, "resources")
STEAM_EXE = os.environ.get("TRAFFICITY_STEAM_EXE")
if not STEAM_EXE:
    raise SystemExit("请先设置 TRAFFICITY_STEAM_EXE 为 steam.exe 路径")
LOGDIR = os.path.join(RES, "mod", "logs")


def kill_game():
    procs = [p for p in psutil.process_iter(["name"]) if p.info["name"] == "Trafficity.exe"]
    for p in procs:
        try:
            p.terminate()
        except Exception:
            pass
    psutil.wait_procs(procs, timeout=10)
    for p in procs:
        if p.is_running():
            try:
                p.kill()
            except Exception:
                pass
    time.sleep(2)


def main():
    kill_game()
    orig = os.path.join(RES, "app.asar.original")
    asar_modded = os.path.join(RES, "app.asar.modded")
    asar_active = os.path.join(RES, "app.asar")
    fuse_asar = os.path.join(WS, "_build_tmp", "app.asar.modded.fuse")
    shutil.copyfile(orig, asar_active)
    shutil.copyfile(fuse_asar, asar_modded)
    shutil.copyfile(fuse_asar, asar_active)
    for f in ("main-mod.js", "renderer-mod.js", "config.json", "VERSION"):
        shutil.copyfile(os.path.join(WS, "mod", f), os.path.join(RES, "mod", f))

    flog = os.path.join(LOGDIR, "fuse.log")
    if os.path.exists(flog):
        try:
            os.replace(flog, os.path.join(LOGDIR, "fuse_prev.log"))
        except Exception as e:
            print("could not rotate fuse.log:", e, flush=True)

    subprocess.Popen([STEAM_EXE, "-applaunch", "5185750"])
    page_c = None
    for i in range(60):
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
            txt = r.get("result", {}).get("result", {}).get("value", "")
            if "\u52a0\u8f7d\u6e38\u620f" in txt:
                page_c = c
                print("menu ready after", i, "s", flush=True)
                break
            c.close()
        except Exception:
            pass

    if page_c is None:
        print("FAILED to get menu page", flush=True)
        return

    def ev(expr):
        r = page_c.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, timeout=20)
        return r.get("result", {}).get("result", {}).get("value")

    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d\\u6e38\\u620f'); if(b) b.click()})()")
    time.sleep(1.5)
    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim().startsWith('6\\n')); if(b) b.click()})()")
    time.sleep(0.5)
    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d'); if(b) b.click()})()")
    print("loading the test save...", flush=True)
    time.sleep(9)
    ev("(()=>{let b=document.querySelector('.top-right-pause-control button:nth-child(2)'); if(b) b.click()})()")
    ev("(()=>{let b=Array.from(document.querySelectorAll('.opf-btn')).find(x=>(x.innerText||'').trim()==='\\u8f66\\u6d41\\u4f18\\u5148'); if(b) b.click()})()")
    print("play clicked, collecting 35s...", flush=True)
    time.sleep(35)
    page_c.close()
    print("collection done", flush=True)

    mapPF = json.load(open(os.path.join(WS, "_build_tmp", "fuse_PF_out.js.map.json"), encoding="utf-8"))
    mapHAP = json.load(open(os.path.join(WS, "_build_tmp", "fuse_HAP_out.js.map.json"), encoding="utf-8"))
    if not os.path.exists(flog):
        print("NO fuse.log produced!", flush=True)
        return
    lines = open(flog, encoding="utf-8", errors="replace").read().splitlines()
    print(f"fuse.log lines={len(lines)}", flush=True)
    # Parse LOOPPROF entries, show latest 2 PF and 2 HAP + union of max ms across all entries
    best = {}
    latest_by = {}
    for ln in lines:
        if " LOOPPROF " not in ln:
            print("OTHER:", ln[:200])
            continue
        path_part, rest = ln.split(" LOOPPROF ", 1)
        kind = "PF" if "pathfinding" in path_part else "HAP"
        arr = json.loads(rest)
        latest_by.setdefault(kind, []).append(arr)
        for lid, val in arr:
            if lid not in best or val[0] > best[lid][0]:
                best[lid] = val
    top_all = sorted(best.items(), key=lambda kv: kv[1][0], reverse=True)[:25]
    print("=== TOP LOOPS BY MAX SINGLE EXECUTION (all reports combined) ===")
    for lid, (maxms, cnt) in top_all:
        m = mapPF.get(lid) or mapHAP.get(lid) or "?"
        print(f"{lid:10s} max={maxms:9.1f}ms  count={cnt:8d}  src: {m}")
    for kind in ("PF", "HAP"):
        arrs = latest_by.get(kind, [])
        if arrs:
            print(f"=== LATEST {kind} report ({len(arrs)} reports total) ===")
            for lid, val in arrs[-1]:
                print(f"  {lid} max={val[0]:.1f}ms count={val[1]}")


if __name__ == "__main__":
    main()
