# -*- coding: utf-8 -*-
"""v2.47: root-cause fix - never truncate routing data structures mid-search.

Root causes identified from v2.46 live logs (s5 spikes 536-1201ms, pw 220-270
across all 4 car partitions, vehicles flying diagonally through blocks):

1. Mid-algorithm time budgets returned INCOMPLETE data as if complete:
   - v243 broke the Dijkstra loop at 15ms -> `ea` returned null -> repair
     `planJourney` returned null -> `applyRepairPlanResult` returned
     PLAN_JOURNEY_FAILED -> car teleported/retry storm. (Removed v243.)
   - v240 passed a 2ms budget into `M` (span-tree BFS) inside `eu`, then CACHED
     allowedLaneSubsections computed from a budget-truncated span tree into
     `ed` for 500 entries. Cars then drove with wrong lane connections.
   - v234 passed a 4ms budget into `M` inside `expandTurningsFrom`, so
     `pickRandomNextTurning` picked turnings from a partial span tree / partial
     neighbour list. Those turnings can be invalid or far away.
   - v236 capped `getRouteNodesWithManoeuvresOnPath` at 3ms returning null;
     `serviceRerouteNeedingTurning` treats null as "no turning" -> s5 cancels
     reroute and fires a fresh `requestPlanJourney` -> repair queue storm.

2. s5 (stranded-route-repair) was the p1 spike source (sub=0/0/0/0/500-1200ms):
   - It ran `serviceRerouteNeedingTurning` (turning-pick span BFS) inline for
     stranded cars every maintenance pass. We remove that inline BFS from s5
     and go straight to a cooldown-limited `planJourney` repair (<=4 cars and
     <=3ms per worker frame, per-car cooldown 5-9s).
   - Vanilla s5 chose the repair anchor by scanning `t.path` from the END
     (furthest remaining path point, potentially hundreds of units away).
     `applyRepairPlanResult` then resets `path` to start at that far locator
     (`currentLanePointLocator`), and the movement loop drives in a STRAIGHT
     LINE toward `path[0]`. That is a direct cause of cars cutting diagonally
     across blocks! We now pick the NEAREST point (scan first 32 from front).
   - Repair failures no longer teleport home on the first failure: only after
     >4 consecutive failures do we fall back to `tt` (teleport home).
   - Maintenance circuit-breaker cooldown capped at 3s (was up to 60s, which
     starved route-fix and let backlogs explode between passes).

3. Movement anti-fly guard: `LANE_POINT_SPACING` is 3. If a car is >90 units
   (30x point spacing) from `path[0]` it has been detached from its path by a
   route reset/repair. Instead of driving straight across buildings toward
   `path[0]`, snap directly onto that on-road lane point.

Also removes v246's rest-at-home throttle (it did not reduce pw in logs and
only delayed resident trips). Applied AFTER v233..v241, so anchors below match
the intermediate patched text (verified count==1 on build).
"""

CW_PATH = "dist/car-worker.bc2585ab.js"
PF_PATH = "dist/pathfinding-worker.5992fecf.js"


# --- car-worker pairs (applied to intermediate patched car-worker) ---------
CW_PAIRS = [
    # 1) Restore exact `M` (getCarRouteNodeNeighbours): full span tree, no partial break.
    (
        "M=(e,t,n,a,l,c,h,p,f,_bMs)=>{let _mT0=performance.now(),g=L.obtain(),m={},",
        "M=(e,t,n,a,l,c,h,p,f)=>{let g=L.obtain(),m={},",
    ),
    (
        "try{for(R(N,null,null,null,null);;){if(_bMs>0&&performance.now()-_mT0>_bMs)break;if(null!==b){",
        "try{for(R(N,null,null,null,null);;){if(null!==b){",
    ),
    (
        "=(0,B.getCarRouteNodeNeighbours)(this.roadNetwork,n,void 0,this.gameTime,this.lockSet,this.carMetadata,void 0,void 0,void 0,4)",
        "=(0,B.getCarRouteNodeNeighbours)(this.roadNetwork,n,void 0,this.gameTime,this.lockSet,this.carMetadata)",
    ),

    # 2) Remove v236's 3ms false-failure cap in getRouteNodesWithManoeuvresOnPath.
    (
        "getRouteNodesWithManoeuvresOnPath(e){let t=[],_grt=performance.now();"
        "for(let n=0;n<e.path.length;n++){if((n&63)===0&&performance.now()-_grt>3)return null;"
        "let i=e.path.get(n).shiftRouteNodeId;",
        "getRouteNodesWithManoeuvresOnPath(e){let t=[];"
        "for(let n=0;n<e.path.length;n++){let i=e.path.get(n).shiftRouteNodeId;",
    ),

    # 3) Bound normal driving reroute turning picks per worker frame (4 instead of 16).
    (
        'if(this.reroutePicksThisFrame>=16||this.reroutePickMsThisFrame>=4)return"deferred";',
        'if(this.reroutePicksThisFrame>=4||this.reroutePickMsThisFrame>=4)return"deferred";',
    ),

    # 4) Rewrite s5: no inline turning-pick BFS, per-car cooldown, near anchor, small cap.
    (
        '_s4=performance.now();let _srDone=0,_srT0=_s4;'
        'for(let e=0;e<ef.length&&!_skipMaint&&_srDone<20&&performance.now()-_srT0<4;e++){'
        'let t=ef[e];try{let e=t.carPlan[0];'
        'if((0,Z.carIsWaitingForPathfinding)(t)||t.route.length>0&&!t.reroute?.needsTurning'
        '||0===t.path.length||!e||"travel to location"!==e.type&&"travel home"!==e.type'
        '||ek.getParkedInGarageBuildingId(t.residentId)||ek.getParkedInParkingSpaceLocator(t.residentId)'
        '||(t.reroute?.needsTurning||eT.beginRerouteNeedingTurning(t,'
        '"travel to location"===e.type?e.destinationBuildingId:t.homeBuildingId),'
        '"none"!==eT.serviceRerouteNeedingTurning(t)))continue;'
        '_srDone++;(0,Z.clearReroute)(t);let n=null;'
        'for(let e=t.path.length-1;e>=0;e--){let i=t.path.get(e);'
        'if(void 0!==i.equivalentLanePointLaneSectionId&&void 0!==i.equivalentLanePointPointIndex){'
        'n={laneSectionId:i.equivalentLanePointLaneSectionId,pointIndex:i.equivalentLanePointPointIndex};break}}'
        'if(null===n){tt(t.residentId,t,ec,ek,N.TeleportHomeReason.STRANDED_EMPTY_ROUTE);continue}'
        'let i="travel to location"===e.type?e.destinationBuildingId:t.homeBuildingId;'
        '(0,Z.requestPlanJourney)(t,{type:"lane point",locator:n},i,"repair",{currentLanePointLocator:n})',

        '_s4=performance.now();let _srDone=0,_srT0=_s4;'
        'for(let e=0;e<ef.length&&!_skipMaint&&_srDone<4&&performance.now()-_srT0<3;e++){'
        'let t=ef[e];try{let e=t.carPlan[0];'
        'if((0,Z.carIsWaitingForPathfinding)(t)||t.route.length>0&&!t.reroute?.needsTurning'
        '||0===t.path.length||!e||"travel to location"!==e.type&&"travel home"!==e.type'
        '||ek.getParkedInGarageBuildingId(t.residentId)||ek.getParkedInParkingSpaceLocator(t.residentId))continue;'
        'let _np=performance.now();if(t.__opfRepairNextT&&_np<t.__opfRepairNextT)continue;'
        '_srDone++;t.__opfRepairNextT=_np+5000+Math.random()*4000;'
        '(0,Z.clearReroute)(t);let n=null;'
        'for(let e=0;e<t.path.length&&e<32;e++){let i=t.path.get(e);'
        'if(void 0!==i.equivalentLanePointLaneSectionId&&void 0!==i.equivalentLanePointPointIndex){'
        'n={laneSectionId:i.equivalentLanePointLaneSectionId,pointIndex:i.equivalentLanePointPointIndex};break}}'
        'if(null===n)continue;'
        'let i="travel to location"===e.type?e.destinationBuildingId:t.homeBuildingId;'
        '(0,Z.requestPlanJourney)(t,{type:"lane point",locator:n},i,"repair",{currentLanePointLocator:n})',
    ),

    # 5) Repair plan failure: backoff and retry, teleport only after >4 consecutive failures.
    (
        'if("repair"===i.purpose){let n=eT.applyRepairPlanResult(t.residentId,e.result);'
        'n!==N.TeleportHomeReason.NONE&&tt(t.residentId,t,ec,ek,n)}',
        'if("repair"===i.purpose){let n=eT.applyRepairPlanResult(t.residentId,e.result);'
        'if(n!==N.TeleportHomeReason.NONE){'
        't.__opfRepairNextT=performance.now()+6000+Math.random()*4000;'
        'if(n===N.TeleportHomeReason.PLAN_JOURNEY_FAILED&&(t.__opfRepairFails||0)<4){'
        't.__opfRepairFails=(t.__opfRepairFails||0)+1}else{'
        't.__opfRepairFails=0,tt(t.residentId,t,ec,ek,n)}}else{t.__opfRepairFails=0}}',
    ),

    # 6) Maintenance circuit breaker: max cooldown 3s instead of 60s.
    (
        'try{if(_n1-_t0>60){let _c=globalThis.__optifineMaintCd||2000;'
        'globalThis.__optifineMaintUntil=_n1+_c;globalThis.__optifineMaintCd=Math.min(60000,_c*2)}',
        'try{if(_n1-_t0>80){let _c=globalThis.__optifineMaintCd||1500;'
        'globalThis.__optifineMaintUntil=_n1+_c;globalThis.__optifineMaintCd=Math.min(3000,_c*2)}',
    ),

    # 7) Movement anti-diagonal-fly guard (p>90 -> snap onto on-road path point, don't beeline).
    (
        'p=Math.sqrt(u*u+h*h);if(o>0&&o>=p){',
        'p=Math.sqrt(u*u+h*h);'
        'if(p>90){if(ek.setCarX(i.residentId,t.x),ek.setCarY(i.residentId,t.y),'
        'ek.setCarA(i.residentId,t.a),eT.gobbleFirstPathPointWithEffects(e),o=0,'
        '(0===i.path.length||ek.getParkedInGarageBuildingId(i.residentId))&&(c=!0));break}'
        'if(o>0&&o>=p){',
    ),
]


PF_PAIRS = [
    # Revert v240's 2ms partial-tree budget inside cached `eu` so cached allowed
    # lane subsections are always computed from a COMPLETE span tree.
    (
        '(0,u.getCarRouteNodeNeighbours)(e,t,r,o,a,s,void 0,void 0,!0,2)',
        '(0,u.getCarRouteNodeNeighbours)(e,t,r,o,a,s,void 0,void 0,!0)',
    ),
]


def v247_pairs():
    return {
        CW_PATH: list(CW_PAIRS),
        PF_PATH: list(PF_PAIRS),
    }
