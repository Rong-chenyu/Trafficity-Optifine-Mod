# -*- coding: utf-8 -*-
"""v2.39: fix hard span-tree leak causing V8 4GB main-cage OOM (pf & save crashes).

Crashpad root cause (17:57:35 save/oom dump e5a97714):
  electron.v8-oom.stack:
    #0 M (getCarRouteNodeNeighbours -> spanPool.createSpan)
    #1 eu (allowed-lane wrapper with cache ed capped at 5e4=50,000 entries)
    #2 eh (addAllowedLanesToFastPlanJourneyResult -> eu per route node)
    #3 en (planJourney)
    #4 k  (pf "planJourney" message)
  v8-oom-main-cage-last-alloc-status = ran out of reservation, largest free 4.25MB.

Why:
  - releaseReachableLaneSpanTreesFromRoute was a NO-OP (`k = e => {}`).
  - planJourney (`en`) built s = fastPlanJourney(...) -> l = eh(...) -> d = ep(l),
    and never released s.route's edgeToGetHere.reachableLaneSpanTree trees.
    ReachableLaneSpanTreePool keeps strong refs to ALL trees in `L.pool` and only
    recycles them on L.release (which sets inUse=false and clears spans back to
    spanPool). Trees were never released -> millions of `laneSectionIds` arrays
    permanently retained -> GC frees 0MB, cage fragments to a few MB free block.
  - Verified eh/ep outputs contain NO reachableLaneSpanTree references, so
    releasing s.route trees after building `d` is safe.

Fix (car-worker & pathfinding-worker both have 7GIKe module with L pool):
  1. Implement k(route) to L.release() each unique edgeToGetHere.reachableLaneSpanTree
     (L.release has built-in poolIndex/inUse guards; dedupe via Set per call).
  2. In `en` (planJourney), run `try { k(s.route) } catch {}` in finally after
     building l/d so input trees return to pool even if eh throws.
  3. Shrink `ed` allowed-lane cache cap from 50,000 to 500 entries.
"""

PF_PATH = "dist/pathfinding-worker.5992fecf.js"
CW_PATH = "dist/car-worker.bc2585ab.js"

K_OLD = "e.startSpan=null,e.continuesToSpans=null},k=e=>{}"
K_NEW = (
    "e.startSpan=null,e.continuesToSpans=null},"
    "k=e=>{if(!Array.isArray(e))return;try{let _s=new Set;for(let _i=0;_i<e.length;_i++){"
    "let _eg=e[_i]&&e[_i].edgeToGetHere,_tr=_eg&&_eg.reachableLaneSpanTree;"
    "if(_tr&&!_s.has(_tr)){_s.add(_tr);try{L.release(_tr)}catch(_r){}}}}catch(_x){}}"
)

EN_OLD = "let l=(0,x.addAllowedLanesToFastPlanJourneyResult)(e,s,n,i,r,o),d=(0,x.toPlanJourneyResult)(l);"
EN_NEW = (
    "let l,d;try{l=(0,x.addAllowedLanesToFastPlanJourneyResult)(e,s,n,i,r,o),"
    "d=(0,x.toPlanJourneyResult)(l)}finally{try{k(s.route)}catch(_re){}}"
)

ED_OLD = "(ec!==e.laneSections||ed.size>=5e4)&&(ed.clear(),ec=e.laneSections);"
ED_NEW = "(ec!==e.laneSections||ed.size>=500)&&(ed.clear(),ec=e.laneSections);"


def v239_pairs():
    return {
        PF_PATH: [(K_OLD, K_NEW), (EN_OLD, EN_NEW), (ED_OLD, ED_NEW)],
        CW_PATH: [(K_OLD, K_NEW), (ED_OLD, ED_NEW)],
    }
