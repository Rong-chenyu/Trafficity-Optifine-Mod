# -*- coding: utf-8 -*-
"""v2.41: fix ROUTER (main-thread) span-tree leak -> save/exit OOM crash.

Crashpad dump 87f3f97c (18:49:49 OOM on save/exit):
  stack join -> r -> S -> c -> f -> $ on the MAIN thread (Router).
  electron.v8-oom-last-few-messages: Mark-Compact (reduce) 1033.3 -> 1033.2 MB,
  last resort; GC in old space requested  -> JS heap is NOT the problem; the
  dump holds 2112 COMMIT blocks (3377.5MB), 1-16MB x1088 blocks (~= the 1071-1129
  cars), all 256KB multiples -> mid-size TypedArray/ArrayBuffer buffers are
  retained by JS references.

Why v239/v240 did not fix it:
  - v239 fixed the SAME no-op release function but ONLY in the two workers
    (pathfinding-worker + car-worker, where it is `k=e=>{}` and pool `L`).
  - The Router (main thread, dist/Router.2fbef894.js) has the SAME module with
    the SAME no-op release function `w=e=>{}` and its own pool `b`. planJourney
    on the main thread builds reachableLaneSpanTree objects that are never
    released -> ReachableLaneSpanTreePool keeps strong refs forever, each tree
    holds `laneSectionIds=[]` arrays -> external buffer churn -> commit OOM.

Fix (Router only):
  1. Implement `w(route)` to release each unique edgeToGetHere.reachableLaneSpanTree
     back to the Router pool `b` (b.release has poolIndex/inUse guards; dedupe
     via a Set per call so the same tree is only released once).
  2. Shrink the Router `ed` allowed-lane cache cap from 50,000 to 500 entries
     (same as the workers already did in v239).
"""

RT_PATH = "dist/Router.2fbef894.js"

W_OLD = "e.startSpan=null,e.continuesToSpans=null},w=e=>{}"
W_NEW = (
    "e.startSpan=null,e.continuesToSpans=null},"
    "w=e=>{if(!Array.isArray(e))return;try{let _s=new Set;for(let _i=0;_i<e.length;_i++){"
    "let _eg=e[_i]&&e[_i].edgeToGetHere,_tr=_eg&&_eg.reachableLaneSpanTree;"
    "if(_tr&&!_s.has(_tr)){_s.add(_tr);try{b.release(_tr)}catch(_r){}}}}catch(_x){}}"
)

ED_OLD = "(ec!==e.laneSections||ed.size>=5e4)&&(ed.clear(),ec=e.laneSections);"
ED_NEW = "(ec!==e.laneSections||ed.size>=500)&&(ed.clear(),ec=e.laneSections);"


def v241_pairs():
    return {
        RT_PATH: [(W_OLD, W_NEW), (ED_OLD, ED_NEW)],
    }
