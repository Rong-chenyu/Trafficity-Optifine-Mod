# -*- coding: utf-8 -*-
"""v2.38: fix pathfinding queue saturation causing residents stuck at home.

Evidence (thread CPU sampling + saved carPlan + code audit):
  - 5 worker threads pegged at ~100% CPU (4000ms CPU in 4000ms wall) while
    car-worker frames take 0-1ms. Pathfinding workers are saturated.
  - nearby pick BFS (er in dWznG) has NO node/time budget and only breaks
    early once >= p matching buildings are found; on neighbourhoods with <p
    nearby candidates it runs a full-map Dijkstra per request.
  - v2.36's 12s pathfindingWait watchdog immediately re-posts pickDest on
    timeout. Pathfinding workers keep computing all stale queued pickDests
    whose requestIds car-workers have already abandoned -> retry storm.
  - Remaining stuck cars show rest timeRemainingIfKnown ~ -0.005 (frozen at
    the value right when pickDest was sent, because pathfindingWait is non-null).

Fixes:
  1. pathfinding-worker: buffer MessagePort car requests and drain via
     MessageChannel in <=8ms slices. Within each batch dedupe pickDest per
     residentId and planJourney per (residentId, endBuildingId) keeping the
     highest requestId; older superseded requests get an immediate cheap
     reply via C() WITHOUT running BFS. Newest messages always get computed.
  2. nearby BFS budget: cap at 15ms or >=6000 visited nodes (checked every
     256 dequeues). On budget exit returns candidates already collected in f
     (existing fallback logic), otherwise normal failure -> quick retry.
  3. car-worker watchdog: timeout 12s -> 20s and backoff 1.5-3.5s random
     instead of immediate 0.5s retry (kills lockstep retry storms).
  4. Telemetry: car-worker periodic perf message adds pw = number of cars in
     partition with pathfindingWait non-null; Router logs pw= in worker-perf.
"""

PF_PATH = "dist/pathfinding-worker.5992fecf.js"
CW_PATH = "dist/car-worker.bc2585ab.js"
RT_PATH = "dist/Router.2fbef894.js"

PF_OLD_PORT = "t.onmessage=e=>{w(t,e.data)},t.start();return}"

PF_NEW_PORT = (
    "let _pfP=t;"
    "if(!globalThis.__opfPfQ){"
    "globalThis.__opfPfQ=[];globalThis.__opfPfPend=[];"
    "globalThis.__opfPfMc=new MessageChannel();globalThis.__opfPfOpen=false;globalThis.__opfPfSkip=0;"
    "globalThis.__opfPfMc.port1.onmessage=()=>{"
    "globalThis.__opfPfOpen=false;"
    "let _batch=globalThis.__opfPfQ.splice(0),_todo=globalThis.__opfPfPend.splice(0),_map={};"
    "for(let _e of _batch){let _d=_e[1],_k=null;"
    'if(_d&&"object"==typeof _d&&"pickDest"===_d.type)_k="p"+_d.residentId;'
    'else if(_d&&"object"==typeof _d&&"planJourney"===_d.type)_k="j"+_d.residentId+"_"+_d.endBuildingId;'
    "if(_k){let _ex=_map[_k];"
    "if(void 0!==_ex){if(_d.requestId>_todo[_ex][1].requestId){"
    "let _old=_todo[_ex];try{C(_old[0],_old[1])}catch(_ce){}globalThis.__opfPfSkip++;_todo[_ex]=_e}"
    "else{try{C(_e[0],_e[1])}catch(_ce2){}globalThis.__opfPfSkip++}}"
    "else{_map[_k]=_todo.length;_todo.push(_e)}}else _todo.push(_e)}"
    "let _t0=performance.now();"
    "for(let _i=0;_i<_todo.length;_i++){if(_i>0&&performance.now()-_t0>8){"
    "globalThis.__opfPfPend=_todo.slice(_i).concat(globalThis.__opfPfPend);break}"
    "try{w(_todo[_i][0],_todo[_i][1])}catch(_we){try{C(_todo[_i][0],_todo[_i][1])}catch(_ce3){}}}"
    "if(globalThis.__opfPfPend.length||globalThis.__opfPfQ.length){"
    "globalThis.__opfPfOpen=true;globalThis.__opfPfMc.port2.postMessage(0)}"
    "};}"
    "_pfP.onmessage=e=>{globalThis.__opfPfQ.push([_pfP,e.data]);"
    "if(!globalThis.__opfPfOpen){globalThis.__opfPfOpen=true;globalThis.__opfPfMc.port2.postMessage(0)}}"
    ",t.start();return}"
)

PF_OLD_BFS = "try{for(let e=0;e<t.length;e++)ee(t[e]);for(;S.getLength()>0;){let t=S.dequeue(),r=y[t];"
PF_NEW_BFS = (
    "let _erT0=performance.now();try{for(let e=0;e<t.length;e++)ee(t[e]);"
    "for(;S.getLength()>0;){"
    "if((R&255)===0&&R>0&&(R>=6000||performance.now()-_erT0>15))break;"
    "let t=S.dequeue(),r=y[t];"
)

# Applied AFTER v236 in spec, so this anchor matches v236's watchdog output:
CW_OLD_WD = (
    'if(performance.now()-(t.__opfWaitStartMs||0)>12000){(0,p.clearPathfindingWait)(t);'
    'let _pl=t.carPlan[0];if(_pl&&"rest at home"===_pl.type)'
    "_pl.timeRemainingIfKnown=Math.min(_pl.timeRemainingIfKnown??0,0.5)}else return;"
)
CW_NEW_WD = (
    'if(performance.now()-(t.__opfWaitStartMs||0)>20000){(0,p.clearPathfindingWait)(t);'
    'let _pl=t.carPlan[0];if(_pl&&"rest at home"===_pl.type)'
    "_pl.timeRemainingIfKnown=1.5+Math.random()*2}else return;"
)

CW_OLD_PERF = (
    "self.postMessage({type:\"perf\",p1:Math.round(_pt1/_ptn),p2:Math.round(_pt2/_ptn),"
    "p3:Math.round(_pt3/_ptn),p4:Math.round(_pt4/_ptn),total:Math.round(performance.now()-_t0)});"
)
CW_NEW_PERF = (
    "self.postMessage({type:\"perf\",p1:Math.round(_pt1/_ptn),p2:Math.round(_pt2/_ptn),"
    "p3:Math.round(_pt3/_ptn),p4:Math.round(_pt4/_ptn),total:Math.round(performance.now()-_t0),"
    "c:ef.length,pw:(()=>{let _c=0;for(let _i=0;_i<ef.length;_i++)if(ef[_i]&&ef[_i].pathfindingWait)_c++;return _c})(),"
    "pr:(globalThis.__opfPfReplies||0),tfms:Math.round(globalThis.__opfTfMs||0),"
    "lanes:Object.keys(ec.laneSections).length,em:em.size,"
    "paths:(()=>{let _p=0;for(let _i=0;_i<ef.length;_i++){let _c=ef[_i];if(_c&&_c.path)_p+=_c.path.length}return _p})(),"
    "pmem:(()=>{try{return performance.memory?Math.round(performance.memory.usedJSHeapSize/1048576):-1}catch(_e){return -1}})()});"
    "globalThis.__opfPfReplies=0;globalThis.__opfTfMs=0;"
)

RT_OLD_PERF = (
    'modLog("worker-perf p1="+e.data.p1+"ms p2="+e.data.p2+"ms p3="+e.data.p3'
    '+"ms p4="+e.data.p4+"ms total="+e.data.total+"ms")'
)
RT_NEW_PERF = (
    'modLog("worker-perf p1="+e.data.p1+"ms p2="+e.data.p2+"ms p3="+e.data.p3'
    '+"ms p4="+e.data.p4+"ms total="+e.data.total+"ms c="+(e.data.c||0)+" pw="+(e.data.pw||0)'
    '+" pr="+(e.data.pr||0)+" tfms="+(e.data.tfms||0)'
    '+" lanes="+(e.data.lanes||0)+" em="+(e.data.em||0)+" paths="+(e.data.paths||0)+" pmem="+(e.data.pmem||-1)+"MB")'
)

CW_OLD_PORT = "e.onmessage=e=>{tf(e.data)}"
CW_NEW_PORT = (
    "e.onmessage=e=>{try{if(e.data&&(\"pickDest result\"===e.data.type||\"planJourney result\"===e.data.type))"
    "globalThis.__opfPfReplies=(globalThis.__opfPfReplies||0)+1}catch(_ce){}"
    "let _tt0=performance.now();try{tf(e.data)}finally{globalThis.__opfTfMs=(globalThis.__opfTfMs||0)+(performance.now()-_tt0)}}"
)

PAIRS = {
    PF_PATH: [(PF_OLD_PORT, PF_NEW_PORT), (PF_OLD_BFS, PF_NEW_BFS)],
    CW_PATH: [(CW_OLD_WD, CW_NEW_WD), (CW_OLD_PERF, CW_NEW_PERF), (CW_OLD_PORT, CW_NEW_PORT)],
    RT_PATH: [(RT_OLD_PERF, RT_NEW_PERF)],
}


def v238_pairs():
    return {k: list(v) for k, v in PAIRS.items()}
