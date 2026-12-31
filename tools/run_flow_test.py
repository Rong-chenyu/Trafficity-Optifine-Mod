#!/usr/bin/env python3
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
    _, alive = psutil.wait_procs(procs, timeout=10)
    for p in alive:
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
    flow_asar = os.path.join(WS, "_build_tmp", "app.asar.modded.flow")
    shutil.copyfile(orig, asar_active)
    shutil.copyfile(flow_asar, asar_modded)
    shutil.copyfile(flow_asar, asar_active)
    for f in ("main-mod.js", "renderer-mod.js", "config.json", "VERSION"):
        shutil.copyfile(os.path.join(WS, "mod", f), os.path.join(RES, "mod", f))

    flog = os.path.join(LOGDIR, "flow.log")
    if os.path.exists(flog):
        os.replace(flog, os.path.join(LOGDIR, "flow_prev.log"))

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
        return

    def ev(expr):
        r = page_c.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, timeout=20)
        return r.get("result", {}).get("value")

    print("load menu click:", ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d\\u6e38\\u620f'); if(b){b.click();return 1} return 0})()"), flush=True)
    time.sleep(1.5)
    print("sel 6:", ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim().startsWith('6\\n')); if(b){b.click();return 1} return 0})()"), flush=True)
    time.sleep(0.5)
    print("load btn:", ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d'); if(b){b.click();return 1} return 0})()"), flush=True)
    time.sleep(10)
    print("play btn:", ev("(()=>{let b=document.querySelector('.top-right-pause-control button:nth-child(2)'); if(b){b.click();return 1} return 0})()"), flush=True)
    print("preset btn:", ev("(()=>{let b=Array.from(document.querySelectorAll('.opf-btn')).find(x=>(x.innerText||'').trim()==='\\u8f66\\u6d41\\u4f18\\u5148'); if(b){b.click();return 1} return 0})()"), flush=True)
    print("collecting 45s...", flush=True)
    for k in range(3):
        time.sleep(15)
        if os.path.exists(flog):
            lines = [l for l in open(flog, encoding="utf-8", errors="replace").read().splitlines() if l.strip()]
            print(f"[t+{(k+1)*15}s] flow.log lines={len(lines)} last 4:", flush=True)
            for l in lines[-4:]:
                print("   ", l[:260], flush=True)
    page_c.close()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
