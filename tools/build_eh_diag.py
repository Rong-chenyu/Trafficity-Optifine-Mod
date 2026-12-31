#!/usr/bin/env python3
"""Diagnostic build: instrument eh (addAllowedLanesToFastPlanJourneyResult)
internals to split eS (getJourneyTokensForTransition) vs eu (allowed-lane
subsections) vs loop overhead. Output: _build_tmp/app.asar.modded.ehdiag
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_modded_asar as b

GAME_DIR = os.environ.get("TRAFFICITY_GAME_DIR")
if not GAME_DIR:
    raise SystemExit("请先设置 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录")
ORIG = os.path.join(GAME_DIR, "resources", "app.asar.original")
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_build_tmp", "app.asar.modded.ehdiag"))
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

# [ehfix] Bound the getCarRouteNodeNeighbours BFS (M function) so a single
# allowedLaneSubsections build (measured up to ~900ms) cannot blow the whole
# eh post-processing budget. Stop expanding once 60ms elapsed.
m_head_old = "M=(e,t,n,a,l,c,h,p,g)=>{let f=L.obtain(),m={},I=void 0===h?[]:Array.isArray(h)?h:[h],y=n=>{"
m_head_new = "M=(e,t,n,a,l,c,h,p,g)=>{let _mT0=performance.now();let f=L.obtain(),m={},I=void 0===h?[]:Array.isArray(h)?h:[h],y=n=>{"
assert pf.count(m_head_old) == 1, f"m_head count={pf.count(m_head_old)}"
pf = pf.replace(m_head_old, m_head_new)

m_loop_old = "for(R(N,null,null,null,null);;){if(null!==b){let e=b;b=null,O(e,v,_,k,M);continue}if(T===B)break;"
m_loop_new = "for(R(N,null,null,null,null);;){if(performance.now()-_mT0>60)break;if(null!==b){let e=b;b=null,O(e,v,_,k,M);continue}if(T===B)break;"
assert pf.count(m_loop_old) == 1, f"m_loop count={pf.count(m_loop_old)}"
pf = pf.replace(m_loop_old, m_loop_new)

# eh internal split probes. Anchor is the exact eh body (after v2385 pathfix
# applied, which is what build_patch_spec+apply_patches produces).
eh_old = (
    "eh=(e,t,n,i,r,o)=>{let _ehT0=performance.now(),a=[],s=[];"
    "for(let l=0;l<t.route.length;l++){let d=t.route[l];"
    "if(null===d.edgeToGetHere){a.push({id:d.id,edgeToGetHere:null,connectionIntoThisNode:d.connectionIntoThisNode,lanePointLocators:d.lanePointLocators});continue}"
    "let c=l>0?t.route[l-1]:t.omittedStart;if(!c)throw Error(\"addAllowedLanesToFastPlanJourneyResult: edge node without previous\");"
    "let u=es(c),p=es(d),g=(0,h.getJourneyTokensForTransition)(e,u,p);"
    "for(let e=0;e<g.length;e++)s.push(g[e]);"
    "let f=performance.now()-_ehT0>12?(d.edgeToGetHere.allowedLaneSubsections||[]):eu(e,u,d.edgeToGetHere.destinationLanePointLocator,d.connectionIntoThisNode.type,n,i,r,o);"
    "a.push({id:d.id,edgeToGetHere:{destinationLanePointLocator:d.edgeToGetHere.destinationLanePointLocator,journeyTokens:g,allowedLaneSubsections:f},connectionIntoThisNode:d.connectionIntoThisNode,lanePointLocators:d.lanePointLocators})}"
    "return{route:a,costSeconds:t.costSeconds,journeyTokens:s}}"
)
eh_new = (
    "eh=(e,t,n,i,r,o)=>{let _ehT0=performance.now(),a=[],s=[];"
    "for(let l=0;l<t.route.length;l++){let d=t.route[l];"
    "if(null===d.edgeToGetHere){a.push({id:d.id,edgeToGetHere:null,connectionIntoThisNode:d.connectionIntoThisNode,lanePointLocators:d.lanePointLocators});continue}"
    "let c=l>0?t.route[l-1]:t.omittedStart;if(!c)throw Error(\"addAllowedLanesToFastPlanJourneyResult: edge node without previous\");"
    "let _s0=performance.now(),u=es(c),p=es(d),g=(0,h.getJourneyTokensForTransition)(e,u,p),_sMs=performance.now()-_s0;"
    "globalThis.__esSum=(globalThis.__esSum||0)+_sMs;globalThis.__esN=(globalThis.__esN||0)+1;if(_sMs>(globalThis.__esMax||0))globalThis.__esMax=_sMs;"
    "for(let e=0;e<g.length;e++)s.push(g[e]);"
    "let _u0=performance.now(),f=performance.now()-_ehT0>12?(d.edgeToGetHere.allowedLaneSubsections||[]):eu(e,u,d.edgeToGetHere.destinationLanePointLocator,d.connectionIntoThisNode.type,n,i,r,o),_uMs=performance.now()-_u0;"
    "globalThis.__euSum=(globalThis.__euSum||0)+_uMs;if(_uMs>(globalThis.__euMax||0))globalThis.__euMax=_uMs;"
    "a.push({id:d.id,edgeToGetHere:{destinationLanePointLocator:d.edgeToGetHere.destinationLanePointLocator,journeyTokens:g,allowedLaneSubsections:f},connectionIntoThisNode:d.connectionIntoThisNode,lanePointLocators:d.lanePointLocators})}"
    "globalThis.__ehN=(globalThis.__ehN||0)+1;globalThis.__ehLenSum=(globalThis.__ehLenSum||0)+t.route.length;"
    "return{route:a,costSeconds:t.costSeconds,journeyTokens:s}}"
)
assert pf.count(eh_old) == 1, f"eh_old count={pf.count(eh_old)}"
pf = pf.replace(eh_old, eh_new)

# Replace the vanilla w handler with one that also emits a periodic STG report
# carrying the eh-split counters (es = getJourneyTokensForTransition, eu =
# allowed-lane subsections). This is the production w handler (no diag probes).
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
    "+' | esAvg='+R(globalThis.__esSum,globalThis.__esN)+' esMax='+Math.round(globalThis.__esMax||0)+' esN='+(globalThis.__esN||0)"
    "+' | euAvg='+R(globalThis.__euSum,Math.max(1,(globalThis.__fCnt||0)-(globalThis.__fNull||0)))+' euMax='+Math.round(globalThis.__euMax||0)"
    "+' | ehN='+(globalThis.__ehN||0)+' ehLenAvg='+R(globalThis.__ehLenSum,Math.max(1,globalThis.__ehN||0))"
    "+' | eaN_avg='+R(globalThis.__eaSumN,globalThis.__eaCalls)+' eaNmax='+(globalThis.__eaMaxN||0)+' cut800='+(globalThis.__eaCut800||0)+' eaCalls='+(globalThis.__eaCalls||0)+' err='+(globalThis.__pfErr||0)"
    "+' | ewHit='+(globalThis.__ewHit||0)+' ewMiss='+(globalThis.__ewMiss||0)+' missAvg='+R(globalThis.__ewMissMs,globalThis.__ewMiss)+' missMax='+Math.round(globalThis.__ewMissMax||0)+' missZ='+R(globalThis.__ewMissZ,globalThis.__ewMiss)+' zMax='+(globalThis.__ewZMax||0)+' ehSkip='+(globalThis.__ehSkip||0);"
    "fetch(location.origin+'/__opf_log',{method:'POST',body:_s}).catch(function(){});}}catch(_be){}}}"
)
assert pf.count(w_old) == 1, f"w_old count={pf.count(w_old)}"
pf = pf.replace(w_old, w_new)

changed[pf_key] = pf.encode("utf-8")

size = b.rebuild_asar(ORIG, OUT, changed)
print("built ehdiag asar:", OUT, size)
