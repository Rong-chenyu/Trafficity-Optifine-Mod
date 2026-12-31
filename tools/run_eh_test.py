#!/usr/bin/env python3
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
SLOG = os.path.join(RES, "mod", "logs", "stage.log")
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
    h0 = sha256(SAV)
    print(f"{os.path.basename(SAV)} hash before:", h0, flush=True)
    kill_game()
    if os.path.exists(SLOG):
        os.replace(SLOG, SLOG + ".prev")

    orig = os.path.join(RES, "app.asar.original")
    asar_modded = os.path.join(RES, "app.asar.modded")
    asar_active = os.path.join(RES, "app.asar")
    d_asar = os.path.join(WS, "_build_tmp", "app.asar.modded.ehdiag")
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

    stat_expr = (
        "(()=>{let s=window.__OPTIFINE_SAVE_STATE__; let pm=s.parallelResidentMetadata,n=0,mov=0,road=0,spSum=0;"
        "for(let i=0;i<=pm.getMaxResidentId();i++){if(!pm.getExists(i))continue;n++;"
        "let g=pm.getParkedInGarageBuildingId(i),ps=pm.getParkedInParkingSpaceLocator(i);"
        "if(g===null&&ps===null){road++;let sp=pm.getSpeed(i)||0;spSum+=sp;if(sp>1)mov++;}}"
        "return {n:n,road:road,mov:mov,avgSp:+(spSum/Math.max(1,road)).toFixed(1),pause:s.pauseStateBuffer[0],gt:Math.round(s.gameTimeBuffer[0])}})()"
    )
    p_pat = re.compile(r"worker-perf p1=(\d+)ms .*?c=(\d+) pw=(\d+) pr=(\d+)")
    for step in range(4):
        time.sleep(10)
        st = ev(stat_expr)
        with open(LOG, "rb") as f:
            f.seek(log_off)
            txt = f.read().decode("utf-8", errors="replace")
        pws, prs = [], []
        for l in txt.splitlines():
            m = p_pat.search(l)
            if m:
                pws.append(int(m.group(3))); prs.append(int(m.group(4)))
        avg_pw = round(sum(pws[-16:])/max(1, len(pws[-16:])), 1)
        avg_pr = round(sum(prs[-16:])/max(1, len(prs[-16:])), 1)
        stglines = []
        if os.path.exists(SLOG):
            stglines = [l for l in open(SLOG, encoding="utf-8", errors="replace").read().splitlines() if l.strip()]
        print(f"[s{step+1}] city={st} avgPw={avg_pw} avgPr={avg_pr}", flush=True)
        for l in stglines[-3:]:
            print("   ", l, flush=True)

    page_c.close()
    kill_game()
    shutil.copyfile(orig, asar_active)
    h1 = sha256(SAV)
    print(f"{os.path.basename(SAV)} hash after :", h1, "UNCHANGED=" + str(h0 == h1), flush=True)
    print("active app.asar restored to original", flush=True)


if __name__ == "__main__":
    main()

