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
      if (ek.getParkedInGarageBuildingId(_rid) || ek.getParkedInParkingSpaceLocator(_rid) || 0 === _c.path.length) {
        _c.__opfSX = void 0;
        _c.__opfST0 = void 0;
        _c.__opfSLast = _now;
        continue;
      }
      _visCars.push(_c);
      let _x = ek.getCarX(_rid), _y = ek.getCarY(_rid);
      if (isNaN(_x) || isNaN(_y)) continue;
      if (void 0 === _c.__opfSX) {
        _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _now;
      } else {
        let _dx = _x - _c.__opfSX, _dy = _y - _c.__opfSY;
        if (_dx * _dx + _dy * _dy > 25) {
          _c.__opfSX = _x; _c.__opfSY = _y; _c.__opfST0 = _now;
        } else if (void 0 !== _c.__opfSLast && _now - _c.__opfSLast > 2000) {
          _c.__opfST0 = _now;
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

INS_NEW = '}catch(e){tm(t,"stranded-route-repair",e)}}' + STUCK_STEP_JS + '_n1=performance.now();'


def v2384_pairs():
    return {
        CW_PATH: [
            (INS_OLD, INS_NEW),
            (WD1_OLD, WD1_NEW),
            (WD2_OLD, WD2_NEW),
        ],
    }
