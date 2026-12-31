# -*- coding: utf-8 -*-
"""v2.38.4: road-stuck 5s -> home (non-traffic-light) + pass-over stuck lead car.

User-requested rules replacing vanilla deadlock handling on road segments:

Rule 1 (stuck on road 5s, NOT at traffic light -> go home):
  - Track each car's position anchor: whenever it moves >6 world units from
    its anchor we reset (x, y, timer). Otherwise accumulate game-time dt
    (capped at 100ms/frame so stutter frames don't over-count, and paused
    time never counts because ty() early-returns on pause).
  - Traffic-light exemption: inspect the first 80 path points (~240m of queue
    at lane point spacing 3) for intersection crossables that HAVE signal
    phases (`phaseIds.length>0`) and are NOT already committed for crossing.
    For each, resolve the source lane-end id (`comingFromId` / fallback
    `enteringJunctionLaneSectionId` / `crossableLockSet` entry) and check the
    current phase's `laneEndsWithGreenLight`. If a signal is red/amber for us,
    the car is traffic-light-bound and is NEVER teleported by Rule 1.
  - At >=5000ms and not signal-bound -> `tt(...PARKING_DEADLOCK)` which parks
    the car in its home garage, clears pathfindingWait/reroute and releases
    all crossable / hard / parking locks. Budget: <=10 per worker per frame.

Rule 2 (lead car completely stuck & not at a traffic light -> drive/fly over it):
  - When car A hasn't moved for >1.5s and A is not signal-bound, query the
    spatial lock index (`eT.lockSet.query`) within radius 34 for another car B
    ahead of A (`dot(posB-posA, headingA) > 0`) that is not parked, whose
    tracked position has been stationary for >=2.5s, and which is not
    signal-bound (checked via B's car object when in this partition, plus B
    speed < 0.1 otherwise).
  - On finding such B: open a 1.4s (game ms) pass window `__opfPassUntil`.
    During that window:
      * `e6` (walk/stop decision) returns `"walk"` for path movement (skips
        `carIsWaitingForPathfinding` and the `lockLevel!==2` hard stop, keeps
        parking-reverse and path-length safety), so A advances along ITS OWN
        road path points right over/through the stuck car.
      * speed phase gives a minimum pass speed (`min(maxSpeed, 14)`, floor 12)
        so lock-count speed capping cannot hold A at 0 during the hop.
  - After the window closes, normal lock/e6 rules resume. No path points or
    lane points are fabricated and no far-waypoint beelines occur.

Also: on-road `pathfindingWait` watchdog 20s -> 8s so a slow/lost reroute reply
never leaves a car parked in the middle of a lane for 20s.
"""

CW_PATH = "dist/car-worker.bc2585ab.js"

# --- e6 walk/stop decision: pass-window override ---------------------------
E6_OLD = (
    'e6=(e,t)=>{let n=e.path,i=n.get(0),r=n.length>=2?n.get(1):null;'
    'return void 0!==i.parkingReversePointsRemaining&&null!==i.parkingReversePointsRemaining'
    '||null!==r&&void 0!==r.parkingReversePointsRemaining&&null!==r.parkingReversePointsRemaining'
    '?"overshoot":(0,Z.carIsWaitingForPathfinding)(e)||null===r||n.length<3||2!==r.lockLevel||t>=32?"stop":"walk"}'
)
E6_NEW = (
    'e6=(e,t)=>{let n=e.path,i=n.get(0),r=n.length>=2?n.get(1):null;'
    'return void 0!==i.parkingReversePointsRemaining&&null!==i.parkingReversePointsRemaining'
    '||null!==r&&void 0!==r.parkingReversePointsRemaining&&null!==r.parkingReversePointsRemaining'
    '?"overshoot":'
    '(e.__opfPassUntil&&e.__opfPassUntil>(globalThis.__opfSimMs||0)&&null!==r&&n.length>=3&&t<24)'
    '?"walk":'
    '((0,Z.carIsWaitingForPathfinding)(e)||null===r||n.length<3||2!==r.lockLevel||t>=32?"stop":"walk")}'
)

# --- traffic-light helper factory (uses eT, module-level) ------------------
# Installed once into globalThis so both the movement pass and Rule 2 can call it.
SIM_ANCHOR_OLD = "let _n1=0,_n2=0,_n3=0,_s1=0"
SIM_ANCHOR_NEW = (
    "let _n1=0,_n2=0,_n3=0,_s1=0;globalThis.__opfSimMs=(globalThis.__opfSimMs||0)+Math.min(t||16,100);"
    "globalThis.__opfHomeCount=0;"
    "if(!globalThis.__opfTLB)globalThis.__opfTLB=function(car){"
    "try{if(!car||!car.path||car.path.length<1)return false;"
    "let _lim=Math.min(80,car.path.length);"
    "for(let _r=0;_r<_lim;_r++){let _pt=car.path.get(_r);"
    "if(!_pt||null==_pt.crossableId)continue;"
    "let _cid=_pt.crossableId,_it=ec.intersections[_cid];"
    "if(!_it||!_it.phaseIds||!_it.phaseIds.length||!_it.phases)continue;"
    "let _cm=false;try{_cm=eT.carHasCommittedToIntersectionCrossing(car,_cid)}catch(_ce){}"
    "if(_cm)continue;"
    "let _src=void 0!==_pt.comingFromId?_pt.comingFromId:(_pt.enteringJunctionLaneSectionId);"
    "if(void 0===_src&&car.crossableLockSet){let _es=car.crossableLockSet.entries;"
    "for(let _k=0;_es&&_k<_es.length;_k++)if(_es[_k].crossableId===_cid&&void 0!==_es[_k].comingFromId){_src=_es[_k].comingFromId;break}}"
    "if(void 0===_src)continue;"
    "let _ph=_it.phases[eT.intersectionMetadata.getCurrentPhaseId(_it.id)];"
    "if(!_ph||!_ph.laneEndsWithGreenLight||!_ph.laneEndsWithGreenLight.includes(_src))return true"
    "}return false}catch(_e){return false}}"
)

# --- Rule 1 + Rule 2 trigger inside movement loop --------------------------
MV_ANCHOR_OLD = (
    "i.appliedParkingSpaceLocator=null;let o=ek.getCarX(i.residentId),a=ek.getCarY(i.residentId);"
)
MV_ANCHOR_NEW = (
    "i.appliedParkingSpaceLocator=null;let o=ek.getCarX(i.residentId),a=ek.getCarY(i.residentId);"
    # position-anchor stuck timer
    "let _sm=globalThis.__opfSimMs||0;"
    "if(void 0===i.__stX){i.__stX=o;i.__stY=a;i.__stMs=0}else{"
    "let _dx=o-i.__stX,_dy=a-i.__stY;"
    "if(_dx*_dx+_dy*_dy>36){i.__stX=o;i.__stY=a;i.__stMs=0}else{i.__stMs=(i.__stMs||0)+Math.min(t||16,100)}}"
    # Rule 1: 5s non-traffic-light road-stuck -> go home
    "if(i.__stMs>=5000&&i.path.length>0&&(globalThis.__opfHomeCount||0)<10"
    "&&!ek.getParkedInGarageBuildingId(i.residentId)&&!ek.getParkedInParkingSpaceLocator(i.residentId)"
    "&&!globalThis.__opfTLB(i)){"
    "globalThis.__opfHomeCount=(globalThis.__opfHomeCount||0)+1;"
    "i.__stMs=0;i.__stX=void 0;i.__opfPassUntil=0;"
    "tt(i.residentId,i,ec,ek,N.TeleportHomeReason.PARKING_DEADLOCK);continue}"
    # Rule 2: find a completely-stuck, non-signal lead car ahead and fly/pass over it
    "if(i.__stMs>1500&&i.path.length>=3&&!(i.__opfPassUntil&&i.__opfPassUntil>_sm+500)&&!globalThis.__opfTLB(i)){"
    "let _q=null;try{_q=eT.lockSet.query(o,a,34,ek.getElevation(i.residentId)||0,\"optifine-pass\");"
    "let _found=!1,_hd=ek.getCarA(i.residentId)||0,_cs=Math.cos(_hd),_sn=Math.sin(_hd),_map=globalThis.__opfBStill||(globalThis.__opfBStill={});"
    "for(let _z=0;_z<64;_z++){let _sl=_q.nextSlot();if(-1===_sl)break;"
    "let _bid=eT.lockSet.carId[_sl];if(_bid===i.residentId)continue;"
    "if(ek.getParkedInGarageBuildingId(_bid)||ek.getParkedInParkingSpaceLocator(_bid))continue;"
    "let _bx=ek.getCarX(_bid),_by=ek.getCarY(_bid),_dx=_bx-o,_dy=_by-a,_d2=_dx*_dx+_dy*_dy;"
    "if(_d2>34*34||_dx*_cs+_dy*_sn<=0)continue;"
    "let _rec=_map[_bid];if(!_rec||Math.abs(_bx-_rec[0])>4||Math.abs(_by-_rec[1])>4){_map[_bid]=[_bx,_by,_sm];_rec=_map[_bid]}"
    "if(_sm-_rec[2]<2500)continue;"
    "let _b=eT.partitionCars[_bid];"
    "if(_b&&globalThis.__opfTLB(_b))continue;"
    "if(!_b&&ek.getSpeed(_bid)>=0.1)continue;"
    "i.__opfPassUntil=_sm+1400;i.__stMs=0;_found=!0;break}"
    "_q.close(),_q=null;"
    "}catch(_pe){try{_q&&_q.close()}catch(_ce){}}}"
)

# --- pass-window speed floor (applied after speed & highway boost logic) ---
SPD_ANCHOR_OLD = "a&&ek.setSpeed(n.residentId,r*M.PARKING_SPEED_MULTIPLIER)"
SPD_ANCHOR_NEW = (
    "a&&ek.setSpeed(n.residentId,r*M.PARKING_SPEED_MULTIPLIER);"
    "if(n.__opfPassUntil&&n.__opfPassUntil>(globalThis.__opfSimMs||0)){"
    "let _ps=ek.getSpeed(n.residentId),_pm=Math.min(r||14,14);if(_ps<_pm)ek.setSpeed(n.residentId,Math.max(_pm,12))}"
)

# --- on-road pathfindingWait watchdog 20s -> 8s ----------------------------
WD1_OLD = "if(performance.now()-(t.__opfWaitStartMs||0)>20000){(0,p.clearPathfindingWait)(t);"
WD1_NEW = "if(performance.now()-(t.__opfWaitStartMs||0)>8000){(0,p.clearPathfindingWait)(t);"
WD2_OLD = "_pl.timeRemainingIfKnown=1.5+Math.random()*2}else return;"
WD2_NEW = "_pl.timeRemainingIfKnown=0.5+Math.random()*1.5}else return;"


def v2384_pairs():
    return {
        CW_PATH: [
            (E6_OLD, E6_NEW),
            (SIM_ANCHOR_OLD, SIM_ANCHOR_NEW),
            (MV_ANCHOR_OLD, MV_ANCHOR_NEW),
            (SPD_ANCHOR_OLD, SPD_ANCHOR_NEW),
            (WD1_OLD, WD1_NEW),
            (WD2_OLD, WD2_NEW),
        ],
    }
