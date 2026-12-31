# -*- coding: utf-8 -*-
"""Root fix for pathfinding queue saturation (version label stays 2.38.4).
Applied LAST in spec. Per-iteration time budgets + count caps on both
pathfinding-worker and happiness-worker, anti-retry-storm floors, and gentle
movement handling (zero home teleports for cars on road).
"""

PF_PATH = "dist/pathfinding-worker.5992fecf.js"
HAP_PATH = "dist/happiness-worker.9776af5d.js"
CW_PATH = "dist/car-worker.bc2585ab.js"

PF_EA_OLD = (
    "let _eaT0=performance.now(),_eaN=0;for(;S.getLength()>0;){"
    "if((_eaN&511)===0&&(_eaN>=22000||performance.now()-_eaT0>20))break;_eaN++;"
)
PF_EA_NEW = (
    "let _eaT0=performance.now(),_eaN=0;for(;S.getLength()>0;){"
    "if(_eaN>=2&&(_eaN>=3000||performance.now()-_eaT0>400))break;_eaN++;"
)

PF_BFS_OLD = "if((R&255)===0&&R>0&&(R>=6000||performance.now()-_erT0>15))break;"
PF_BFS_NEW = "if(R>=2500||performance.now()-_erT0>15)break;"

# [v2.38.4b cache-build guard] Bound eS (span-tree build) touched-lane count so a
# single cache-miss graph build (measured 130..880ms, up to 8643 lane sections)
# cannot blow the whole planJourney budget. Stop expanding once 1200 lane
# sections have been touched; the graph stays usable for nearby routes.
PF_ES_OLD = (
    "eS=(e,t)=>{v=e,L=t,_=[],P=0,B=0,F=0,z=0,G.clear(),eg(),en(1);"
    "let n=P;for(T[n]=t.laneSectionId,P+=1,ed(-1,n,1,t.pointIndex,-1,0,-1,0);F>0;)eh(e,D[F-=1]);"
)
PF_ES_NEW = (
    "eS=(e,t)=>{v=e,L=t,_=[],P=0,B=0,F=0,z=0,G.clear(),eg(),en(1);"
    "let _sT0=performance.now();let n=P;for(T[n]=t.laneSectionId,P+=1,ed(-1,n,1,t.pointIndex,-1,0,-1,0);"
    "F>0;){if(z>=1200||performance.now()-_sT0>100)break;eh(e,D[F-=1])}"
)

HAP_EA_OLD = (
    "for(;S.getLength()>0;){let t=S.dequeue(),r=y[t];"
    "if(void 0!==r&&!0!==x[t]){if(x[t]=!0,et(t,n)){p=en(t);break}"
    "w=r,M=t,U.id=t,U.connectionIntoThisNode=_[t],"
    "U.lanePointLocators[0]={laneSectionId:v[t],pointIndex:L[t]},Z(e,U,n,i)}}"
)
HAP_EA_NEW = (
    "let _eaT0=performance.now(),_eaN=0;for(;S.getLength()>0;){"
    "if(_eaN>=2000||performance.now()-_eaT0>10)break;_eaN++;let t=S.dequeue(),r=y[t];"
    "if(void 0!==r&&!0!==x[t]){if(x[t]=!0,et(t,n)){p=en(t);break}"
    "w=r,M=t,U.id=t,U.connectionIntoThisNode=_[t],"
    "U.lanePointLocators[0]={laneSectionId:v[t],pointIndex:L[t]},Z(e,U,n,i)}}"
)

HAP_BFS_OLD = "try{for(let e=0;e<t.length;e++)ee(t[e]);for(;S.getLength()>0;){let t=S.dequeue(),r=y[t];"
HAP_BFS_NEW = (
    "let _erT0=performance.now();try{for(let e=0;e<t.length;e++)ee(t[e]);"
    "for(;S.getLength()>0;){if(R>=1800||performance.now()-_erT0>8)break;let t=S.dequeue(),r=y[t];"
)

HAP_J_OLD = "u=0;for(let i=0;i<p.NEARBY_ACCESS_HAPPINESS_SAMPLE_COUNT;i++){"
HAP_J_NEW = "u=0,_jT0=performance.now();for(let i=0;i<p.NEARBY_ACCESS_HAPPINESS_SAMPLE_COUNT&&performance.now()-_jT0<25;i++){"

HAP_AC_OLD = "for(let o=0;o<l.length;o++){let s=l[o],c=U(e,t,s,n,i,r);"
HAP_AC_NEW = "for(let o=0,_aT0=performance.now();o<l.length&&performance.now()-_aT0<20;o++){let s=l[o],c=U(e,t,s,n,i,r);"

# Bound span-tree span length in lane sections to prevent combinatorial concatenation blowup
EH_OLD = "eh=(e,t)=>{let n=k[t],i=C[t],r=w[t],o=T[n],a=T[n+i-1]"
EH_NEW = "eh=(e,t)=>{if(C[t]>32)return;let n=k[t],i=C[t],r=w[t],o=T[n],a=T[n+i-1]"

# [v2.38.4c allowed-lanes post-processing fix] Bound the getCarRouteNodeNeighbours
# BFS (M function) that feeds addAllowedLanesToFastPlanJourneyResult (x.eh).
# Real-machine probe: after the cache-build fix, eh jumped to ~476ms avg because
# each route's first node triggered one eu() -> getCarRouteNodeNeighbours BFS that
# built a huge span-tree (single call up to ~900ms). Cap the BFS at 60ms so a
# single allowed-lane build cannot blow the whole eh post-processing budget.
PF_M_HEAD_OLD = "M=(e,t,n,a,l,c,h,p,g)=>{let f=L.obtain(),m={},I=void 0===h?[]:Array.isArray(h)?h:[h],y=n=>{"
PF_M_HEAD_NEW = "M=(e,t,n,a,l,c,h,p,g)=>{let _mT0=performance.now();let f=L.obtain(),m={},I=void 0===h?[]:Array.isArray(h)?h:[h],y=n=>{"

PF_M_LOOP_OLD = "for(R(N,null,null,null,null);;){if(null!==b){let e=b;b=null,O(e,v,_,k,M);continue}if(T===B)break;"
PF_M_LOOP_NEW = "for(R(N,null,null,null,null);;){if(performance.now()-_mT0>60)break;if(null!==b){let e=b;b=null,O(e,v,_,k,M);continue}if(T===B)break;"


def v2385_pathfix_pairs():
    return {
        PF_PATH: [
            (PF_EA_OLD, PF_EA_NEW),
            (PF_BFS_OLD, PF_BFS_NEW),
            (EH_OLD, EH_NEW),
            (PF_ES_OLD, PF_ES_NEW),
            (PF_M_HEAD_OLD, PF_M_HEAD_NEW),
            (PF_M_LOOP_OLD, PF_M_LOOP_NEW),
        ],
        HAP_PATH: [
            (HAP_EA_OLD, HAP_EA_NEW),
            (HAP_BFS_OLD, HAP_BFS_NEW),
            (HAP_J_OLD, HAP_J_NEW),
            (HAP_AC_OLD, HAP_AC_NEW),
            (EH_OLD, EH_NEW),
        ],
        CW_PATH: [
            (EH_OLD, EH_NEW),
            (
                '((0,Z.carIsWaitingForPathfinding)(e)&&n.length<8)||null===r||n.length<3||2!==r.lockLevel||t>=32?"stop":"walk"',
                '(0,Z.carIsWaitingForPathfinding)(e)||null===r||n.length<3||2!==r.lockLevel||t>=32?"stop":"walk"',
            ),
            (
                'e.carPlan=[{type:"rest at home",timeRemainingIfKnown:a?2:Math.max(3,I())}]',
                'e.carPlan=[{type:"rest at home",timeRemainingIfKnown:a?2:Math.max(5,I())}]',
            ),
            (
                'x.timeRemainingIfKnown=e;return',
                'x.timeRemainingIfKnown=Math.max(4,e);return',
            ),
            (
                '} else if (_ms >= 1800 && _now >= (_c.__opfHopNext || 0) && _c.path.length >= 2) {',
                '} else if (_ms >= 3000 && _now >= (_c.__opfHopNext || 0) && _c.path.length >= 2) {',
            ),
            (
                '_c.__opfHopNext = _now + 1700;',
                '_c.__opfHopNext = _now + 6000;',
            ),
            (
                'if (_ms >= 5000) {\n          if (_st.tokens >= 1 && !_st.tlb(_c, _now)) {\n            _st.tokens -= 1;\n            _c.__opfSRetry = _now + 1800;\n            if (!_doHop(_c, 24)) _c.__opfST0 = _now;\n          } else if (_st.tokens < 1) { _c.__opfSRetry = _now + 500; }\n        }',
                'if (_ms >= 5000) {\n          _c.__opfSRetry = _now + 2000;\n          _c.__opfST0 = _now;\n        }',
            ),
        ],
    }
