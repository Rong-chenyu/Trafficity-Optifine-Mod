# -*- coding: utf-8 -*-
"""v2.35 renderer / main / config updates."""
import json
import os
import shutil
import subprocess

WS = os.environ.get("TRAFFICITY_MOD_DIR")
if not WS:
    WS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GAME_DIR = os.environ.get("TRAFFICITY_GAME_DIR")
if not GAME_DIR:
    raise SystemExit("请先设置 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录")
GAME_MOD = os.path.join(GAME_DIR, "resources", "mod")


def read_lf(p):
    raw = open(p, "rb").read()
    return raw.decode("utf-8").replace("\r\n", "\n"), raw.count(b"\r\n") > 0


def write_preserving(p, text, crlf):
    open(p, "wb").write((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


def rep(t, old, new, label):
    c = t.count(old)
    if c != 1:
        raise SystemExit("FAIL [%s] anchor count=%d: %r" % (label, c, old[:140]))
    print("ok:", label)
    return t.replace(old, new, 1)


def splice(t, a, b, new_text, label):
    i = t.find(a)
    j = t.find(b, i + len(a)) if i >= 0 else -1
    if i < 0 or j < 0:
        raise SystemExit("FAIL splice " + label)
    print("ok splice:", label)
    return t[:i] + new_text + t[j:]


HW_UI_JS = [
    "  var brushUndoStack = [];",
    "  var hwUiEl = null;",
    "  var hwUiVisible = false;",
    "  var hwDragState = null;",
    "",
    "  function brushPushMarks() {",
    "    try {",
    "      var marks = window.__OPTIFINE_HIGHWAY_MARKS__ || {};",
    "      var ss = window.__OPTIFINE_SAVE_STATE__;",
    "      if (ss) { var hm = {}; for (var k in marks) if (marks[k]) hm[k] = true; ss.__optifineHighway = hm; }",
    "      window.__OPTIFINE_HW_DIRTY_REV__ = (window.__OPTIFINE_HW_DIRTY_REV__ || 0) + 1;",
    "    } catch (e) {}",
    "  }",
    "",
    "  function brushUndo() {",
    "    try {",
    "      var entry = brushUndoStack.pop();",
    "      if (!entry) { modLog('brush undo: nothing to undo'); return false; }",
    "      var marks = window.__OPTIFINE_HIGHWAY_MARKS__;",
    "      for (var i = 0; i < entry.ids.length; i++) {",
    "        var id = entry.ids[i];",
    "        if (entry.prev[i]) marks[id] = true; else delete marks[id];",
    "      }",
    "      brushPushMarks(); brushEnsureDraw(); modLog('brush undo ' + entry.ids.length + ' sections');",
    "      return true;",
    "    } catch (e) { return false; }",
    "  }",
    "",
    "  function brushClearAll() {",
    "    try {",
    "      var marks = window.__OPTIFINE_HIGHWAY_MARKS__;",
    "      if (marks) for (var k in marks) delete marks[k];",
    "      brushUndoStack = []; brushPushMarks(); brushEnsureDraw();",
    "      modLog('brush cleared all highway marks');",
    "    } catch (e2) {}",
    "  }",
    "",
    "  function toggleBrushEnabled(on) {",
    "    try {",
    "      brush.enabled = (typeof on === 'boolean') ? on : !brush.enabled;",
    "      cfg.brushEnabled = brush.enabled; publish();",
    "      if (brush.enabled) { try { var ae = document.activeElement; if (ae && ae.blur) ae.blur(); } catch (e2) {} }",
    "      try { var p = document.getElementById(PANEL_ID); if (p && p._rows && p._rows.brush && p._rows.brush.inp) p._rows.brush.inp.checked = brush.enabled; } catch (e2) {}",
    "      brushEnsureDraw();",
    "    } catch (e) {}",
    "  }",
    "",
    "  function buildHighwayUi() {",
    "    if (hwUiEl) return hwUiEl;",
    "    var st = document.createElement('style');",
    "    st.textContent = [",
    "      '#optifine-hw-panel{position:fixed;top:90px;left:20px;width:340px;z-index:2147483645;background:rgba(18,24,36,0.94);color:#e8eef8;border:1px solid #3b82f6;border-radius:10px;font:13px/1.45 \"Microsoft YaHei\",sans-serif;box-shadow:0 8px 28px rgba(0,0,0,0.45);user-select:none;display:none;}',",
    "      '#optifine-hw-panel .hwp-head{padding:8px 12px;background:rgba(59,130,246,0.22);cursor:move;font-weight:bold;border-radius:10px 10px 0 0;display:flex;justify-content:space-between;align-items:center;}',",
    "      '#optifine-hw-panel .hwp-x{cursor:pointer;padding:0 6px;color:#cbd5e1;font-size:16px;}',",
    "      '#optifine-hw-panel .hwp-body{padding:8px 12px 10px;}',",
    "      '#optifine-hw-panel .hwp-row{display:flex;align-items:center;justify-content:space-between;margin:6px 0;gap:8px;}',",
    "      '#optifine-hw-panel .hwp-row input[type=range]{flex:1;}',",
    "      '#optifine-hw-panel .hwp-val{min-width:48px;text-align:right;color:#93c5fd;font-variant-numeric:tabular-nums;}',",
    "      '#optifine-hw-panel .hwp-btns{display:flex;gap:6px;margin:6px 0;}',",
    "      '#optifine-hw-panel .hwp-btn{flex:1;background:#1e3a5f;color:#dbeafe;border:1px solid #3b82f6;border-radius:5px;padding:4px 6px;cursor:pointer;font-size:12px;}',",
    "      '#optifine-hw-panel .hwp-btn:hover{background:#2b5288;}',",
    "      '#optifine-hw-panel .hwp-grp{color:#93c5fd;font-weight:bold;margin:8px 0 2px;border-top:1px solid rgba(59,130,246,0.25);padding-top:6px;}',",
    "      '#optifine-hw-panel .hwp-hint{color:#94a3b8;font-size:11px;margin-top:4px;}',",
    "      '#optifine-hw-panel .hwp-status{background:rgba(59,130,246,0.1);border-radius:6px;padding:5px 8px;margin-top:6px;font-size:12px;}'",
    "    ].join('');",
    "    document.head.appendChild(st);",
    "    var box = document.createElement('div');",
    "    box.id = 'optifine-hw-panel';",
    "    box.innerHTML = '<div class=\"hwp-head\"><span>高速公路控制台（U 开关）</span><span class=\"hwp-x\">&times;</span></div><div class=\"hwp-body\"></div>';",
    "    document.body.appendChild(box);",
    "    var body = box.querySelector('.hwp-body');",
    "    box.querySelector('.hwp-x').onclick = function () { setHighwayUiVisible(false); };",
]
HW_UI_JS.extend([
    "",
    "    function group(txt) { var g = document.createElement('div'); g.className = 'hwp-grp'; g.textContent = txt; body.appendChild(g); }",
    "    function mkRow(txt) { var r = document.createElement('div'); r.className = 'hwp-row'; var l = document.createElement('span'); l.textContent = txt; l.style.minWidth = '128px'; r.appendChild(l); body.appendChild(r); return r; }",
    "    function hint(txt) { var h = document.createElement('div'); h.className = 'hwp-hint'; h.textContent = txt; body.appendChild(h); }",
    "    function slider(label, key, min, max, step, fmt, onVal) {",
    "      var r = mkRow(label);",
    "      var inp = document.createElement('input'); inp.type = 'range'; inp.min = min; inp.max = max; inp.step = step;",
    "      inp.value = cfg[key] !== undefined ? cfg[key] : DEFAULTS[key];",
    "      var v = document.createElement('span'); v.className = 'hwp-val';",
    "      function upd() { var nv = parseFloat(inp.value); cfg[key] = nv; v.textContent = fmt ? fmt(nv) : String(nv); publish(); if (onVal) onVal(nv); }",
    "      inp.addEventListener('input', upd);",
    "      inp.addEventListener('change', function () { upd(); try { inp.blur(); } catch (e) {} });",
    "      upd(); r.appendChild(inp); r.appendChild(v);",
    "      return inp;",
    "    }",
    "    function toggle(label, key, special) {",
    "      var r = mkRow(label); var inp = document.createElement('input'); inp.type = 'checkbox';",
    "      inp.checked = special === 'brush' ? !!brush.enabled : !!cfg[key];",
    "      inp.addEventListener('change', function () {",
    "        if (special === 'brush') toggleBrushEnabled(inp.checked); else { cfg[key] = inp.checked; publish(); }",
    "        try { inp.blur(); } catch (e) {}",
    "        inp.checked = special === 'brush' ? !!brush.enabled : !!cfg[key];",
    "      });",
    "      r.appendChild(inp); return inp;",
    "    }",
    "    function btn(text, fn) { var b = document.createElement('button'); b.className = 'hwp-btn'; b.textContent = text; b.onclick = function () { try { b.blur(); } catch (e) {} fn(); }; return b; }",
    "    function btnRow() { var r = document.createElement('div'); r.className = 'hwp-btns'; body.appendChild(r); return r; }",
    "",
    "    group('高速提速参数（立即生效）');",
    "    toggle('启用刷子标记的高速提速', 'highwayMarkBoostEnabled');",
    "    slider('高速速度倍率', 'highwaySpeedMult', 1.0, 4.0, 0.05, function (v) { return v.toFixed(2) + 'x'; });",
    "    slider('次快速(2车道)倍率', 'secondarySpeedMult', 1.0, 2.5, 0.05, function (v) { return v.toFixed(2) + 'x'; });",
    "    hint('倍率同时作用于刷出的高速路与≥3车道路段。觉得刷完不快，把倍率调高试试。');",
    "",
    "    group('刷子工具');",
    "    toggle('刷子模式开关（快捷键 H）', 'brushEnabled', 'brush');",
    "    slider('刷子半径', 'brushRadius', 5, 160, 1, function (v) { return Math.round(v) + 'm'; }, function (v) { brush.radius = v; });",
    "    toggle('一次刷整条连通路（关=只刷单段）', 'brushWholeRoad');",
    "    var r1 = btnRow(); r1.appendChild(btn('撤销上次涂抹', function () { brushUndo(); })); r1.appendChild(btn('清除全部标记', function () { brushClearAll(); }));",
    "    var r2 = btnRow(); r2.appendChild(btn('立即推送标记', function () { brushPushMarks(); })); r2.appendChild(btn('开关刷子(H)', function () { toggleBrushEnabled(); }));",
    "    hint('左键=标记高速，右键=取消。标记随存档保存。刷子开启时 WASD 仍可平移视角。');",
    "",
    "    group('同步状态');",
    "    var stEl = document.createElement('div'); stEl.className = 'hwp-status'; body.appendChild(stEl);",
    "    setInterval(function () {",
    "      if (!hwUiVisible) return;",
    "      var marks = window.__OPTIFINE_HIGHWAY_MARKS__ || {}, n = 0;",
    "      for (var k in marks) if (marks[k]) n++;",
    "      var pushed = window.__OPTIFINE_HW_PUSHED_COUNT__;",
    "      var pushedTxt = (typeof pushed === 'number') ? (pushed + ' 段') : '尚未推送';",
    "      stEl.innerHTML = '已标记：<b>' + n + '</b> 段　车辆线程已收到：<b>' + pushedTxt + '</b>' +",
    "        ((typeof pushed === 'number' && n === pushed) ? '<br><span style=\"color:#34d399\">已同步到车辆线程</span>' : '<br><span style=\"color:#fbbf24\">同步中（或点立即推送）</span>') +",
    "        '<br>当前高速倍率：' + (cfg.highwaySpeedMult || 2.5).toFixed(2) + 'x';",
    "    }, 700);",
    "",
    "    box.querySelector('.hwp-head').addEventListener('mousedown', function (e) { hwDragState = { dx: e.clientX - box.offsetLeft, dy: e.clientY - box.offsetTop }; e.preventDefault(); });",
    "    document.addEventListener('mousemove', function (e) { if (!hwDragState) return; box.style.left = (e.clientX - hwDragState.dx) + 'px'; box.style.top = (e.clientY - hwDragState.dy) + 'px'; });",
    "    document.addEventListener('mouseup', function () { hwDragState = null; });",
    "    hwUiEl = box; return box;",
    "  }",
    "",
    "  function setHighwayUiVisible(v) {",
    "    hwUiVisible = !!v; buildHighwayUi();",
    "    hwUiEl.style.display = hwUiVisible ? 'block' : 'none';",
    "    if (hwUiVisible) { try { var ae = document.activeElement; if (ae && ae.blur) ae.blur(); } catch (e) {} }",
    "  }",
    "  function toggleHighwayUi() { setHighwayUiVisible(!hwUiVisible); }",
    "",
])


BRUSH_DRAW_JS = "\n".join([
    "  var _bpCache = null, _bpCacheMarksCount = -1, _bpCacheLs = null, _bpLastDrawAt = 0;",
    "",
    "  function brushGetSectionBBox(sec) {",
    "    var pts = sec.points, n = brushPointCount(pts), x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;",
    "    for (var i = 0; i < n; i++) { var xy = brushGetXY(pts, i); if (!xy) continue; var x = xy[0], y = xy[1]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }",
    "    return { n: n, x0: x0, y0: y0, x1: x1, y1: y1, pts: pts };",
    "  }",
    "",
    "  function brushDraw() {",
    "    try {",
    "      var ov = brush.overlay, ctx = brush.ctx; if (!ov || !ctx) return;",
    "      var W = ov.width, H = ov.height; ctx.clearRect(0, 0, W, H);",
    "      var cam = window.__OPTIFINE_CAMERA__, marks = window.__OPTIFINE_HIGHWAY_MARKS__, ss = window.__OPTIFINE_SAVE_STATE__;",
    "      if (cam && marks && ss && ss.laneSections) {",
    "        var count = 0; for (var mk in marks) if (marks[mk]) count++;",
    "        if (count !== _bpCacheMarksCount || _bpCacheLs !== ss.laneSections || _bpCache === null) {",
    "          var items = [];",
    "          for (var id in marks) { if (!marks[id]) continue; var sec = ss.laneSections[id]; if (!sec || !sec.points) continue; var bb = brushGetSectionBBox(sec); if (bb.n && isFinite(bb.x0)) items.push({ bb: bb, n: bb.n }); }",
    "          _bpCache = items; _bpCacheMarksCount = count; _bpCacheLs = ss.laneSections;",
    "        }",
    "        var z = cam.z || 1, cw = W / 2, ch = H / 2;",
    "        var vx0 = cam.x - (cw + 80) / z, vx1 = cam.x + (cw + 80) / z, vy0 = cam.y - (ch + 80) / z, vy1 = cam.y + (ch + 80) / z;",
    "        ctx.strokeStyle = 'rgba(255,205,70,0.9)'; ctx.lineWidth = 5; ctx.lineJoin = 'round'; ctx.lineCap = 'round'; ctx.beginPath();",
    "        var any = false;",
    "        for (var k = 0; k < _bpCache.length; k++) {",
    "          var it = _bpCache[k], bb = it.bb;",
    "          if (bb.x1 < vx0 || bb.x0 > vx1 || bb.y1 < vy0 || bb.y0 > vy1) continue;",
    "          for (var i = 0; i < it.n; i++) { var xy = brushGetXY(bb.pts, i); if (!xy) continue; var sx = cw + (xy[0] - cam.x) * z, sy = ch + (xy[1] - cam.y) * z; if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy); any = true; }",
    "        }",
    "        if (any) ctx.stroke();",
    "      }",
    "      if (brush.enabled && brush.mouse.inside) {",
    "        var cam2 = window.__OPTIFINE_CAMERA__, r = brush.radius * (cam2 ? (cam2.z || 1) : 1), mx = brush.mouse.x, my = brush.mouse.y;",
    "        ctx.strokeStyle = 'rgba(120,225,255,0.95)'; ctx.lineWidth = 1.5; ctx.setLineDash([7, 5]); ctx.beginPath(); ctx.arc(mx, my, r, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);",
    "        ctx.strokeStyle = 'rgba(120,225,255,0.6)'; ctx.beginPath(); ctx.moveTo(mx - 6, my); ctx.lineTo(mx + 6, my); ctx.moveTo(mx, my - 6); ctx.lineTo(mx, my + 6); ctx.stroke();",
    "      }",
    "    } catch (e) {}",
    "  }",
    "",
])

def J(lines):
    return "\n".join(lines)


def main():
    rm_path = os.path.join(WS, "mod", "renderer-mod.js")
    t, crlf = read_lf(rm_path)
    if not os.path.exists(rm_path + ".bak_v235_pre"):
        shutil.copy2(rm_path, rm_path + ".bak_v235_pre")

    t = rep(t, "    brushEnabled: false,\n    brushRadius: 50,",
            "    brushEnabled: false,\n    brushRadius: 50,\n"
            "    brushWholeRoad: true,\n    highwayMarkBoostEnabled: true,", "DEFAULTS")
    t = rep(t, "var GC_THRESHOLD_MB = 850;", "var GC_THRESHOLD_MB = 1700;", "gc threshold")
    t = rep(t, "var GC_HARD_MB = 1050;", "var GC_HARD_MB = 1850;", "gc hard")
    t = rep(t, "var gapMs = 50;", "var gapMs = 120;", "gapMs")

    t = rep(t, '        } else if (e.key === "h" || e.key === "H") {',
            J([
                '        } else if (e.key === "u" || e.key === "U") {',
                '          var aeU = document.activeElement;',
                '          if (aeU && (aeU.tagName === "INPUT" || aeU.tagName === "TEXTAREA")) { if (aeU.type !== "range" && aeU.type !== "checkbox") return; }',
                '          e.preventDefault(); e.stopPropagation(); toggleHighwayUi();',
                '          modLog("highway UI toggled");',
                '        } else if (e.key === "h" || e.key === "H") {',
            ]), "U hotkey")

    i = t.index('    var brushBtns = el("div", "opf-presets", "");')
    j = t.index('    panel.appendChild(el("div", "opf-hint", "开启刷子在游戏画面上', i)
    t = t[:i] + J([
        '    var brushBtns = el("div", "opf-presets", "");',
        '    var clearAll = el("button", "opf-btn", "清除全部标记");',
        '    clearAll.onclick = function () { brushClearAll(); };',
        '    var brushApply = el("button", "opf-btn", "立即推送标记");',
        '    brushApply.onclick = function () { brushPushMarks(); };',
        '    var openHwUi = el("button", "opf-btn", "高速控制台(U)");',
        '    openHwUi.onclick = function () { toggleHighwayUi(); };',
        '    brushBtns.appendChild(clearAll); brushBtns.appendChild(brushApply); brushBtns.appendChild(openHwUi);',
        '    panel.appendChild(brushBtns);',
        '    panel.appendChild(el("div", "opf-hint", "刷子 H 键开关，高速控制台按 U。左键=标为高速（按高速倍率提速），右键=取消。支持撤销，随存档保存。"));',
        '',
        '',
    ]) + t[j:]
    print("ok F6 brush buttons")

    t = rep(t, "  function brushScreenToWorld(sx, sy) {",
            "\n".join(HW_UI_JS) + "  function brushScreenToWorld(sx, sy) {", "insert HW UI")

    t = rep(t, J([
        "      if (n > 0) {",
        "        // Make workers reclassify marked sections (lane sync) right away.",
        "        window.__OPTIFINE_FORCE_LANE_SYNC__ = true;",
        "        ss.__optifineDirty = 1;",
        '        try { modLog("brush loaded " + n + " marks from save (lane sync requested)"); } catch (e3) {}',
        "      }",
    ]), J([
        "      window.__OPTIFINE_HW_DIRTY_REV__ = (window.__OPTIFINE_HW_DIRTY_REV__ || 0) + 1;",
        "      if (n > 0) { try { modLog('brush loaded ' + n + ' marks from save (pushing to workers)'); } catch (e3) {} }",
    ]), "brushLoadFromSave push")

    old_paint = J([
        "      var changed = false;",
        "      var ids = null;",
        "      if (bestId !== null) {",
        "        // v2.32: mark/unmark the whole connected road (segments built one by",
        "        // one join by endpoint proximity + direction), not just the single",
        "        // segment under the cursor.",
        "        ids = brushConnectedIds(ls, bestId, 120);",
        "        for (var bi = 0; bi < ids.length; bi++) {",
        "          var bid = ids[bi];",
        "          if (mark) { if (!marks[bid]) { marks[bid] = true; changed = true; } }",
        "          else { if (marks[bid]) { delete marks[bid]; changed = true; } }",
        "        }",
        "      }",
        "      if (changed) {",
        "        var hm = {};",
        "        for (var k in marks) if (marks[k]) hm[k] = true;",
        "        ss.__optifineHighway = hm;",
        "        ss.__optifineDirty = 1;",
        "        window.__OPTIFINE_FORCE_LANE_SYNC__ = true;",
        "        brushEnsureDraw();",
    ])
    new_paint = J([
        "      var changed = false;",
        "      var ids = null, prevStates = null;",
        "      if (bestId !== null) {",
        "        ids = (cfg.brushWholeRoad === false) ? [String(bestId)] : brushConnectedIds(ls, bestId, 120);",
        "        prevStates = [];",
        "        for (var bi = 0; bi < ids.length; bi++) {",
        "          var bid = ids[bi]; prevStates.push(marks[bid] ? 1 : 0);",
        "          if (mark) { if (!marks[bid]) { marks[bid] = true; changed = true; } }",
        "          else { if (marks[bid]) { delete marks[bid]; changed = true; } }",
        "        }",
        "      }",
        "      if (changed) {",
        "        if (prevStates) { brushUndoStack.push({ ids: ids, prev: prevStates }); if (brushUndoStack.length > 40) brushUndoStack.shift(); }",
        "        var hm = {}; for (var k in marks) if (marks[k]) hm[k] = true;",
        "        ss.__optifineHighway = hm; brushPushMarks(); brushEnsureDraw();",
    ])
    t = rep(t, old_paint, new_paint, "brushPaintAt push/undo")

    t = splice(t, "  function brushDraw() {", "  function brushDrawLoop() {", BRUSH_DRAW_JS, "brushDraw")
    t = rep(t, "    brushDraw();\n    requestAnimationFrame(brushDrawLoop);",
            J([
                "    var _nw = performance.now();",
                "    if (_nw - _bpLastDrawAt >= 50) { _bpLastDrawAt = _nw; brushDraw(); }",
                "    requestAnimationFrame(brushDrawLoop);",
            ]), "brushDrawLoop 20fps")
    t = rep(t, "window.__TRAFFICITY_MOD__ = { version: 4 };",
            "window.__TRAFFICITY_MOD__ = { version: 235 };", "version tag")

    write_preserving(rm_path, t, crlf)
    r = subprocess.run(["node", "--check", rm_path], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("renderer node --check failed:\n" + r.stderr)
    shutil.copy2(rm_path, os.path.join(GAME_MOD, "renderer-mod.js"))
    print("renderer-mod.js OK & deployed")

    apply_main_and_cfg()


def apply_main_and_cfg():
    mm_path = os.path.join(WS, "mod", "main-mod.js")
    m, mcrlf = read_lf(mm_path)
    if not os.path.exists(mm_path + ".bak_v235_pre"):
        shutil.copy2(mm_path, mm_path + ".bak_v235_pre")

    old_log = J([
        "function log(...args) {",
        "  if (!CFG.logging.enabled) return;",
        "  try {",
        "    fs.mkdirSync(LOG_DIR, { recursive: true });",
        "    const line =",
        '      new Date().toISOString() + " [main-mod] " + args.map(String).join(" ") + "\\n";',
        "    fs.appendFileSync(LOG_FILE, line);",
        "  } catch (_) {",
        "    /* never let logging break the game */",
        "  }",
        "}",
    ])
    new_log = J([
        "const LOG_BUF = [];",
        "let logFlushTimer = null, logDirReady = false, logWriteInFlight = false;",
        "function ensureLogDir() { if (logDirReady) return; try { fs.mkdirSync(LOG_DIR, { recursive: true }); } catch (_) {} logDirReady = true; }",
        "function flushLogBuffer() {",
        "  if (logWriteInFlight || LOG_BUF.length === 0) return;",
        "  ensureLogDir();",
        '  const chunk = LOG_BUF.splice(0, LOG_BUF.length).join("");',
        "  logWriteInFlight = true;",
        '  fs.promises.appendFile(LOG_FILE, chunk, "utf8").catch(() => {}).finally(() => { logWriteInFlight = false; if (LOG_BUF.length > 500) flushLogBuffer(); });',
        "}",
        "function startLogFlusher() {",
        "  if (logFlushTimer) return;",
        "  logFlushTimer = setInterval(flushLogBuffer, 2000);",
        "  if (logFlushTimer && logFlushTimer.unref) logFlushTimer.unref();",
        "  ensureLogDir();",
        '  try { if (fs.statSync(LOG_FILE).size > 32 * 1024 * 1024) fs.truncateSync(LOG_FILE, 0); } catch (_) {}',
        "}",
        "function log(...args) {",
        "  if (!CFG.logging.enabled) return;",
        "  try {",
        '    const line = new Date().toISOString() + " [main-mod] " + args.map(String).join(" ") + "\\n";',
        "    LOG_BUF.push(line);",
        "    if (LOG_BUF.length > 2000) LOG_BUF.splice(0, LOG_BUF.length - 2000);",
        "    if (LOG_BUF.length >= 120) flushLogBuffer();",
        "  } catch (_) {}",
        "}",
    ])
    m = rep(m, old_log, new_log, "buffered log")
    m = rep(m, "        if (usedMb > 1300) {", "        if (usedMb > 1850) {", "watch hard")
    m = rep(m, J([
        '          log("renderer mem: HARD GC triggered by main-watch (used>1300MB)");',
        "        } else if (usedMb > 1000) {",
    ]), J([
        '          log("renderer mem: HARD GC triggered by main-watch (used>1850MB)");',
        "        } else if (usedMb > 1600) {",
    ]), "watch soft")
    m = rep(m, 'log("renderer mem: GC triggered by main-watch (used>1000MB)");',
            'log("renderer mem: GC triggered by main-watch (used>1600MB)");', "watch text")

    m = rep(m, J([
        '    ipcMain.on("mod-log", (_event, msg) => {',
        "      try {",
        '        log("[renderer]", String(msg));',
        "      } catch (_) {}",
        "    });",
    ]), J([
        "    let perfTokens = 25, perfDropped = 0;",
        "    setInterval(() => { perfTokens = 25; if (perfDropped > 0) { log('perf logs rate-limited, dropped:', perfDropped); perfDropped = 0; } }, 1000).unref();",
        '    ipcMain.on("mod-log", (_event, msg) => {',
        "      try {",
        "        const s = String(msg);",
        '        if (s.startsWith("frame ") || s.startsWith("worker-frame ") || s.startsWith("worker-perf")) { if (perfTokens <= 0) { perfDropped++; return; } perfTokens--; }',
        '        log("[renderer]", s);',
        "      } catch (_) {}",
        "    });",
    ]), "IPC rate limit")
    m = rep(m, "    startPerfLog();\n", "    startPerfLog();\n    startLogFlusher();\n", "start flusher")

    write_preserving(mm_path, m, mcrlf)
    r2 = subprocess.run(["node", "--check", mm_path], capture_output=True, text=True)
    if r2.returncode != 0:
        raise SystemExit("main node --check failed:\n" + r2.stderr)
    shutil.copy2(mm_path, os.path.join(GAME_MOD, "main-mod.js"))
    print("main-mod.js OK & deployed")

    for cfgp in [os.path.join(WS, "mod", "config.json"), os.path.join(GAME_MOD, "config.json")]:
        raw = open(cfgp, encoding="utf-8-sig").read()
        raw = raw.replace('"thresholdMb": 850', '"thresholdMb": 1700')
        raw = raw.replace('"hardMb": 1050', '"hardMb": 1850')
        raw = raw.replace('"frameGapMs": 50', '"frameGapMs": 120')
        raw = raw.replace('"workerGapMs": 30', '"workerGapMs": 150')
        json.loads(raw)
        open(cfgp, "w", encoding="utf-8").write(raw)
        print("config updated:", cfgp)
    print("ALL v2.35 applied")


if __name__ == "__main__":
    main()
