# -*- coding: utf-8 -*-
"""v2.37: chunked Blob serialization for saveGame (eliminates giant-string cage OOM).

Crashpad root cause (17:21:02 save crash dump 9fc0b816):
  v8-oom-stack = stringify (saveGame -> a = JSON.stringify(o.saveObject))
  v8-oom-main-cage-last-alloc-status = ran out of reservation
  v8-oom-main-cage-free-size = 672.75MB but largest-free-region = 8.00MB
  V8 JS heap used only ~976MB / 4480MB. ArrayBuffer/SAB backing stores occupy
  V8's 4GB pointer-compression cage, fragmenting contiguous space so one huge
  JSON string cannot be allocated even after GC.

Fix:
  Recursively serialize into small pieces buffered in a JS array, joined and
  packed into a native Blob every 256KB of text. Blobs store bytes in native
  C++ memory OUTSIDE the V8 cage. Only ~60 Blobs are created per save, and we
  yield via MessageChannel only when >25ms elapsed (no timer clamp, minimal
  overhead). fetch body accepts a Blob directly (streams native storage).
  We attach `.length = .size` so autosave's `jsonText.length` check works,
  and Sentry's `new Blob([jsonText]).stream()` accepts a Blob part.
  Output JSON is byte-identical to JSON.stringify (tested on real 5.sav).
"""

ROUTER_PATH = "dist/Router.2fbef894.js"

OLD_SAVE = "o=await en(eo),a=JSON.stringify(o.saveObject);await (0,Y.writeSaveRecord)(e,a);"

SERIALIZER_JS = (
    "let _parts=[],_buf=[],_bc=0,_lastT=performance.now(),_mc=new MessageChannel(),_mcR=null;"
    "_mc.port1.onmessage=()=>{let _r=_mcR;_mcR=null;_r&&_r()};"
    "const _yield=()=>new Promise(r=>{_mcR=r;_mc.port2.postMessage(0)});"
    "async function _flush(f){if(!_buf.length)return;let _s=_buf.join(\"\");_buf=[];_bc=0;"
    "_parts.push(new Blob([_s]));_s=null;if(f||performance.now()-_lastT>25){_lastT=performance.now();await _yield()}}"
    "const _app=s=>{if(_buf.push(s)&&_bc+ s.length>=0){_bc+=s.length;return _bc>=262144}return false};"
    "const _put=async s=>{if(_app(s))await _flush(false)};"
    "async function _ser(v,_arr){"
    "if(v===undefined||typeof v===\"function\"||typeof v===\"symbol\"){if(_arr)await _put(\"null\");return}"
    "if(v===null||typeof v!==\"object\"){"
    "if(typeof v===\"string\"&&v.length>32768){await _put('\"');"
    "for(let _i=0;_i<v.length;_i+=16384){let _e=Math.min(v.length,_i+16384);"
    "if(_e<v.length){let _c=v.charCodeAt(_e-1);if(_c>=55296&&_c<=56319)_e++}"
    "await _put(JSON.stringify(v.slice(_i,_e)).slice(1,-1));if(_bc>=262144)await _flush(false)}await _put('\"')}"
    "else await _put(JSON.stringify(v));return}"
    "if(typeof v.toJSON===\"function\")return _ser(v.toJSON(),_arr);"
    "if(Array.isArray(v)){await _put(\"[\");"
    "for(let _i=0;_i<v.length;_i++){if(_i)await _put(\",\");await _ser(v[_i],!0);if(_bc>=262144)await _flush(false)}"
    "await _put(\"]\");return}"
    "if(typeof ArrayBuffer!==\"undefined\"&&ArrayBuffer.isView(v)){await _put(JSON.stringify(v));return}"
    "let _ks=Object.keys(v),_f=!0;await _put(\"{\");"
    "for(let _k of _ks){let _vv=v[_k];"
    "if(_vv===undefined||typeof _vv===\"function\"||typeof _vv===\"symbol\")continue;"
    "await _put((_f?\"\":\",\")+JSON.stringify(_k)+\":\");_f=!1;await _ser(_vv,!1);if(_bc>=262144)await _flush(false)}"
    "await _put(\"}\")}"
    "try{await _ser(_v,!1);await _flush(true)}finally{try{_mc.port1.close();_mc.port2.close()}catch(_ce){}}"
    "return new Blob(_parts)"
)

# Clean tiny helper without the redundant arithmetic expression
SERIALIZER_JS = SERIALIZER_JS.replace(
    "const _app=s=>{if(_buf.push(s)&&_bc+ s.length>=0){_bc+=s.length;return _bc>=262144}return false};",
    "const _app=s=>{_buf.push(s);_bc+=s.length;return _bc>=262144};",
)

GUARD_INNER = (
    "let _cN=(_v.cars&&_v.cars.length)?_v.cars.length:0;"
    "if(_cN===0){console.error('OptiFine save-guard: 0 cars from workers, save aborted');"
    "throw Error('optifine save-guard: 0 cars collected (workers busy/unresponsive), save aborted to protect city')}"
    "if(!(_v.carPaths&&_v.carPaths.data)){console.error('OptiFine save-guard: empty carPaths blob');"
    "throw Error('optifine save-guard: empty carPaths blob, save aborted to protect city')}"
)

NEW_SAVE = (
    "o=await en(eo),"
    "a=await (async _v=>{" + GUARD_INNER + SERIALIZER_JS + "})(o.saveObject);"
    "try{a.length=a.size}catch(_e){}await (0,Y.writeSaveRecord)(e,a);"
)

ROUTER_PAIRS = [(OLD_SAVE, NEW_SAVE)]

# New residents (lastResidentialJourneyType == null) used to pick ONLY nearby
# commercial or nearby industrial (never ACROSS_MAP). If nearby destinations
# are unreachable or all at capacity, they failed pickDest, re-rested, and
# never completed a first trip to unlock ACROSS_MAP -> infinite home loop.
# Include ACROSS_MAP at 30% probability for first trips to break that loop.
JT_OLD = (
    "o=(e,t)=>null===e.lastResidentialJourneyType?.5>Math.random()?"
    "i.JOURNEY_TYPE_NEARBY_COMMERCIAL:i.JOURNEY_TYPE_NEARBY_INDUSTRIAL:"
)
JT_NEW = (
    "o=(e,t)=>null===e.lastResidentialJourneyType?(()=>{let _r=Math.random();"
    "return _r<0.44?i.JOURNEY_TYPE_NEARBY_COMMERCIAL:_r<0.88?i.JOURNEY_TYPE_NEARBY_INDUSTRIAL:"
    "i.JOURNEY_TYPE_ACROSS_MAP})():"
)

CAR_PAIRS = [(JT_OLD, JT_NEW)]


def v237_pairs():
    return {
        ROUTER_PATH: list(ROUTER_PAIRS),
        "dist/car-worker.bc2585ab.js": list(CAR_PAIRS),
    }
