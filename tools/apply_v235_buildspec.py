# -*- coding: utf-8 -*-
"""Edit build_modded_asar.py's patch spec for v2.35, verifying anchors first."""

import os
import shutil

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "build_modded_asar.py")

OLD_RWS = (
    "requestWorkerWorldSync(e){let _m=window.__TRAFFICITY_MOD_CFG__||{},"
    "_ps=this.pauseStateBuffer?this.pauseStateBuffer[0]:0,"
    "_gt=this.gameTimeBuffer?this.gameTimeBuffer[0]:0,"
    "_fs=!!window.__OPTIFINE_FORCE_LANE_SYNC__;if(_fs)window.__OPTIFINE_FORCE_LANE_SYNC__=false;"
    "if(!_fs&&_ps===0&&_gt>(_m.roadHardeningMinGameTime??30)&&(_m.roadHardeningEnabled!==false)"
    "&&!this.isTutorialWorld&&this.gameState&&this.gameState.carWorkers&&this.gameState.carWorkers.length>0)"
    '{e=e.filter(x=>x!==\\"laneSections\\"&&x!==\\"junctions\\"&&x!==\\"intersections\\")}'
    'else if(!_fs&&_ps===1&&e.indexOf(\\"laneSections\\")>=0){this.__optifineDirty=1;'
    'e=e.filter(x=>x!==\\"laneSections\\"&&x!==\\"junctions\\"&&x!==\\"intersections\\")}'
    'for(let t of(this.throwIfRoadNetworkStaging(\\"worker world sync\\"),e))this.pendingWorkerSyncFields.add(t);'
    "this.flushWorkerWorldSyncUnlessBatching()}"
)
NEW_RWS = (
    "requestWorkerWorldSync(e){let _m=window.__TRAFFICITY_MOD_CFG__||{},"
    "_ps=this.pauseStateBuffer?this.pauseStateBuffer[0]:0,"
    "_gt=this.gameTimeBuffer?this.gameTimeBuffer[0]:0;"
    "if(_ps===0&&_gt>(_m.roadHardeningMinGameTime??30)&&(_m.roadHardeningEnabled!==false)"
    "&&!this.isTutorialWorld&&this.gameState&&this.gameState.carWorkers&&this.gameState.carWorkers.length>0)"
    '{e=e.filter(x=>x!==\\"laneSections\\"&&x!==\\"junctions\\"&&x!==\\"intersections\\")}'
    'for(let t of(this.throwIfRoadNetworkStaging(\\"worker world sync\\"),e))this.pendingWorkerSyncFields.add(t);'
    "this.flushWorkerWorldSyncUnlessBatching()}"
)

OLD_N7 = (
    "try{let _ss=nk().saveState;if(_ss&&_ss.__optifineDirty&&_ss.pauseStateBuffer&&_ss.pauseStateBuffer[0]===0)"
    "{_ss.__optifineDirty=0;try{_ss.workerSyncedFingerprints=null;"
    '_ss.requestWorkerWorldSync([\\"laneSections\\",\\"junctions\\",\\"intersections\\",\\"parkingGarageCrossables\\"])}'
    "catch(_e2){}}}catch(_e3){}"
)
NEW_N7 = (
    "try{let _now2=performance.now(),_hm=window.__OPTIFINE_HIGHWAY_MARKS__,"
    "_want=window.__OPTIFINE_HW_DIRTY_REV__||0,_sent=window.__OPTIFINE_HW_SENT_REV__||0,"
    "_lt=window.__OPTIFINE_HW_LAST_PUSH__||0;"
    "if(_want!==_sent&&_now2-_lt>150){"
    "let _ids=[];if(_hm)for(let _k in _hm)if(_hm[_k])_ids.push(Number(_k));"
    "let _ws=(nk().carWorkers&&nk().carWorkers.length?nk().carWorkers:(nk().gameState&&nk().gameState.carWorkers));"
    'if(_ws&&_ws.length){for(let _wi=0;_wi<_ws.length;_wi++)_ws[_wi].postMessage({type:\\"optifine-highway-marks\\",ids:_ids});'
    "window.__OPTIFINE_HW_SENT_REV__=_want;window.__OPTIFINE_HW_LAST_PUSH__=_now2;"
    "window.__OPTIFINE_HW_PUSHED_COUNT__=_ids.length;}}}catch(_mp){}"
)

OLD_LC = (
    "let _cls=_n>=3?3:(_n===2?2:1);"
    "let _hm=window.__OPTIFINE_HIGHWAY_MARKS__;"
    "if(_hm&&(_hm[_id]||(_hm.has&&_hm.has(_id))))_cls=3;"
)
NEW_LC = "let _cls=_n>=3?3:(_n===2?2:1);"

OLD_SP_HW = '"if(_ls&&_ls.lanes&&_ls.lanes.length>=3){"'
NEW_SP_HW = '"if(_isM||(_ls&&_ls.lanes&&_ls.lanes.length>=3)){"'

OLD_SP_DECL = (
    '"let _ls=_hw&&void 0!==_hw.equivalentLanePointLaneSectionId?ec.laneSections[_hw.equivalentLanePointLaneSectionId]:null;"'
)
NEW_SP_DECL = (
    OLD_SP_DECL + "\n"
    '            "let _idM=_hw&&void 0!==_hw.equivalentLanePointLaneSectionId?_hw.equivalentLanePointLaneSectionId:null;"'
    "\n"
    '            "let _hmM=globalThis.__optifineHwIds,_bmOn=(!_cfg||_cfg[16]===undefined||_cfg[16]>0.5);"'
    "\n"
    '            "let _isM=_bmOn&&_idM!==null&&_hmM&&_hmM[_idM]===1;"'
)

OLD_CB = "_cb[15]=_m.outerTeleport?1:0}catch"
NEW_CB = "_cb[15]=_m.outerTeleport?1:0,_cb[16]=_m.highwayMarkBoostEnabled===false?0:1}catch"

OLD_CW_MSG = 'if("frame"===t)return void tI();if(t&&"object"==typeof t&&t.type){'
NEW_CW_MSG = (
    'if("frame"===t)return void tI();'
    'if(t&&"object"==typeof t&&"optifine-highway-marks"===t.type){'
    'try{let _s=Object.create(null),_a=t.ids||[];for(let _i=0;_i<_a.length;_i++)_s[_a[_i]]=1;'
    "globalThis.__optifineHwIds=_s;globalThis.__optifineHwCount=_a.length}catch(_he){}return}"
    'if(t&&"object"==typeof t&&t.type){'
)

SPECIAL_CW_INSERT = (
    "            # [v2.35] brush marks delivered directly to car-workers (no laneSections sync)\n"
    "            (" + repr(OLD_CW_MSG) + ", " + repr(NEW_CW_MSG) + "),\n"
)


def main():
    raw = open(P, "rb").read()
    txt = raw.decode("utf-8")
    crlf = "\r\n" in txt
    t = txt.replace("\r\n", "\n")

    def rep(old, new, label):
        nonlocal t
        c = t.count(old)
        if c != 1:
            raise SystemExit("FAIL %s: count=%d\n%s" % (label, c, old[:160]))
        t = t.replace(old, new, 1)
        print("ok:", label)

    rep(OLD_RWS, NEW_RWS, "requestWorkerWorldSync")
    rep(OLD_N7, NEW_N7, "n7 marks push")
    rep(OLD_LC, NEW_LC, "lane-class no _hm")
    rep(OLD_SP_HW, NEW_SP_HW, "speed_new mark boost cond")
    rep(OLD_SP_DECL, NEW_SP_DECL, "speed_new mark vars")
    rep(OLD_CB, NEW_CB, "_cb[16]")

    anchor = "            # [v2.8] highway speed boost (freeway segments run up to speedMult x max)\n"
    if t.count(anchor) != 1:
        raise SystemExit("FAIL anchor for cw insert")
    t = t.replace(anchor, SPECIAL_CW_INSERT + anchor, 1)
    print("ok: car-worker marks message pair inserted")

    out = t.replace("\n", "\r\n") if crlf else t
    bak = P + ".bak_v235_pre"
    if not os.path.exists(bak):
        shutil.copy2(P, bak)
    open(P, "wb").write(out.encode("utf-8"))
    print("wrote", P)


if __name__ == "__main__":
    main()
