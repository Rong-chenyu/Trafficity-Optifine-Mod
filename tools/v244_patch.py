# -*- coding: utf-8 -*-
"""v2.44: path cache (方案F) - memoize repeated planJourney results.

Commuting trips repeatedly ask for the same (startLocator, endBuildingId)
route. Each call re-runs the full Dijkstra. This patch caches the final
planJourney result keyed by start+end, invalidated whenever the world's
laneSections object identity changes (same trick as the existing ed/ec cache),
so road edits during play never serve stale routes.

IMPORTANT: this patch must run AFTER v239, which rewrote the `en` body to
release the route's span tree in a try/finally. The anchor below is the
POST-v239 `en` body (it contains `let l,d;try{...}finally{try{k(s.route)}...}`).
The cache lives on globalThis to avoid lexical-binding conflicts inside the
minified module factory.

Safety:
  - Cache only successful results (non-null).
  - Cap at 1500 entries; clear all when exceeded (simple, bounded memory).
  - v239's span-tree release still runs before caching (k(s.route) is kept).
"""

PF_PATH = "dist/pathfinding-worker.5992fecf.js"

# POST-v239 `en` body (v239 changed `let l=...` into `let l,d;try{...}finally{...}`).
EN_OLD = (
    "en=(e,t,n,i,r,o,a=!1)=>{a&&console.log(\"=== PLANJOURNEY (fast) START ===\","
    "{startLocator:t,endBuildingId:n});let s=(0,x.fastPlanJourney)(e,t,n,i,r,o);"
    "if(null===s)return a&&console.log(\"=== PLANJOURNEY (fast) END (null) ===\"),null;"
    "let l,d;try{l=(0,x.addAllowedLanesToFastPlanJourneyResult)(e,s,n,i,r,o),"
    "d=(0,x.toPlanJourneyResult)(l)}finally{try{k(s.route)}catch(_re){}}"
    "return a&&console.log(\"=== PLANJOURNEY (fast) END ===\","
    "{routeLength:d.route.length,costSeconds:d.costSeconds,tokenCount:d.journeyTokens.length}),d}"
)

EN_NEW = (
    "en=(e,t,n,i,r,o,a=!1)=>{"
    "let _pfC=globalThis.__opfPfCache,_pfG=globalThis.__opfPfGen;"
    "if(!_pfC){_pfC=new Map;globalThis.__opfPfCache=_pfC;globalThis.__opfPfGen=null;}"
    "let _gen=e&&e.laneSections;"
    "if(_gen!==globalThis.__opfPfGen){_pfC.clear();globalThis.__opfPfGen=_gen;}"
    "let _k=\"\";"
    "try{"
    "let _lp=t&&(t.lanePointLocators?t.lanePointLocators[0]:(t.locator?t.locator:null));"
    "if(_lp)_k=_lp.laneSectionId+\":\"+_lp.pointIndex+\">\"+n;"
    "}catch(_ke){_k=\"\"}"
    "if(_k){let _hit=_pfC.get(_k);"
    "if(void 0!==_hit)return a&&console.log(\"=== PLANJOURNEY (fast) CACHE HIT ===\"),_hit;}"
    "a&&console.log(\"=== PLANJOURNEY (fast) START ===\",{startLocator:t,endBuildingId:n});"
    "let s=(0,x.fastPlanJourney)(e,t,n,i,r,o);"
    "if(null===s)return a&&console.log(\"=== PLANJOURNEY (fast) END (null) ===\"),null;"
    "let l,d;try{l=(0,x.addAllowedLanesToFastPlanJourneyResult)(e,s,n,i,r,o),"
    "d=(0,x.toPlanJourneyResult)(l)}finally{try{k(s.route)}catch(_re){}}"
    "if(_k&&d&&d.route){"
    "if(_pfC.size>=1500)_pfC.clear();"
    "_pfC.set(_k,d);}"
    "return a&&console.log(\"=== PLANJOURNEY (fast) END ===\","
    "{routeLength:d.route.length,costSeconds:d.costSeconds,tokenCount:d.journeyTokens.length}),d}"
)


def v244_pairs():
    return {
        PF_PATH: [(EN_OLD, EN_NEW)],
    }
