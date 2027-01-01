# -*- coding: utf-8 -*-
"""v2.38.4 (clean rewrite): 5s non-signal road-stuck -> home + safe pass-over.

Completely replaces the broken first cut of v2.38.4. The old version failed
because:
  1. It zeroed the stuck timer BEFORE calling `tt` (teleport home). `tt`
     returns false when home has no free parking space / no garage, so cars
     never teleported and the timer kept resetting to zero.
  2. It ran heavy inline work inside the movement loop for every stuck car
     every tick (80-point scans + lockSet.query), slowing sim ticks into
     slow motion; its dt cap then stretched "5s" to 30-60s wall time.
  3. It overrode `e6` to force walk on non-hard-locked points, disturbing
     vanilla path and hard-lock advancement.

This rewrite:
  - NEVER touches `e6`, the movement loop or the speed loop. All logic is in
    ONE self-contained, wall-clock budgeted step placed at the end of p1
    maintenance in `ty` (after the pause early-return, so paused time is
    never counted). Wrapped in try/catch so it can never throw out of `ty`
    or skip the `done` reply, and never calls `return` in `ty` scope.
  - Uses real wall-clock `performance.now()` for stuck durations (real 5s
    is real 5s). A >2s visit-gap grace resets the timer so a global stall
    never causes an instant mass teleport when ticks resume.
  - Rotating cursor visits <=64 cars per tick and stops after 2.0ms. Signal
    verdicts are cached 1s per car so red-light queues cost almost nothing.
  - Rule 1: road-stuck >=5000ms and not at a red/amber traffic light ->
    `tt()`. Checks `tt`'s boolean result: success resets the anchor; failure
    keeps the timer, clears stale pathfindingWait/reroute so the car is not
    frozen on stale state, and retries after 3s until home or driving.
  - Rule 2 (pass over stuck lead car): at most 1 hop per worker per 600ms,
    per-car cooldown 12s. Finds a stuck (>=2.5s), non-signal, non-parked car
    B ahead of A within 30 units among cars just visited this tick. Hops A
    along A's OWN existing path to a point >=12 units past B, then calls
    the game's own `eT.resetPathAndExtendAfterRouteFix` to rebuild a clean
    locked path starting AT that point. No e6 override, no manual lock edits.
  - Emits a compact `worker-msg-slow mt=diag ...` line every 4s via the
    existing Router log channel (zero Router changes) to report real tick
    counts and rescue counters in mod.log.
"""

CW_PATH = "dist/car-worker.bc2585ab.js"

# Shorter on-road pathfindingWait timeout (20s -> 8s).
WD1_OLD = "if(performance.now()-(t.__opfWaitStartMs||0)>20000){(0,p.clearPathfindingWait)(t);"
WD1_NEW = "if(performance.now()-(t.__opfWaitStartMs||0)>8000){(0,p.clearPathfindingWait)(t);"
WD2_OLD = "_pl.timeRemainingIfKnown=1.5+Math.random()*2}else return;"
WD2_NEW = "_pl.timeRemainingIfKnown=0.5+Math.random()*1.5}else return;"

# End of p1 maintenance in ty(), immediately before `_n1` timing stop.
INS_OLD = '}catch(e){tm(t,"stranded-route-repair",e)}}_n1=performance.now();'

STUCK_STEP_JS = r"""
try {
  let _st = globalThis.__opfStuckState;
  if (!_st) {
    _st = globalThis.__opfStuckState = { cur: 0, runs: 0, hOk: 0, hFail: 0, hop: 0, lastHopAt: 0, lastLog: performance.now(), tlb: null };
  }
  if (!_st.tlb) {
    _st.tlb = function(car, now) {
      if (now - (car.__opfSTlbAt || 0) < 1000) return car.__opfSTlbV;
      let _v = false;
      try {
        if (car && car.path && car.path.length > 0) {
          let _lim = Math.min(80, car.path.length);
          for (let _r = 0; _r < _lim; _r++) {
            let _pt = car.path.get(_r);
            if (!_pt || null == _pt.crossableId) continue;
            let _cid = _pt.crossableId, _it = ec.intersections[_cid];
            if (!_it || !_it.phaseIds || !_it.phaseIds.length || !_it.phases) continue;
            let _cm = false;
            try { _cm = eT.carHasCommittedToIntersectionCrossing(car, _cid); } catch (_ce) {}
            if (_cm) continue;
            let _src = void 0 !== _pt.comingFromId ? _pt.comingFromId : _pt.enteringJunctionLaneSectionId;
            if (void 0 === _src && car.crossableLockSet) {
              let _es = car.crossableLockSet.entries;
              for (let _k = 0; _es && _k < _es.length; _k++) {
                if (_es[_k].crossableId === _cid && void 0 !== _es[_k].comingFromId) { _src = _es[_k].comingFromId; break; }
              }
            }
            if (void 0 === _src) continue;
            let _ph = _it.phases[eT.intersectionMetadata.getCurrentPhaseId(_it.id)];
            if (!_ph || !_ph.laneEndsWithGreenLight || !_ph.laneEndsWithGreenLight.includes(_src)) { _v = true; break; }
          }
        }
      } catch (_e) { _v = false; }
      car.__opfSTlbAt = now;
      car.__opfSTlbV = _v;
      return _v;
    };
  }
  let _now = performance.now(), _b0 = _now, _n = ef.length;
  if (_n > 0) {
    _st.runs++;
    let _visCars = [], _homes = 0, _s5Now = 0;
    for (let _it = 0; _it < 64; _it++) {
      if (_it > 0 && (_it & 3) === 0 && performance.now() - _b0 > 2) break;
      let _c = ef[_st.cur];
      _st.cur = (_st.cur + 1) % _n;
      if (!_c) continue;
      let _rid = _c.residentId;
      let _pl0 = _c.carPlan && _c.carPlan[0], _pt0 = _pl0 ? _pl0.type : "";
      let _gar = ek.getParkedInGarageBuildingId(_rid), _psl = ek.getParkedInParkingSpaceLocator(_rid);
      // Safely parked only: inside a garage, or holding a parking-space locator with empty path and a non-driving plan.
      // Cars with path.length===0 or stale parking locators stuck on junction/ramp exits are NOT skipped.
      let _safePark = !!_gar || (!!_psl && 0 === _c.path.length && ("wait at location" === _pt0 || "rest at home" === _pt0));
      if (_safePark) {
        _c.__opfSX = void 0; _c.__opfST0 = void 0; _c.__opfEP0 = void 0; _c.__opfSLast = _now;
        if ("rest at home" === _pt0 && _c.pathfindingWait) {
          if (!_c.__opfHW0) _c.__opfHW0 = _now;
          if (_now - _c.__opfHW0 > 12000) {
            _c.__opfHW0 = _now;
            try { (0, Z.clearPathfindingWait)(_c); } catch (_hw) {}
            _pl0.timeRemainingIfKnown = 0.2 + Math.random() * 0.5;
          }
        } else { _c.__opfHW0 = void 0; }
        continue;
      }
      _c.__opfHW0 = void 0;
      _visCars.push(_c);
      let _x = ek.getCarX(_rid), _y = ek.getCarY(_rid);
      if (isNaN(_x) || isNaN(_y)) continue;
      if (0 === _c.path.length) {
        // Empty-path on-road / junction-exit / ramp-exit zombie: track continuously.
        if (void 0 === _c.__opfEP0) _c.__opfEP0 = _now;
        _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _c.__opfEP0;
      } else {
        _c.__opfEP0 = void 0;
        if (void 0 === _c.__opfSX) {
          _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _now;
        } else {
          let _dx = _x - _c.__opfSX, _dy = _y - _c.__opfSY;
          if (_dx * _dx + _dy * _dy > 25) {
            _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _now;
          } else if (void 0 !== _c.__opfSLast && _now - _c.__opfSLast > 15000) {
            _c.__opfST0 = _now;
          }
        }
      }
      _c.__opfSLast = _now;
      let _ms = _now - (_c.__opfST0 || _now);
      _c.__opfSMs = _ms;
      if (_ms >= 5000) _s5Now++;
      if (_ms >= 5000 && _homes < 6 && _now >= (_c.__opfSRetry || 0)) {
        if (_st.tlb(_c, _now)) {
          _c.__opfSRetry = _now + 2000;
        } else {
          _homes++;
          _c.__opfSRetry = _now + 3000;
          let _ok = false;
          try { _ok = tt(_rid, _c, ec, ek, N.TeleportHomeReason.PARKING_DEADLOCK); } catch (_te) { _ok = false; }
          if (_ok) {
            _st.hOk++;
            _c.__opfSX = void 0; _c.__opfST0 = void 0; _c.__opfSRetry = void 0;
          } else {
            _st.hFail++;
            try { if (_c.pathfindingWait) (0, Z.clearPathfindingWait)(_c); } catch (_ce1) {}
            try { (0, Z.clearReroute)(_c); } catch (_ce2) {}
          }
        }
      }
    }
    // Phase 2 (Rule 2 pass-over): evaluated AFTER this batch is collected so
    // pair matching is independent of cursor visitation order.
    if (_visCars.length > 1 && _now - _st.lastHopAt > 600) {
      for (let _ia = 0; _ia < _visCars.length; _ia++) {
        if (performance.now() - _b0 > 2.5) break;
        if (_st.lastHopAt === _now || _now - _st.lastHopAt < 600) break;
        let _ca = _visCars[_ia];
        if (!(_ca.__opfSMs >= 1500 && _ca.__opfSMs < 5000) || _now < (_ca.__opfHopCd || 0)) continue;
        if (_st.tlb(_ca, _now)) continue;
        let _aid = _ca.residentId;
        let _x = ek.getCarX(_aid), _y = ek.getCarY(_aid);
        let _h0 = _ca.path.get(0), _dirx = _h0 ? _h0.x - _x : 0, _diry = _h0 ? _h0.y - _y : 0;
        let _dl = Math.sqrt(_dirx * _dirx + _diry * _diry);
        if (_dl < 0.5) { let _ha = ek.getCarA(_aid) || 0; _dirx = Math.cos(_ha); _diry = Math.sin(_ha); }
        else { _dirx /= _dl; _diry /= _dl; }
        for (let _j = 0; _j < _visCars.length; _j++) {
          let _b = _visCars[_j];
          if (_b === _ca) continue;
          if (_now - (_b.__opfST0 || _now) < 2500) continue;
          let _bid = _b.residentId;
          if (ek.getSpeed(_bid) >= 0.1) continue;
          let _bx = ek.getCarX(_bid), _by = ek.getCarY(_bid), _bdx = _bx - _x, _bdy = _by - _y, _d2 = _bdx * _bdx + _bdy * _bdy;
          if (_d2 > 900 || _d2 < 1) continue;
          if (_bdx * _dirx + _bdy * _diry <= 0) continue;
          if (_st.tlb(_b, _now)) continue;
          let _pt = null, _lim = Math.min(40, _ca.path.length);
          for (let _k = 0; _k < _lim; _k++) {
            let _p = _ca.path.get(_k);
            if (void 0 === _p.equivalentLanePointLaneSectionId || void 0 === _p.equivalentLanePointPointIndex) continue;
            let _ex = _p.x - _bx, _ey = _p.y - _by, _ux = _p.x - _x, _uy = _p.y - _y;
            if (_ex * _ex + _ey * _ey >= 144 && _ux * _ux + _uy * _uy <= 3600 && _ux * _bdx + _uy * _bdy > 0) { _pt = _p; break; }
          }
          if (!_pt) continue;
          let _loc = { laneSectionId: _pt.equivalentLanePointLaneSectionId, pointIndex: _pt.equivalentLanePointPointIndex };
          _st.lastHopAt = _now;
          _ca.__opfHopCd = _now + 12000;
          ek.setCarX(_aid, _pt.x);
          ek.setCarY(_aid, _pt.y);
          if (void 0 !== _pt.a) ek.setCarA(_aid, _pt.a);
          try { eT.resetPathAndExtendAfterRouteFix(_aid, _loc, function () {}, false); } catch (_re) {}
          _st.hop++;
          _ca.__opfSX = void 0; _ca.__opfST0 = void 0;
          break;
        }
      }
    }
    if (_now - _st.lastLog > 4000) {
      _st.lastLog = _now;
      try {
        self.postMessage({ type: "worker-msg-slow", mt: "diag runs=" + _st.runs + " hOk=" + _st.hOk + " hFail=" + _st.hFail + " hop=" + _st.hop + " s5=" + _s5Now, el: 0 });
      } catch (_le) {}
    }
  }
} catch (_se) {}
"""

# v2.38.4 user request: replace 5s teleport-home with forward hops inside the 5s window.
STUCK_STEP_JS = r"""
try {
  let _st = globalThis.__opfStuckState;
  if (!_st) {
    _st = globalThis.__opfStuckState = { cur: 0, runs: 0, hOk: 0, hFail: 0, hop: 0, pfC: 0, tokens: 6, lastTok: performance.now(), lastLog: performance.now(), tlb: null };
  }
  if (!_st.tlb) {
    _st.tlb = function (car, now) {
      if (now - (car.__opfSTlbAt || 0) < 1000) return car.__opfSTlbV;
      let _v = false;
      try {
        if (car && car.path && car.path.length > 0) {
          let _lim = Math.min(80, car.path.length);
          for (let _r = 0; _r < _lim; _r++) {
            let _pt = car.path.get(_r);
            if (!_pt || null == _pt.crossableId) continue;
            let _cid = _pt.crossableId, _it = ec.intersections[_cid];
            if (!_it || !_it.phaseIds || !_it.phaseIds.length || !_it.phases) continue;
            let _cm = false;
            try { _cm = eT.carHasCommittedToIntersectionCrossing(car, _cid); } catch (_ce) {}
            if (_cm) continue;
            let _src = void 0 !== _pt.comingFromId ? _pt.comingFromId : _pt.enteringJunctionLaneSectionId;
            if (void 0 === _src && car.crossableLockSet) {
              let _es = car.crossableLockSet.entries;
              for (let _k = 0; _es && _k < _es.length; _k++) {
                if (_es[_k].crossableId === _cid && void 0 !== _es[_k].comingFromId) { _src = _es[_k].comingFromId; break; }
              }
            }
            if (void 0 === _src) continue;
            let _ph = _it.phases[eT.intersectionMetadata.getCurrentPhaseId(_it.id)];
            if (!_ph || !_ph.laneEndsWithGreenLight || !_ph.laneEndsWithGreenLight.includes(_src)) { _v = true; break; }
          }
        }
      } catch (_e) { _v = false; }
      car.__opfSTlbAt = now;
      car.__opfSTlbV = _v;
      return _v;
    };
  }
  let _now = performance.now(), _b0 = _now, _n = ef.length;
  let _dtTok = Math.max(0, _now - (_st.lastTok || _now));
  _st.lastTok = _now;
  _st.tokens = Math.min(6, (_st.tokens || 0) + _dtTok * 0.008);
  let _doHop = (car, minAhead) => {
    let _pth = car.path, _len = _pth ? _pth.length : 0;
    if (_len <= 0) return false;
    let _rid = car.residentId, _cx = ek.getCarX(_rid), _cy = ek.getCarY(_rid);
    let _pt = null, _scan = Math.min(28, _len);
    for (let _k = 0; _k < _scan; _k++) {
      let _p = _pth.get(_k);
      if (!_p || void 0 === _p.equivalentLanePointLaneSectionId || void 0 === _p.equivalentLanePointPointIndex) continue;
      let _dx = _p.x - _cx, _dy = _p.y - _cy, _d2 = _dx * _dx + _dy * _dy;
      if (_d2 >= minAhead * minAhead && _d2 <= 3600) { _pt = _p; break; }
      if (_d2 >= 9 && !_pt) _pt = _p;
    }
    if (!_pt) {
      let _p0 = _pth.get(0);
      if (_p0 && void 0 !== _p0.equivalentLanePointLaneSectionId && void 0 !== _p0.equivalentLanePointPointIndex) _pt = _p0;
    }
    if (!_pt) return false;
    let _loc = { laneSectionId: _pt.equivalentLanePointLaneSectionId, pointIndex: _pt.equivalentLanePointPointIndex };
    ek.setCarX(_rid, _pt.x);
    ek.setCarY(_rid, _pt.y);
    if (void 0 !== _pt.a) ek.setCarA(_rid, _pt.a);
    car.stoppedTime = 0;
    try { (0, Z.clearPathfindingWait)(car); } catch (_cw) {}
    try { if (car.reroute) (0, Z.clearReroute)(car); } catch (_cr) {}
    try { eT.resetPathAndExtendAfterRouteFix(_rid, _loc, function () {}, false); } catch (_rf) {}
    car.__opfSX = _pt.x; car.__opfSY = _pt.y; car.__opfST0 = performance.now(); car.__opfEP0 = void 0;
    _st.hop++;
    return true;
  };
  if (_n > 0) {
    _st.runs++;
    let _homes = 0, _s5Now = 0;
    for (let _it = 0; _it < 64; _it++) {
      if (_it > 0 && (_it & 3) === 0 && performance.now() - _b0 > 2) break;
      let _c = ef[_st.cur];
      _st.cur = (_st.cur + 1) % _n;
      if (!_c) continue;
      let _rid = _c.residentId;
      let _pl0 = _c.carPlan && _c.carPlan[0], _pt0 = _pl0 ? _pl0.type : "";
      let _gar = ek.getParkedInGarageBuildingId(_rid), _psl = ek.getParkedInParkingSpaceLocator(_rid);
      let _safePark = !!_gar || (!!_psl && 0 === _c.path.length && ("wait at location" === _pt0 || "rest at home" === _pt0));
      if (_safePark) {
        _c.__opfSX = void 0; _c.__opfST0 = void 0; _c.__opfEP0 = void 0; _c.__opfSLast = _now; _c.__opfPfKey = 0;
        if ("rest at home" === _pt0 && _c.pathfindingWait) {
          if (!_c.__opfHW0) _c.__opfHW0 = _now;
          if (_now - _c.__opfHW0 > 12000) {
            _c.__opfHW0 = _now;
            try { (0, Z.clearPathfindingWait)(_c); } catch (_hw) {}
            _pl0.timeRemainingIfKnown = 0.2 + Math.random() * 0.5;
          }
        } else { _c.__opfHW0 = void 0; }
        continue;
      }
      _c.__opfHW0 = void 0;
      // Clear stale on-road pathfindingWait (>2.5s) so cars with a valid path keep moving instead of parking mid-lane.
      if (_c.pathfindingWait) {
        let _wk = _c.pathfindingWait.requestId;
        if (_c.__opfPfKey !== _wk) { _c.__opfPfKey = _wk; _c.__opfPfT0 = _now; }
        else if (_c.path.length > 0 && _now - (_c.__opfPfT0 || _now) > 2500) {
          try { (0, Z.clearPathfindingWait)(_c); } catch (_pw) {}
          _st.pfC++; _c.__opfPfT0 = _now;
        }
      } else { _c.__opfPfKey = 0; }

      let _x = ek.getCarX(_rid), _y = ek.getCarY(_rid);
      if (isNaN(_x) || isNaN(_y)) continue;
      if (0 === _c.path.length) {
        if (void 0 === _c.__opfEP0) _c.__opfEP0 = _now;
        _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _c.__opfEP0;
      } else {
        _c.__opfEP0 = void 0;
        if (void 0 === _c.__opfSX) { _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _now; }
        else {
          let _dx = _x - _c.__opfSX, _dy = _y - _c.__opfSY;
          if (_dx * _dx + _dy * _dy > 25) { _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _now; }
          else if (void 0 !== _c.__opfSLast && _now - _c.__opfSLast > 15000) { _c.__opfST0 = _now; }
        }
      }
      _c.__opfSLast = _now;
      let _ms = _now - (_c.__opfST0 || _now);
      if (_ms >= 5000) _s5Now++;

      if (_ms >= 5000 && _now >= (_c.__opfSRetry || 0)) {
        if (!_st.tlb(_c, _now)) {
          if (_c.path.length === 0) {
            if (_homes < 3) {
              _homes++;
              _c.__opfSRetry = _now + 3000;
              let _ok = false;
              try { _ok = tt(_rid, _c, ec, ek, N.TeleportHomeReason.PARKING_DEADLOCK); } catch (_te) { _ok = false; }
              if (_ok) { _st.hOk++; _c.__opfSX = void 0; _c.__opfST0 = void 0; _c.__opfEP0 = void 0; _c.__opfSRetry = void 0; }
            }
          } else if (_st.tokens >= 1) {
            // Still stuck after hops inside the 5s window: bigger forward hop, never send a path-having car home.
            _st.tokens -= 1;
            _c.__opfSRetry = _now + 1800;
            if (!_doHop(_c, 24)) { _c.__opfST0 = _now; }
          }
        }
      } else if (_ms >= 1500 && _ms < 5000 && _now >= (_c.__opfHopNext || 0) && _c.path.length >= 2) {
        // Inside the 5s window: try hopping forward a segment along own path (at ~1.5s, ~3.1s, ~4.7s).
        if (_st.tokens >= 1 && !_st.tlb(_c, _now)) {
          _st.tokens -= 1;
          _c.__opfHopNext = _now + 1600;
          if (!_doHop(_c, 16)) { _c.__opfHopNext = _now + 800; }
        }
      }
    }
    if (_now - _st.lastLog > 4000) {
      _st.lastLog = _now;
      try {
        self.postMessage({ type: "worker-msg-slow", mt: "diag runs=" + _st.runs + " hops=" + _st.hop + " pfC=" + _st.pfC + " home=" + _st.hOk + " hFail=" + _st.hFail + " s5=" + _s5Now, el: 0 });
      } catch (_le) {}
    }
  }
} catch (_se) {}
"""

# Final v2.38.4 car-worker stuck step: zero home-teleports for on-road cars; forward hops
# and in-place repair re-planning for empty-path cars; keep in-flight replies valid.
STUCK_STEP_JS = r"""
try {
  let _st = globalThis.__opfStuckState;
  if (!_st) {
    _st = globalThis.__opfStuckState = { cur: 0, runs: 0, hop: 0, rePlan: 0, tokens: 4, lastTok: performance.now(), lastEmptyReq: 0, lastLog: performance.now(), tlb: null };
  }
  if (!_st.tlb) {
    _st.tlb = function (car, now) {
      if (now - (car.__opfSTlbAt || 0) < 1000) return car.__opfSTlbV;
      let _v = false;
      try {
        if (car && car.path && car.path.length > 0) {
          let _lim = Math.min(80, car.path.length);
          for (let _r = 0; _r < _lim; _r++) {
            let _pt = car.path.get(_r);
            if (!_pt || null == _pt.crossableId) continue;
            let _cid = _pt.crossableId, _it = ec.intersections[_cid];
            if (!_it || !_it.phaseIds || !_it.phaseIds.length || !_it.phases) continue;
            let _cm = false;
            try { _cm = eT.carHasCommittedToIntersectionCrossing(car, _cid); } catch (_ce) {}
            if (_cm) continue;
            let _src = void 0 !== _pt.comingFromId ? _pt.comingFromId : _pt.enteringJunctionLaneSectionId;
            if (void 0 === _src && car.crossableLockSet) {
              let _es = car.crossableLockSet.entries;
              for (let _k = 0; _es && _k < _es.length; _k++) {
                if (_es[_k].crossableId === _cid && void 0 !== _es[_k].comingFromId) { _src = _es[_k].comingFromId; break; }
              }
            }
            if (void 0 === _src) continue;
            let _ph = _it.phases[eT.intersectionMetadata.getCurrentPhaseId(_it.id)];
            if (!_ph || !_ph.laneEndsWithGreenLight) continue;
            if (!_ph.laneEndsWithGreenLight.includes(_src)) { _v = true; break; }
          }
        }
      } catch (_e) { _v = false; }
      car.__opfSTlbAt = now;
      car.__opfSTlbV = _v;
      return _v;
    };
  }
  let _now = performance.now(), _b0 = _now, _n = ef.length;
  let _dtTok = Math.max(0, _now - (_st.lastTok || _now));
  _st.lastTok = _now;
  _st.tokens = Math.min(4, (_st.tokens || 0) + _dtTok * 0.004);
  let _doHop = (car, minAhead) => {
    let _pth = car.path, _len = _pth ? _pth.length : 0;
    if (_len <= 0) return false;
    let _rid = car.residentId, _cx = ek.getCarX(_rid), _cy = ek.getCarY(_rid);
    let _pt = null, _scan = Math.min(28, _len);
    for (let _k = 0; _k < _scan; _k++) {
      let _p = _pth.get(_k);
      if (!_p || void 0 === _p.equivalentLanePointLaneSectionId || void 0 === _p.equivalentLanePointPointIndex) continue;
      let _dx = _p.x - _cx, _dy = _p.y - _cy, _d2 = _dx * _dx + _dy * _dy;
      if (_d2 >= minAhead * minAhead && _d2 <= 3600) { _pt = _p; break; }
      if (_d2 >= 9 && !_pt) _pt = _p;
    }
    if (!_pt) {
      let _p0 = _pth.get(0);
      if (_p0 && void 0 !== _p0.equivalentLanePointLaneSectionId && void 0 !== _p0.equivalentLanePointPointIndex) _pt = _p0;
    }
    if (!_pt) return false;
    let _loc = { laneSectionId: _pt.equivalentLanePointLaneSectionId, pointIndex: _pt.equivalentLanePointPointIndex };
    ek.setCarX(_rid, _pt.x);
    ek.setCarY(_rid, _pt.y);
    if (void 0 !== _pt.a) ek.setCarA(_rid, _pt.a);
    car.stoppedTime = 0;
    try { eT.resetPathAndExtendAfterRouteFix(_rid, _loc, function () {}, false); } catch (_rf) {}
    car.__opfSX = _pt.x; car.__opfSY = _pt.y; car.__opfST0 = performance.now(); car.__opfEP0 = void 0;
    _st.hop++;
    return true;
  };
  if (_n > 0) {
    _st.runs++;
    let _s5Now = 0;
    for (let _it = 0; _it < 64; _it++) {
      if (_it > 0 && (_it & 3) === 0 && performance.now() - _b0 > 2) break;
      let _c = ef[_st.cur];
      _st.cur = (_st.cur + 1) % _n;
      if (!_c) continue;
      let _rid = _c.residentId;
      let _pl0 = _c.carPlan && _c.carPlan[0], _pt0 = _pl0 ? _pl0.type : "";
      let _gar = ek.getParkedInGarageBuildingId(_rid), _psl = ek.getParkedInParkingSpaceLocator(_rid);
      let _safePark = !!_gar || (!!_psl && 0 === _c.path.length && ("wait at location" === _pt0 || "rest at home" === _pt0));
      if (_safePark) {
        _c.__opfSX = void 0; _c.__opfST0 = void 0; _c.__opfEP0 = void 0; _c.__opfSLast = _now;
        if ("rest at home" === _pt0 && _c.pathfindingWait) {
          if (!_c.__opfHW0) _c.__opfHW0 = _now;
          if (_now - _c.__opfHW0 > 12000) {
            _c.__opfHW0 = _now;
            try { (0, Z.clearPathfindingWait)(_c); } catch (_hw) {}
            _pl0.timeRemainingIfKnown = 0.2 + Math.random() * 0.5;
          }
        } else { _c.__opfHW0 = void 0; }
        continue;
      }
      _c.__opfHW0 = void 0;
      // Keep last on-road lane locator for in-place repair if path later runs dry.
      if (_c.path.length > 0) {
        let _p0 = _c.path.get(0);
        if (_p0 && void 0 !== _p0.equivalentLanePointLaneSectionId && void 0 !== _p0.equivalentLanePointPointIndex) {
          _c.__opfLastLoc = { laneSectionId: _p0.equivalentLanePointLaneSectionId, pointIndex: _p0.equivalentLanePointPointIndex };
        }
      }
      let _x = ek.getCarX(_rid), _y = ek.getCarY(_rid);
      if (isNaN(_x) || isNaN(_y)) continue;
      if (0 === _c.path.length) {
        if (void 0 === _c.__opfEP0) _c.__opfEP0 = _now;
        _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _c.__opfEP0;
      } else {
        _c.__opfEP0 = void 0;
        if (void 0 === _c.__opfSX) { _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _now; }
        else {
          let _dx = _x - _c.__opfSX, _dy = _y - _c.__opfSY;
          if (_dx * _dx + _dy * _dy > 25) { _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _now; }
          else if (void 0 !== _c.__opfSLast && _now - _c.__opfSLast > 15000) { _c.__opfST0 = _now; }
        }
      }
      _c.__opfSLast = _now;
      let _ms = _now - (_c.__opfST0 || _now);
      if (_ms >= 5000) _s5Now++;

      if (_c.path.length === 0) {
        // Empty-path on-road car: re-plan route IN PLACE (never teleport home).
        if (_ms >= 5000 && _now - _st.lastEmptyReq > 1200 && _now >= (_c.__opfReplanAt || 0) && !_c.pathfindingWait && _c.__opfLastLoc) {
          let _dest = "travel to location" === _pt0 && _pl0.destinationBuildingId !== undefined ? _pl0.destinationBuildingId : _c.homeBuildingId;
          if (void 0 !== _dest && null !== _dest) {
            _st.lastEmptyReq = _now;
            _c.__opfReplanAt = _now + 12000;
            _c.__opfEP0 = _now;
            try { (0, Z.requestPlanJourney)(_c, { type: "lane point", locator: _c.__opfLastLoc }, _dest, "repair", { currentLanePointLocator: _c.__opfLastLoc }); _st.rePlan++; } catch (_rp) {}
          }
        }
      } else if (_now >= (_c.__opfSRetry || 0)) {
        if (_ms >= 5000) {
          if (_st.tokens >= 1 && !_st.tlb(_c, _now)) {
            _st.tokens -= 1;
            _c.__opfSRetry = _now + 1800;
            if (!_doHop(_c, 24)) _c.__opfST0 = _now;
          } else if (_st.tokens >= 1 && _ms >= 20000) {
            _st.tokens -= 1;
            _c.__opfSRetry = _now + 2500;
            if (!_doHop(_c, 24)) _c.__opfST0 = _now;
          } else if (_st.tokens < 1) { _c.__opfSRetry = _now + 500; }
        } else if (_ms >= 1800 && _now >= (_c.__opfHopNext || 0) && _c.path.length >= 2) {
          if (_st.tokens >= 1 && !_st.tlb(_c, _now)) {
            _st.tokens -= 1;
            _c.__opfHopNext = _now + 1700;
            if (!_doHop(_c, 16)) _c.__opfHopNext = _now + 800;
          } else { _c.__opfHopNext = _now + 300; }
        }
      }
    }
    if (_now - _st.lastLog > 4000) {
      _st.lastLog = _now;
      try {
        self.postMessage({ type: "worker-msg-slow", mt: "diag runs=" + _st.runs + " hops=" + _st.hop + " rePlan=" + _st.rePlan + " s5=" + _s5Now, el: 0 });
      } catch (_le) {}
    }
  }
} catch (_se) {}
"""

INS_NEW = '}catch(e){tm(t,"stranded-route-repair",e)}}' + STUCK_STEP_JS + '_n1=performance.now();'


PF_PATH = "dist/pathfinding-worker.5992fecf.js"

# --- Wide destination fallback inside 7GIKe (reuses its planJourney `en`) ---
PF_EXPORT_OLD = 'e(t.exports,"planJourney",()=>en),'
PF_EXPORT_NEW = 'e(t.exports,"planJourney",()=>en),e(t.exports,"optifineWidePick",()=>_wp),'

PF_DEF_OLD = 'V=(e,t,n,i,r,o,a,s)=>Y(e,(0,d.getExitGarageNodes)(e,t),n,i,r,o,a,s),q=(e,t,n,i,r,o,a)=>'

WP_JS = r"""
_wp = (_road, _msg, _gt, _ls, _cm, _vm, _gen) => {
  let _t0 = performance.now();
  try {
    let _homeId = _msg.homeBuildingId;
    let _starts = [];
    try {
      let _exNodes = null;
      if (_msg.pickKind === "nearbyVisitorFromSpace" && _msg.parkedLocator !== undefined) {
        _exNodes = l("gKom7").getExitParkingSpaceNodes(_road, _msg.parkedLocator);
      } else if (_homeId !== undefined && _homeId !== null) {
        _exNodes = l("gKom7").getExitGarageNodes(_road, _homeId);
      }
      if (_exNodes) {
        for (let _e = 0; _e < _exNodes.length && _starts.length < 4; _e++) {
          let _nds = _exNodes[_e] && _exNodes[_e].lanePointLocators;
          if (_nds && _nds[0] && _road.laneSections[_nds[0].laneSectionId]) {
            _starts.push({ type: "lane point", locator: { laneSectionId: _nds[0].laneSectionId, pointIndex: _nds[0].pointIndex } });
          }
        }
      }
    } catch (_se) {}
    if (!_starts.length) return null;

    let _pool = globalThis.__opfWidePool;
    if (!_pool || _pool.g !== _gen || _pool.b !== _road.buildings) {
      _pool = { g: _gen, b: _road.buildings, malls: [], works: [], other: [] };
      try {
        let _defs = l("aS4Aq"), _fp = l("7ctnM"), _hvn = l("6hect");
        for (let _k in _road.buildings) {
          let _id = Number(_k);
          if (isNaN(_id) || (_homeId !== undefined && _id === _homeId)) continue;
          let _bd = _road.buildings[_k];
          if (!_bd || !_bd.footprint || !_fp.isFootprintValid(_bd.footprint)) continue;
          let _def = _defs.getBuildingDefinition(_bd.type);
          if (!_def) continue;
          let _hasPark = (_def.parkingSpaces && _def.parkingSpaces.length > 0) || _def.parkingGarageEntrance !== undefined;
          if (!_hasPark) continue;
          let _it = { id: _id, x: _bd.footprint.centerX || 0, y: _bd.footprint.centerY || 0 };
          let _cat = _def.buildingCategory;
          if (_cat === "commercial") _pool.malls.push(_it);
          else if (_cat === "office" || _cat === "industrial") _pool.works.push(_it);
          else if (_hvn.buildingHasGetVisitedNeed && _hvn.buildingHasGetVisitedNeed(_bd.type)) _pool.other.push(_it);
        }
      } catch (_pe) {}
      globalThis.__opfWidePool = _pool;
    }

    let _shuf = arr => {
      let _r = arr.slice();
      for (let _i = _r.length - 1; _i > 0; _i--) {
        let _j = Math.floor(Math.random() * (_i + 1)), _tmp = _r[_i];
        _r[_i] = _r[_j]; _r[_j] = _tmp;
      }
      return _r;
    };
    let _cap = bid => {
      try { return l("fHkbl").getAvailableIncomingVisitorCapacity(_road, bid, _vm); } catch (_ce) { return 1; }
    };
    let _reach = bid => {
      for (let _s = 0; _s < _starts.length && _s < 2; _s++) {
        try {
          let _pl = en(_road, _starts[_s], bid, _gt, _ls, _cm, false);
          if (_pl && _pl.route && _pl.route.length > 0) return true;
        } catch (_re) {}
      }
      return false;
    };

    // Tier 1+2: full-map malls (commercial) and workplaces (office/industrial) with free capacity.
    let _mS = _shuf(_pool.malls).slice(0, 28), _wS = _shuf(_pool.works).slice(0, 22), _mix = [], _mi = 0, _wi = 0;
    while (_mix.length < 50 && (_mi < _mS.length || _wi < _wS.length)) {
      if (_mi < _mS.length) _mix.push(_mS[_mi++].id);
      if (_wi < _wS.length) _mix.push(_wS[_wi++].id);
    }
    for (let _i = 0; _i < _mix.length; _i++) {
      if (_i > 0 && performance.now() - _t0 > 22) break;
      let _bid = _mix[_i];
      if (_cap(_bid) <= 0) continue;
      if (_reach(_bid)) return { buildingId: _bid, mode: "wide" };
    }

    // Tier 3: loop-drive and come back home ("绕一圈回家") - nearest reachable loop buildings first.
    let _homeB = homeIdOk(_homeId, _road);
    let _hx = _homeB && _homeB.footprint ? (_homeB.footprint.centerX || 0) : 0;
    let _hy = _homeB && _homeB.footprint ? (_homeB.footprint.centerY || 0) : 0;
    let _oth = _shuf(_pool.other.concat(_pool.malls)).slice(0, 40);
    if (_homeB && _homeB.footprint) {
      _oth.sort((a, b) => ((a.x - _hx) * (a.x - _hx) + (a.y - _hy) * (a.y - _hy)) - ((b.x - _hx) * (b.x - _hx) + (b.y - _hy) * (b.y - _hy)));
    }
    for (let _pass = 0; _pass < 2; _pass++) {
      for (let _i = 0; _i < Math.min(_oth.length, 10); _i++) {
        if (performance.now() - _t0 > 38) return null;
        let _bid = _oth[_i].id;
        if (_pass === 0 && _cap(_bid) <= 0) continue;
        if (_reach(_bid)) return { buildingId: _bid, mode: "loop" };
      }
    }
    return null;
  } catch (_err) {
    return null;
  }
},
"""

WP_JS = WP_JS.replace("homeIdOk(_homeId, _road)", "(void 0 !== _homeId ? _road.buildings[_homeId] : null)")

# Final v2.38.4 wide pick: PURE in-memory pool sampling (<1ms, ZERO planJourney probes).
WP_JS = r"""
_wp = (_road, _msg, _gt, _ls, _cm, _vm, _gen) => {
  try {
    let _homeId = _msg.homeBuildingId;
    let _pool = globalThis.__opfWidePool;
    if (!_pool || _pool.g !== _gen || _pool.b !== _road.buildings) {
      _pool = { g: _gen, b: _road.buildings, malls: [], works: [], other: [], capFn: l("fHkbl").getAvailableIncomingVisitorCapacity };
      try {
        let _defs = l("aS4Aq"), _fp = l("7ctnM"), _hvn = l("6hect");
        for (let _k in _road.buildings) {
          let _id = Number(_k);
          if (isNaN(_id) || (_homeId !== undefined && _id === _homeId)) continue;
          let _bd = _road.buildings[_k];
          if (!_bd || !_bd.footprint || !_fp.isFootprintValid(_bd.footprint)) continue;
          let _def = _defs.getBuildingDefinition(_bd.type);
          if (!_def) continue;
          let _hasPark = (_def.parkingSpaces && _def.parkingSpaces.length > 0) || _def.parkingGarageEntrance !== undefined;
          if (!_hasPark) continue;
          let _it = { id: _id, x: _bd.footprint.centerX || 0, y: _bd.footprint.centerY || 0 };
          let _cat = _def.buildingCategory;
          if (_cat === "commercial") _pool.malls.push(_it);
          else if (_cat === "office" || _cat === "industrial") _pool.works.push(_it);
          else if (_hvn.buildingHasGetVisitedNeed && _hvn.buildingHasGetVisitedNeed(_bd.type)) _pool.other.push(_it);
        }
      } catch (_pe) {}
      globalThis.__opfWidePool = _pool;
    }
    let _capFn = _pool.capFn;
    let _hasCap = bid => {
      try { return _capFn(_road, bid, _vm) > 0; } catch (_ce) { return true; }
    };
    // Draw random distinct samples from an array without copying the whole array.
    let _sample = (arr, cnt) => {
      let _out = [], _seen = new Set();
      let _tries = 0;
      while (_out.length < cnt && _seen.size < arr.length && _tries < cnt * 3) {
        _tries++;
        let _ix = Math.floor(Math.random() * arr.length);
        if (_seen.has(_ix)) continue;
        _seen.add(_ix); _out.push(arr[_ix]);
      }
      return _out;
    };
    // Nearest-first among sampled citywide malls & workplaces so routes stay short and computable.
    let _homeB0 = void 0 !== _homeId ? _road.buildings[_homeId] : null;
    let _hx0 = _homeB0 && _homeB0.footprint ? (_homeB0.footprint.centerX || 0) : 0;
    let _hy0 = _homeB0 && _homeB0.footprint ? (_homeB0.footprint.centerY || 0) : 0;
    let _mS = _sample(_pool.malls, 32), _wS = _sample(_pool.works, 24);
    let _mix = _mS.concat(_wS);
    _mix.sort((a, b) => ((a.x - _hx0) * (a.x - _hx0) + (a.y - _hy0) * (a.y - _hy0)) - ((b.x - _hx0) * (b.x - _hx0) + (b.y - _hy0) * (b.y - _hy0)));
    for (let _i = 0; _i < _mix.length; _i++) {
      let _bid = _mix[_i].id;
      if (_hasCap(_bid)) return { buildingId: _bid, mode: "wide-near" };
    }
    // Loop-drive fallback ("绕一圈回家"): prefer nearby loop buildings with capacity.
    let _homeB = _homeB0;
    let _hx = _hx0;
    let _hy = _hy0;
    let _cand = _sample(_pool.other.length ? _pool.other : _pool.malls, 24);
    _cand.sort((a, b) => ((a.x - _hx) * (a.x - _hx) + (a.y - _hy) * (a.y - _hy)) - ((b.x - _hx) * (b.x - _hx) + (b.y - _hy) * (b.y - _hy)));
    for (let _i = 0; _i < _cand.length; _i++) {
      if (_hasCap(_cand[_i].id)) return { buildingId: _cand[_i].id, mode: "loop" };
    }
    if (_cand.length > 0) return { buildingId: _cand[0].id, mode: "loop-any" };
    return null;
  } catch (_err) {
    return null;
  }
},
"""

PF_DEF_NEW = PF_DEF_OLD.replace(",q=(e,t,n,i,r,o,a)=>", "," + WP_JS.strip().rstrip(",") + ",q=(e,t,n,i,r,o,a)=>")

K_OLD = (
    'if("nearbyVisitorFromSpace"===t.pickKind){if(void 0===t.parkedLocator||void 0===t.nearbyKind)throw Error("nearbyVisitorFromSpace missing parkedLocator/nearbyKind");'
    'let i=(0,c.pickDestinationNearbyWithIncomingVisitorCapacity)(I,t.parkedLocator,t.nearbyKind,n,y,x,b,"trip");'
    'null===i.buildingId&&A(t,i),e.postMessage({type:"pickDest result",requestId:t.requestId,residentId:t.residentId,worldGeneration:t.worldGeneration,buildingId:i.buildingId,'
    'failureReason:i.failureReason,matchingReachableCount:i.matchingReachableCount,eligibleCount:i.eligibleCount,atCapacityCount:i.atCapacityCount,exitHasNoRoutes:!0===i.exitHasNoRoutes});return}'
    'if("nearbyVisitorFromGarage"===t.pickKind){if(void 0===t.nearbyKind)throw Error("nearbyVisitorFromGarage missing nearbyKind");'
    'let i=(0,c.pickDestinationNearbyWithIncomingVisitorCapacityFromGarage)(I,t.homeBuildingId,t.nearbyKind,n,y,x,b,"trip");'
    'null===i.buildingId&&A(t,i),e.postMessage({type:"pickDest result",requestId:t.requestId,residentId:t.residentId,worldGeneration:t.worldGeneration,buildingId:i.buildingId,'
    'failureReason:i.failureReason,matchingReachableCount:i.matchingReachableCount,eligibleCount:i.eligibleCount,atCapacityCount:i.atCapacityCount,exitHasNoRoutes:!0===i.exitHasNoRoutes});return}'
    'throw Error(`Unknown pickDest kind: ${t.pickKind}`)}'
)

K_NEW = r"""
if ("nearbyVisitorFromSpace" === t.pickKind) {
  if (void 0 === t.parkedLocator || void 0 === t.nearbyKind) throw Error("nearbyVisitorFromSpace missing parkedLocator/nearbyKind");
  let i = (0, c.pickDestinationNearbyWithIncomingVisitorCapacity)(I, t.parkedLocator, t.nearbyKind, n, y, x, b, "trip"), _wide = false;
  if (null === i.buildingId) {
    let _w = (0, c.optifineWidePick)(I, t, n, y, x, b, _);
    if (_w && _w.buildingId) {
      i = { buildingId: _w.buildingId, failureReason: null, matchingReachableCount: i.matchingReachableCount || 1, eligibleCount: 1, atCapacityCount: 0, exitHasNoRoutes: false };
      _wide = true;
    } else { A(t, i); }
  }
  e.postMessage({ type: "pickDest result", requestId: t.requestId, residentId: t.residentId, worldGeneration: t.worldGeneration, buildingId: i.buildingId, failureReason: i.failureReason, matchingReachableCount: i.matchingReachableCount, eligibleCount: i.eligibleCount, atCapacityCount: i.atCapacityCount, exitHasNoRoutes: _wide ? false : !0 === i.exitHasNoRoutes });
  return;
}
if ("nearbyVisitorFromGarage" === t.pickKind) {
  if (void 0 === t.nearbyKind) throw Error("nearbyVisitorFromGarage missing nearbyKind");
  let i = (0, c.pickDestinationNearbyWithIncomingVisitorCapacityFromGarage)(I, t.homeBuildingId, t.nearbyKind, n, y, x, b, "trip"), _wide = false;
  if (null === i.buildingId) {
    let _w = (0, c.optifineWidePick)(I, t, n, y, x, b, _);
    if (_w && _w.buildingId) {
      i = { buildingId: _w.buildingId, failureReason: null, matchingReachableCount: i.matchingReachableCount || 1, eligibleCount: 1, atCapacityCount: 0, exitHasNoRoutes: false };
      _wide = true;
    } else { A(t, i); }
  }
  e.postMessage({ type: "pickDest result", requestId: t.requestId, residentId: t.residentId, worldGeneration: t.worldGeneration, buildingId: i.buildingId, failureReason: i.failureReason, matchingReachableCount: i.matchingReachableCount, eligibleCount: i.eligibleCount, atCapacityCount: i.atCapacityCount, exitHasNoRoutes: _wide ? false : !0 === i.exitHasNoRoutes });
  return;
}
throw Error(`Unknown pickDest kind: ${t.pickKind}`);
}
"""


def v2384_pairs():
    return {
        CW_PATH: [
            (INS_OLD, INS_NEW),
            (WD1_OLD, WD1_NEW),
            (WD2_OLD, WD2_NEW),
            # Keep driving on hard-locked path while pathfinding reply is pending (stop when path <8 pts).
            (
                '(0,Z.carIsWaitingForPathfinding)(e)||null===r||n.length<3||2!==r.lockLevel||t>=32?"stop":"walk"',
                '((0,Z.carIsWaitingForPathfinding)(e)&&n.length<8)||null===r||n.length<3||2!==r.lockLevel||t>=32?"stop":"walk"',
            ),
            # Minimum 3s rest after a failed/budget-cut travelTo route to prevent retry storms.
            (
                'e.carPlan=[{type:"rest at home",timeRemainingIfKnown:a?2:I()}]',
                'e.carPlan=[{type:"rest at home",timeRemainingIfKnown:a?2:Math.max(3,I())}]',
            ),
        ],
        PF_PATH: [
            (PF_EXPORT_OLD, PF_EXPORT_NEW),
            (PF_DEF_OLD, PF_DEF_NEW),
            (K_OLD, K_NEW.strip()),
            # Restore allowed-lane cache capacity (500 caused cache thrashing -> full span BFS per node).
            (
                '(ec!==e.laneSections||ed.size>=500)&&(ed.clear(),ec=e.laneSections);',
                '(ec!==e.laneSections||ed.size>=5e4)&&(ed.clear(),ec=e.laneSections);',
            ),
            # Tighten eh allowed-lane per-request budget from 40ms to 12ms (fallback reuses valid existing allowed lanes).
            (
                'let f=performance.now()-_ehT0>40?',
                'let f=performance.now()-_ehT0>12?',
            ),
            # Clean Dijkstra budget inside `ea` local loop only (finally{Q()} resets all local state; no shared caches).
            (
                'for(;S.getLength()>0;){let t=S.dequeue(),r=y[t];if(void 0!==r&&!0!==x[t]){if(x[t]=!0,et(t,n)){p=en(t);break}w=r,M=t,U.id=t,U.connectionIntoThisNode=_[t],U.lanePointLocators[0]={laneSectionId:v[t],pointIndex:L[t]},Z(e,U,n,i)}}',
                'let _eaT0=performance.now(),_eaN=0;for(;S.getLength()>0;){if((_eaN&511)===0&&(_eaN>=22000||performance.now()-_eaT0>20))break;_eaN++;let t=S.dequeue(),r=y[t];if(void 0!==r&&!0!==x[t]){if(x[t]=!0,et(t,n)){p=en(t);break}w=r,M=t,U.id=t,U.connectionIntoThisNode=_[t],U.lanePointLocators[0]={laneSectionId:v[t],pointIndex:L[t]},Z(e,U,n,i)}}',
            ),
            # Restore direct vanilla port dispatch (bypass v238 custom MessageChannel self-posting queue).
            (
                '_pfP.onmessage=e=>{globalThis.__opfPfQ.push([_pfP,e.data]);if(!globalThis.__opfPfOpen){globalThis.__opfPfOpen=true;globalThis.__opfPfMc.port2.postMessage(0)}},t.start();return}',
                't.onmessage=e=>{w(t,e.data)},t.start();return}',
            ),
        ],
    }
