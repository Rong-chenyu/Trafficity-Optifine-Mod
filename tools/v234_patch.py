# -*- coding: utf-8 -*-
"""v2.34: fix cars frozen by pickRandomNextTurning + brush persistence on load.

Evidence (v2.33 sub-phase timing in mod.log):
  worker-slow ... p1=10365 ... sub=0/2/0/0/10362 rfMax=1 sk=0
  worker-slow ... p1=25093 ... sub=0/1/0/0/25092 rfMax=0 sk=0
  -> s5 (the stranded-route-repair loop) eats 10-25s. Every other p1 sub-phase
     is 0-2ms. The stranded loop calls serviceRerouteNeedingTurning ->
     pickRandomNextTurning, whose candidate loop runs a full
     expandTurningsFrom (getCarRouteNodeNeighbours BFS) per candidate turning
     (1 + N expansions worst case). The internal "16 picks / 4ms per frame"
     budget only checks BEFORE each pick, so one slow pick blows the frame,
     and gameTime freezes because the main thread waits for every worker.

Fix (car-worker):
  - getCarRouteNodeNeighbours (internal name M) gains an optional 10th arg
    _bMs: a wall-clock budget for its span-tree BFS loop (default 0 = off).
    Breaking out is memory-safe: the existing finally block releases pooled
    queue entries (F stays false -> cleanup loop runs), and callers release
    the span tree via the pool.
  - expandTurningsFrom (used by turning picks) passes a 4ms budget for the
    span tree and its neighbour scan is inherently bounded by tree size.
  - pickRandomNextTurning: cap the candidate scan to 6ms wall-clock and do at
    most 2 dead-end probe expansions per call instead of an unbounded loop
    (it still remembers and returns the first valid candidate `t`).

Fix (Router, load path):
  - Vanilla load copies save fields onto `eu` explicitly and dropped
    `__optifineHighway`, so brush marks written into the .sav were never
    restored. Add `eu.__optifineHighway = r.__optifineHighway ?? {}` on load.

Shared by build_modded_asar.py and apply_v234_to_asar.py.
"""

CAR_PAIRS = [
    (
        "M=(e,t,n,a,l,c,h,p,f)=>{let g=L.obtain(),m={},",
        "M=(e,t,n,a,l,c,h,p,f,_bMs)=>{let _mT0=performance.now(),g=L.obtain(),m={},",
    ),
    (
        "try{for(R(N,null,null,null,null);;){if(null!==b)",
        "try{for(R(N,null,null,null,null);;){"
        "if(_bMs>0&&performance.now()-_mT0>_bMs)break;if(null!==b)",
    ),
    (
        "=(0,B.getCarRouteNodeNeighbours)(this.roadNetwork,n,void 0,"
        "this.gameTime,this.lockSet,this.carMetadata)",
        "=(0,B.getCarRouteNodeNeighbours)(this.roadNetwork,n,void 0,"
        "this.gameTime,this.lockSet,this.carMetadata,void 0,void 0,void 0,4)",
    ),
    (
        "if(s.allowedLaneSubsections=l,null===t&&(t=a),r>=3)break;",
        "if(s.allowedLaneSubsections=l,null===t&&(t=a),r>=2)break;",
    ),
    (
        "for(let o=0;o<n.length;o++){let a=n[o],s=a.edgeToGetHere",
        "for(let o=0,_prt0=performance.now();o<n.length"
        "&&performance.now()-_prt0<6;o++){let a=n[o],s=a.edgeToGetHere",
    ),
]

ROUTER_PAIRS = [
    (
        "eu.congestionSweepCursor=r.congestionSweepCursor,",
        "eu.congestionSweepCursor=r.congestionSweepCursor,"
        "eu.__optifineHighway=r.__optifineHighway??{},",
    ),
]

CAR_WORKER_PATH = "dist/car-worker.bc2585ab.js"
ROUTER_PATH = "dist/Router.2fbef894.js"


def v234_pairs():
    return {
        CAR_WORKER_PATH: list(CAR_PAIRS),
        ROUTER_PATH: list(ROUTER_PAIRS),
    }
