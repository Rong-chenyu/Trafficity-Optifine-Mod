# -*- coding: utf-8 -*-
"""v2.33: car-worker p1 sub-phase timing + maintenance-loop circuit breaker.

Why:
  After pressing Start the city's cars never move. mod.log shows
  worker-slow p1 ~= 10000ms while p2/p3/p4 are ~1-10ms and gameTime barely
  advances. The main thread waits for every car worker to answer "done" before
  advancing gameTime, so a 10s p1 frame freezes the whole city for 10s.

What this does (car-worker):
  - Splits p1 into sub-phases and reports them in slow-frame messages:
    s1 = housekeeping (tl/td after world generation change), s2 = route-fix
    loop, s3 = garbage crossable locks, s4 = junction-override loop,
    s5 = stranded-route-repair, rfMax = longest single fixPathAndRoute call,
    sk = 1 when maintenance was skipped by the breaker on this frame.
  - Circuit breaker: when a frame's p1 exceeds 60ms, maintenance loops
    (route-fix, garbage locks, junction-override, stranded repair) are skipped
    for a cooldown (2s, doubling per repeat up to 60s) so speed / pathing /
    movement run every frame and cars keep driving. Maintenance resumes once
    the cooldown expires; cooldown resets to 2s on a clean frame.
  - Fixes the stranded-route-repair budget bug: _srDone only incremented on
    one branch after expensive work, so the loop could run unbounded. It now
    has a 4ms wall-clock budget checked at the top of every iteration plus a
    20-item cap. Route-fix and junction budgets are tightened to 4ms.

Shared by tools/build_modded_asar.py (build from pristine asar) and
tools/apply_v233_to_asar.py (in-place patch of an already-modded asar).
"""

CAR_PAIRS = [
    (
        "let _n1=0,_n2=0,_n3=0;",
        "let _n1=0,_n2=0,_n3=0,_s1=0,_s2=0,_s3=0,_s4=0,_s5=0,_rfMax1=0,"
        "_skipMaint=!!globalThis.__optifineSkipMaint;",
    ),
    (
        "eg!==n&&(eg=n,tl(),td());let _rfT0=performance.now();",
        "eg!==n&&(eg=n,tl(),td());_s1=performance.now();let _rfT0=_s1;",
    ),
    (
        "for(let e=0;e<ef.length&&performance.now()-_rfT0<(_cfg?_cfg[9]:5);e++){",
        "for(let e=0;e<ef.length&&!_skipMaint&&performance.now()-_rfT0<4;e++){",
    ),
    (
        "let a=eT.fixPathAndRouteAndSayWhetherWeShouldTeleportHome(e,!1,o,ey);",
        "let _rfC0=performance.now();let a="
        "eT.fixPathAndRouteAndSayWhetherWeShouldTeleportHome(e,!1,o,ey);"
        "{let _d=performance.now()-_rfC0;if(_d>_rfMax1)_rfMax1=_d}",
    ),
    (
        '}catch(e){tm(t,"route-fix",e)}}if(null!==eE&&1===eE[0])',
        '}catch(e){tm(t,"route-fix",e)}}_s2=performance.now();'
        'if(null!==eE&&1===eE[0])',
    ),
    (
        "eT&&eT.processGarbageCrossableLocks();let _joT0=performance.now();",
        "if(!_skipMaint){try{eT&&eT.processGarbageCrossableLocks()}"
        "catch(_gce){}}_s3=performance.now();let _joT0=_s3;",
    ),
    (
        "for(let e=0;e<ef.length&&performance.now()-_joT0<15;e++){",
        "for(let e=0;e<ef.length&&!_skipMaint&&performance.now()-_joT0<4;e++){",
    ),
    (
        '}catch(e){tm(n,"junction-override",e)}}let _srDone=0;'
        "for(let e=0;e<ef.length&&_srDone<(_cfg?_cfg[10]:50);e++){",
        '}catch(e){tm(n,"junction-override",e)}}_s4=performance.now();'
        "let _srDone=0,_srT0=_s4;"
        "for(let e=0;e<ef.length&&!_skipMaint&&_srDone<20"
        "&&performance.now()-_srT0<4;e++){",
    ),
    (
        "_n1=performance.now();_pt1+=_n1-_t0;let i=t/1e3;",
        "_n1=performance.now();_pt1+=_n1-_t0;"
        "try{if(_n1-_t0>60){let _c=globalThis.__optifineMaintCd||2000;"
        "globalThis.__optifineMaintUntil=_n1+_c;"
        "globalThis.__optifineMaintCd=Math.min(60000,_c*2)}"
        "else if(!_skipMaint){globalThis.__optifineMaintCd=2000}"
        "globalThis.__optifineSkipMaint=_n1<(globalThis.__optifineMaintUntil||0)"
        "}catch(_be){}let i=t/1e3;",
    ),
    (
        'p4:Math.round(performance.now()-_n3)});self.postMessage("done")}',
        "p4:Math.round(performance.now()-_n3),"
        "s1:Math.round(_s1-_t0),s2:Math.round(_s2-_s1),s3:Math.round(_s3-_s2),"
        "s4:Math.round(_s4-_s3),s5:Math.round(_n1-_s4),mx:Math.round(_rfMax1),"
        'sk:_skipMaint?1:0});self.postMessage("done")}',
    ),
]

ROUTER_PAIRS = [
    (
        'modLog("worker-slow gt="+Math.round(e.data.gameTime)'
        '+" el="+e.data.elapsed+"ms p1="+e.data.p1+" p2="+e.data.p2'
        '+" p3="+e.data.p3+" p4="+e.data.p4+"ms")',
        'modLog("worker-slow gt="+Math.round(e.data.gameTime)'
        '+" el="+e.data.elapsed+"ms p1="+e.data.p1+" p2="+e.data.p2'
        '+" p3="+e.data.p3+" p4="+e.data.p4+"ms sub="'
        '+(e.data.s1||0)+"/"+(e.data.s2||0)+"/"+(e.data.s3||0)'
        '+"/"+(e.data.s4||0)+"/"+(e.data.s5||0)'
        '+" rfMax="+(e.data.mx||0)+" sk="+(e.data.sk||0))',
    ),
]

CAR_WORKER_PATH = "dist/car-worker.bc2585ab.js"
ROUTER_PATH = "dist/Router.2fbef894.js"


def v233_pairs():
    return {
        CAR_WORKER_PATH: list(CAR_PAIRS),
        ROUTER_PATH: list(ROUTER_PAIRS),
    }
