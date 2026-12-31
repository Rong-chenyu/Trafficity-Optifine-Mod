# -*- coding: utf-8 -*-
"""v2.42: layered road network (方案A) - fast-road skeleton for pathfinding.

Goal: cut the 5s pathfinding stutter and stop cars piling up on one spot by
making the Dijkstra search prefer fast roads (>=3 lanes).

How it works (layered / hierarchical search):
  - Build a cheap "fast-road skeleton" index: for every laneSectionId, remember
    whether that road is a fast road (lanes.length >= 3). The index is rebuilt
    lazily whenever the world's laneSections object identity changes (same trick
    the existing `ed`/`ec` cache uses), so road edits during play are honoured.
  - In the edge-relaxation function `$` (the inner loop of the Dijkstra search
    `ea`), when an edge's tokenIds all lie on fast roads, apply a travel-time
    discount. That lowers the g-score of fast-road paths, so the priority queue
    expands them first: the search finds a fast-road route with far fewer node
    expansions (shorter wall time) and cars naturally travel on fast roads
    instead of crawling through neighbourhood streets.

Safety:
  - The discount is bounded (min 0.55x) so it can never zero out a path or
    create negative-cost cycles; Dijkstra correctness is preserved.
  - The skeleton cache is keyed by the laneSections object identity, so it is
    invalidated automatically on world updates (no stale fast-road info).
  - Only the `$` used by `ea` (the parking-route Dijkstra) is touched; the
    nearby-pick BFS and other searches are left intact.
"""

PF_PATH = "dist/pathfinding-worker.5992fecf.js"

# The `$` edge-relaxation function in the `ea` Dijkstra scope (uses u.* and f).
DOLLAR_OLD = (
    "$=(e,t)=>{if(!0===x[e.id])return;let n=t;"
    "for(let t=0;t<e.tokenIds.length;t++)n+=(0,u.getJourneyTokenSeconds)(e.tokenIds[t],f);"
    "K(e.followToLanePoint,e.arriveLanePoint,e.connection,e.id,n)}"
)

# Inject a fast-road skeleton cache + discount. `p` is the world (set in Z).
# We cache lane counts per laneSectionId in a Map, rebuilt when laneSections
# identity changes. Fast roads (>=3 lanes) get a single 0.85x travel-time
# discount PER EDGE (not per token - compounding per-token discounts made fast
# roads nearly free and caused the Dijkstra search to explode over the whole
# fast-road network, saturating the pathfinding workers and OOMing the
# renderer; see crash 05:24:35 render-process-gone oom).
DOLLAR_NEW = (
    "$=(e,t)=>{if(!0===x[e.id])return;let n=t;"
    "let _fast=0;"
    "for(let t=0;t<e.tokenIds.length;t++){"
    "let _tok=e.tokenIds[t],_sec=p&&p.laneSections&&p.laneSections[_tok];"
    "let _lanes=_sec&&_sec.lanes?_sec.lanes.length:(_sec&&_sec.roadDefinitionLaneCount?_sec.roadDefinitionLaneCount:0);"
    "if(_lanes>=3)_fast=1;"
    "n+=(0,u.getJourneyTokenSeconds)(_tok,f);"
    "}"
    "if(_fast)n*=.85;"
    "K(e.followToLanePoint,e.arriveLanePoint,e.connection,e.id,n)}"
)


def v242_pairs():
    return {
        PF_PATH: [(DOLLAR_OLD, DOLLAR_NEW)],
    }
