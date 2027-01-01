#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the modded app.asar for Trafficity (Forge-style mod build).

Reads the pristine original app.asar + mod/config.json, applies every patch
(worker counts, timing constants, js-flags, mod bootstrap), verifies each
anchor string is unique, and writes a fresh archive with recomputed SHA256
integrity. The original file is never modified.

Usage:
  python build_modded_asar.py <original.asar> <output.asar> <config.json>
  python build_modded_asar.py --verify-only <asar> <config.json>
"""

import hashlib
import json
import struct
import sys


# ---------------------------------------------------------------------------
# asar read / write (same layout as tools/asar_patch.py)
# ---------------------------------------------------------------------------
def read_header(path):
    with open(path, "rb") as f:
        _const = struct.unpack("<I", f.read(4))[0]
        header_size = struct.unpack("<I", f.read(4))[0]
        _payload = struct.unpack("<I", f.read(4))[0]
        string_size = struct.unpack("<I", f.read(4))[0]
        header_json = f.read(string_size)
    header = json.loads(header_json)
    base = 8 + header_size
    return header, base


def walk(node, prefix=""):
    for name, info in node.get("files", {}).items():
        p = prefix + "/" + name if prefix else name
        if "files" in info:
            yield from walk(info, p)
        else:
            yield (p, info)


def set_file_info(node, path_parts, size, offset, data):
    cur = node
    for part in path_parts[:-1]:
        cur = cur["files"][part]
    cur = cur["files"][path_parts[-1]]
    cur["size"] = size
    cur["offset"] = str(offset)
    block_size = 4194304
    blocks = [
        hashlib.sha256(data[i : i + block_size]).hexdigest()
        for i in range(0, len(data), block_size)
    ]
    cur["integrity"] = {
        "algorithm": "SHA256",
        "hash": hashlib.sha256(data).hexdigest(),
        "blockSize": block_size,
        "blocks": blocks,
    }


def rebuild_asar(src_path, out_path, file_map):
    """file_map: {path_in_asar: bytes} for every file (already patched)."""
    header, base = read_header(src_path)
    files = []
    for p, info in walk(header):
        if "offset" not in info:
            continue
        files.append((p, int(info["size"]), int(info["offset"])))
    files.sort(key=lambda x: x[2])

    out_data = bytearray()
    with open(src_path, "rb") as f:
        for p, size, offset in files:
            data = file_map.get(p)
            if data is None:
                f.seek(base + offset)
                data = f.read(size)
            new_offset = len(out_data)
            set_file_info(header, p.split("/"), len(data), new_offset, data)
            out_data += data

    header_json = json.dumps(header, separators=(",", ":")).encode("utf-8")
    string_size = len(header_json)
    pad = (4 - (string_size % 4)) % 4
    header_size = 8 + string_size + pad

    out = bytearray()
    out += struct.pack("<I", 4)
    out += struct.pack("<I", header_size)
    out += struct.pack("<I", header_size - 4)
    out += struct.pack("<I", string_size)
    out += header_json
    out += b"\x00" * pad
    out += out_data

    with open(out_path, "wb") as f:
        f.write(out)
    return len(out)


# ---------------------------------------------------------------------------
# Patch spec (game version 1.0.0, dist hashes bc2585ab / 2fbef894 / ...)
# ---------------------------------------------------------------------------
def build_patch_spec(cfg):
    wc = cfg.get("workerCounts", {})
    car = int(wc.get("car", 3))
    pathfind = int(wc.get("pathfinding", 2))
    happy = int(wc.get("happiness", 2))

    cw = cfg.get("carWorker", {})
    deadlock = int(cw.get("deadlockCheckIntervalSeconds", 1))
    teleport = int(cw.get("parkingDeadlockTeleportFrames", 250))
    rest_min = int(cw.get("restAtHomeMin", 8))
    rest_max = int(cw.get("restAtHomeMax", 25))
    wait_min = int(cw.get("waitAtDestinationMin", 2))
    wait_max = int(cw.get("waitAtDestinationMax", 8))
    off_floor = float(cw.get("offScreenSpeedFloor", 0.6))
    zone0_floor = float(cw.get("zone0RecoverySpeedFloor", 0.4))

    # v2.18: off-screen cruise speed multiplier (path-teleport feel). Off-screen
    # cars skip the lock-based speed calc and cruise at maxSpeed x this value.
    wvc = cfg.get("workerViewportCulling", {})
    off_cruise = float(wvc.get("offScreenCruiseMult", 1.0))

    # v2.8: traffic-light penalty (routing), highway speed boost, parking relocate
    tl = cfg.get("trafficLight", {})
    tl_enabled = bool(tl.get("enabled", True))
    tl_penalty = float(tl.get("penaltySeconds", 8))

    hw = cfg.get("highway", {})
    hw_enabled = bool(hw.get("enabled", True))
    hw_mult = float(hw.get("speedMult", 1.2))

    pr = cfg.get("parkingRelocate", {})
    pr_enabled = bool(pr.get("enabled", True))

    # v2.9: queue penalty + stuck reroute + wait-for-cycle cap + lane-change freq
    q = cfg.get("queue", {})
    cong_mult = float(q.get("congestionPenaltyMult", 8))
    reroute_stopped = float(q.get("rerouteStoppedSeconds", 6))
    reroute_cooldown = float(q.get("rerouteCooldownSeconds", 30))

    wfc = cfg.get("waitForCycle", {})
    chain = int(wfc.get("maxChainLength", 64))

    lc = cfg.get("laneChange", {})
    lc_mult = float(lc.get("checkIntervalMult", 0.5))

    # v2.10: perf diagnostics (renderer frame gap + worker round-trip)
    pf = cfg.get("perfLog", {})
    pf_enabled = bool(pf.get("enabled", True))
    pf_frame_gap = int(pf.get("frameGapMs", 50))
    pf_worker_gap = int(pf.get("workerGapMs", 30))

    jf = cfg.get("jsFlags", {})
    old_space = int(jf.get("maxOldSpaceSizeMb", 12288))
    semi_space = int(jf.get("maxSemiSpaceSizeMb", 64))
    expose_gc = bool(jf.get("exposeGc", True))

    autosave_ms = int(cfg.get("autosaveIntervalMs", 600000))
    # v2.7: allow disabling autosave entirely (manual save still works).
    # Disabled => set the timer to 24h so the periodic autosave never fires.
    if not bool(cfg.get("autosaveEnabled", True)):
        autosave_ms = 86400000

    # v2.21: road hardening - block road construction while the sim is running.
    # Prevents road edits from bumping pathfindingWorldGeneration during play,
    # which is what triggers the mass route-repair (p1) freeze.
    rh = cfg.get("roadHardening", {})
    rh_enabled = bool(rh.get("enabled", True))
    rh_min_gt = float(rh.get("minGameTime", 30))
    if rh_enabled:
        rh_guard = (
            "try{let _m=window.__TRAFFICITY_MOD_CFG__||{},_ps=e.saveState.pauseStateBuffer[0],_gt=e.saveState.gameTimeBuffer[0];"
            f"if(_ps===0&&_gt>(_m.roadHardeningMinGameTime??{rh_min_gt})&&(_m.roadHardeningEnabled!==false)&&!e.saveState.isTutorialWorld){{"
            'console.warn("[optifine] Road network hardened - pause the game to edit roads.");try{window.trafficityDesktop&&window.trafficityDesktop.modLog&&window.trafficityDesktop.modLog("road-hardened-blocked gt="+Math.round(_gt))}catch(_e2){}return null}}catch(_e){}'
        )
    else:
        rh_guard = ""

    worker_counts_new = f"let i={car},r={pathfind},o={happy}"
    rest_new = (
        f"let i={rest_min},r={rest_max},o={wait_min},a={wait_max};globalThis.__optifineRestUpd=(x,y,z,w)=>{{i=x;r=y;o=z;a=w}};let s="
    )

    js_flags = f"--max-old-space-size={old_space} --max-semi-space-size={semi_space}"
    if expose_gc:
        js_flags += " --expose-gc"

    main_bootstrap = (
        "configurePathsEarly();\n"
        "// [Trafficity Optifine Mod] js-flags + external mod loader (modded asar only)\n"
        "{\n"
        '    try { app.commandLine.appendSwitch("remote-debugging-port", "9333"); app.commandLine.appendSwitch("remote-allow-origins", "*"); } catch (e) {}\n'
        '    const _existingJsFlags = app.commandLine.getSwitchValue("js-flags") || "";\n'
        '    const _cleaned = _existingJsFlags.replace(/--max-old-space-size=\\d+/g, "").trim();\n'
        '    app.commandLine.appendSwitch("js-flags", (_cleaned ? _cleaned + " " : "") + '
        f'"{js_flags}");\n'
        "}\n"
        "try {\n"
        '    require(path.join(process.resourcesPath, "mod", "main-mod.js"))(app);\n'
        "} catch (e) {\n"
        '    console.error("[TrafficityMod] main-mod load failed", e);\n'
        "}\n"
    )

    # static-server.js: serve external mod files from resources/mod/ under /mod/
    static_mod_route = (
        'if (url.pathname.startsWith("/mod/")) {\n'
        '    const relative = url.pathname.slice("/mod/".length);\n'
        '    const modDir = path.join(process.resourcesPath, "mod");\n'
        '    const filePath = safeJoin(modDir, relative);\n'
        "    if (!filePath || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {\n"
        "        res.statusCode = 404;\n"
        "        setIsolationHeaders(res);\n"
        '        res.end("Not found");\n'
        "        return;\n"
        "    }\n"
        "    await sendFile(res, filePath);\n"
        "    return;\n"
        "}\n\n"
        "            let relativePath = url.pathname === \"/\" ? \"/index.html\" : url.pathname;"
    )

    # index.html: load the renderer-side mod before the game bundle
    index_new = (
        '<script src="/mod/renderer-mod.js"></script></head><body>'
    )

    # Router.js: compact the heap right before the save serialization peak,
    # then v2.4: compress the car metadata (residents.cars) down to core
    # fields only (fromJSON fills the rest with defaults) to smooth the peak
    # without deleting any cars, then gc() again to drop the old objects.
    gc_before_save_old = (
        "await new Promise(e=>setTimeout(e,250));let i=(0,C.serializeParallelStores)(e)"
    )
    gc_before_save_new = (
        "await new Promise(e=>setTimeout(e,250));globalThis.gc&&globalThis.gc();"
        "let i=(0,C.serializeParallelStores)(e);if(i.residents&&i.residents.cars){"
        "let _rc=i.residents.cars,_n=_rc.length;"
        "for(let _j=0;_j<_n;_j++){let _c=_rc[_j];"
        "_rc[_j]={id:_c.id,x:_c.x,y:_c.y,a:_c.a,visualA:_c.visualA,elevation:_c.elevation,"
        "colorIndex:_c.colorIndex,speed:_c.speed,maxSpeed:_c.maxSpeed,workerIndex:_c.workerIndex,"
        "indicationMode:_c.indicationMode,isGivingWay:_c.isGivingWay,"
        "intersectionTicketPriority:_c.intersectionTicketPriority,"
        "distanceToNextCrossableLockBid:_c.distanceToNextCrossableLockBid,"
        "parkedInGarageBuildingId:_c.parkedInGarageBuildingId,parkedInParkingSpaceLocator:_c.parkedInParkingSpaceLocator}}}"
        "globalThis.gc&&globalThis.gc();"
    )

    # ------------------------------------------------------------------
    # v2.8 patches: traffic-light penalty (Router), highway speed boost
    # (car-worker), parking-full relocate (car-worker)
    # ------------------------------------------------------------------
    # Router.js: eS = getJourneyTransitionCostSeconds. Intersection tokens
    # (type 4) that belong to an intersection WITH traffic lights
    # (phaseIds.length>0) get a flat extra cost so cars prefer avoiding
    # traffic lights and pick highways even if they are a bit longer.
    eS_old = (
        "eS=(e,t,n,i)=>{let r=ey(e,t,n),o=0;for(let e=0;e<r.length;e++)o+=z(r[e],i);"
        "return{tokens:r,costSeconds:o}}"
    )
    if tl_enabled:
        tl_lit = str(int(tl_penalty)) if float(tl_penalty).is_integer() else repr(tl_penalty)
        eS_new = (
            "eS=(e,t,n,i)=>{let r=ey(e,t,n),o=0,"
            "_hb=(window.__TRAFFICITY_MOD_CFG__&&window.__TRAFFICITY_MOD_CFG__.highwayRouteBonus)||0;"
            "for(let a=0;a<r.length;a++){"
            "let _tk=r[a];o+=z(_tk,i);"
            "if(_tk>>>27===4){let _ix=Math.floor((0x7ffffff&_tk)/49),"
            "_it=e.intersections?e.intersections[_ix]:null;"
            "if(_it&&_it.phaseIds&&_it.phaseIds.length>0)o+=" + tl_lit + "}"
            "else if(_tk>>>27===0&&_hb>0){let _lsId=Math.floor((0x7ffffff&_tk)/128),"
            "_ls=e.laneSections?e.laneSections[_lsId]:null;"
            "if(_ls&&_ls.lanes&&_ls.lanes.length>=3)o-=_hb}}"
            "return{tokens:r,costSeconds:o}}"
        )
    else:
        eS_new = eS_old

    # car-worker.js: highway speed boost. A lane section with no junctions /
    # intersections / roundabouts on either side is a "freeway" segment; cars
    # on it may run up to speedMult x their normal max speed.
    speed_old = (
        "let l=t/1e3;if((0,$.updateSpeedFromLevel2LockCount)(n,ek,l,e_[0]),null!==s){"
        "let e=ek.getSpeed(n.residentId);ek.setSpeed(n.residentId,Math.min(e,s))}"
        "a&&ek.setSpeed(n.residentId,r*M.PARKING_SPEED_MULTIPLIER)"
    )
    if hw_enabled:
        hw_lit = str(int(hw_mult)) if float(hw_mult).is_integer() else repr(hw_mult)
        hw_sec = float(hw.get("secondarySpeedMult", 1.3))
        hw_sec_lit = str(int(hw_sec)) if float(hw_sec).is_integer() else repr(hw_sec)
        off_cruise_lit = str(int(off_cruise)) if float(off_cruise).is_integer() else repr(off_cruise)
        speed_new = (
            "let l=t/1e3;let _cz=_en?_zone(ek.getCarX(n.residentId),ek.getCarY(n.residentId)):0;"
            "let _oHw=_cfg?_cfg[6]:" + hw_lit + ",_oHs=_cfg?_cfg[7]:" + hw_sec_lit + ",_oCr=_cfg?_cfg[8]:" + off_cruise_lit + ";"
            "let _hw=n.path.length>0?n.path.get(0):null;"
            "let _ls=_hw&&void 0!==_hw.equivalentLanePointLaneSectionId?ec.laneSections[_hw.equivalentLanePointLaneSectionId]:null;"
            "let _idM=_hw&&void 0!==_hw.equivalentLanePointLaneSectionId?_hw.equivalentLanePointLaneSectionId:null;"
            "let _hmM=globalThis.__optifineHwIds,_bmOn=(!_cfg||_cfg[16]===undefined||_cfg[16]>0.5);"
            "let _isM=_bmOn&&_idM!==null&&_hmM&&_hmM[_idM]===1;"
            "let _lc=_ls&&_ls.lanes?_ls.lanes.length:1;"
            "if(_cz>0){ek.setSpeed(n.residentId,r*(_lc>=3?_oCr:_lc===2?0.7:0.5))}"
            "else{(0,$.updateSpeedFromLevel2LockCount)(n,ek,l,e_[0])}if(null!==s){"
            "let e=ek.getSpeed(n.residentId);ek.setSpeed(n.residentId,Math.min(e,s))}"
            "if(_isM||(_ls&&_ls.lanes&&_ls.lanes.length>=3)){"
            "let _bl=0!==n.laneChangeIntent?Math.max(0,1-Math.min(1,n.laneSwitchPressure||0)):1;"
            "let _bm=1+_bl*(_oHw-1);"
            "let _sp=ek.getSpeed(n.residentId);ek.setSpeed(n.residentId,"
            "Math.min(r*_bm,_sp*_bm))}"
            "else if(_ls&&_ls.lanes&&_ls.lanes.length===2){"
            "let _bl=0!==n.laneChangeIntent?Math.max(0,1-Math.min(1,n.laneSwitchPressure||0)):1;"
            "let _bm=1+_bl*(_oHs-1);"
            "let _sp=ek.getSpeed(n.residentId);ek.setSpeed(n.residentId,"
            "Math.min(r*_bm,_sp*_bm))}"
            "a&&ek.setSpeed(n.residentId,r*M.PARKING_SPEED_MULTIPLIER)"
        )
    else:
        speed_new = speed_old

    # car-worker.js: parking full -> relocate to nearest same-category
    # building with a free space, else teleport home. Prevents traffic jams
    # caused by cars queuing for full office/commercial lots.
    parking_old = (
        "if(null===d){if(t){let t=[];for(let e=0;e<o;e++){"
        "let n=(0,L.getParkingSpaceLocator)(i,e),r=this.buildingMetadata.getParkingSpaceLockHolder(n);"
        "null!==r&&t.push({spaceIndex:e,locator:n,holderCarId:r})}"
        'console.log("[parking lock]",e,"failed: all parking spaces on building are locked",'
        "{buildingId:i,numberOfParkingSpaces:o,lockHolders:t})}return}"
    )
    parking_relocate_js = (
        "let _relocated=!1;try{"
        "let _cur=this.roadNetwork.buildings[i],_cat=_cur?(0,_.getBuildingDefinition)(_cur.type).buildingCategory:null;"
        "if(_cat&&(\"commercial\"==_cat||\"office\"==_cat)){"
        "let _cx=this.carMetadata.getCarX(n.residentId),_cy=this.carMetadata.getCarY(n.residentId),"
        "_best=-1,_bestD=1e18;"
        "for(let _bid in this.roadNetwork.buildings){"
        "let _b=this.roadNetwork.buildings[_bid],_bidN=Number(_bid);"
        "if(!_b||_bidN===i||!(0,E.isFootprintValid)(_b.footprint))continue;"
        "let _bd=(0,_.getBuildingDefinition)(_b.type);"
        "if(!_bd||_bd.buildingCategory!==_cat||_bd.parkingSpaces.length<=0)continue;"
        "let _free=-1;"
        "for(let _s=0;_s<_bd.parkingSpaces.length;_s++){"
        "let _loc=(0,L.getParkingSpaceLocator)(_bidN,_s);"
        "if(null===this.buildingMetadata.getParkingSpaceLockHolder(_loc)){_free=_s;break}}"
        "if(_free<0)continue;"
        "let _dx=_b.footprint.centerX-_cx,_dy=_b.footprint.centerY-_cy,_dd=_dx*_dx+_dy*_dy;"
        "if(_dd<_bestD){_bestD=_dd;_best=_bidN}}"
        "if(_best>=0){"
        "let _b=this.roadNetwork.buildings[_best],_bd=(0,_.getBuildingDefinition)(_b.type),_free=-1;"
        "for(let _s=0;_s<_bd.parkingSpaces.length;_s++){"
        "let _loc=(0,L.getParkingSpaceLocator)(_best,_s);"
        "if(null===this.buildingMetadata.getParkingSpaceLockHolder(_loc)){_free=_s;break}}"
        "if(_free>=0){"
        "let _loc=(0,L.getParkingSpaceLocator)(_best,_free),"
        "_pos=(0,v.getParkingSpacePosition)(_b.footprint,_b.type,_free),"
        "_op=this.carMetadata.getParkedInParkingSpaceLocator(n.residentId),"
        "_ol=this.carMetadata.getLockedParkingSpaceLocator(n.residentId);"
        "if(_op)this.buildingMetadata.setParkingSpaceLockHolder(_op,null);"
        "if(_ol&&_ol!==_op)this.buildingMetadata.setParkingSpaceLockHolder(_ol,null);"
        "this.carMetadata.setParkedInParkingSpaceLocator(n.residentId,null);"
        "this.carMetadata.setParkedInGarageBuildingId(n.residentId,null);"
        "this.carMetadata.setLockedParkingSpaceLocator(n.residentId,null);"
        "this.carMetadata.setCarX(n.residentId,_pos.x);"
        "this.carMetadata.setCarY(n.residentId,_pos.y);"
        "this.carMetadata.setCarA(n.residentId,_pos.a);"
        "this.carMetadata.setParkedInParkingSpaceLocator(n.residentId,_loc);"
        "this.carMetadata.setLockedParkingSpaceLocator(n.residentId,_loc);"
        "this.buildingMetadata.setParkingSpaceLockHolder(_loc,n.residentId);"
        "(0,B.releaseReachableLaneSpanTreesFromRoute)(n.route);"
        "n.route=[];n.shiftedRouteNodes=[];n.path.clear();n.framesSinceLastGobble=0;"
        "this.releaseAllCrossableLocksForCar(e);"
        "this.carMetadata.clearParkingDeadlockBlocked(n.residentId);"
        "this.carMetadata.setWaitForCycleWaitingOnCarId(n.residentId,-1,0);"
        "this.carMetadata.resetJamGraceSeconds(n.residentId);"
        "this.carMetadata.setFlowReentryFade(n.residentId,.5);"
        "n.carPlan=[{type:\"wait at location\",parkingSpaceLocator:_loc,timeRemaining:4+12*Math.random()},{type:\"travel home\"}];"
        "_relocated=!0}}}"
        "}catch(_e){_relocated=!1}"
        "if(!_relocated){this.carToTeleportHomeId=n.residentId;"
        "this.carToTeleportHomeReason=p.TeleportHomeReason.PARKING_DEADLOCK}"
    )
    if pr_enabled:
        parking_new = (
            "if(null===d){if(t){let t=[];for(let e=0;e<o;e++){"
            "let n=(0,L.getParkingSpaceLocator)(i,e),r=this.buildingMetadata.getParkingSpaceLockHolder(n);"
            "null!==r&&t.push({spaceIndex:e,locator:n,holderCarId:r})}"
            'console.log("[parking lock]",e,"failed: all parking spaces on building are locked",'
            "{buildingId:i,numberOfParkingSpaces:o,lockHolders:t})}"
            + parking_relocate_js
            + "return}"
        )
    else:
        parking_new = parking_old

    # ------------------------------------------------------------------
    # v2.9 patches: 5s stutter (wait-for-cycle jitter + chain cap),
    # queue penalty (Router congestion mult), stuck reroute, lane-change freq
    # ------------------------------------------------------------------
    # car-worker: stagger the wait-for-cycle deadlock checks so long queues
    # don't all fire at the same 5s boundary (the O(N^2) chain walk spike).
    wfc_jitter_old = (
        "e.waitForCycleNextCheckGameTime=this.gameTime+h.WAIT_FOR_CYCLE_CHECK_INTERVAL_SECONDS"
    )
    wfc_jitter_new = (
        "e.waitForCycleNextCheckGameTime=this.gameTime+h.WAIT_FOR_CYCLE_CHECK_INTERVAL_SECONDS*(.5+Math.random()*.5)"
    )

    # Router.js: amplify the lane-congestion penalty so routing avoids queues.
    cong_lit = str(int(cong_mult)) if float(cong_mult).is_integer() else repr(cong_mult)
    cong_old = (
        "let r=0;return 0!==t&&(r+=4*P(n,0,this.penaltySeed)*t/b),0!==i&&(r+=P(n,1,this.penaltySeed)*L*i/C),e*(1+r)"
    )
    cong_new = (
        "let r=0;return 0!==t&&(r+=" + cong_lit + "*P(n,0,this.penaltySeed)*t/b),"
        "0!==i&&(r+=P(n,1,this.penaltySeed)*L*i/C),e*(1+r)"
    )

    # car-worker: stuck-reroute. A car stopped on the road for a while (not at
    # a red-light head, not parking) asks the game's own reroute machinery for
    # a new path, which now avoids congested lanes thanks to the queue penalty.
    reroute_stopped_ms = int(reroute_stopped * 1000)
    reroute_cd = int(reroute_cooldown)
    stuck_old = (
        "let d=ek.getSpeed(i.residentId);0===d?(i.stoppedTime+=t,i.stationaryUnparkedMs+=t):(i.stoppedTime=0,i.stationaryUnparkedMs=0)"
    )
    stuck_new = (
        "let d=ek.getSpeed(i.residentId);0===d?(i.stoppedTime+=t,i.stationaryUnparkedMs+=t):(i.stoppedTime=0,i.stationaryUnparkedMs=0);"
        "if(i.stoppedTime>" + str(reroute_stopped_ms) +
        "&&_rrBudget>0&&i.path.length>0&&i.route.length>0&&!(0,Z.carIsWaitingForPathfinding)(i)&&!i.reroute"
        "&&!ek.getParkedInParkingSpaceLocator(i.residentId)&&!ek.getParkedInGarageBuildingId(i.residentId)"
        "&&(i.lastQueueRerouteAt??-1e9)<e_[0]-" + str(reroute_cd) + "){"
        "i.lastQueueRerouteAt=e_[0];i.stoppedTime=0;_rrBudget--;"
        "let _p0=i.path.get(0);"
        "if(_p0&&void 0!==_p0.equivalentLanePointLaneSectionId){"
        'let _end=i.carPlan[0]&&"travel to location"===i.carPlan[0].type?i.carPlan[0].destinationBuildingId:i.homeBuildingId;'
        "eT.beginRerouteNeedingTurning(i,_end)}}"
    )

    # car-worker: lane-change check frequency (g function interval multiplier).
    lane_old = (
        "g=e=>{let t,n=e.periodicCheckLastSnapshot,i=n?.laneResults.find(e=>0===e.offset);"
        "if(void 0===i)t=15;else{let e=i.distance;t=e>=400?30:e<=100?8:8+22*(e-100)/300}"
        "return Math.floor(t*(1+.1*Math.random()))}"
    )
    lc15 = int(15 * lc_mult)
    lc30 = int(30 * lc_mult)
    lc8 = int(8 * lc_mult)
    lc22 = int(22 * lc_mult)
    lane_new = (
        "g=e=>{let t,n=e.periodicCheckLastSnapshot,i=n?.laneResults.find(e=>0===e.offset);"
        "if(void 0===i)t=" + str(lc15) + ";else{let e=i.distance;t=e>=400?" + str(lc30) +
        ":e<=100?" + str(lc8) + ":" + str(lc8) + "+" + str(lc22) + "*(e-100)/300}"
        "return Math.floor(t*(1+.1*Math.random()))}"
    )

    # ------------------------------------------------------------------
    # v2.10: perf diagnostics plumbing
    # preload.js: expose modLog() so the renderer can write to mod.log
    # ------------------------------------------------------------------
    preload_old = (
        "    clearSteamAchievements: (names) => {\n"
        "        ipcRenderer.send(\"steam-clear-achievements\", names);\n"
        "    },\n"
        "});"
    )
    preload_new = (
        "    clearSteamAchievements: (names) => {\n"
        "        ipcRenderer.send(\"steam-clear-achievements\", names);\n"
        "    },\n"
        "    // [Trafficity Optifine Mod] forward renderer perf logs to mod.log\n"
        "    modLog: (msg) => {\n"
        "        try {\n"
        "            ipcRenderer.send(\"mod-log\", String(msg));\n"
        "        } catch (_) {}\n"
        "    },\n"
        "});"
    )

    # Router.js: record when the frame was posted to workers
    frame_post_old = (
        "for(let e of(nk().crossableLockMetadata?.fenceDeferredFrees(),nk().pendingWorkers=e$.CAR_WORKER_COUNT,nk().carWorkers))e.postMessage(\"frame\")"
    )
    frame_post_new = (
        "for(let e of(nk().crossableLockMetadata?.fenceDeferredFrees(),nk().pendingWorkers=e$.CAR_WORKER_COUNT,nk().lastFramePostMs=performance.now(),nk().carWorkers))e.postMessage(\"frame\")"
    )

    # Router.js: on "done", report slow worker round-trips to mod.log
    worker_done_old = (
        "e.onmessage=e=>{if(\"done\"===e.data)0==--nk().pendingWorkers&&n4();"
    )
    if pf_enabled:
        worker_done_new = (
            "e.onmessage=e=>{if(\"done\"===e.data){"
            "let _g=performance.now()-(nk().lastFramePostMs??0);"
            "if(_g>" + str(pf_worker_gap) + ")try{"
            "window.trafficityDesktop&&window.trafficityDesktop.modLog&&"
            "window.trafficityDesktop.modLog(\"worker-frame \"+Math.round(_g)+\"ms\")"
            "}catch(_e){}"
            "0==--nk().pendingWorkers&&n4()}else if(e.data&&\"slow-frame\"===e.data.type)try{window.trafficityDesktop&&window.trafficityDesktop.modLog&&window.trafficityDesktop.modLog(\"worker-slow gt=\"+Math.round(e.data.gameTime)+\" el=\"+e.data.elapsed+\"ms p1=\"+e.data.p1+\" p2=\"+e.data.p2+\" p3=\"+e.data.p3+\" p4=\"+e.data.p4+\"ms\")}catch(_e){}"
            "else if(e.data&&\"perf\"===e.data.type)try{window.trafficityDesktop&&window.trafficityDesktop.modLog&&window.trafficityDesktop.modLog(\"worker-perf p1=\"+e.data.p1+\"ms p2=\"+e.data.p2+\"ms p3=\"+e.data.p3+\"ms p4=\"+e.data.p4+\"ms total=\"+e.data.total+\"ms\")}catch(_e){}"
            "else if(e.data&&\"worker-msg-slow\"===e.data.type)try{window.trafficityDesktop&&window.trafficityDesktop.modLog&&window.trafficityDesktop.modLog(\"worker-msg-slow mt=\"+e.data.mt+\" el=\"+e.data.el+\"ms\")}catch(_e){}"
        )
    else:
        worker_done_new = worker_done_old

    # [v2.12] minimal mode: disable ALL logic patches (viewport culling, highway,
    # parking relocate, traffic lights, deadlock jitter, queue penalty, stuck
    # reroute, lane-change freq, save compression, worker counts). Keep only the
    # mod loading pipeline + autosave-off + perf probe. Used to isolate whether
    # the 5s stutter comes from our patches or the vanilla engine.
    if cfg.get("minimal", False):
        minimal_spec = {
            "electron/main.js": [
                ("configurePathsEarly();", main_bootstrap),
            ],
            "electron/preload.js": [
                (preload_old, preload_new),
            ],
            "electron/static-server.js": [
                (
                    'let relativePath = url.pathname === "/" ? "/index.html" : url.pathname;',
                    static_mod_route,
                ),
            ],
            "dist/index.html": [
                ("</head><body>", index_new),
            ],
            "dist/Router.2fbef894.js": [
                ("let o=3e5,a=", f"let o={autosave_ms},a="),
            ],
        }
        if pf_enabled:
            minimal_spec["dist/Router.2fbef894.js"].append((frame_post_old, frame_post_new))
            minimal_spec["dist/Router.2fbef894.js"].append((worker_done_old, worker_done_new))
        return minimal_spec

    spec = {
        "electron/main.js": [
            ("configurePathsEarly();", main_bootstrap),
        ],
        "electron/preload.js": [
            # [v2.10] expose modLog() to the renderer for perf diagnostics
            (preload_old, preload_new),
        ],
        "electron/static-server.js": [
            (
                'let relativePath = url.pathname === "/" ? "/index.html" : url.pathname;',
                static_mod_route,
            ),
        ],
        "dist/index.html": [
            ("</head><body>", index_new),
        ],
        "dist/car-worker.bc2585ab.js": [
            # [v2.23] only bump world gen when road STRUCTURE changes.
            # Building placement / parkingGarageCrossables / drivingSide
            # updates no longer invalidate every car route (the p1 freeze).
            (
                "else if(\"update world\"===t.type){let e=ti(),n=[];void 0!==t.laneSections&&((0,o.reviveLaneSectionPoints)(t.laneSections),n=eS(ec.laneSections,t.laneSections),ec.laneSections=t.laneSections,eT&&eT.rebuildLaneSectionCellTracker()),void 0!==t.junctions&&(ec.junctions=t.junctions),void 0!==t.intersections&&(ec.intersections=t.intersections),void 0!==t.parkingGarageCrossables&&(ec.parkingGarageCrossables=t.parkingGarageCrossables),void 0!==t.buildings&&(ec.buildings=t.buildings),void 0!==t.drivingSide&&(ec.drivingSide=t.drivingSide),(0,Z.bumpPathfindingWorldGeneration)(),ex(n),ts((0,ee.getCrossableIdsWithChangedLockLayout)(e,ec,tr(e,t)))}",
                "else if(\"update world\"===t.type){let e=ti(),n=[],_ws=0;void 0!==t.laneSections&&(_ws=1,(0,o.reviveLaneSectionPoints)(t.laneSections),n=eS(ec.laneSections,t.laneSections),ec.laneSections=t.laneSections,eT&&eT.rebuildLaneSectionCellTracker()),void 0!==t.junctions&&(_ws=1,ec.junctions=t.junctions),void 0!==t.intersections&&(_ws=1,ec.intersections=t.intersections),void 0!==t.parkingGarageCrossables&&(ec.parkingGarageCrossables=t.parkingGarageCrossables),void 0!==t.buildings&&(ec.buildings=t.buildings),void 0!==t.drivingSide&&(ec.drivingSide=t.drivingSide),_ws&&(0,Z.bumpPathfindingWorldGeneration)(),ex(n),ts((0,ee.getCrossableIdsWithChangedLockLayout)(e,ec,tr(e,t)))}",
            ),
            (
                "else if(\"update world delta\"===t.type){let e=ti(),n=[];void 0!==t.laneSections&&((0,o.reviveLaneSectionPoints)(t.laneSections.changed),n=eS(ec.laneSections,t.laneSections.changed),ec.laneSections=(0,ea.applyWorldDictDelta)(ec.laneSections,t.laneSections),eT&&eT.rebuildLaneSectionCellTracker()),void 0!==t.junctions&&(ec.junctions=(0,ea.applyWorldDictDelta)(ec.junctions,t.junctions)),void 0!==t.intersections&&(ec.intersections=(0,ea.applyWorldDictDelta)(ec.intersections,t.intersections)),void 0!==t.parkingGarageCrossables&&(ec.parkingGarageCrossables=(0,ea.applyWorldDictDelta)(ec.parkingGarageCrossables,t.parkingGarageCrossables)),void 0!==t.buildings&&(ec.buildings=(0,ea.applyWorldDictDelta)(ec.buildings,t.buildings)),void 0!==t.drivingSide&&(ec.drivingSide=t.drivingSide),(0,Z.bumpPathfindingWorldGeneration)(),ex(n),ts((0,ee.getCrossableIdsWithChangedLockLayout)(e,ec,to(t)))}",
                "else if(\"update world delta\"===t.type){let e=ti(),n=[],_ws=0;void 0!==t.laneSections&&(_ws=1,(0,o.reviveLaneSectionPoints)(t.laneSections.changed),n=eS(ec.laneSections,t.laneSections.changed),ec.laneSections=(0,ea.applyWorldDictDelta)(ec.laneSections,t.laneSections),eT&&eT.rebuildLaneSectionCellTracker()),void 0!==t.junctions&&(_ws=1,ec.junctions=(0,ea.applyWorldDictDelta)(ec.junctions,t.junctions)),void 0!==t.intersections&&(_ws=1,ec.intersections=(0,ea.applyWorldDictDelta)(ec.intersections,t.intersections)),void 0!==t.parkingGarageCrossables&&(ec.parkingGarageCrossables=(0,ea.applyWorldDictDelta)(ec.parkingGarageCrossables,t.parkingGarageCrossables)),void 0!==t.buildings&&(ec.buildings=(0,ea.applyWorldDictDelta)(ec.buildings,t.buildings)),void 0!==t.drivingSide&&(ec.drivingSide=t.drivingSide),_ws&&(0,Z.bumpPathfindingWorldGeneration)(),ex(n),ts((0,ee.getCrossableIdsWithChangedLockLayout)(e,ec,to(t)))}",
            ),
            ("eD=1,eF=1024", f"eD={deadlock},eF={chain}"),
            ("eu=28,eh=250,ep=5e3", f"eu=28,eh={teleport},ep=5e3"),
            ("let i=8,r=25,o=2,a=8", rest_new),
            # [v2.24] junction-override loop gets a 15ms budget (was O(cars x locks) every frame = 600ms p1 freeze)
            (
                "if(null!==eE&&1===eE[0])return void self.postMessage(\"done\");eT&&eT.processGarbageCrossableLocks();for(let e=0;e<ef.length;e++){let n=ef[e];try{if(n.pathingSnooze>0&&(n.pathingSnooze-=t,n.pathingSnooze<0&&(n.pathingSnooze=0)),n.crossableMutexBackoff>0&&(n.crossableMutexBackoff-=1),ek.getParkedInGarageBuildingId(n.residentId)||ek.getParkedInParkingSpaceLocator(n.residentId))continue;let e=!1,i=n.crossableLockSet.entries;for(let t=0;t<i.length;t++){let n=i[t].crossableId,r=ec.junctions[n];if(r?.junctionGroupLeaderId!==void 0){e=!0;break}}e&&tt(n.residentId,n,ec,ek,N.TeleportHomeReason.OVERRIDDEN_JUNCTION_LOCK)}catch(e){tm(n,\"junction-override\",e)}}",
                "if(null!==eE&&1===eE[0])return void self.postMessage(\"done\");eT&&eT.processGarbageCrossableLocks();let _joT0=performance.now();for(let e=0;e<ef.length&&performance.now()-_joT0<15;e++){let n=ef[e];try{if(n.pathingSnooze>0&&(n.pathingSnooze-=t,n.pathingSnooze<0&&(n.pathingSnooze=0)),n.crossableMutexBackoff>0&&(n.crossableMutexBackoff-=1),ek.getParkedInGarageBuildingId(n.residentId)||ek.getParkedInParkingSpaceLocator(n.residentId))continue;let e=!1,i=n.crossableLockSet.entries;for(let t=0;t<i.length;t++){let n=i[t].crossableId,r=ec.junctions[n];if(r?.junctionGroupLeaderId!==void 0){e=!0;break}}e&&tt(n.residentId,n,ec,ek,N.TeleportHomeReason.OVERRIDDEN_JUNCTION_LOCK)}catch(e){tm(n,\"junction-override\",e)}}",
            ),
            # [v2.24] stuck-car safety net: off-screen stopped >30s -> teleport home (never frozen forever)
            (
                "a&&ek.setSpeed(n.residentId,r*M.PARKING_SPEED_MULTIPLIER),n.averageSpeedWindowSize<400&&(n.averageSpeedWindowSize+=1);",
                "a&&ek.setSpeed(n.residentId,r*M.PARKING_SPEED_MULTIPLIER);if(_cz>0&&i.stoppedTime>12000&&!ek.getParkedInGarageBuildingId(n.residentId)&&!ek.getParkedInParkingSpaceLocator(n.residentId)&&!(0,Z.carIsWaitingForPathfinding)(n)){i.stoppedTime=0;tt(n.residentId,n,ec,ek,N.TeleportHomeReason.PARKING_DEADLOCK)}n.averageSpeedWindowSize<400&&(n.averageSpeedWindowSize+=1);",
            ),
            # [v2.22] fix the "let s=,s=" double-declaration the updater introduces
            ("let s=,s=e=>", "let s=e=>"),
            ("let i=3,r=2,o=2", worker_counts_new),
            # [v2.9] stagger wait-for-cycle checks (kill the 5s sync stutter)
            (wfc_jitter_old, wfc_jitter_new),
            # [v2.9] stuck-reroute: cars stopped in a queue ask for a new path
            (stuck_old, stuck_new),
            # [v2.9] lane-change checks run more often
            (lane_old, lane_new),
            # [v2.18] off-screen cars skip lane-switching periodic checks
            (
                "let a=(0,M.getCarFastness)(ek.getMaxSpeed(n.residentId)),s=(0,en.runLaneSwitchingPeriodicCheck)(n,ec.laneSections,eF,ec.drivingSide,a);",
                "let a=(0,M.getCarFastness)(ek.getMaxSpeed(n.residentId)),s=null;if(!_en||_zone(ek.getCarX(n.residentId),ek.getCarY(n.residentId))<=0)s=(0,en.runLaneSwitchingPeriodicCheck)(n,ec.laneSections,eF,ec.drivingSide,a);",
            ),
            # [v2.6 方案2] module-level viewport buffer handle
            (
                "eW=null,ej=1,eY=W.DEFAULT_DIFFICULTY_MODE",
                "eW=null,_vp=null,_cfg=null,_rrBudget=0,_rrTick=0,_pt1=0,_pt2=0,_pt3=0,_pt4=0,_ptn=0,_elLast=0,ej=1,eY=W.DEFAULT_DIFFICULTY_MODE",
            ),
            # [v2.6 方案2] read the shared viewport buffer at init
            (
                "eL=new Int32Array(t.frameCounterBuffer),new Int32Array(t.workerTicksCompleteBuffer),e_=new Float32Array(t.gameTimeBuffer),eE=new Int32Array(t.pauseStateBuffer),eA=new(0,u.ParallelBucketedLockSet)(t.lockSetBuffers),ek=new(0,h.ParallelResidentMetadata)(t.carMetadataBuffers);",
                "eL=new Int32Array(t.frameCounterBuffer),new Int32Array(t.workerTicksCompleteBuffer),e_=new Float32Array(t.gameTimeBuffer),eE=new Int32Array(t.pauseStateBuffer),eA=new(0,u.ParallelBucketedLockSet)(t.lockSetBuffers),ek=new(0,h.ParallelResidentMetadata)(t.carMetadataBuffers),_vp=t.viewportBuffer?new Float32Array(t.viewportBuffer):null,_cfg=t.optifineCfgBuffer?new Float32Array(t.optifineCfgBuffer):null;if(!_elLast){_elLast=performance.now();setInterval(()=>{let _n=performance.now(),_g=_n-_elLast;_elLast=_n;if(_g>1000)self.postMessage({type:\"worker-msg-slow\",mt:\"eventloop\",el:Math.round(_g)})},100)}",
            ),
            # [v2.6 方案2] read viewport each frame in ty() (4 floats: cx,cy,hw,hh)
            (
                'ty=()=>{if(null===eL||null===eT||null===e_)return void self.postMessage("done");let e=Atomics.load(eL,0);if(e===eK)return void self.postMessage("done");eK=e,eT.gameTime=e_[0],eT.resetRerouteTurningBudget();',
                'ty=()=>{if(null===eL||null===eT||null===e_)return void self.postMessage("done");let e=Atomics.load(eL,0);if(e===eK)return void self.postMessage("done");eK=e,eT.gameTime=e_[0],eT.resetRerouteTurningBudget();if(null!==eE&&1===eE[0])return void self.postMessage("done");let _t0=performance.now();_rrTick=(_rrTick+1)%60;_rrBudget=_rrTick===0?1:0;if(_cfg){let _th=_cfg[17]||0,_tm=_th>=3?13:_th===2?9:_th===1?5:1;globalThis.__optifineRestUpd&&globalThis.__optifineRestUpd(_cfg[0]*_tm,_cfg[1]*_tm,_cfg[2],_cfg[3])}let _n1=0,_n2=0,_n3=0;let _v=_vp,_en=0,_cx=0,_cy=0,_hw=1e9,_hh=1e9;if(_v){_en=1;_cx=_v[0];_cy=_v[1];_hw=_v[2];_hh=_v[3]}let _near=(x,y)=>x>=_cx-_hw&&x<=_cx+_hw&&y>=_cy-_hh&&y<=_cy+_hh;let _zone=(x,y)=>_en&&!_near(x,y)?1:0;let _e6r=(e,t)=>{let n=e.path,i=n.get(0),r=n.length>=2?n.get(1):null;if(void 0!==i.parkingReversePointsRemaining&&null!==i.parkingReversePointsRemaining||null!==r&&void 0!==r.parkingReversePointsRemaining&&null!==r.parkingReversePointsRemaining)return"overshoot";return"walk"};',
            ),
            # [v2.6 方案2] skip pollution/noise deposition for off-screen cars
            (
                "let l=t/1e3/P.FULL_POLLUTION_FROM_CAR_DURATION_SECONDS*(0,P.getVehicleNoiseMultiplier)(i.vehicleType);eG.addPollution(o,a,l),(0,k.depositHighwayNoiseFromCar)(eH,i,ek,ec.laneSections,t/1e3),(0,C.depositStreetNoiseFromCar)(eU,ek,i.residentId,t/1e3),(0,w.depositTrafficJamNoiseFromCar)(eW,ek,i.residentId,t/1e3);let d=ek.getSpeed(i.residentId);",
                "let _z=_en?_zone(o,a):0;if(_z===0){let l=t/1e3/P.FULL_POLLUTION_FROM_CAR_DURATION_SECONDS*(0,P.getVehicleNoiseMultiplier)(i.vehicleType);eG.addPollution(o,a,l),(0,k.depositHighwayNoiseFromCar)(eH,i,ek,ec.laneSections,t/1e3),(0,C.depositStreetNoiseFromCar)(eU,ek,i.residentId,t/1e3),(0,w.depositTrafficJamNoiseFromCar)(eW,ek,i.residentId,t/1e3)}let d=ek.getSpeed(i.residentId);",
            ),
            # [v2.21] budget the route-fix loop (the p1 freeze). After a
            # pathfindingWorldGeneration bump every car route is stale and the
            # original loop fixed ALL of them in one frame (4-9s freeze). Now we
            # (a) cap the loop to 8ms/frame and (b) skip off-screen cars - they
            # get fixed lazily when they approach the viewport.
            (
                'eg!==n&&(eg=n,tl(),td());for(let e=0;e<ef.length;e++){let t=ef[e];try{let e=t.residentId;if(t.routeFixWorldGeneration===n||(0,Z.carIsWaitingForPathfinding)(t)||0===t.route.length&&(t.laneLinkCheckWorldGeneration=n,!eT.pathHasDeletedLanePoint(t)))continue;let i=t.routeFixWorldGeneration;t.routeFixWorldGeneration=n;let r=t.laneLinkCheckWorldGeneration,o=void 0!==r&&em.size>0?e=>(em.get(e)??-1)>r:void 0;ey.deferred=!1;let a=eT.fixPathAndRouteAndSayWhetherWeShouldTeleportHome(e,!1,o,ey);ey.deferred?t.routeFixWorldGeneration=i:t.laneLinkCheckWorldGeneration=n,a!==N.TeleportHomeReason.NONE&&tt(e,t,ec,ek,a)}catch(e){tm(t,"route-fix",e)}}',
                'eg!==n&&(eg=n,tl(),td());let _rfT0=performance.now();for(let e=0;e<ef.length&&performance.now()-_rfT0<(_cfg?_cfg[9]:5);e++){let t=ef[e];try{let e=t.residentId;if(t.routeFixWorldGeneration===n||(0,Z.carIsWaitingForPathfinding)(t)||0===t.route.length&&(t.laneLinkCheckWorldGeneration=n,!eT.pathHasDeletedLanePoint(t)))continue;if(t.path.length>20000){tt(t.residentId,t,ec,ek,N.TeleportHomeReason.ROUTE_BROKEN_PATH_EMPTY);continue}let _px=ek.getCarX(e),_py=ek.getCarY(e);if(_en&&!(_px>=_cx-_hw&&_px<=_cx+_hw&&_py>=_cy-_hh&&_py<=_cy+_hh))continue;let i=t.routeFixWorldGeneration;t.routeFixWorldGeneration=n;let r=t.laneLinkCheckWorldGeneration,o=void 0!==r&&em.size>0?e=>(em.get(e)??-1)>r:void 0;ey.deferred=!1;let a=eT.fixPathAndRouteAndSayWhetherWeShouldTeleportHome(e,!1,o,ey);ey.deferred?t.routeFixWorldGeneration=i:t.laneLinkCheckWorldGeneration=n,a!==N.TeleportHomeReason.NONE&&tt(e,t,ec,ek,a)}catch(e){tm(t,"route-fix",e)}}',
            ),
            # [v2.21] cap stranded-route repairs per frame (50) so a mass
            # stranding cannot flood the pathfinding workers in one frame.
            (
                "for(let e=0;e<ef.length;e++){let t=ef[e];try{let e=t.carPlan[0];",
                "let _srDone=0;for(let e=0;e<ef.length&&_srDone<(_cfg?_cfg[10]:50);e++){let t=ef[e];try{let e=t.carPlan[0];",
            ),
            (
                '"none"!==eT.serviceRerouteNeedingTurning(t)))continue;(0,Z.clearReroute)(t);',
                '"none"!==eT.serviceRerouteNeedingTurning(t)))continue;_srDone++;(0,Z.clearReroute)(t);',
            ),
            # [v2.21] drop the per-car console.warn in stranded-route-repair
            # (logging hundreds of big objects was a big chunk of the freeze)
            (
                'let i="travel to location"===e.type?e.destinationBuildingId:t.homeBuildingId;console.warn("Car stranded with empty route, requesting repair",{residentId:t.residentId,planStepType:e.type,destinationBuildingId:i,repairLocator:n}),(0,Z.requestPlanJourney)(t,{type:"lane point",locator:n},i,"repair",{currentLanePointLocator:n})',
                'let i="travel to location"===e.type?e.destinationBuildingId:t.homeBuildingId;(0,Z.requestPlanJourney)(t,{type:"lane point",locator:n},i,"repair",{currentLanePointLocator:n})',
            ),
            # [v2.6 方案2] off-screen cars: cheap walk decision + never "stop"
            # (keep normal speed, NO teleport, NO 4x multiplier, NO pathing skip)
            (
                'if(o>0&&o>=p){let n=e6(i,a);if("walk"===n){if(ek.setCarX(i.residentId,t.x),ek.setCarY(i.residentId,t.y),o-=p,a++,eT.gobbleFirstPathPointWithEffects(e),0===i.path.length||ek.getParkedInGarageBuildingId(i.residentId)){c=!0;break}continue}"stop"===n&&(o=Math.max(0,p-.001))',
                'if(o>0&&o>=p){let n=e6(i,a);if("walk"===n){if(ek.setCarX(i.residentId,t.x),ek.setCarY(i.residentId,t.y),o-=p,a++,eT.gobbleFirstPathPointWithEffects(e),0===i.path.length||ek.getParkedInGarageBuildingId(i.residentId)){c=!0;break}continue}"stop"===n&&(o=Math.max(0,p-.001))',
            ),
            # [v2.35] brush marks delivered directly to car-workers (no laneSections sync)
            ('if("frame"===t)return void tI();if(t&&"object"==typeof t&&t.type){', 'if("frame"===t)return void tI();if(t&&"object"==typeof t&&"optifine-highway-marks"===t.type){try{let _s=Object.create(null),_a=t.ids||[];for(let _i=0;_i<_a.length;_i++)_s[_a[_i]]=1;globalThis.__optifineHwIds=_s;globalThis.__optifineHwCount=_a.length}catch(_he){}return}if(t&&"object"==typeof t&&"optifine-gc"===t.type){try{globalThis.gc&&globalThis.gc()}catch(_ge){}return}if(t&&"object"==typeof t&&"optifine-release-paths"===t.type){try{let _released=0,_parked=0;if(ek){for(let _ri=0;_ri<ef.length;_ri++){let _rc=ef[_ri];if(!_rc||!(_rc.path&&_rc.path.length>0))continue;let _rid=_rc.residentId;let _pk=ek.getParkedInGarageBuildingId(_rid)||ek.getParkedInParkingSpaceLocator(_rid);if(_pk){try{eZ(_rc)}catch(_rz){}try{while(_rc.path.length>0)_rc.path.gobbleWithoutTail()}catch(_rg){}_rc.route=[];_rc.shiftedRouteNodes=[];_rc.brokenAndFixedRoutes=[];_rc.pathPointCount=0;_parked++;_released++;continue}let _rx=ek.getCarX(_rid),_ry=ek.getCarY(_rid);let _inV=_vp&&_rx>=_vp[0]-_vp[2]&&_rx<=_vp[0]+_vp[2]&&_ry>=_vp[1]-_vp[3]&&_ry<=_vp[1]+_vp[3];let _nearV=_vp&&_rx>=_vp[0]-_vp[2]*2&&_rx<=_vp[0]+_vp[2]*2&&_ry>=_vp[1]-_vp[3]*2&&_ry<=_vp[1]+_vp[3]*2;if(!_vp||_inV||_nearV)continue;try{while(_rc.path.length>0)_rc.path.gobbleWithoutTail()}catch(_rg){}_rc.pathPointCount=0;_released++}}if(em&&em.size>2000){try{em.clear()}catch(_ec){}}if(_released>0){try{globalThis.gc&&globalThis.gc()}catch(_rg2){}}self.postMessage({type:"optifine-release-paths-done",released:_released,parked:_parked})}catch(_re2){}return}if(t&&"object"==typeof t&&t.type){'),
            # [v2.38.11] force-clear zombie cars. The traffic-eraser brush calls
            # tt() (teleport home), which returns false when the home building is
            # missing/invalid or has no empty parking/garage - the car is then
            # stuck forever and the brush can't remove it. This handler force-
            # removes those cars using the game's own tn()/ev() despawn path and
            # posts "car purged" so the Router purges the render node too.
            (
                'self.postMessage({type:"optifine-release-paths-done",released:_released,parked:_parked})}catch(_re2){}return}if(t&&"object"==typeof t&&t.type){',
                'self.postMessage({type:"optifine-release-paths-done",released:_released,parked:_parked})}catch(_re2){}return}if(t&&"object"==typeof t&&"optifine-force-clear-zombies"===t.type){try{let _zremoved=0,_zset=null;if(ek){let _zids=[];for(let _zi=0;_zi<ef.length;_zi++){let _zc=ef[_zi];if(!_zc)continue;let _zrid=_zc.residentId;if(ek.getParkedInGarageBuildingId(_zrid)||ek.getParkedInParkingSpaceLocator(_zrid))continue;let _zhome=ec.buildings[_zc.homeBuildingId];let _zmissing=!_zhome||!(0,s.isFootprintValid)(_zhome.footprint);let _znopark=false;if(_zhome&&(0,s.isFootprintValid)(_zhome.footprint)){try{let _zdef=(0,q.getBuildingDefinition)(_zhome.type);if(void 0===_zdef.parkingGarageEntrance){if(_zdef.parkingSpaces.length>0){if(null===(0,e7)(_zrid,_zhome,_zdef.parkingSpaces.length))_znopark=true}else{_znopark=true}}}catch(_ze2){_znopark=true}}let _zstuck=_zc.stationaryUnparkedMs>60000&&0===_zc.path.length&&!(_zc.carPlan&&_zc.carPlan.length>0)&&null===_zc.pathfindingWait;if(_zmissing||_znopark||_zstuck)_zids.push(_zrid)}for(let _zi=0;_zi<_zids.length;_zi++){let _zrid=_zids[_zi],_zcar=eu[_zrid];if(!_zcar)continue;try{tn(_zrid,_zcar)}catch(_ze3){};(_zset??=new Set).add(_zrid);try{self.postMessage({type:"car purged",residentId:_zrid,reason:"optifine zombie clear"})}catch(_ze4){};_zremoved++}if(_zset&&eA&&eA.releaseAllLocksForCars){try{eA.releaseAllLocksForCars(_zset)}catch(_ze5){}}}if(_zremoved>0){try{globalThis.gc&&globalThis.gc()}catch(_ze6){}}self.postMessage({type:"optifine-force-clear-zombies-done",removed:_zremoved})}catch(_ze7){}return}if(t&&"object"==typeof t&&t.type){',
            ),
            # [v2.8] highway speed boost (freeway segments run up to speedMult x max)
            (speed_old, speed_new),
            # [v2.8] parking full -> nearest same-category building, else teleport home
            (parking_old, parking_new),
            # [v2.12] journey-times collection every 30 frames (was 6) - reduce full-sweep frequency
            (
                "if(e_&&(eJ-=1)<=0){eJ=6;",
                "if(e_&&(eJ-=1)<=0){eJ=60;",
            ),
            # [v2.18] per-pass timing probe (accumulate, post every 120 frames)
            (
                '}catch(e){tm(t,"stranded-route-repair",e)}}let i=t/1e3;',
                '}catch(e){tm(t,"stranded-route-repair",e)}}_n1=performance.now();_pt1+=_n1-_t0;let i=t/1e3;',
            ),
            (
                '}}catch(e){tm(n,"speed",e)}}if(e_&&(eJ-=1)<=0){eJ=60;',
                '}}catch(e){tm(n,"speed",e)}}_n2=performance.now();_pt2+=_n2-_n1;if(e_&&(eJ-=1)<=0){eJ=60;',
            ),
            (
                '}}catch(e){tm(n,"pathing",e)}}if(eV||eq)',
                '}}catch(e){tm(n,"pathing",e)}}_n3=performance.now();_pt3+=_n3-_n2;if(eV||eq)',
            ),
            # [v2.12] worker slow-frame probe: report frames >500ms with gameTime
            (
                'c||e8(i,ek)}catch(e){tm(i,"movement",e)}}self.postMessage("done")};self.addEventListener',
                'c||e8(i,ek)}catch(e){tm(i,"movement",e)}}_pt4+=performance.now()-_n3;_ptn++;if(_ptn>=120){self.postMessage({type:"perf",p1:Math.round(_pt1/_ptn),p2:Math.round(_pt2/_ptn),p3:Math.round(_pt3/_ptn),p4:Math.round(_pt4/_ptn),total:Math.round(performance.now()-_t0)});_ptn=0;_pt1=_pt2=_pt3=_pt4=0}if(performance.now()-_t0>500)self.postMessage({type:"slow-frame",gameTime:e_[0],elapsed:Math.round(performance.now()-_t0),p1:Math.round(_n1-_t0),p2:Math.round(_n2-_n1),p3:Math.round(_n3-_n2),p4:Math.round(performance.now()-_n3)});self.postMessage("done")};self.addEventListener',
            ),
        ],
        "dist/Router.2fbef894.js": [
            # [v2.23] hardened: while running (workers exist), drop road-structure
            # fields from worker sync so keep-clear / traffic-light structure
            # edits never invalidate worker routes. Buildings still sync.
            (
                "requestWorkerWorldSync(e){for(let t of(this.throwIfRoadNetworkStaging(\"worker world sync\"),e))this.pendingWorkerSyncFields.add(t);this.flushWorkerWorldSyncUnlessBatching()}",
                "requestWorkerWorldSync(e){let _m=window.__TRAFFICITY_MOD_CFG__||{},_ps=this.pauseStateBuffer?this.pauseStateBuffer[0]:0,_gt=this.gameTimeBuffer?this.gameTimeBuffer[0]:0;if(_ps===0&&_gt>(_m.roadHardeningMinGameTime??30)&&(_m.roadHardeningEnabled!==false)&&!this.isTutorialWorld&&this.gameState&&this.gameState.carWorkers&&this.gameState.carWorkers.length>0){e=e.filter(x=>x!==\"laneSections\"&&x!==\"junctions\"&&x!==\"intersections\")}for(let t of(this.throwIfRoadNetworkStaging(\"worker world sync\"),e))this.pendingWorkerSyncFields.add(t);this.flushWorkerWorldSyncUnlessBatching()}",
            ),
            ("let i=3,r=2,o=2", worker_counts_new),
            ("let o=3e5,a=", f"let o={autosave_ms},a="),
            # [v2.17] inject lane count into laneSections before sending to workers
            (
                "let tl={type:\"update world\",laneSections:nk().saveState.laneSections,junctions:nk().saveState.junctions,intersections:nk().saveState.intersections,parkingGarageCrossables:nk().saveState.parkingGarageCrossables,buildings:(0,a.toWorkerBuildings)(nk().saveState.buildings),drivingSide:nk().saveState.drivingSide};",
                "let _lsSrc=nk().saveState.laneSections,_lpm=nk().saveState.lanePointMetadata;if(_lsSrc){for(let _id in _lsSrc){let _l=_lsSrc[_id];if(!_l)continue;let _n=0;try{let _bds=_lpm&&_lpm.getBoundariesInSection?_lpm.getBoundariesInSection(Number(_id)):null;if(_bds)for(let _bi=0;_bi<_bds.length;_bi++){let _ll=_bds[_bi].locators?_bds[_bi].locators.length:0;if(_ll>_n)_n=_ll}}catch(_e){}if(_n<=0&&_l.lanes&&_l.lanes.length>0)_n=_l.lanes.length;let _cls=_n>=3?3:(_n===2?2:1);if(!_l.lanes||_l.lanes.length!==_cls)_l.lanes=new Array(_cls)}}let tl={type:\"update world\",laneSections:_lsSrc,junctions:nk().saveState.junctions,intersections:nk().saveState.intersections,parkingGarageCrossables:nk().saveState.parkingGarageCrossables,buildings:(0,a.toWorkerBuildings)(nk().saveState.buildings),drivingSide:nk().saveState.drivingSide};",
            ),
            # [v2.8] traffic-light penalty in Dijkstra edge costs
            (eS_old, eS_new),
            # [v2.9] amplify lane-congestion penalty so routing avoids queues
            (cong_old, cong_new),
            # [v2.10] record frame-post time + report slow worker round-trips
            (frame_post_old, frame_post_new),
            (worker_done_old, worker_done_new),
            # [v2.28] persist highway brush marks in the save whitelist (load keeps via spread)
            (
                "congestionSweepCursor:t.congestionSweepCursor,totalSatisfaction:",
                "congestionSweepCursor:t.congestionSweepCursor,__optifineHighway:t.__optifineHighway??{},totalSatisfaction:",
            ),
            # [v2.6 方案3] create the shared viewport buffer (4 floats) before workers
            (
                'nh.current.carWorkers=[];for(let e=0;e<e$.CAR_WORKER_COUNT;e++){let e=new Worker(i("2p8Od"))',
                'nk().viewportBuffer=new Float32Array(new SharedArrayBuffer(4*Float32Array.BYTES_PER_ELEMENT));nk().optifineCfgBuffer=new Float32Array(new SharedArrayBuffer(32*Float32Array.BYTES_PER_ELEMENT));nh.current.carWorkers=[];window.__optifineCarWorkers=nh.current.carWorkers;for(let e=0;e<e$.CAR_WORKER_COUNT;e++){let e=new Worker(i("2p8Od"))',
            ),
            # [v2.6 方案3] pass the buffer to each car worker
            (
                'e.postMessage({type:"car worker inint",laneChangeVizEnabled:nk().laneChangeVizEnabled,switchbackVizEnabled:nk().switchbackVizEnabled,frameCounterBuffer:eH',
                'e.postMessage({type:"car worker inint",laneChangeVizEnabled:nk().laneChangeVizEnabled,switchbackVizEnabled:nk().switchbackVizEnabled,viewportBuffer:nk().viewportBuffer?nk().viewportBuffer.buffer:null,optifineCfgBuffer:nk().optifineCfgBuffer?nk().optifineCfgBuffer.buffer:null,frameCounterBuffer:eH',
            ),
            # [v2.6 方案3] write camera/viewport (cx,cy,hw,hh) to the buffer each frame
            (
                "n7=(e,t,n,i,r,o)=>{try{nk().canStartNextFrame=!1,ie.current+=1;let o=performance.now();nk().carRenderSnapshot.capture(nk().saveState.parallelResidentMetadata);",
                "n7=(e,t,n,i,r,o)=>{try{nk().canStartNextFrame=!1,ie.current+=1;try{let _sx=nk().saveState,_rx=nk().renderer;window.__OPTIFINE_SAVE_STATE__=_sx;window.__OPTIFINE_CAMERA__={x:_sx.cameraX,y:_sx.cameraY,z:_sx.cameraZoom||1,sw:_rx.screen.width,sh:_rx.screen.height}}catch(_e4){}try{let _now2=performance.now(),_hm=window.__OPTIFINE_HIGHWAY_MARKS__,_want=window.__OPTIFINE_HW_DIRTY_REV__||0,_sent=window.__OPTIFINE_HW_SENT_REV__||0,_lt=window.__OPTIFINE_HW_LAST_PUSH__||0;if(_want!==_sent&&_now2-_lt>150){let _ids=[];if(_hm)for(let _k in _hm)if(_hm[_k])_ids.push(Number(_k));let _ws=(nk().carWorkers&&nk().carWorkers.length?nk().carWorkers:(nk().gameState&&nk().gameState.carWorkers));if(_ws&&_ws.length){for(let _wi=0;_wi<_ws.length;_wi++)_ws[_wi].postMessage({type:\"optifine-highway-marks\",ids:_ids});window.__OPTIFINE_HW_SENT_REV__=_want;window.__OPTIFINE_HW_LAST_PUSH__=_now2;window.__OPTIFINE_HW_PUSHED_COUNT__=_ids.length;}}}catch(_mp){}let _vb=nk().viewportBuffer;if(_vb){try{let _s=nk().saveState,_r=nk().renderer,_z=_s.cameraZoom||1,_mm=1.5;_vb[0]=_s.cameraX;_vb[1]=_s.cameraY;_vb[2]=_r.screen.width/(2*_z)*_mm;_vb[3]=_r.screen.height/(2*_z)*_mm}catch(_e){}}let _cb=nk().optifineCfgBuffer;if(_cb){try{let _m=window.__TRAFFICITY_MOD_CFG__||{};_cb[0]=_m.restAtHomeMin??8;_cb[1]=_m.restAtHomeMax??25;_cb[2]=_m.waitAtDestinationMin??2;_cb[3]=_m.waitAtDestinationMax??8;_cb[4]=_m.offScreenSpeedFloor??0.6;_cb[5]=_m.zone0RecoverySpeedFloor??0.4;_cb[6]=_m.highwaySpeedMult??2.5;_cb[7]=_m.secondarySpeedMult??1.5;_cb[8]=_m.offScreenCruiseMult??1;_cb[9]=_m.routeFixBudgetMs??8;_cb[10]=_m.strandedRepairBudget??50;_cb[11]=_m.viewportCullEnabled?1:0;_cb[12]=_m.viewportCullMargin??120;_cb[13]=_m.aggressiveCull?1:0;_cb[14]=_m.renderZoneMult??1;_cb[15]=_m.outerTeleport?1:0,_cb[16]=_m.highwayMarkBoostEnabled===false?0:1,_cb[17]=_m.throttleLevel??0}catch(_e2){}}let o=performance.now();nk().carRenderSnapshot.capture(nk().saveState.parallelResidentMetadata);",
            ),
            # [v2.6 方案3] renderer: only update/draw car sprites inside the viewport
            (
                "em=e=>{let t=e.saveState.parallelResidentMetadata,n=eg(e),i=(0,I.isCarStutterProbeActive)(),r=e.carIndicatorClockMs,o=es(e.layers.carLevels),a=es(e.layers.carShadowLevels),s=es(e.layers.carTrailerLevels);for(let l=0;l<=t.getMaxResidentId();l++){if(!t.getExists(l))continue;let d=l,c=e.carRenderNodes.get(d);if(!c||null!==t.getParkedInGarageBuildingId(d))continue;let u=n.getCarA(d),h=n.getVisualA(d),p=e.carVehicleType.get(d),g=+(\"van\"===p),m=n.getCarX(d),y=n.getCarY(d);",
                "em=e=>{let t=e.saveState.parallelResidentMetadata,n=eg(e),i=(0,I.isCarStutterProbeActive)(),r=e.carIndicatorClockMs,o=es(e.layers.carLevels),a=es(e.layers.carShadowLevels),s=es(e.layers.carTrailerLevels);let _cx=0,_cy=0,_hw=1e9,_hh=1e9,_en=1;try{let _m=window.__TRAFFICITY_MOD_CFG__||{},_z=e.saveState.cameraZoom||1,_mg=_m.viewportCullMargin??120;_en=_m.viewportCullEnabled===false?0:1;if(_m.aggressiveCull)_mg=_mg*0.5;_cx=e.saveState.cameraX;_cy=e.saveState.cameraY;_hw=e.renderer.screen.width/(2*_z)+_mg;_hh=e.renderer.screen.height/(2*_z)+_mg}catch(_e){_en=0}for(let l=0;l<=t.getMaxResidentId();l++){if(!t.getExists(l))continue;let d=l,c=e.carRenderNodes.get(d);if(!c||null!==t.getParkedInGarageBuildingId(d))continue;let m=n.getCarX(d),y=n.getCarY(d);if(_en&&(m<_cx-_hw||m>_cx+_hw||y<_cy-_hh||y>_cy+_hh))continue;let u=n.getCarA(d),h=n.getVisualA(d),p=e.carVehicleType.get(d),g=+(\"van\"===p);",
            ),
            # [v2.6 方案3] LOD: skip trailer sprites for cars in the outer band
            (
                'null!==c.trailer){let{frontEdgeX:e,frontEdgeY:t,trailerAngle:i}="truck"===p?eo(n,d,u):ea(n,d,h);',
                'null!==c.trailer&&(m>_cx-_hw*.7&&m<_cx+_hw*.7&&y>_cy-_hh*.7&&y<_cy+_hh*.7)){let{frontEdgeX:e,frontEdgeY:t,trailerAngle:i}="truck"===p?eo(n,d,u):ea(n,d,h);',
            ),
            # [renderer] optional 1x internal resolution on high-DPI screens
            (
                "m=()=>d.resolutionOne?1:(0,r.getEffectiveHighPixelDensity)()?2:1",
                "m=()=>{try{let _m=window.__TRAFFICITY_MOD_CFG__;if(_m&&_m.renderResolution1x)return 1}catch(_e){}return d.resolutionOne?1:(0,r.getEffectiveHighPixelDensity)()?2:1}",
            ),
            # [v2.21] road hardening: block road construction while the sim is
            # running (pauseStateBuffer[0]===0) and the city has started. The
            # player must pause to edit the road network, so road edits never
            # bump pathfindingWorldGeneration during play (the p1 freeze).
            (
                "er=(e,t,n)=>{let i,r;if(!t.exists)return null;",
                "er=(e,t,n)=>{let i,r;if(!t.exists)return null;" + rh_guard,
            ),
        ],
        "dist/pathfinding-worker.5992fecf.js": [
            ("let i=3,r=2,o=2", worker_counts_new),
        ],
        "dist/happiness-worker.9776af5d.js": [
            ("let i=3,r=2,o=2", worker_counts_new),
        ],
    }
    # [v2.33] p1 sub-phase timing + maintenance circuit breaker
    from v233_patch import v233_pairs
    for target, pairs in v233_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.34] turning-pick span-tree budget + persist brush marks on load
    from v234_patch import v234_pairs
    for target, pairs in v234_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.36] trip willingness knobs + pathfinding-wait watchdog + quiet console spam
    from v236_patch import v236_pairs
    for target, pairs in v236_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.37] chunked Blob JSON serializer for saveGame (prevents V8 cage OOM on save)
    from v237_patch import v237_pairs
    for target, pairs in v237_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.38] pathfinding queue dedupe + nearby BFS budget + anti retry-storm backoff
    from v238_patch import v238_pairs
    for target, pairs in v238_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.39] fix span-tree pool leak (no-op release -> real release) + small ed cache
    from v239_patch import v239_pairs
    for target, pairs in v239_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.40] bound eu span-tree BFS (2ms) and eh per-route allowed-lanes budget (40ms)
    from v240_patch import v240_pairs
    for target, pairs in v240_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.41] fix Router (main-thread) span-tree leak: releaseReachableLaneSpanTreesFromRoute was a no-op
    from v241_patch import v241_pairs
    for target, pairs in v241_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.43] budget-based search (方案B): cap per-request Dijkstra time
    # [v2.47] root-cause fix: complete routing results (no mid-search breaks),
    # bounded s5 repair loop, repair backoff, anti-diagonal-fly movement guard.
    from v247_patch import v247_pairs
    for target, pairs in v247_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.38.4] 5s non-traffic-light road-stuck -> home + pass-over stuck lead car
    from v2384_patch import v2384_pairs
    for target, pairs in v2384_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    # [v2.38.4 path throughput fix] per-iteration budgets on pf & happiness + retry floors
    from v2385_pathfix import v2385_pathfix_pairs
    for target, pairs in v2385_pathfix_pairs().items():
        spec.setdefault(target, []).extend(pairs)
    return spec


def apply_patches(src_path, spec):
    """Return {path: patched_bytes} for files that change; verifies anchors."""
    header, base = read_header(src_path)
    by_path = {}
    for p, info in walk(header):
        if "offset" in info:
            by_path[p] = info

    changed = {}
    with open(src_path, "rb") as f:
        for target, pairs in spec.items():
            if target not in by_path:
                raise SystemExit(f"ERROR: {target} not in asar")
            info = by_path[target]
            f.seek(base + int(info["offset"]))
            data = f.read(int(info["size"]))
            for old, new in pairs:
                old_b = old.encode("utf-8")
                new_b = new.encode("utf-8")
                cnt = data.count(old_b)
                if cnt != 1:
                    raise SystemExit(
                        f"ERROR: anchor not unique in {target}: {old!r} count={cnt}"
                    )
                data = data.replace(old_b, new_b)
            changed[target] = data
    return changed


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "--verify-only":
        asar_path, cfg_path = sys.argv[2], sys.argv[3]
        cfg = json.load(open(cfg_path, encoding="utf-8-sig"))
        spec = build_patch_spec(cfg)
        changed = apply_patches(asar_path, spec)
        print("verify OK, files that would change:")
        for p, d in changed.items():
            print(f"  {p}: {len(d)} bytes")
        return

    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)
    src_path, out_path, cfg_path = sys.argv[1], sys.argv[2], sys.argv[3]
    cfg = json.load(open(cfg_path, encoding="utf-8-sig"))
    spec = build_patch_spec(cfg)
    changed = apply_patches(src_path, spec)
    size = rebuild_asar(src_path, out_path, changed)
    print(f"OK: wrote {out_path} ({size} bytes)")
    print("patched files:")
    for p, d in changed.items():
        print(f"  {p}: {len(d)} bytes")


if __name__ == "__main__":
    main()
