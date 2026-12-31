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
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_build_tmp", "app.asar.modded.ewdiag"))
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
    '                    try { fs.appendFileSync(path.join(process.resourcesPath, "mod", "logs", "ew.log"), _body + "\\n"); } catch (e) {}\n'
    '                    res.statusCode = 200; res.end("ok");\n'
    '                });\n'
    '                return;\n'
    '            }'
)
changed[ss_key] = ss.replace(ss_anc, route).encode("utf-8")

pf_key = "dist/pathfinding-worker.5992fecf.js"
pf = changed[pf_key].decode("utf-8")

a1o = "eA=e=>{for(let e of b)e.clear();let t=eS(I,e),n=0;"
a1n = "eA=e=>{let _aT0=performance.now();for(let e of b)e.clear();let t=eS(I,e),n=0;"
a2o = "return{expansion:t,dependencyKinds:i,dependencyIds:r,dependencyGens:o,validatedAtSyncCount:S,startLaneSectionId:e.laneSectionId,startPointIndex:e.pointIndex,laneTravelTokensByFollowTo:null,dependencyKeys:null}"
a2n = (
    "let _r={expansion:t,dependencyKinds:i,dependencyIds:r,dependencyGens:o,validatedAtSyncCount:S,startLaneSectionId:e.laneSectionId,startPointIndex:e.pointIndex,laneTravelTokensByFollowTo:null,dependencyKeys:null};"
    "let _dA=performance.now()-_aT0;globalThis.__eaCnt=(globalThis.__eaCnt||0)+1;globalThis.__eaSum=(globalThis.__eaSum||0)+_dA;"
    "if(_dA>(globalThis.__eaMax||0)){globalThis.__eaMax=_dA;globalThis.__eaMaxZ=t.touchedLaneIds.length;globalThis.__eaMaxEdges=t.edges.length;}"
    "return _r"
)
a3o = "ew=(e,t)=>{eP(e);let n=h.get(t.laneSectionId);void 0===n&&(n=new Map,h.set(t.laneSectionId,n));let i=n.get(t.pointIndex);return void 0!==i&&ek(i)||(i=eA(t),n.set(t.pointIndex,i)),ey(i.expansion),eC=i,i.expansion}"
a3n = (
    "ew=(e,t)=>{let _wT0=performance.now();eP(e);let _pMs=performance.now()-_wT0;"
    "globalThis.__pSum=(globalThis.__pSum||0)+_pMs;if(_pMs>(globalThis.__pMax||0))globalThis.__pMax=_pMs;"
    "let _mBefore=globalThis.__eaCnt||0;let n=h.get(t.laneSectionId);void 0===n&&(n=new Map,h.set(t.laneSectionId,n));"
    "let i=n.get(t.pointIndex);void 0!==i&&ek(i)||(i=eA(t),n.set(t.pointIndex,i));"
    "let _miss=(globalThis.__eaCnt||0)>_mBefore;let _touched=i.expansion.touchedLaneIds.length;"
    "ey(i.expansion);eC=i;let _wMs=performance.now()-_wT0;globalThis.__ewCnt=(globalThis.__ewCnt||0)+1;globalThis.__ewSum=(globalThis.__ewSum||0)+_wMs;"
    "if(_wMs>(globalThis.__ewMax||0)){globalThis.__ewMax=_wMs;globalThis.__ewSlowMiss=_miss;globalThis.__ewSlowTouched=_touched;}"
    "let _nw=performance.now();if(_nw-(globalThis.__ewRepT||0)>1200){globalThis.__ewRepT=_nw;try{"
    "let _s='EWPROF ewCnt='+(globalThis.__ewCnt||0)+' ewSumMs='+Math.round(globalThis.__ewSum||0)+' ewMaxMs='+Math.round(globalThis.__ewMax||0)"
    "+' slowMiss='+globalThis.__ewSlowMiss+' slowTouched='+globalThis.__ewSlowTouched+' eAMissCnt='+(globalThis.__eaCnt||0)+' eAMaxMs='+Math.round(globalThis.__eaMax||0)+' eaMaxZ='+globalThis.__eaMaxZ+' eaMaxEdges='+globalThis.__eaMaxEdges"
    "+' pMaxMs='+Math.round(globalThis.__pMax||0)+' pAvgMs='+((globalThis.__pSum||0)/Math.max(1,globalThis.__ewCnt||0)).toFixed(2);"
    "fetch(location.origin+'/__opf_log',{method:'POST',body:_s}).catch(function(){})}catch(_e){}"
    "}return i.expansion}"
)
assert pf.count(a1o) == 1 and pf.count(a2o) == 1 and pf.count(a3o) == 1
pf = pf.replace(a1o, a1n).replace(a2o, a2n).replace(a3o, a3n)
changed[pf_key] = pf.encode("utf-8")

size = b.rebuild_asar(ORIG, OUT, changed)
print("built ewdiag asar:", OUT, size)
