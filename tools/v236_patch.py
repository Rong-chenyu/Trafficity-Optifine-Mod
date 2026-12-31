# -*- coding: utf-8 -*-
"""v2.36: resident trip willingness + travel/pick watchdog + minor stutter cleanup.

Root causes addressed:
  - getExtraLegWaitSeconds ("normal" difficulty adds 10-20s extra home wait)
    and NO_DESTINATION_RETRY (5-20s re-rest when no destination/parking found)
    were NOT controlled by the F6 rest sliders or "车流优先" preset. They now
    read multipliers from optifineCfgBuffer slots 19 (_cb[19]) and 18 (_cb[18])
    (slot 17 is reserved for throttleLevel in v2.38.2).
  - pathfindingWait had no timestamp or timeout: if a pathfinding reply was
    lost/never came, v() early-returned forever (car stuck at home). Requests
    now stamp __opfWaitStartMs; v() clears a wait older than 12s and nudges
    resting cars to retry within 0.5s. Late replies are ignored by vanilla's
    requestId check (verified).
  - Stutters even with few cars: getRouteNodesWithManoeuvresOnPath scanned
    whole paths per car without a time check; now capped at 3ms per call
    (returns null on timeout, callers already handle null). Also removes
    high-frequency console.warn calls that serialize route objects / spam
    per failing resident.
"""

CAR_PAIRS = [
    (
        'l=(e,t,n)=>"normal"!==e||"car"!==t?0:(10+10*Math.random())*s(n)',
        'l=(e,t,n)=>{let _el0="normal"!==e||"car"!==t?0:(10+10*Math.random())*s(n);'
        "return globalThis.__opfExtraLegScale!==undefined?_el0*globalThis.__opfExtraLegScale:_el0}",
    ),
    (
        "I=()=>i.NO_DESTINATION_RETRY_MIN_SECONDS+Math.random()*"
        "(i.NO_DESTINATION_RETRY_MAX_SECONDS-i.NO_DESTINATION_RETRY_MIN_SECONDS)",
        "I=()=>(i.NO_DESTINATION_RETRY_MIN_SECONDS+Math.random()*"
        "(i.NO_DESTINATION_RETRY_MAX_SECONDS-i.NO_DESTINATION_RETRY_MIN_SECONDS))"
        "*(globalThis.__opfNoDestScale!==undefined?globalThis.__opfNoDestScale:1)",
    ),
    (
        'e.pathfindingWait={requestId:r,worldGeneration:o,kind:"pickDest"',
        'e.__opfWaitStartMs=performance.now();e.pathfindingWait={requestId:r,worldGeneration:o,kind:"pickDest"',
    ),
    (
        'e.pathfindingWait={requestId:s,worldGeneration:o,kind:"planJourney"',
        'e.__opfWaitStartMs=performance.now();e.pathfindingWait={requestId:s,worldGeneration:o,kind:"planJourney"',
    ),
    (
        "v=(e,t,n,r,a,s,l,d,c,f)=>{if((0,p.carIsWaitingForPathfinding)(t))return;",
        "v=(e,t,n,r,a,s,l,d,c,f)=>{if((0,p.carIsWaitingForPathfinding)(t)){"
        "if(performance.now()-(t.__opfWaitStartMs||0)>12000){(0,p.clearPathfindingWait)(t);"
        'let _pl=t.carPlan[0];if(_pl&&"rest at home"===_pl.type)'
        "_pl.timeRemainingIfKnown=Math.min(_pl.timeRemainingIfKnown??0,0.5)}else return;}",
    ),
    (
        "getRouteNodesWithManoeuvresOnPath(e){let t=[];for(let n=0;n<e.path.length;n++){"
        "let i=e.path.get(n).shiftRouteNodeId;",
        "getRouteNodesWithManoeuvresOnPath(e){let t=[],_grt=performance.now();"
        "for(let n=0;n<e.path.length;n++){"
        "if((n&63)===0&&performance.now()-_grt>3)return null;"
        "let i=e.path.get(n).shiftRouteNodeId;",
    ),
    (
        'console.warn("new route for car",e,"is",n.route),',
        "void 0,",
    ),
    (
        'console.warn("Teleported car home",e,"resident",t.residentId,"reason",r,'
        "N.TELEPORT_HOME_REASON_LABELS[r])",
        "void 0",
    ),
    (
        "console.warn(`Car ${t.residentId} picked ${g(y)} but no destination found "
        "(${n}; matchingReachable=${i} eligible=${r} atCapacity=${o}). "
        "Re-resting ${e.toFixed(1)}s.`)",
        "void 0",
    ),
    (
        "globalThis.__optifineRestUpd&&globalThis.__optifineRestUpd(_cfg[0]*_tm,_cfg[1]*_tm,_cfg[2],_cfg[3])",
        "globalThis.__optifineRestUpd&&globalThis.__optifineRestUpd(_cfg[0]*_tm,_cfg[1]*_tm,_cfg[2],_cfg[3]),"
        "globalThis.__opfExtraLegScale=_cfg[19],globalThis.__opfNoDestScale=_cfg[18]",
    ),
]

ROUTER_PAIRS = [
    (
        "_cb[16]=_m.highwayMarkBoostEnabled===false?0:1",
        "_cb[16]=_m.highwayMarkBoostEnabled===false?0:1,"
        "_cb[19]=_m.extraLegWaitScale??1,_cb[18]=_m.noDestRetryScale??1",
    ),
]

CAR_WORKER_PATH = "dist/car-worker.bc2585ab.js"
ROUTER_PATH = "dist/Router.2fbef894.js"


def v236_pairs():
    return {
        CAR_WORKER_PATH: list(CAR_PAIRS),
        ROUTER_PATH: list(ROUTER_PAIRS),
    }
