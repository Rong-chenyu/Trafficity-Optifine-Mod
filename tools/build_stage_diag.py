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
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_build_tmp", "app.asar.modded.stg"))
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
    '                    try { fs.appendFileSync(path.join(process.resourcesPath, "mod", "logs", "stage.log"), _body + "\\n"); } catch (e) {}\n'
    '                    res.statusCode = 200; res.end("ok");\n'
    '                });\n'
    '                return;\n'
    '            }'
)
changed[ss_key] = ss.replace(ss_anc, route).encode("utf-8")

pf_key = "dist/pathfinding-worker.5992fecf.js"
pf = changed[pf_key].decode("utf-8")

# ea loop done counter (no out-of-scope vars)
ea_end_old = "finally{Q()}return null===p?null:el(p)"
ea_end_new = "finally{Q()}globalThis.__eaCalls=(globalThis.__eaCalls||0)+1;return null===p?null:el(p)"
assert pf.count(ea_end_old) == 1
pf = pf.replace(ea_end_old, ea_end_new)

budget_old = "if(_eaN>=2&&(_eaN>=3000||performance.now()-_eaT0>400))break;_eaN++;"
budget_new = "if(_eaN>=2&&(_eaN>=3000||performance.now()-_eaT0>400)){globalThis.__eaCut800=(globalThis.__eaCut800||0)+1;globalThis.__eaSumN=(globalThis.__eaSumN||0)+_eaN;break}_eaN++;"
assert pf.count(budget_old) == 1
pf = pf.replace(budget_old, budget_new)

# en stage timings
en_f_old = "let s=(0,x.fastPlanJourney)(e,t,n,i,r,o);"
en_f_new = (
    "let _ft0=performance.now(),s=(0,x.fastPlanJourney)(e,t,n,i,r,o),_fMs=performance.now()-_ft0;"
    "globalThis.__fCnt=(globalThis.__fCnt||0)+1;globalThis.__fSum=(globalThis.__fSum||0)+_fMs;"
    "if(_fMs>(globalThis.__fMax||0))globalThis.__fMax=_fMs;"
    "if(!s)globalThis.__fNull=(globalThis.__fNull||0)+1;"
    "else{let _rl=s.route?s.route.length:0;globalThis.__rlSum=(globalThis.__rlSum||0)+_rl;if(_rl>(globalThis.__rlMax||0))globalThis.__rlMax=_rl;}"
)
assert pf.count(en_f_old) == 1
pf = pf.replace(en_f_old, en_f_new)

en_e_old = "try{l=(0,x.addAllowedLanesToFastPlanJourneyResult)(e,s,n,i,r,o),d=(0,x.toPlanJourneyResult)(l)}finally{try{k(s.route)}catch(_re){}}"
en_e_new = (
    "try{let _et0=performance.now();l=(0,x.addAllowedLanesToFastPlanJourneyResult)(e,s,n,i,r,o);"
    "let _em=performance.now()-_et0;globalThis.__ehSum=(globalThis.__ehSum||0)+_em;if(_em>(globalThis.__ehMax||0))globalThis.__ehMax=_em;"
    "let _tt0=performance.now();d=(0,x.toPlanJourneyResult)(l);globalThis.__toSum=(globalThis.__toSum||0)+(performance.now()-_tt0)}"
    "finally{try{k(s.route)}catch(_re){}}"
)
assert pf.count(en_e_old) == 1
pf = pf.replace(en_e_old, en_e_new)

# w periodic report
w_old = (
    "w=(e,t)=>{try{k(e,t)}catch(i){(0,n.reportWorkerCaughtError)(i,`pathfinding:${t?.type}`);"
    'try{(0,c.releaseAllRoutingSpanPoolObjects)(),y?.releaseAllQueries()}catch(e){(0,n.reportWorkerCaughtError)(e,"pathfinding:reclaim")}'
    'try{C(e,t)}catch(e){(0,n.reportWorkerCaughtError)(e,"pathfinding:reply")}}}'
)
w_new = (
    "w=(e,t)=>{let _ws=performance.now();globalThis.__kIn=(globalThis.__kIn||0)+1;"
    "try{k(e,t)}catch(i){(0,n.reportWorkerCaughtError)(i,`pathfinding:${t?.type}`);"
    'try{(0,c.releaseAllRoutingSpanPoolObjects)(),y?.releaseAllQueries()}catch(e){(0,n.reportWorkerCaughtError)(e,"pathfinding:reclaim")}'
    'try{C(e,t)}catch(e){(0,n.reportWorkerCaughtError)(e,"pathfinding:reply")}globalThis.__pfErr=(globalThis.__pfErr||0)+1;'
    "try{globalThis.__errN=(globalThis.__errN||0)+1;if(globalThis.__errN<=12){let _st=String(i&&i.stack||i).slice(0,1400);"
    "fetch(location.origin+'/__opf_log',{method:'POST',body:'ERRSTACK '+t.type+' '+(t.pickKind||'')+' :: '+_st}).catch(function(){})}}catch(_er){}}"
    "finally{globalThis.__kDone=(globalThis.__kDone||0)+1;globalThis.__wSum=(globalThis.__wSum||0)+(performance.now()-_ws);"
    "try{let _n=performance.now();if(_n-(globalThis.__stT||0)>1500){globalThis.__stT=_n;"
    "let R=(a,b)=>Math.round((a||0)/Math.max(1,b||0));"
    "let _s='STG w='+(globalThis.__kDone||0)+' wAvg='+R(globalThis.__wSum,globalThis.__kDone)+'ms'"
    "+' | fCnt='+(globalThis.__fCnt||0)+' fAvg='+R(globalThis.__fSum,globalThis.__fCnt)+' fMax='+Math.round(globalThis.__fMax||0)+' fNull='+(globalThis.__fNull||0)"
    "+' rLenAvg='+R(globalThis.__rlSum,Math.max(1,(globalThis.__fCnt||0)-(globalThis.__fNull||0)))+' rLenMax='+(globalThis.__rlMax||0)"
    "+' | ehAvg='+R(globalThis.__ehSum,Math.max(1,(globalThis.__fCnt||0)-(globalThis.__fNull||0)))+' ehMax='+Math.round(globalThis.__ehMax||0)+' toAvg='+R(globalThis.__toSum,Math.max(1,(globalThis.__fCnt||0)-(globalThis.__fNull||0)))"
    "+' | eaN_avg='+R(globalThis.__eaSumN,globalThis.__eaCalls)+' eaNmax='+(globalThis.__eaMaxN||0)+' cut800='+(globalThis.__eaCut800||0)+' eaCalls='+(globalThis.__eaCalls||0)+' err='+(globalThis.__pfErr||0)"
    "+' | ewHit='+(globalThis.__ewHit||0)+' ewMiss='+(globalThis.__ewMiss||0)+' missAvg='+R(globalThis.__ewMissMs,globalThis.__ewMiss)+' missMax='+Math.round(globalThis.__ewMissMax||0)+' missZ='+R(globalThis.__ewMissZ,globalThis.__ewMiss)+' zMax='+(globalThis.__ewZMax||0)+' ehSkip='+(globalThis.__ehSkip||0);"
    "fetch(location.origin+'/__opf_log',{method:'POST',body:_s}).catch(function(){});}}catch(_be){}}}"
)
assert pf.count(w_old) == 1
pf = pf.replace(w_old, w_new)

# ew hit/miss probes (9D4RE getCachedNodeExpansion)
ew_old = "ew=(e,t)=>{eP(e);let n=h.get(t.laneSectionId);void 0===n&&(n=new Map,h.set(t.laneSectionId,n));let i=n.get(t.pointIndex);return void 0!==i&&ek(i)||(i=eA(t),n.set(t.pointIndex,i)),ey(i.expansion),eC=i,i.expansion}"
ew_new = (
    "ew=(e,t)=>{eP(e);let _b0=performance.now();let n=h.get(t.laneSectionId);void 0===n&&(n=new Map,h.set(t.laneSectionId,n));"
    "let i=n.get(t.pointIndex);"
    "if(void 0!==i&&ek(i)){globalThis.__ewHit=(globalThis.__ewHit||0)+1;let _d0=performance.now()-_b0;if(_d0>(globalThis.__ewHitMax||0))globalThis.__ewHitMax=_d0}"
    "else{let _m0=performance.now();i=eA(t);let _mMs=performance.now()-_m0;globalThis.__ewMiss=(globalThis.__ewMiss||0)+1;globalThis.__ewMissMs=(globalThis.__ewMissMs||0)+_mMs;if(_mMs>(globalThis.__ewMissMax||0))globalThis.__ewMissMax=_mMs;"
    "let _z=(i&&i.expansion&&i.expansion.touchedLaneIds)?i.expansion.touchedLaneIds.length:0;globalThis.__ewMissZ=(globalThis.__ewMissZ||0)+_z;if(_z>(globalThis.__ewZMax||0))globalThis.__ewZMax=_z;"
    "n.set(t.pointIndex,i)}"
    "return ey(i.expansion),eC=i,i.expansion}"
)
assert pf.count(ew_old) == 1, f"ew_old count={pf.count(ew_old)}"
pf = pf.replace(ew_old, ew_new)

# eh skip counter (v2385 EH_NEW guard already applied: C[t]>32 return)
eh_skip_old = "if(C[t]>32)return;let n=k[t],i=C[t],r=w[t],o=T[n],a=T[n+i-1]"
eh_skip_new = "if(C[t]>32){globalThis.__ehSkip=(globalThis.__ehSkip||0)+1;return}let n=k[t],i=C[t],r=w[t],o=T[n],a=T[n+i-1]"
assert pf.count(eh_skip_old) == 1, f"eh_skip count={pf.count(eh_skip_old)}"
pf = pf.replace(eh_skip_old, eh_skip_new)

changed[pf_key] = pf.encode("utf-8")

size = b.rebuild_asar(ORIG, OUT, changed)
print("built stg asar:", OUT, size)
