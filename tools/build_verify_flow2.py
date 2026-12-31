#!/usr/bin/env python3
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_modded_asar as b

GAME_DIR = os.environ.get("TRAFFICITY_GAME_DIR")
if not GAME_DIR:
    raise SystemExit("请先设置 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录")
ORIG = os.path.join(GAME_DIR, "resources", "app.asar.original")
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_build_tmp", "app.asar.modded.vfy2"))
CFG = os.path.join(os.path.dirname(__file__), "..", "mod", "config.json")

cfg = json.load(open(CFG, encoding="utf-8-sig"))
spec = b.build_patch_spec(cfg)
changed = b.apply_patches(ORIG, spec)

ss_key = "electron/static-server.js"
ss = changed[ss_key].decode("utf-8")
ss_anc = 'const url = new URL(req.url || "/", "http://127.0.0.1");'
assert ss.count(ss_anc) == 1
route = (
    ss_anc + '\n            if (url.pathname === "/__opf_log") {\n'
    '                let _body = "";\n'
    '                req.on("data", c => { _body += c.toString("utf8"); if (_body.length > 32768) _body = _body.slice(0, 32768); });\n'
    '                req.on("end", () => {\n'
    '                    try { fs.appendFileSync(path.join(process.resourcesPath, "mod", "logs", "vfy2.log"), _body + "\\n"); } catch (e) {}\n'
    '                    res.statusCode = 200; res.end("ok");\n'
    '                });\n'
    '                return;\n'
    '            }'
)
changed[ss_key] = ss.replace(ss_anc, route).encode("utf-8")

pf_key = "dist/pathfinding-worker.5992fecf.js"
pf = changed[pf_key].decode("utf-8")

# Count planJourney results non-null vs null
pj_old = "let i=(0,c.planJourney)(I,t.startLocator,t.endBuildingId,n,y,x,!1);"
pj_new = pj_old + "globalThis.__pjN=(globalThis.__pjN||0)+1;if(i)globalThis.__pjOK=(globalThis.__pjOK||0)+1;"
assert pf.count(pj_old) == 1
pf = pf.replace(pj_old, pj_new)

port_old = "t.onmessage=e=>{w(t,e.data)},t.start();return}"
port_new = (
    "t.onmessage=e=>{globalThis.__portIn=(globalThis.__portIn||0)+1;w(t,e.data)},t.start();return}"
)
assert pf.count(port_old) == 1
pf = pf.replace(port_old, port_new)

# Replace w with instrumented version that also posts periodic summary (async fetch)
w_old = (
    "w=(e,t)=>{try{k(e,t)}catch(i){(0,n.reportWorkerCaughtError)(i,`pathfinding:${t?.type}`);"
    'try{(0,c.releaseAllRoutingSpanPoolObjects)(),y?.releaseAllQueries()}catch(e){(0,n.reportWorkerCaughtError)(e,"pathfinding:reclaim")}'
    'try{C(e,t)}catch(e){(0,n.reportWorkerCaughtError)(e,"pathfinding:reply")}}}'
)
w_new = (
    "w=(e,t)=>{let _ws=performance.now();globalThis.__kIn=(globalThis.__kIn||0)+1;globalThis.__kCurStart=_ws;"
    "globalThis.__kCurT=t.type+'.'+(t.pickKind||'');"
    "try{k(e,t)}catch(i){(0,n.reportWorkerCaughtError)(i,`pathfinding:${t?.type}`);"
    'try{(0,c.releaseAllRoutingSpanPoolObjects)(),y?.releaseAllQueries()}catch(e){(0,n.reportWorkerCaughtError)(e,"pathfinding:reclaim")}'
    'try{C(e,t)}catch(e){(0,n.reportWorkerCaughtError)(e,"pathfinding:reply")}'
    "globalThis.__pfErr=(globalThis.__pfErr||0)+1}"
    "finally{globalThis.__kDone=(globalThis.__kDone||0)+1;globalThis.__kLastMs=performance.now()-_ws;"
    "if(globalThis.__kLastMs>(globalThis.__kMaxMs||0))globalThis.__kMaxMs=globalThis.__kLastMs;"
    "globalThis.__kSumMs=(globalThis.__kSumMs||0)+globalThis.__kLastMs;"
    "try{let _n=performance.now();if(_n-(globalThis.__pfBeatT||0)>1500){globalThis.__pfBeatT=_n;"
    "let _s='V2BEAT portIn='+(globalThis.__portIn||0)+' kIn='+(globalThis.__kIn||0)+' kDone='+(globalThis.__kDone||0)"
    "+' maxMs='+Math.round(globalThis.__kMaxMs||0)+' avgMs='+Math.round((globalThis.__kSumMs||0)/Math.max(1,globalThis.__kDone||0))"
    "+' pjN='+(globalThis.__pjN||0)+' pjOK='+(globalThis.__pjOK||0)+' cur='+globalThis.__kCurT;"
    "fetch(location.origin+'/__opf_log',{method:'POST',body:_s}).catch(function(){});}}catch(_be){}}}"
)
assert pf.count(w_old) == 1
pf = pf.replace(w_old, w_new)
changed[pf_key] = pf.encode("utf-8")

size = b.rebuild_asar(ORIG, OUT, changed)
print("built vfy2 asar:", OUT, size)
