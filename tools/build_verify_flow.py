#!/usr/bin/env python3
"""Build candidate v2385 asar + non-blocking async PFBEAT telemetry for verification."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_modded_asar as b

GAME_DIR = os.environ.get("TRAFFICITY_GAME_DIR")
if not GAME_DIR:
    raise SystemExit("请先设置 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录")
ORIG = os.path.join(GAME_DIR, "resources", "app.asar.original")
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_build_tmp", "app.asar.modded.vfy"))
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
    '                    try { fs.appendFileSync(path.join(process.resourcesPath, "mod", "logs", "vfy.log"), _body + "\\n"); } catch (e) {}\n'
    '                    res.statusCode = 200; res.end("ok");\n'
    '                });\n'
    '                return;\n'
    '            }'
)
changed[ss_key] = ss.replace(ss_anc, route).encode("utf-8")

pf_key = "dist/pathfinding-worker.5992fecf.js"
pf = changed[pf_key].decode("utf-8")
port_old = "t.onmessage=e=>{w(t,e.data)},t.start();return}"
port_new = (
    "t.onmessage=e=>{globalThis.__portIn=(globalThis.__portIn||0)+1;"
    "if(!globalThis.__pfBeat)globalThis.__pfBeat=function(){"
    "try{let _n=performance.now();if(_n-(globalThis.__pfBeatT||0)<1000)return;globalThis.__pfBeatT=_n;"
    "let _s='VBEAT portIn='+(globalThis.__portIn||0)+' kIn='+(globalThis.__kIn||0)+' kDone='+(globalThis.__kDone||0)"
    "+' maxMs='+Math.round(globalThis.__kMaxMs||0)+' lastMs='+Math.round(globalThis.__kLastMs||0)"
    "+' cur='+ (globalThis.__kCurT||'-') +' curMs='+Math.round(globalThis.__kCurStart?(performance.now()-globalThis.__kCurStart):0)"
    "+' types='+JSON.stringify(globalThis.__pfTypeIn||{});"
    "fetch(location.origin+'/__opf_log',{method:'POST',body:_s}).catch(function(){});"
    "}catch(_e){}};"
    "try{let _ty=e.data&&e.data.type;globalThis.__pfTypeIn=globalThis.__pfTypeIn||{};globalThis.__pfTypeIn[_ty]=(globalThis.__pfTypeIn[_ty]||0)+1}catch(_x){}"
    "globalThis.__pfBeat();w(t,e.data)},t.start();return}"
)
assert pf.count(port_old) == 1, pf.count(port_old)
pf = pf.replace(port_old, port_new)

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
    "globalThis.__pfErr=(globalThis.__pfErr||0)+1;globalThis.__pfLastErr=String(i&&i.stack||i).slice(0,240)}"
    "finally{globalThis.__kDone=(globalThis.__kDone||0)+1;globalThis.__kLastMs=performance.now()-_ws;"
    "if(globalThis.__kLastMs>(globalThis.__kMaxMs||0))globalThis.__kMaxMs=globalThis.__kLastMs;"
    "globalThis.__pfBeat&&globalThis.__pfBeat()}}"
)
assert pf.count(w_old) == 1, pf.count(w_old)
pf = pf.replace(w_old, w_new)
changed[pf_key] = pf.encode("utf-8")

cw_key = "dist/car-worker.bc2585ab.js"
cw = changed[cw_key].decode("utf-8")
p_old = (
    'p=(e,t)=>{let n=r[e.pathfindingWorkerIndex];'
    'if(!n)throw Error(`No pathfinding port for index ${e.pathfindingWorkerIndex}`);n.postMessage(t)}'
)
p_new = (
    'p=(e,t)=>{globalThis.__reqSent=(globalThis.__reqSent||0)+1;'
    'let _ix=e.pathfindingWorkerIndex;globalThis.__reqByIdx=globalThis.__reqByIdx||{};globalThis.__reqByIdx[_ix]=(globalThis.__reqByIdx[_ix]||0)+1;'
    'let n=r[_ix];if(!n)throw Error("No pathfinding port for index "+_ix);n.postMessage(t)}'
)
assert cw.count(p_old) == 1, cw.count(p_old)
cw = cw.replace(p_old, p_new)

d_old = '"diag runs=" + _st.runs + " hops=" + _st.hop + " rePlan=" + _st.rePlan + " s5=" + _s5Now'
d_new = (
    '"diag runs=" + _st.runs + " hops=" + _st.hop + " rePlan=" + _st.rePlan + " s5=" + _s5Now'
    ' + " sent=" + (globalThis.__reqSent||0) + " byIdx=" + JSON.stringify(globalThis.__reqByIdx||{})'
)
assert cw.count(d_old) == 1, cw.count(d_old)
cw = cw.replace(d_old, d_new)
changed[cw_key] = cw.encode("utf-8")

size = b.rebuild_asar(ORIG, OUT, changed)
print("built vfy asar:", OUT, size)
