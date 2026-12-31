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
            p.kill()  # hard kill without any save/write
        except Exception:
            pass
    psutil.wait_procs(procs, timeout=10)
    time.sleep(2)


def main():
    h0 = sha256(SAV)
    print(f"{os.path.basename(SAV)} hash before:", h0, flush=True)
    kill_game()

    orig = os.path.join(RES, "app.asar.original")
    asar_modded = os.path.join(RES, "app.asar.modded")
    asar_active = os.path.join(RES, "app.asar")
    pf_asar = os.path.join(WS, "_build_tmp", "app.asar.modded.v2384pf")
    shutil.copyfile(orig, asar_active)
    shutil.copyfile(pf_asar, asar_modded)
    shutil.copyfile(pf_asar, asar_active)
    for f in ("main-mod.js", "renderer-mod.js", "config.json", "VERSION"):
        shutil.copyfile(os.path.join(WS, "mod", f), os.path.join(RES, "mod", f))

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
        print("menu timeout - cleaning up", flush=True)
        kill_game()
        shutil.copyfile(orig, asar_active)
        return

    def ev(expr):
        r = page_c.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, timeout=20)
        if "exceptionDetails" in r:
            return {"EXC": str(r["exceptionDetails"])[:200]}
        return r.get("result", {}).get("value")

    print("click load menu:", ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d\\u6e38\\u620f'); if(b){b.click();return 1} return 0})()"), flush=True)
    time.sleep(2)
    print("sel 6:", ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim().startsWith('6\\n')); if(b){b.click();return 1} return 0})()"), flush=True)
    time.sleep(0.5)
    print("load btn:", ev("(()=>{let b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').trim()==='\\u52a0\\u8f7d'); if(b){b.click();return 1} return 0})()"), flush=True)

    # Wait until city actually loaded: .top-right-pause-control present AND brush loaded in log or body has 城市等级
    for i in range(90):
        time.sleep(2)
        ok = ev("!!document.querySelector('.top-right-pause-control') && (document.body.innerText.indexOf('\\u57ce\\u5e02\\u7b49\\u7ea7') >= 0 || document.body.innerText.indexOf('$') >= 0)")
        if ok is True and i >= 4:
            # ensure extra 5s for worker world sync
            time.sleep(5)
            print(f"city loaded after ~{5 + i*2 + 5}s", flush=True)
            break

    print("play click:", ev("(()=>{let b=document.querySelector('.top-right-pause-control button:nth-child(2)'); if(b){b.click();return 1} return 0})()"), flush=True)
    print("preset click:", ev("(()=>{let b=Array.from(document.querySelectorAll('.opf-btn')).find(x=>(x.innerText||'').trim()==='\\u8f66\\u6d41\\u4f18\\u5148'); if(b){b.click();return 1} return 0})()"), flush=True)

    stat_expr = (
        "(()=>{let s=window.__OPTIFINE_SAVE_STATE__; if(!s||!s.parallelResidentMetadata) return {ok:false};"
        "let pm=s.parallelResidentMetadata,n=0,mov=0,road=0,spSum=0;"
        "for(let i=0;i<=pm.getMaxResidentId();i++){if(!pm.getExists(i))continue;n++;"
        "let g=pm.getParkedInGarageBuildingId?pm.getParkedInGarageBuildingId(i):null;"
        "let ps=pm.getParkedInParkingSpaceLocator?pm.getParkedInParkingSpaceLocator(i):null;"
        "if(g===null&&ps===null){road++;let sp=pm.getSpeed(i)||0;spSum+=sp;if(sp>1)mov++;}}"
        "return {n:n,road:road,mov:mov,avgSp:+(spSum/Math.max(1,road)).toFixed(2),"
        "pause:s.pauseStateBuffer?s.pauseStateBuffer[0]:null,gt:s.gameTimeBuffer?Math.round(s.gameTimeBuffer[0]*10)/10:null}})()"
    )
    p_pat = re.compile(r"worker-perf p1=(\d+)ms .*?c=(\d+) pw=(\d+) pr=(\d+)")
    for step in range(10):
        time.sleep(10)
        st = ev(stat_expr)
        txt = open(LOG, encoding="utf-8", errors="replace").read()
        lines = txt.splitlines()[-600:]
        pws, prs = [], []
        for l in lines:
            m = p_pat.search(l)
            if m:
                pws.append(int(m.group(3))); prs.append(int(m.group(4)))
        avg_pw = round(sum(pws[-16:])/max(1, len(pws[-16:])), 1)
        avg_pr = round(sum(prs[-16:])/max(1, len(prs[-16:])), 1)
        print(f"[sample {step+1:2d}] cityStats={st} | recent avgPw={avg_pw} avgPr={avg_pr} (last16 perf)", flush=True)

    page_c.close()
    kill_game()
    shutil.copyfile(orig, asar_active)
    shutil.copyfile(asar_modded, os.path.join(RES, "app.asar.modded"))
    h1 = sha256(SAV)
    print(f"{os.path.basename(SAV)} hash after :", h1, "UNCHANGED=" + str(h0 == h1), flush=True)
    print("active app.asar restored to original", flush=True)


if __name__ == "__main__":
    main()
