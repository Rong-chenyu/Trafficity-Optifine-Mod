# -*- coding: utf-8 -*-
"""v2.43: budget-based search (方案B) - cap per-request Dijkstra time.

The parking-route Dijkstra `ea` can expand a huge portion of the road network
for one car (especially long cross-city trips), pegging the pathfinding
workers and causing frame hitches. This patch caps each `ea` search at a
wall-clock budget: once exceeded, the search stops and returns null so the
existing retry/backoff machinery (v238) re-queues it. Search correctness is
unchanged - a path that fits in budget is still optimal.
"""

PF_PATH = "dist/pathfinding-worker.5992fecf.js"

LOOP_OLD = (
    "for(;S.getLength()>0;){let t=S.dequeue(),r=y[t];"
    "if(void 0!==r&&!0!==x[t]){if(x[t]=!0,et(t,n)){p=en(t);break}"
    "w=r,M=t,U.id=t,U.connectionIntoThisNode=_[t],"
    "U.lanePointLocators[0]={laneSectionId:v[t],pointIndex:L[t]},Z(e,U,n,i)}}"
)

# Budget: check every 256 dequeues; if >15ms elapsed, stop expanding.
# 8ms was too aggressive - long trips kept timing out, cars retried, and the
# pathfinding queue stayed saturated (pw=246+), causing "walk one step, stutter
# three". 15ms only intercepts pathological searches.
LOOP_NEW = (
    "let _bT0=performance.now(),_bN=0;"
    "for(;S.getLength()>0;){let t=S.dequeue(),r=y[t];"
    "if(void 0!==r&&!0!==x[t]){if(x[t]=!0,et(t,n)){p=en(t);break}"
    "w=r,M=t,U.id=t,U.connectionIntoThisNode=_[t],"
    "U.lanePointLocators[0]={laneSectionId:v[t],pointIndex:L[t]},Z(e,U,n,i)}"
    "if(++_bN%256===0&&performance.now()-_bT0>15)break}"
)


def v243_pairs():
    return {
        PF_PATH: [(LOOP_OLD, LOOP_NEW)],
    }
