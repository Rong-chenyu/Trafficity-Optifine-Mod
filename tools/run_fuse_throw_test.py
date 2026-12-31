#!/usr/bin/env python3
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
LOGDIR = os.path.join(RES, "mod", "logs")


def kill_game():
    procs = [p for p in psutil.process_iter(["name"]) if p.info["name"] == "Trafficity.exe"]
    for p in procs:
        try:
            p.terminate()
        except Exception:
            pass
    psutil.wait_procs(procs, timeout=12)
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
        os.replace(flog, os.path.join(LOGDIR, "fuse_prev.log"))

    t_launch = time.time()
    subprocess.Popen([STEAM_EXE, "-applaunch", "5185750"])
    page_c = None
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
                print(f"menu ready after {time.time()-t_launch:.1f}s", flush=True)
                break
            c.close()
        except Exception:
            pass

    if page_c is None:
        print("menu not found within 120s", flush=True)
        return

    def ev(expr):
        r = page_c.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, timeout=20)
        return r.get("result", {}).get("value")

    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d\\u6e38\\u620f'); if(b) b.click()})()")
    time.sleep(1.5)
    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim().startsWith('6\\n')); if(b) b.click()})()")
    time.sleep(0.5)
    ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d'); if(b) b.click()})()")
    print("loading the test save...", flush=True)
    time.sleep(10)
    ev("(()=>{let b=document.querySelector('.top-right-pause-control button:nth-child(2)'); if(b) b.click()})()")
    ev("(()=>{let b=Array.from(document.querySelectorAll('.opf-btn')).find(x=>(x.innerText||'').trim()==='\\u8f66\\u6d41\\u4f18\\u5148'); if(b) b.click()})()")
    print("collecting 35s...", flush=True)
    time.sleep(35)
    page_c.close()

    if not os.path.exists(flog):
        print("NO fuse.log", flush=True)
        return
    text = open(flog, encoding="utf-8", errors="replace").read()
    entries = [e for e in text.split("\n\n") if e.strip()]
    print(f"fuse.log entries={len(entries)}", flush=True)
    pf_lines = open(os.path.join(WS, "_build_tmp", "fuse_PF_out.js"), encoding="utf-8").read().split("\n")
    hap_lines = open(os.path.join(WS, "_build_tmp", "fuse_HAP_out.js"), encoding="utf-8").read().split("\n")

    # Print unique loop IDs and their stack summary + exact loop source line snippet
    seen_lids = set()
    for e in entries:
        lines = [x for x in e.splitlines() if x.strip()]
        head = lines[0] if lines else ""
        lid = head.split(" ")[1] if " " in head else head
        if lid in seen_lids:
            continue
        seen_lids.add(lid)
        print("=== FUSE", head, "===")
        for fr in lines[2:10]:
            print("  ", fr.strip())
        # find col for lid in fused file header
        is_pf = lid.startswith("PF-")
        arr = pf_lines if is_pf else hap_lines
        marker = f'let _id="{lid}";'
        for li, line_txt in enumerate(arr):
            pos = line_txt.find(marker)
            if pos >= 0:
                snippet = line_txt[max(0, pos - 180):pos + 120]
                print(f"  [loop context line {li+1} col {pos}]: {snippet}")
                break


if __name__ == "__main__":
    main()
