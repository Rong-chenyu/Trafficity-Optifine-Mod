# -*- coding: utf-8 -*-
"""v2.46: trip-start throttle - cap pathfinding request volume at the source.

Root cause (log evidence): pw=246-264, i.e. 246+ of 370 cars waiting for
pathfinding at once. The pathfinding worker processes requests serially; when
the request rate (trip starts x 2 requests: pickDest + planJourney) exceeds
the processing rate, the queue saturates and cars freeze waiting. Budget
tuning (v2.43 8ms) made it worse by causing retry storms; relaxing to 15ms
(v2.44.1) helps but does not bound the request rate.

Fix: feedback control in the car-worker. The frame loop already counts cars
with pathfindingWait for the perf message; we store that count in a global
(__opfPw / __opfCarCount). When a resident's "rest at home" timer expires and
more than 60% of the partition's cars are already waiting for pathfinding,
the resident stays home a little longer (0.1-0.3s) instead of firing a new
pickDest. This throttles new requests while the queue is backed up and lets
it drain; once pw drops below the threshold, trips resume normally. It never
permanently reduces traffic - it only smooths the request rate.
"""

CW_PATH = "dist/car-worker.bc2585ab.js"

# 1) Store the waiting-car count in a global every time the perf message is
#    built (runs ~3x/frame with 370 cars, so the throttle reacts quickly).
#    NOTE: the assignment must live OUTSIDE the postMessage({...}) object
#    literal (a dotted property name is a syntax error), so the anchor starts
#    at the self.postMessage call and the statements are prepended before it.
PERF_OLD = (
    "self.postMessage({type:\"perf\",p1:Math.round(_pt1/_ptn),p2:Math.round(_pt2/_ptn),"
    "p3:Math.round(_pt3/_ptn),p4:Math.round(_pt4/_ptn),total:Math.round(performance.now()-_t0),"
    "c:ef.length,pw:(()=>{let _c=0;for(let _i=0;_i<ef.length;_i++)if(ef[_i]&&ef[_i].pathfindingWait)_c++;return _c})(),"
    "pr:(globalThis.__opfPfReplies||0),tfms:Math.round(globalThis.__opfTfMs||0)});"
)
PERF_NEW = (
    "globalThis.__opfPw=(()=>{let _c=0;for(let _i=0;_i<ef.length;_i++)"
    "if(ef[_i]&&ef[_i].pathfindingWait)_c++;return _c})();"
    "globalThis.__opfCarCount=ef.length;"
    "self.postMessage({type:\"perf\",p1:Math.round(_pt1/_ptn),p2:Math.round(_pt2/_ptn),"
    "p3:Math.round(_pt3/_ptn),p4:Math.round(_pt4/_ptn),total:Math.round(performance.now()-_t0),"
    "c:ef.length,pw:globalThis.__opfPw,"
    "pr:(globalThis.__opfPfReplies||0),tfms:Math.round(globalThis.__opfTfMs||0)});"
)

# 2) Throttle: when a rest timer expires but the pathfinding queue is backed
#    up (>60% of cars waiting), stay home a little longer instead of firing a
#    new pickDest request. The delay is short (0.1-0.3s) so residents still
#    leave home promptly - it only smooths the request rate, never cancels.
REST_OLD = (
    'if("rest at home"===S.type&&null!==S.timeRemainingIfKnown&&'
    "(S.timeRemainingIfKnown-=r,S.timeRemainingIfKnown<=0)){"
)
REST_NEW = (
    'if("rest at home"===S.type&&null!==S.timeRemainingIfKnown&&'
    "(S.timeRemainingIfKnown-=r,S.timeRemainingIfKnown<=0)){"
    "let _pw=globalThis.__opfPw||0,_cc=globalThis.__opfCarCount||1;"
    "if(_pw>_cc*0.6){S.timeRemainingIfKnown=0.1+Math.random()*0.2;return}"
)


def v246_pairs():
    return {
        CW_PATH: [(PERF_OLD, PERF_NEW), (REST_OLD, REST_NEW)],
    }
