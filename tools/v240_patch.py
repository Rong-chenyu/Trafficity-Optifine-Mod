# -*- coding: utf-8 -*-
"""v2.40: stop planJourney post-processing span-BFS explosion (CPU & cage churn).

Crash stack (18:23:17 & 17:57:35 OOMs):
  M (getCarRouteNodeNeighbours span-tree BFS) <- eu (cached wrapper, unbounded
  10th param _bMs!) <- eh (per route node loop, unbounded per planJourney) <- en.

Fix:
  - Pass 2ms span-tree budget to getCarRouteNodeNeighbours inside eu (10th arg).
  - Add a 40ms wall-clock budget to eh's per-route loop; once exceeded, reuse
    the route edge's existing allowedLaneSubsections instead of running more
    eu BFS (still computes journeyTokens normally, so output shape unchanged).
  - Also lower first-trip ACROSS_MAP probability from 30% -> 12% (in v237_patch)
    to reduce cross-city long-route planJourney volume while still unlocking.
"""

PF_PATH = "dist/pathfinding-worker.5992fecf.js"
CW_PATH = "dist/car-worker.bc2585ab.js"

EU_OLD = "(0,u.getCarRouteNodeNeighbours)(e,t,r,o,a,s,void 0,void 0,!0)"
EU_NEW = "(0,u.getCarRouteNodeNeighbours)(e,t,r,o,a,s,void 0,void 0,!0,2)"

EH_HEAD_OLD = "eh=(e,t,n,i,r,o)=>{let a=[],s=[];"
EH_HEAD_NEW = "eh=(e,t,n,i,r,o)=>{let _ehT0=performance.now(),a=[],s=[];"

EH_CALL_OLD = "let f=eu(e,u,d.edgeToGetHere.destinationLanePointLocator,d.connectionIntoThisNode.type,n,i,r,o);"
EH_CALL_NEW = (
    "let f=performance.now()-_ehT0>40?"
    "(d.edgeToGetHere.allowedLaneSubsections||[]):"
    "eu(e,u,d.edgeToGetHere.destinationLanePointLocator,d.connectionIntoThisNode.type,n,i,r,o);"
)


def v240_pairs():
    return {
        PF_PATH: [
            (EU_OLD, EU_NEW),
            (EH_HEAD_OLD, EH_HEAD_NEW),
            (EH_CALL_OLD, EH_CALL_NEW),
        ],
        # Disable destructive car-purge `tl` (the SOLE sender of "car purged"
        # in car-worker). When pathfindingWorldGeneration changed before
        # worker's ec.buildings was populated, tl() misjudged homes as missing
        # and purged all cars (permanently removed on main thread too).
        CW_PATH: [(
            'tl=()=>{let e=[],t=null;for(let t=0;t<ef.length;t++){let n=ef[t],i=ec.buildings[n.homeBuildingId];'
            'i&&(0,s.isFootprintValid)(i.footprint)||e.push(n.residentId)}'
            'for(let n=0;n<e.length;n++){let i=e[n],r=eu[i];'
            'r&&(tn(i,r),(t??=new Set).add(i),self.postMessage({type:"car purged",residentId:i,reason:"missing home building"}))}'
            'null!==t&&eA?.releaseAllLocksForCars(t)},',
            "tl=()=>{},",
        )],
    }
