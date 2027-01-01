// Trafficity Optifine Mod - renderer side.
// Loaded by the modded dist/index.html via <script src="/mod/renderer-mod.js">.
// Runs ONLY when the modded app.asar is active. Must never throw.
//
// v2.22: adds an in-game tuning panel (F6) that lets the player adjust
// traffic volume, speeds, rendering aggressiveness and road hardening live.
// Values are published to window.__TRAFFICITY_MOD_CFG__; the patched Router
// copies them into a SharedArrayBuffer (optifineCfgBuffer) which the car
// workers read every frame.
(function () {
  "use strict";

  var GC_THRESHOLD_MB = 1400;

  // ------------------------------------------------------------------
  // Config object (published to window). Defaults are chosen so the mod
  // does NOT throttle traffic by default: rest/wait are near-vanilla.
  // ------------------------------------------------------------------
  var DEFAULTS = {
    restAtHomeMin: 8,
    restAtHomeMax: 25,
    extraLegWaitScale: 1,
    noDestRetryScale: 0.4,
    waitAtDestinationMin: 2,
    waitAtDestinationMax: 8,
    offScreenSpeedFloor: 0.6,
    zone0RecoverySpeedFloor: 0.4,
    highwaySpeedMult: 2.5,
    secondarySpeedMult: 1.5,
    highwayRouteBonus: 3,
    offScreenCruiseMult: 1.0,
    brushEnabled: false,
    brushRadius: 50,
    brushWholeRoad: true,
    highwayMarkBoostEnabled: true,
    routeFixBudgetMs: 8,
    strandedRepairBudget: 50,
    viewportCullEnabled: false,
    viewportCullMargin: 120,
    aggressiveCull: false,
    renderZoneMult: 1.0,
    outerTeleport: false,
    roadHardeningEnabled: true,
    roadHardeningMinGameTime: 30,
    trafficLightPenalty: 4,
    congestionPenaltyMult: 6,
  };

  var cfg = {};
  function deepMerge(base, over) {
    var out = {};
    var k;
    for (k in base) if (Object.prototype.hasOwnProperty.call(base, k)) out[k] = base[k];
    if (over) for (k in over) if (Object.prototype.hasOwnProperty.call(over, k)) out[k] = over[k];
    return out;
  }
  cfg = deepMerge(DEFAULTS, cfg);

  function publish() {
    window.__TRAFFICITY_MOD_CFG__ = cfg;
  }

  // Load config.json (the mod's static config) to seed the panel defaults.
  function loadStaticConfig() {
    try {
      fetch("/mod/config.json")
        .then(function (r) { return r.json(); })
        .then(function (c) {
          if (!c) return;
          if (c.carWorker) {
            if (typeof c.carWorker.restAtHomeMin === "number") cfg.restAtHomeMin = c.carWorker.restAtHomeMin;
            if (typeof c.carWorker.restAtHomeMax === "number") cfg.restAtHomeMax = c.carWorker.restAtHomeMax;
            if (typeof c.carWorker.waitAtDestinationMin === "number") cfg.waitAtDestinationMin = c.carWorker.waitAtDestinationMin;
            if (typeof c.carWorker.waitAtDestinationMax === "number") cfg.waitAtDestinationMax = c.carWorker.waitAtDestinationMax;
            if (typeof c.carWorker.offScreenSpeedFloor === "number") cfg.offScreenSpeedFloor = c.carWorker.offScreenSpeedFloor;
            if (typeof c.carWorker.zone0RecoverySpeedFloor === "number") cfg.zone0RecoverySpeedFloor = c.carWorker.zone0RecoverySpeedFloor;
          }
          if (c.highway) {
            if (typeof c.highway.speedMult === "number") cfg.highwaySpeedMult = c.highway.speedMult;
            if (typeof c.highway.secondarySpeedMult === "number") cfg.secondarySpeedMult = c.highway.secondarySpeedMult;
            if (typeof c.highway.routeBonus === "number") cfg.highwayRouteBonus = c.highway.routeBonus;
          }
          if (c.workerViewportCulling) {
            if (typeof c.workerViewportCulling.offScreenCruiseMult === "number") cfg.offScreenCruiseMult = c.workerViewportCulling.offScreenCruiseMult;
          }
          if (c.trafficLight && typeof c.trafficLight.penaltySeconds === "number") cfg.trafficLightPenalty = c.trafficLight.penaltySeconds;
          if (c.queue && typeof c.queue.congestionPenaltyMult === "number") cfg.congestionPenaltyMult = c.queue.congestionPenaltyMult;
          if (c.roadHardening) {
            if (typeof c.roadHardening.enabled === "boolean") cfg.roadHardeningEnabled = c.roadHardening.enabled;
            if (typeof c.roadHardening.minGameTime === "number") cfg.roadHardeningMinGameTime = c.roadHardening.minGameTime;
          }
          publish();
          syncPanelFromCfg();
        })
        .catch(function () { publish(); });
    } catch (e) { publish(); }
  }

  // ------------------------------------------------------------------
  // Tuning panel UI
  // ------------------------------------------------------------------
  var PANEL_ID = "optifine-mod-panel";
  var panelEl = null;
  var panelVisible = false;
  var dragState = null;

  function el(tag, cls, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html !== undefined) e.innerHTML = html;
    return e;
  }

  function buildPanel() {
    if (document.getElementById(PANEL_ID)) return document.getElementById(PANEL_ID);
    var style = document.createElement("style");
    style.id = PANEL_ID + "-style";
    style.textContent =
      "#" + PANEL_ID + "{position:fixed;top:80px;right:16px;width:330px;max-height:80vh;overflow-y:auto;" +
      "background:rgba(18,22,30,.94);color:#dfe6f0;font:12px/1.5 'Segoe UI',system-ui,sans-serif;" +
      "border:1px solid #3a4a5f;border-radius:8px;padding:12px 14px;z-index:2147483647;user-select:none;" +
      "box-shadow:0 8px 30px rgba(0,0,0,.6);cursor:default;}\n" +
      "#" + PANEL_ID + " .opf-title{font-size:13px;font-weight:700;color:#7cc4ff;margin-bottom:2px;cursor:move;}\n" +
      "#" + PANEL_ID + " .opf-sub{color:#8aa0b8;font-size:11px;margin-bottom:8px;}\n" +
      "#" + PANEL_ID + " .opf-group{font-weight:700;color:#ffd479;margin:10px 0 4px;border-top:1px solid #2c3648;padding-top:8px;}\n" +
      "#" + PANEL_ID + " .opf-row{display:flex;align-items:center;justify-content:space-between;margin:5px 0;}\n" +
      "#" + PANEL_ID + " .opf-row label{flex:0 0 118px;color:#c7d3e2;}\n" +
      "#" + PANEL_ID + " .opf-row input[type=range]{flex:1;margin:0 6px;}\n" +
      "#" + PANEL_ID + " .opf-row .opf-val{flex:0 0 52px;text-align:right;color:#7cc4ff;font-variant-numeric:tabular-nums;}\n" +
      "#" + PANEL_ID + " .opf-row .opf-val2{flex:0 0 88px;text-align:right;color:#7cc4ff;font-variant-numeric:tabular-nums;}\n" +
      "#" + PANEL_ID + " .opf-toggle{position:relative;width:34px;height:18px;flex:0 0 34px;}\n" +
      "#" + PANEL_ID + " .opf-toggle input{opacity:0;width:0;height:0;}\n" +
      "#" + PANEL_ID + " .opf-slider{position:absolute;cursor:pointer;top:0;left:0;right:0;bottom:0;background:#3a4a5f;border-radius:18px;transition:.15s;}\n" +
      "#" + PANEL_ID + " .opf-slider:before{position:absolute;content:'';height:14px;width:14px;left:2px;top:2px;background:#c7d3e2;border-radius:50%;transition:.15s;}\n" +
      "#" + PANEL_ID + " .opf-toggle input:checked + .opf-slider{background:#2e9e5b;}\n" +
      "#" + PANEL_ID + " .opf-toggle input:checked + .opf-slider:before{transform:translateX(16px);}\n" +
      "#" + PANEL_ID + " .opf-presets{display:flex;gap:6px;margin:8px 0;}\n" +
      "#" + PANEL_ID + " .opf-btn{flex:1;background:#24344a;color:#c7d3e2;border:1px solid #3a4a5f;border-radius:5px;padding:4px 2px;font-size:11px;cursor:pointer;}\n" +
      "#" + PANEL_ID + " .opf-btn:hover{background:#2e4a6b;}\n" +
      "#" + PANEL_ID + " .opf-hint{color:#7a8ea6;font-size:10px;margin-top:6px;line-height:1.4;}\n" +
      "#" + PANEL_ID + " .opf-close{float:right;cursor:pointer;color:#8aa0b8;font-size:14px;}\n" +
      "#" + PANEL_ID + " .opf-close:hover{color:#fff;}\n";
    document.head.appendChild(style);

    var panel = el("div", "", "");
    panel.id = PANEL_ID;
    panel.style.display = "none";

    var title = el("div", "opf-title", '<span class="opf-close" id="' + PANEL_ID + '-close">&times;</span>Trafficity Optifine <span style="color:#8aa0b8;font-weight:400">(F6)</span>');
    var sub = el("div", "opf-sub", "实时调参 · 改完立即生效 · 游戏内保存由主进程负责");
    panel.appendChild(title);
    panel.appendChild(sub);

    // Presets
    var presets = el("div", "opf-presets", "");
    var mkPreset = function (label, vals) {
      var b = el("button", "opf-btn", label);
      b.onclick = function () {
        for (var k in vals) if (Object.prototype.hasOwnProperty.call(vals, k)) cfg[k] = vals[k];
        publish();
        syncPanelFromCfg();
        modLog("preset " + label + " applied");
      };
      return b;
    };
    presets.appendChild(mkPreset("车流优先", { restAtHomeMin: 1, restAtHomeMax: 4, waitAtDestinationMin: 1, waitAtDestinationMax: 2, extraLegWaitScale: 0, noDestRetryScale: 0.15 }));
    presets.appendChild(mkPreset("平衡", { restAtHomeMin: 8, restAtHomeMax: 25, waitAtDestinationMin: 2, waitAtDestinationMax: 8, extraLegWaitScale: 1, noDestRetryScale: 1 }));
    presets.appendChild(mkPreset("流畅优先", { restAtHomeMin: 120, restAtHomeMax: 360, waitAtDestinationMin: 15, waitAtDestinationMax: 60, extraLegWaitScale: 2, noDestRetryScale: 1.5 }));
    panel.appendChild(presets);

    // Build a slider row
    function sliderRow(label, key, min, max, step, fmt, valWidth) {
      var row = el("div", "opf-row");
      var lab = el("label", "", label);
      var inp = document.createElement("input");
      inp.type = "range";
      inp.min = String(min);
      inp.max = String(max);
      inp.step = String(step);
      inp.value = String(cfg[key] !== undefined ? cfg[key] : DEFAULTS[key]);
      var val = el("div", valWidth === "wide" ? "opf-val2" : "opf-val", "");
      function refresh() {
        var v = parseFloat(inp.value);
        cfg[key] = v;
        val.textContent = fmt ? fmt(v) : String(Math.round(v * 100) / 100);
        publish();
      }
      inp.addEventListener("input", refresh);
      inp.addEventListener("change", refresh);
      refresh();
      row.appendChild(lab);
      row.appendChild(inp);
      row.appendChild(val);
      return { row: row, inp: inp, refresh: refresh };
    }

    // Build a toggle row
    function toggleRow(label, key) {
      var row = el("div", "opf-row");
      var lab = el("label", "", label);
      var t = el("label", "opf-toggle", "");
      var inp = document.createElement("input");
      inp.type = "checkbox";
      inp.checked = !!cfg[key];
      var slider = el("span", "opf-slider", "");
      t.appendChild(inp);
      t.appendChild(slider);
      inp.addEventListener("change", function () {
        cfg[key] = inp.checked;
        publish();
        modLog("toggle " + key + "=" + inp.checked);
      });
      row.appendChild(lab);
      row.appendChild(t);
      return { row: row, inp: inp };
    }

    var rows = {};

    // --- Traffic volume ---
    panel.appendChild(el("div", "opf-group", "交通量与居民出行（数值越小出门越频繁）"));
    rows.rest = sliderRow("在家休息(秒)", "restAtHomeMin", 0, 300, 1, function (v) {
      return Math.round(cfg.restAtHomeMin) + "-" + Math.round(cfg.restAtHomeMax) + "s";
    }, "wide");
    panel.appendChild(rows.rest.row);
    rows.restMax = sliderRow("在家最久(秒)", "restAtHomeMax", 0, 600, 1, function (v) { return Math.round(v) + "s"; });
    panel.appendChild(rows.restMax.row);
    rows.wait = sliderRow("目的地停留(秒)", "waitAtDestinationMin", 0, 60, 1, function (v) {
      return Math.round(cfg.waitAtDestinationMin) + "-" + Math.round(cfg.waitAtDestinationMax) + "s";
    }, "wide");
    panel.appendChild(rows.wait.row);
    rows.waitMax = sliderRow("停留最久(秒)", "waitAtDestinationMax", 0, 120, 1, function (v) { return Math.round(v) + "s"; });
    rows.legScale = sliderRow("额外在家等待", "extraLegWaitScale", 0, 2, 0.05, function (v) { return Math.round(v * 100) + "%"; });
    panel.appendChild(rows.legScale.row);
    rows.ndScale = sliderRow("无车位重试等待", "noDestRetryScale", 0.1, 2, 0.05, function (v) { return Math.round(v * 100) + "%"; });
    panel.appendChild(rows.ndScale.row);
    panel.appendChild(el("div", "opf-hint", "说明：「额外在家等待」是基础休息外额外多待在家的时间（正常难度默认约10~20秒），调到0%即取消额外等待、休息完立刻出门；「无车位重试等待」是找不到目的地或空车位后，重新尝试前等待的时间比例。想街上车多直接点「车流优先」。"));
    panel.appendChild(rows.waitMax.row);

    // --- Speed ---
    panel.appendChild(el("div", "opf-group", "速度"));
    rows.hw = sliderRow("快速路(≥3车道)", "highwaySpeedMult", 1, 4, 0.1, function (v) { return v.toFixed(1) + "x"; });
    panel.appendChild(rows.hw.row);
    rows.hwsec = sliderRow("次快速路(2车道)", "secondarySpeedMult", 1, 3, 0.1, function (v) { return v.toFixed(1) + "x"; });
    panel.appendChild(rows.hwsec.row);
    rows.hwroute = sliderRow("高速选路权重", "highwayRouteBonus", 0, 10, 0.5, function (v) { return v.toFixed(1) + "s/段"; });
    panel.appendChild(rows.hwroute.row);
    rows.cruise = sliderRow("屏外巡航", "offScreenCruiseMult", 0.5, 4, 0.1, function (v) { return v.toFixed(1) + "x"; });
    panel.appendChild(rows.cruise.row);

    // --- Rendering (aggressive) ---
    panel.appendChild(el("div", "opf-group", "渲染（激进策略）"));
    rows.cull = toggleRow("视口裁剪", "viewportCullEnabled");
    panel.appendChild(rows.cull.row);
    rows.cullMargin = sliderRow("裁剪边距", "viewportCullMargin", 0, 400, 10, function (v) { return Math.round(v) + "px"; });
    panel.appendChild(rows.cullMargin.row);
    rows.agg = toggleRow("激进裁剪(更小视口)", "aggressiveCull");
    panel.appendChild(rows.agg.row);
    rows.zone = sliderRow("区带倍率", "renderZoneMult", 0.5, 3, 0.1, function (v) { return v.toFixed(1) + "x"; });
    panel.appendChild(rows.zone.row);
    rows.outer = toggleRow("外圈传送回家", "outerTeleport");
    panel.appendChild(rows.outer.row);

    // --- Road network ---
    panel.appendChild(el("div", "opf-group", "路网"));
    rows.rh = toggleRow("道路硬化(运行中禁修路)", "roadHardeningEnabled");
    panel.appendChild(rows.rh.row);
    rows.rhgt = sliderRow("硬化最小游戏时间", "roadHardeningMinGameTime", 0, 300, 5, function (v) { return Math.round(v) + "s"; });
    panel.appendChild(rows.rhgt.row);

    // --- Routing / perf ---
    panel.appendChild(el("div", "opf-group", "路由与性能"));
    rows.rf = sliderRow("路由修复预算", "routeFixBudgetMs", 2, 30, 1, function (v) { return Math.round(v) + "ms"; });
    panel.appendChild(rows.rf.row);
    rows.sr = sliderRow("寻路修复预算", "strandedRepairBudget", 10, 200, 5, function (v) { return Math.round(v); });
    panel.appendChild(rows.sr.row);
    rows.tl = sliderRow("红绿灯惩罚", "trafficLightPenalty", 0, 15, 1, function (v) { return Math.round(v) + "s"; });
    panel.appendChild(rows.tl.row);
    rows.cong = sliderRow("拥堵惩罚", "congestionPenaltyMult", 1, 20, 1, function (v) { return Math.round(v) + "x"; });
    panel.appendChild(rows.cong.row);

    // --- Highway brush ---
    panel.appendChild(el("div", "opf-group", "高速公路刷子（涂抹=标记高速）"));
    var brushRow = el("div", "opf-row");
    var brushLab = el("label", "", "刷子模式");
    var brushT = el("label", "opf-toggle", "");
    var brushInp = document.createElement("input");
    brushInp.type = "checkbox";
    brushInp.checked = !!cfg.brushEnabled;
    var brushSl = el("span", "opf-slider", "");
    brushT.appendChild(brushInp);
    brushT.appendChild(brushSl);
    brushInp.addEventListener("change", function () {
      cfg.brushEnabled = brushInp.checked;
      brush.enabled = brushInp.checked;
      if (brush.enabled) { try { brushInp.blur(); } catch (e3) {} }
      publish();
      brushEnsureDraw();
      modLog("brush enabled=" + brushInp.checked);
    });
    brushRow.appendChild(brushLab);
    brushRow.appendChild(brushT);
    panel.appendChild(brushRow);
    rows.brush = { inp: brushInp };

    var brushR = sliderRow("刷子半径", "brushRadius", 5, 160, 1, function (v) { return Math.round(v) + "m"; });
    brushR.inp.addEventListener("input", function () { brush.radius = parseFloat(brushR.inp.value); });
    panel.appendChild(brushR.row);
    rows.brushR = brushR;

    var brushBtns = el("div", "opf-presets", "");
    var clearAll = el("button", "opf-btn", "清除全部标记");
    clearAll.onclick = function () { brushClearAll(); };
    var brushApply = el("button", "opf-btn", "立即推送标记");
    brushApply.onclick = function () { brushPushMarks(); };
    var openHwUi = el("button", "opf-btn", "高速控制台(U)");
    openHwUi.onclick = function () { toggleHighwayUi(); };
    brushBtns.appendChild(clearAll); brushBtns.appendChild(brushApply); brushBtns.appendChild(openHwUi);
    panel.appendChild(brushBtns);
    panel.appendChild(el("div", "opf-hint", "刷子 H 键开关，高速控制台按 U。左键=标为高速（按高速倍率提速），右键=取消。支持撤销，随存档保存。"));

    panel.appendChild(el("div", "opf-hint", "开启刷子在游戏画面上：左键拖动涂抹=标记为高速（≥3车道/2.5倍速）；右键拖动=取消标记。标记随存档保存，保存后重载游戏仍生效。"));

    panel.appendChild(el("div", "opf-hint", "提示：调完即可关面板(F6)。车流优先=更多车更热闹但更吃性能；流畅优先=更少车更顺滑。道路硬化开启时运行中不能修路，需先暂停(空格)。"));

    document.body.appendChild(panel);

    // Close button
    var closeBtn = document.getElementById(PANEL_ID + "-close");
    if (closeBtn) closeBtn.onclick = function () { setPanelVisible(false); };

    // Drag
    title.addEventListener("mousedown", function (e) {
      dragState = { dx: e.clientX - panel.offsetLeft, dy: e.clientY - panel.offsetTop };
      e.preventDefault();
    });
    document.addEventListener("mousemove", function (e) {
      if (!dragState) return;
      panel.style.left = (e.clientX - dragState.dx) + "px";
      panel.style.top = (e.clientY - dragState.dy) + "px";
      panel.style.right = "auto";
    });
    document.addEventListener("mouseup", function () { dragState = null; });

    panel._rows = rows;
    return panel;
  }

  function syncPanelFromCfg() {
    try {
      var p = document.getElementById(PANEL_ID);
      if (!p || !p._rows) return;
      var rows = p._rows;
      function setSlider(spec, key) {
        if (spec && spec.inp) {
          spec.inp.value = String(cfg[key] !== undefined ? cfg[key] : DEFAULTS[key]);
          if (spec.refresh) spec.refresh();
        }
      }
      setSlider(rows.rest, "restAtHomeMin");
      setSlider(rows.restMax, "restAtHomeMax");
      setSlider(rows.wait, "waitAtDestinationMin");
      setSlider(rows.waitMax, "waitAtDestinationMax");
      setSlider(rows.hw, "highwaySpeedMult");
      setSlider(rows.hwsec, "secondarySpeedMult");
      setSlider(rows.hwroute, "highwayRouteBonus");
      setSlider(rows.cruise, "offScreenCruiseMult");
      setSlider(rows.cullMargin, "viewportCullMargin");
      setSlider(rows.zone, "renderZoneMult");
      setSlider(rows.rhgt, "roadHardeningMinGameTime");
      setSlider(rows.rf, "routeFixBudgetMs");
      setSlider(rows.sr, "strandedRepairBudget");
      setSlider(rows.tl, "trafficLightPenalty");
      if (rows.legScale) setSlider(rows.legScale, "extraLegWaitScale");
      if (rows.ndScale) setSlider(rows.ndScale, "noDestRetryScale");
      setSlider(rows.cong, "congestionPenaltyMult");
      setSlider(rows.brushR, "brushRadius");
      if (rows.cull && rows.cull.inp) rows.cull.inp.checked = !!cfg.viewportCullEnabled;
      if (rows.agg && rows.agg.inp) rows.agg.inp.checked = !!cfg.aggressiveCull;
      if (rows.outer && rows.outer.inp) rows.outer.inp.checked = !!cfg.outerTeleport;
      if (rows.rh && rows.rh.inp) rows.rh.inp.checked = !!cfg.roadHardeningEnabled;
      if (rows.brush && rows.brush.inp) {
        rows.brush.inp.checked = !!cfg.brushEnabled;
        brush.enabled = !!cfg.brushEnabled;
      }
      if (rows.brushR && rows.brushR.inp) brush.radius = parseFloat(rows.brushR.inp.value) || 15;
    } catch (e) {}
  }

  function setPanelVisible(v) {
    panelVisible = v;
    try {
      if (!panelEl) panelEl = buildPanel();
      panelEl.style.display = v ? "block" : "none";
    } catch (e) {}
  }

  function togglePanel() {
    setPanelVisible(!panelVisible);
  }

  function setupHotkey() {
    document.addEventListener("keydown", function (e) {
      try {
        if (brush.enabled && !e.ctrlKey && !e.metaKey && !e.altKey) {
          var kk = (e.key || "").toLowerCase();
          if (kk === "w" || kk === "a" || kk === "s" || kk === "d") {
            var aeW = document.activeElement;
            if (aeW && aeW.closest && aeW.closest("#" + PANEL_ID) && aeW.blur) aeW.blur();
          }
        }
        if (e.key === "F6") {
          e.preventDefault();
          e.stopPropagation();
          togglePanel();
        } else if (e.key === "u" || e.key === "U") {
          var aeU = document.activeElement;
          if (aeU && (aeU.tagName === "INPUT" || aeU.tagName === "TEXTAREA")) { if (aeU.type !== "range" && aeU.type !== "checkbox") return; }
          e.preventDefault(); e.stopPropagation(); toggleHighwayUi();
          modLog("highway UI toggled");
        } else if (e.key === "h" || e.key === "H") {
          // v2.32: H toggles the highway brush (H = Highway). Ignore while
          // typing in the panel's inputs.
          var ae = document.activeElement;
          if (ae && (ae.tagName === "INPUT" || ae.tagName === "TEXTAREA")) return;
          e.preventDefault();
          e.stopPropagation();
          brush.enabled = !brush.enabled;
          if (brush.enabled) { try { var aeB = document.activeElement; if (aeB && aeB.blur) aeB.blur(); } catch (e3) {} }
          cfg.brushEnabled = brush.enabled;
          publish();
          try {
            var p = document.getElementById(PANEL_ID);
            if (p && p._rows && p._rows.brush && p._rows.brush.inp) p._rows.brush.inp.checked = brush.enabled;
          } catch (e2) {}
          brushEnsureDraw();
          modLog("brush hotkey enabled=" + brush.enabled);
        }
      } catch (e2) {}
    }, true);
  }

  // ------------------------------------------------------------------
  // Memory guard (v2.29: frame-safe GC + leak/oom defense)
  // ------------------------------------------------------------------
  // v2.28 bug: _queueGc() waited on requestIdleCallback(timeout:3000).
  // The game never idles, so the queued GC never ran and the heap climbed
  // 1480 -> 1843MB in ~98s (log 08:37:30 -> 08:39:08) until the OS killed
  // the renderer with render-process-gone(oom). v2.29 uses setTimeout(0),
  // which is guaranteed to run right after the current task/frame.
  // v2.38.2: threshold lowered from 1700/1850 -> 1300/1500. The renderer's
  // JS heap stays ~1.2-1.3GB but the PROCESS (PM) climbs to 4.2GB+ because of
  // native TypedArray/ArrayBuffer backing stores. Collecting the JS heap
  // earlier helps the GC find and free dead SharedArrayBuffers, and keeps the
  // heap far away from the ~4.4GB commit limit so a stutter burst can't push
  // us over the edge.
  // v2.38.5: revert v2.47's 2400/3000 raise. The renderer's JS heap climbs
  // 100-400MB/frame during active sim and hits 2400MB within ~30s, so a
  // 2400MB threshold only fires when the process is already near the ~4.4GB
  // commit limit -> render-process-gone(oom). Collect early (1300/1500) to
  // keep the heap far from the limit; the 5-10s GC stutter is far better
  // than a crash.
  var GC_THRESHOLD_MB = 1300;   // low watermark -> collect (8s cooldown)
  var GC_HARD_MB = 1500;       // emergency -> collect (4s cooldown)
  var _gcLastAt = 0;
  var _gcQueued = false;
  var _gcRunning = false;
  var _lastHeap = 0;           // leak detection: size at last non-GC check
  var _lastHeapAt = 0;

  function _doGc(why) {
    if (_gcRunning || typeof gc !== "function") return;
    _gcRunning = true;
    try {
      var m = performance.memory;
      var before = m ? m.usedJSHeapSize : 0;
      gc(); // full stop-the-world collect
      _gcLastAt = Date.now();
      try {
        var after = m ? m.usedJSHeapSize : 0;
        if (window.trafficityDesktop && window.trafficityDesktop.modLog) {
          window.trafficityDesktop.modLog(
            "manual-gc " + why + " heap=" + Math.round(before / 1048576) +
            "->" + Math.round(after / 1048576) + "MB reclaimed=" +
            Math.round((before - after) / 1048576) + "MB"
          );
        }
      } catch (e2) {}
    } catch (e) {}
    _gcRunning = false;
  }

  function _runGcIfNeeded(force) {
    try {
      var m = performance.memory;
      if (!m) return;
      var now = Date.now();
      var used = m.usedJSHeapSize;
      var gap = force ? 4000 : 8000;
      if (now - _gcLastAt < gap) return;
      if (used > GC_HARD_MB * 1048576) {
        _doGc("hard");
        // v2.38.6: hard pressure -> also soft-restart car-workers to release
        // their native span-tree / route-cache memory (5 min cooldown inside).
        try { _softRestartWorkers("hard"); } catch (e) {}
        // v2.38.10 (ModernFix): also actively release off-screen car paths.
        try { _postWorkerReleasePaths("hard"); } catch (e) {}
        return;
      }
      if (used > GC_THRESHOLD_MB * 1048576) { _doGc("threshold"); return; }
      // Leak detection: grew >150MB in under 15s while above 600MB -> collect.
      // v2.38.5: tightened from v2.47's 500MB/60s/1200MB (too lenient - the
      // heap grows 400MB in a single frame). Catches the fast climb before it
      // reaches the commit limit.
      if (_lastHeapAt > 0 && used > 600 * 1048576) {
        var dt = now - _lastHeapAt;
        var grew = used - _lastHeap;
        if (dt > 0 && dt < 15000 && grew > 150 * 1048576) { _doGc("growth"); return; }
      }
      _lastHeap = used;
      _lastHeapAt = now;
    } catch (e) {}
  }

  function _queueGc(force) {
    if (_gcQueued) return;
    _gcQueued = true;
    // setTimeout(0) is guaranteed to run after the current task, so the
    // stop-the-world gc() lands between frames (never mid-frame). This is
    // the critical fix: requestIdleCallback never fired in a busy renderer.
    setTimeout(function () {
      _gcQueued = false;
      _runGcIfNeeded(force);
    }, 0);
  }

  // ------------------------------------------------------------------
  // v2.38.6 worker soft-restart safety net (方案1)
  // When the renderer heap stays high, dump + restore all car-workers via
  // the game's own roundTripCarWorkers() (proven save/load path), then force
  // a GC inside each worker. This rebuilds each worker's ParallelPathingManager
  // and drops stale span-tree / route-cache objects, releasing native memory
  // that a plain renderer gc() cannot reach. Cooldown prevents stutter storms.
  // ------------------------------------------------------------------
  var _workerRestartLastAt = 0;
  var _workerRestartRunning = false;

  function _postWorkerGc() {
    try {
      var ws = (window.__TRAFFICITY_MOD_CFG__ && window.__TRAFFICITY_MOD_CFG__.gameState)
        ? window.__TRAFFICITY_MOD_CFG__.gameState.carWorkers
        : null;
      if (!ws) ws = (window.nk && window.nk().carWorkers) ? window.nk().carWorkers : null;
      if (!ws || !ws.length) return;
      for (var i = 0; i < ws.length; i++) {
        try { ws[i].postMessage({ type: "optifine-gc" }); } catch (e) {}
      }
    } catch (e) {}
  }

  // v2.38.10 (ModernFix): actively release off-screen car path/route data.
  // The worker keeps every car's ResidentCarPath + route lane-span-trees alive
  // for the whole session; the span-tree pool only shrinks after an error.
  // This posts a message that frees path/route data for cars outside the
  // viewport (they rebuild it lazily when they re-enter) and fully releases
  // parked cars (route + path), then runs gc() inside the worker. Note: we do
  // NOT call releaseAllRoutingSpanPoolObjects() here - that clears the span
  // trees of ACTIVE in-viewport cars too and breaks their routing, so it is
  // only safe after an error. This is the "release_protochunks" analog from
  // ModernFix - actively evict data instead of waiting for GC.
  var _releasePathsLastAt = 0;
  var _releasePathsRunning = false;
  function _postWorkerReleasePaths(why) {
    if (_releasePathsRunning) return;
    var now = Date.now();
    if (now - _releasePathsLastAt < 120000) return; // 2 min cooldown
    var ws = window.__optifineCarWorkers || null;
    if (!ws) ws = (window.__TRAFFICITY_MOD_CFG__ && window.__TRAFFICITY_MOD_CFG__.gameState)
      ? window.__TRAFFICITY_MOD_CFG__.gameState.carWorkers
      : null;
    if (!ws) ws = (window.nk && window.nk().carWorkers) ? window.nk().carWorkers : null;
    if (!ws || !ws.length) {
      modLog("release-paths skipped: no carWorkers (optifine=" + (!!window.__optifineCarWorkers) +
        " cfg=" + (!!(window.__TRAFFICITY_MOD_CFG__ && window.__TRAFFICITY_MOD_CFG__.gameState)) +
        " nk=" + (typeof window.nk) + ") why=" + why);
      return;
    }
    _releasePathsRunning = true;
    _releasePathsLastAt = now;
    var done = 0;
    for (var i = 0; i < ws.length; i++) {
      try {
        ws[i].postMessage({ type: "optifine-release-paths" });
        done++;
      } catch (e) {}
    }
    modLog("release-paths sent to " + done + " workers why=" + why);
    setTimeout(function () { _releasePathsRunning = false; }, 3000);
  }

  // v2.38.11 (zombie cars): the traffic-eraser brush teleports cars home via
  // tt(), which fails when the home building is missing/invalid or has no
  // empty parking/garage - those cars stay on the road forever and the brush
  // can't remove them. This posts a message that force-removes such cars in
  // the worker (tn()/ev() despawn + "car purged" so the Router cleans the
  // render node). Runs on a 90s cooldown and also right after the brush is
  // used, so the player's erase action actually clears the stuck cars.
  var _clearZombiesLastAt = 0;
  var _clearZombiesRunning = false;
  function _postWorkerClearZombies(why) {
    if (_clearZombiesRunning) return;
    var now = Date.now();
    if (now - _clearZombiesLastAt < 90000) return; // 90s cooldown
    var ws = window.__optifineCarWorkers || null;
    if (!ws) ws = (window.__TRAFFICITY_MOD_CFG__ && window.__TRAFFICITY_MOD_CFG__.gameState)
      ? window.__TRAFFICITY_MOD_CFG__.gameState.carWorkers
      : null;
    if (!ws) ws = (window.nk && window.nk().carWorkers) ? window.nk().carWorkers : null;
    if (!ws || !ws.length) return;
    _clearZombiesRunning = true;
    _clearZombiesLastAt = now;
    var done = 0;
    for (var i = 0; i < ws.length; i++) {
      try {
        ws[i].postMessage({ type: "optifine-force-clear-zombies" });
        done++;
      } catch (e) {}
    }
    modLog("clear-zombies sent to " + done + " workers why=" + why);
    setTimeout(function () { _clearZombiesRunning = false; }, 3000);
  }

  window.__trafficityClearZombies = function (why) {
    try { _postWorkerClearZombies(why || "manual"); } catch (e) {}
  };

  function _softRestartWorkers(why) {
    if (_workerRestartRunning) return;
    var now = Date.now();
    if (now - _workerRestartLastAt < 300000) return; // 5 min cooldown
    if (typeof window.roundTripCarWorkers !== "function") return;
    _workerRestartRunning = true;
    _workerRestartLastAt = now;
    modLog("worker-restart start why=" + why);
    try {
      var p = window.roundTripCarWorkers();
      if (p && typeof p.then === "function") {
        p.then(function (r) {
          try {
            _postWorkerGc();
            if (typeof gc === "function") gc();
            modLog("worker-restart done ok=" + (r && r.ok) + " cars=" + (r && r.before ? r.before.length : "?"));
          } catch (e) {}
          _workerRestartRunning = false;
        }).catch(function (e) {
          modLog("worker-restart failed " + String(e && e.message || e));
          _workerRestartRunning = false;
        });
      } else {
        _postWorkerGc();
        _workerRestartRunning = false;
      }
    } catch (e) {
      modLog("worker-restart error " + String(e && e.message || e));
      _workerRestartRunning = false;
    }
  }

  window.__trafficitySoftRestartWorkers = function (why) {
    try { _softRestartWorkers(why || "manual"); } catch (e) {}
  };

  window.__trafficityReleasePaths = function (why) {
    try { _postWorkerReleasePaths(why || "manual"); } catch (e) {}
  };

  // Main process calls this when IT sees the renderer heap climbing.
  window.__trafficityForceGc = function (why) {
    try { _queueGc(true); } catch (e) {}
  };

  // v2.38.2: main process escalates traffic throttling when the PROCESS
  // memory (workingSetSize) climbs. Level 0 = normal, 1 = mild, 2 = strong,
  // 3 = emergency (also teleports off-screen cars home). The patched Router
  // copies cfg.throttleLevel into optifineCfgBuffer[17] every frame, and the
  // car workers multiply their rest/wait times by (1 + level*3).
  var _opfUserOuter;
var _opfEmgUntil;
window.__trafficitySetThrottle = function (level) {
    try {
      level = Math.max(0, Math.min(3, Math.floor(level || 0)));
      cfg.throttleLevel = level;
      // Emergency pressure-relief: only temporarily force outerTeleport during
      // a memory emergency, then restore the player's own choice shortly after.
      if (_opfUserOuter === undefined || _opfUserOuter === null) _opfUserOuter = !!cfg.outerTeleport;
      if (level >= 3) {
        cfg.outerTeleport = true;
        // v2.38.6: keep off-screen cars teleported home longer during a memory
        // emergency so the renderer PM drops fast (was 20s, too short to help).
        _opfEmgUntil = Date.now() + 60000;
      } else if (level === 0) {
        if (!(_opfEmgUntil && Date.now() < _opfEmgUntil)) {
          cfg.outerTeleport = _opfUserOuter;
        }
      }
      modLog("throttle set to " + level);
    } catch (e) {}
  };

  function startPeriodicGc() {
    if (typeof gc !== "function") return;
    var intervalSec = 15;
    try {
      fetch("/mod/config.json")
        .then(function (r) { return r.json(); })
        .then(function (c) {
          if (c && c.rendererGc) {
            if (c.rendererGc.intervalSeconds) intervalSec = c.rendererGc.intervalSeconds;
            if (c.rendererGc.thresholdMb) GC_THRESHOLD_MB = c.rendererGc.thresholdMb;
            if (c.rendererGc.hardMb) GC_HARD_MB = c.rendererGc.hardMb;
          }
          schedule(intervalSec);
        })
        .catch(function () { schedule(intervalSec); });
    } catch (e) { schedule(intervalSec); }
  }
  function schedule(sec) {
    setInterval(function () {
      try {
        var m = performance.memory;
        if (m && m.usedJSHeapSize > GC_THRESHOLD_MB * 1048576) _queueGc(false);
        // v2.38.7: every 5 min, soft-restart workers to prevent gradual
        // native-memory climb even when the JS heap looks fine.
        try {
          if (Date.now() - _workerRestartLastAt > 300000) _softRestartWorkers("periodic");
        } catch (e) {}
        // v2.38.10 (ModernFix): every 2 min, actively release off-screen paths.
        try { _postWorkerReleasePaths("periodic"); } catch (e) {}
        // v2.38.11 (zombie cars): every 2 min, force-clear stuck cars the
        // brush can't teleport home.
        try { _postWorkerClearZombies("periodic"); } catch (e) {}
      } catch (e) {}
    }, sec * 1000);
  }

  // v2.38.11 (zombie cars): when the player actively uses the traffic-eraser
  // brush, also force-clear zombie cars so stuck cars actually disappear.
  setInterval(function () {
    try {
      var nk = window.nk;
      if (!nk || !nk().cursorMode) return;
      if (nk().cursorMode.mode === "traffic eraser" && nk().mouseIsDown) {
        _postWorkerClearZombies("brush");
      }
    } catch (e) {}
  }, 1000);

  // ------------------------------------------------------------------
  // Perf probe (unchanged)
  // ------------------------------------------------------------------
  function modLog(msg) {
    try {
      if (window.trafficityDesktop && typeof window.trafficityDesktop.modLog === "function") {
        window.trafficityDesktop.modLog(msg);
        return;
      }
    } catch (e) {}
    try { console.log("[TrafficityMod][perf] " + msg); } catch (e) {}
  }
  function startPerfProbe() {
    var gapMs = 120;
    var lastT = performance.now();
    var lastGc = null;
    var heapAtLast = 0;
    try {
      fetch("/mod/config.json")
        .then(function (r) { return r.json(); })
        .then(function (c) {
          if (c && c.perfLog && c.perfLog.frameGapMs) gapMs = c.perfLog.frameGapMs;
        })
        .catch(function () {});
    } catch (e) {}
    try {
      if (typeof PerformanceObserver === "function") {
        var po = new PerformanceObserver(function (list) {
          try {
            var entries = list.getEntries();
            for (var i = 0; i < entries.length; i++) {
              var e = entries[i];
              lastGc = { kind: e.kind === 1 ? "major" : e.kind === 2 ? "minor" : "?", ms: Math.round(e.duration), at: Math.round(performance.now()) };
              if (e.duration > 15) modLog("GC " + lastGc.kind + " " + Math.round(e.duration) + "ms heap=" + (performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : "?") + "MB");
            }
          } catch (e2) {}
        });
        // v2.38.2: DO NOT observe GC entries. Chromium keeps every GC
        // PerformanceEntry in a buffer that is never drained, so the
        // PerformanceObserver itself leaked native memory over hours of
        // play (a major contributor to the 4.2GB PM). lastGc stays null and
        // the frame log reports "noGC" - an acceptable trade for stopping
        // the leak.
      }
    } catch (e) {}
    function tick() {
      try {
        var now = performance.now();
        var gap = now - lastT;
        lastT = now;
        if (gap > gapMs) {
          var heap = performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : -1;
          var gcInfo = lastGc ? " lastGC=" + lastGc.kind + "(" + lastGc.ms + "ms@" + (now - lastGc.at) + "ms ago)" : " noGC";
          modLog("frame " + Math.round(gap) + "ms heap=" + heap + "MB" + gcInfo + (heapAtLast ? " heapDelta=" + (heap - heapAtLast) + "MB" : ""));
          heapAtLast = heap;
        }
      } catch (e) {}
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  // ------------------------------------------------------------------
  // Highway brush (v2.28): paint roads to mark them as highways.
  // Marks live in window.__OPTIFINE_HIGHWAY_MARKS__ ({id:true}) and are
  // consumed by the patched Router (lane-class inject) + saved into the
  // save whitelist via __optifineHighway.
  // ------------------------------------------------------------------
  var brush = {
    enabled: false,
    radius: 50,
    mouse: { x: 0, y: 0, inside: false },
    overlay: null,
    ctx: null,
    dragging: false,
    paintMode: true,
    lastPaint: 0
  };
  var brushLoaded = false;
  var brushLoadedSaveRef = null;
  var brushDrawRunning = false;

  function brushInit() {
    // v2.30 fix: renderer-mod.js is injected in <head> (see build_modded_asar.py:
    // '<script src="/mod/renderer-mod.js"></script></head><body>'), so at boot
    // document.body does NOT exist yet. The old code did
    // document.body.appendChild(ov) immediately and the exception was swallowed
    // by catch{}, which silently disabled the whole brush (no listeners ever
    // registered -> painting did nothing, while the F6 panel still worked
    // because buildPanel() runs 5s later). Now we wait for the body.
    var initNow = function () {
      try {
        brush.radius = cfg.brushRadius || 50;
        if (!window.__OPTIFINE_HIGHWAY_MARKS__) window.__OPTIFINE_HIGHWAY_MARKS__ = {};
        var ov = document.createElement("canvas");
        ov.id = "optifine-brush-overlay";
        ov.style.cssText = "position:fixed;top:0;left:0;pointer-events:none;z-index:2147483646;";
        document.body.appendChild(ov);
        brush.overlay = ov;
        brush.ctx = ov.getContext("2d");
        function resize() {
          ov.width = window.innerWidth || document.documentElement.clientWidth || 1;
          ov.height = window.innerHeight || document.documentElement.clientHeight || 1;
        }
        resize();
        window.addEventListener("resize", resize);
        document.addEventListener("mousedown", brushMouseDown, true);
        document.addEventListener("mousemove", brushMouseMove, true);
        document.addEventListener("mouseup", function () { brush.dragging = false; }, true);
        document.addEventListener("mouseleave", function () { brush.mouse.inside = false; }, true);
        document.addEventListener("contextmenu", brushContextMenu, true);
        // Poll for the loaded save (loaded once) so brush marks survive reload.
        setInterval(function () { brushLoadFromSave(); }, 1500);
        brushLoadFromSave();
        modLog("brush init ok (body ready, overlay attached)");
      } catch (e) {
        modLog("brush init error: " + ((e && e.stack) || e));
      }
    };
    if (document.body) { initNow(); return; }
    // Body not ready yet: wait for DOMContentLoaded, with a poll fallback.
    var tries = 0;
    var poll = setInterval(function () {
      tries++;
      if (document.body) { clearInterval(poll); initNow(); }
      else if (tries > 30) { clearInterval(poll); modLog("brush init deferred: body never appeared (tries=" + tries + ")"); }
    }, 500);
    try {
      document.addEventListener("DOMContentLoaded", function () {
        clearInterval(poll);
        if (document.body) initNow();
      });
    } catch (e) {
      modLog("brush init DOMContentLoaded add error: " + ((e && e.message) || e));
    }
  }

  function brushOnPanel(e) {
    try {
      var t = e.target;
      if (t && t.closest && t.closest("#" + PANEL_ID)) return true;
    } catch (e2) {}
    return false;
  }

  function brushLoadFromSave() {
    try {
      var ss = window.__OPTIFINE_SAVE_STATE__;
      if (!ss || !ss.laneSections) return;
      if (brushLoaded && brushLoadedSaveRef === ss) return;
      var marks = window.__OPTIFINE_HIGHWAY_MARKS__;
      if (!marks) { marks = {}; window.__OPTIFINE_HIGHWAY_MARKS__ = marks; }
      // Drop marks belonging to a different save before applying this one.
      for (var oldK in marks) delete marks[oldK];
      var saved = ss.__optifineHighway;
      var n = 0;
      if (saved) {
        for (var k in saved) if (saved[k]) { marks[k] = true; n++; }
      }
      brushLoaded = true;
      brushLoadedSaveRef = ss;
      window.__OPTIFINE_HW_DIRTY_REV__ = (window.__OPTIFINE_HW_DIRTY_REV__ || 0) + 1;
      if (n > 0) { try { modLog('brush loaded ' + n + ' marks from save (pushing to workers)'); } catch (e3) {} }
      brushEnsureDraw();
    } catch (e) {}
  }

  var brushUndoStack = [];
  var hwUiEl = null;
  var hwUiVisible = false;
  var hwDragState = null;

  function brushPushMarks() {
    try {
      var marks = window.__OPTIFINE_HIGHWAY_MARKS__ || {};
      var ss = window.__OPTIFINE_SAVE_STATE__;
      if (ss) { var hm = {}; for (var k in marks) if (marks[k]) hm[k] = true; ss.__optifineHighway = hm; }
      window.__OPTIFINE_HW_DIRTY_REV__ = (window.__OPTIFINE_HW_DIRTY_REV__ || 0) + 1;
    } catch (e) {}
  }

  function brushUndo() {
    try {
      var entry = brushUndoStack.pop();
      if (!entry) { modLog('brush undo: nothing to undo'); return false; }
      var marks = window.__OPTIFINE_HIGHWAY_MARKS__;
      for (var i = 0; i < entry.ids.length; i++) {
        var id = entry.ids[i];
        if (entry.prev[i]) marks[id] = true; else delete marks[id];
      }
      brushPushMarks(); brushEnsureDraw(); modLog('brush undo ' + entry.ids.length + ' sections');
      return true;
    } catch (e) { return false; }
  }

  function brushClearAll() {
    try {
      var marks = window.__OPTIFINE_HIGHWAY_MARKS__;
      if (marks) for (var k in marks) delete marks[k];
      brushUndoStack = []; brushPushMarks(); brushEnsureDraw();
      modLog('brush cleared all highway marks');
    } catch (e2) {}
  }

  function toggleBrushEnabled(on) {
    try {
      brush.enabled = (typeof on === 'boolean') ? on : !brush.enabled;
      cfg.brushEnabled = brush.enabled; publish();
      if (brush.enabled) { try { var ae = document.activeElement; if (ae && ae.blur) ae.blur(); } catch (e2) {} }
      try { var p = document.getElementById(PANEL_ID); if (p && p._rows && p._rows.brush && p._rows.brush.inp) p._rows.brush.inp.checked = brush.enabled; } catch (e2) {}
      brushEnsureDraw();
    } catch (e) {}
  }

  function buildHighwayUi() {
    if (hwUiEl) return hwUiEl;
    var st = document.createElement('style');
    st.textContent = [
      '#optifine-hw-panel{position:fixed;top:90px;left:20px;width:340px;z-index:2147483645;background:rgba(18,24,36,0.94);color:#e8eef8;border:1px solid #3b82f6;border-radius:10px;font:13px/1.45 "Microsoft YaHei",sans-serif;box-shadow:0 8px 28px rgba(0,0,0,0.45);user-select:none;display:none;}',
      '#optifine-hw-panel .hwp-head{padding:8px 12px;background:rgba(59,130,246,0.22);cursor:move;font-weight:bold;border-radius:10px 10px 0 0;display:flex;justify-content:space-between;align-items:center;}',
      '#optifine-hw-panel .hwp-x{cursor:pointer;padding:0 6px;color:#cbd5e1;font-size:16px;}',
      '#optifine-hw-panel .hwp-body{padding:8px 12px 10px;}',
      '#optifine-hw-panel .hwp-row{display:flex;align-items:center;justify-content:space-between;margin:6px 0;gap:8px;}',
      '#optifine-hw-panel .hwp-row input[type=range]{flex:1;}',
      '#optifine-hw-panel .hwp-val{min-width:48px;text-align:right;color:#93c5fd;font-variant-numeric:tabular-nums;}',
      '#optifine-hw-panel .hwp-btns{display:flex;gap:6px;margin:6px 0;}',
      '#optifine-hw-panel .hwp-btn{flex:1;background:#1e3a5f;color:#dbeafe;border:1px solid #3b82f6;border-radius:5px;padding:4px 6px;cursor:pointer;font-size:12px;}',
      '#optifine-hw-panel .hwp-btn:hover{background:#2b5288;}',
      '#optifine-hw-panel .hwp-grp{color:#93c5fd;font-weight:bold;margin:8px 0 2px;border-top:1px solid rgba(59,130,246,0.25);padding-top:6px;}',
      '#optifine-hw-panel .hwp-hint{color:#94a3b8;font-size:11px;margin-top:4px;}',
      '#optifine-hw-panel .hwp-status{background:rgba(59,130,246,0.1);border-radius:6px;padding:5px 8px;margin-top:6px;font-size:12px;}'
    ].join('');
    document.head.appendChild(st);
    var box = document.createElement('div');
    box.id = 'optifine-hw-panel';
    box.innerHTML = '<div class="hwp-head"><span>高速公路控制台（U 开关）</span><span class="hwp-x">&times;</span></div><div class="hwp-body"></div>';
    document.body.appendChild(box);
    var body = box.querySelector('.hwp-body');
    box.querySelector('.hwp-x').onclick = function () { setHighwayUiVisible(false); };

    function group(txt) { var g = document.createElement('div'); g.className = 'hwp-grp'; g.textContent = txt; body.appendChild(g); }
    function mkRow(txt) { var r = document.createElement('div'); r.className = 'hwp-row'; var l = document.createElement('span'); l.textContent = txt; l.style.minWidth = '128px'; r.appendChild(l); body.appendChild(r); return r; }
    function hint(txt) { var h = document.createElement('div'); h.className = 'hwp-hint'; h.textContent = txt; body.appendChild(h); }
    function slider(label, key, min, max, step, fmt, onVal) {
      var r = mkRow(label);
      var inp = document.createElement('input'); inp.type = 'range'; inp.min = min; inp.max = max; inp.step = step;
      inp.value = cfg[key] !== undefined ? cfg[key] : DEFAULTS[key];
      var v = document.createElement('span'); v.className = 'hwp-val';
      function upd() { var nv = parseFloat(inp.value); cfg[key] = nv; v.textContent = fmt ? fmt(nv) : String(nv); publish(); if (onVal) onVal(nv); }
      inp.addEventListener('input', upd);
      inp.addEventListener('change', function () { upd(); try { inp.blur(); } catch (e) {} });
      upd(); r.appendChild(inp); r.appendChild(v);
      return inp;
    }
    function toggle(label, key, special) {
      var r = mkRow(label); var inp = document.createElement('input'); inp.type = 'checkbox';
      inp.checked = special === 'brush' ? !!brush.enabled : !!cfg[key];
      inp.addEventListener('change', function () {
        if (special === 'brush') toggleBrushEnabled(inp.checked); else { cfg[key] = inp.checked; publish(); }
        try { inp.blur(); } catch (e) {}
        inp.checked = special === 'brush' ? !!brush.enabled : !!cfg[key];
      });
      r.appendChild(inp); return inp;
    }
    function btn(text, fn) { var b = document.createElement('button'); b.className = 'hwp-btn'; b.textContent = text; b.onclick = function () { try { b.blur(); } catch (e) {} fn(); }; return b; }
    function btnRow() { var r = document.createElement('div'); r.className = 'hwp-btns'; body.appendChild(r); return r; }

    group('高速提速参数（立即生效）');
    toggle('启用刷子标记的高速提速', 'highwayMarkBoostEnabled');
    slider('高速速度倍率', 'highwaySpeedMult', 1.0, 4.0, 0.05, function (v) { return v.toFixed(2) + 'x'; });
    slider('次快速(2车道)倍率', 'secondarySpeedMult', 1.0, 2.5, 0.05, function (v) { return v.toFixed(2) + 'x'; });
    hint('倍率同时作用于刷出的高速路与≥3车道路段。觉得刷完不快，把倍率调高试试。');

    group('刷子工具');
    toggle('刷子模式开关（快捷键 H）', 'brushEnabled', 'brush');
    slider('刷子半径', 'brushRadius', 5, 160, 1, function (v) { return Math.round(v) + 'm'; }, function (v) { brush.radius = v; });
    toggle('一次刷整条连通路（关=只刷单段）', 'brushWholeRoad');
    var r1 = btnRow(); r1.appendChild(btn('撤销上次涂抹', function () { brushUndo(); })); r1.appendChild(btn('清除全部标记', function () { brushClearAll(); }));
    var r2 = btnRow(); r2.appendChild(btn('立即推送标记', function () { brushPushMarks(); })); r2.appendChild(btn('开关刷子(H)', function () { toggleBrushEnabled(); }));
    hint('左键=标记高速，右键=取消。标记随存档保存。刷子开启时 WASD 仍可平移视角。');

    group('同步状态');
    var stEl = document.createElement('div'); stEl.className = 'hwp-status'; body.appendChild(stEl);
    setInterval(function () {
      if (!hwUiVisible) return;
      var marks = window.__OPTIFINE_HIGHWAY_MARKS__ || {}, n = 0;
      for (var k in marks) if (marks[k]) n++;
      var pushed = window.__OPTIFINE_HW_PUSHED_COUNT__;
      var pushedTxt = (typeof pushed === 'number') ? (pushed + ' 段') : '尚未推送';
      stEl.innerHTML = '已标记：<b>' + n + '</b> 段　车辆线程已收到：<b>' + pushedTxt + '</b>' +
        ((typeof pushed === 'number' && n === pushed) ? '<br><span style="color:#34d399">已同步到车辆线程</span>' : '<br><span style="color:#fbbf24">同步中（或点立即推送）</span>') +
        '<br>当前高速倍率：' + (cfg.highwaySpeedMult || 2.5).toFixed(2) + 'x';
    }, 700);

    box.querySelector('.hwp-head').addEventListener('mousedown', function (e) { hwDragState = { dx: e.clientX - box.offsetLeft, dy: e.clientY - box.offsetTop }; e.preventDefault(); });
    document.addEventListener('mousemove', function (e) { if (!hwDragState) return; box.style.left = (e.clientX - hwDragState.dx) + 'px'; box.style.top = (e.clientY - hwDragState.dy) + 'px'; });
    document.addEventListener('mouseup', function () { hwDragState = null; });
    hwUiEl = box; return box;
  }

  function setHighwayUiVisible(v) {
    hwUiVisible = !!v; buildHighwayUi();
    hwUiEl.style.display = hwUiVisible ? 'block' : 'none';
    if (hwUiVisible) { try { var ae = document.activeElement; if (ae && ae.blur) ae.blur(); } catch (e) {} }
  }
  function toggleHighwayUi() { setHighwayUiVisible(!hwUiVisible); }
  function brushScreenToWorld(sx, sy) {
    var cam = window.__OPTIFINE_CAMERA__;
    if (!cam) return null;
    var w = window.innerWidth || document.documentElement.clientWidth || 1;
    var h = window.innerHeight || document.documentElement.clientHeight || 1;
    var z = cam.z || 1;
    return { x: cam.x + (sx - w / 2) / z, y: cam.y + (sy - h / 2) / z };
  }

  function brushPointSegDist(x1, y1, x2, y2, px, py) {
    var dx = x2 - x1, dy = y2 - y1;
    var len2 = dx * dx + dy * dy;
    var t = len2 ? ((px - x1) * dx + (py - y1) * dy) / len2 : 0;
    t = t < 0 ? 0 : (t > 1 ? 1 : t);
    var cx = x1 + t * dx, cy = y1 + t * dy;
    var ex = px - cx, ey = py - cy;
    return Math.sqrt(ex * ex + ey * ey);
  }

  function brushGetXY(pts, i) {
    if (typeof pts.x === "function") return [pts.x(i), pts.y(i)];
    if (pts.coords && typeof pts.coords !== "function" && pts.coords.length) {
      var c = pts.coords;
      return [c[i * 5], c[i * 5 + 1]];
    }
    var p = pts[i];
    if (p) return [p.x, p.y];
    if (pts instanceof Float64Array) return [pts[i * 2], pts[i * 2 + 1]];
    return null;
  }

  function brushPointCount(pts) {
    if (!pts) return 0;
    if (typeof pts.length === "number") return pts.length;
    if (pts.coords && typeof pts.coords !== "function" && pts.coords.length) {
      return Math.floor(pts.coords.length / 5);
    }
    if (pts instanceof Float64Array) return Math.floor(pts.length / 2);
    return 0;
  }

  function brushDistToSection(sec, wx, wy) {
    if (!sec || !sec.points) return 1e9;
    var pts = sec.points;
    var n = brushPointCount(pts);
    if (!n) return 1e9;
    // Bounding-box reject using first/last point so we don't scan every point
    // of every lane section on every mouse move.
    var a0 = brushGetXY(pts, 0), b0 = brushGetXY(pts, n - 1);
    if (!a0 || !b0) return 1e9;
    var mnx = Math.min(a0[0], b0[0]), mxx = Math.max(a0[0], b0[0]);
    var mny = Math.min(a0[1], b0[1]), mxy = Math.max(a0[1], b0[1]);
    if (wx < mnx - 300 || wx > mxx + 300 || wy < mny - 300 || wy > mxy + 300) return 1e9;
    var minD = 1e9;
    var px = null, py = null;
    for (var i = 0; i < n; i++) {
      var xy = brushGetXY(pts, i);
      if (!xy) continue;
      var x = xy[0], y = xy[1];
      if (px !== null) {
        var d = brushPointSegDist(px, py, x, y, wx, wy);
        if (d < minD) minD = d;
      }
      px = x; py = y;
    }
    return minD;
  }


  var brushGridCache = null;
  function brushSectionEnds(sec) {
    if (!sec || !sec.points) return null;
    var pts = sec.points;
    var n = brushPointCount(pts);
    if (!n) return null;
    var a0 = brushGetXY(pts, 0), b0 = brushGetXY(pts, n - 1);
    if (!a0 || !b0) return null;
    return { ax: a0[0], ay: a0[1], bx: b0[0], by: b0[1] };
  }
  function brushEnsureGrid(ls) {
    var n = 0; for (var k in ls) n++;
    if (brushGridCache && brushGridCache.count === n) return brushGridCache;
    var gs = 40, map = {}, ends = {};
    for (var id in ls) {
      var sec = ls[id];
      if (!sec) continue;
      var e = brushSectionEnds(sec);
      if (!e) continue;
      ends[id] = e;
      var c = [[e.ax, e.ay], [e.bx, e.by]];
      for (var i = 0; i < 2; i++) {
        var gx = Math.floor(c[i][0] / gs), gy = Math.floor(c[i][1] / gs);
        var key = gx + "," + gy;
        if (!map[key]) map[key] = [];
        if (map[key].indexOf(id) < 0) map[key].push(id);
      }
    }
    brushGridCache = { count: n, gs: gs, map: map, ends: ends };
    return brushGridCache;
  }
  function brushConnectedIds(ls, startId, limit) {
    var grid = brushEnsureGrid(ls);
    var out = [startId];
    var visited = {}; visited[startId] = true;
    var queue = [startId];
    var tol = 3, tol2 = tol * tol;
    var gs = grid.gs;
    function continuation(e1, e2) {
      var pairs = [
        [e1.ax, e1.ay, e2.ax, e2.ay, 0, 0],
        [e1.ax, e1.ay, e2.bx, e2.by, 0, 1],
        [e1.bx, e1.by, e2.ax, e2.ay, 1, 0],
        [e1.bx, e1.by, e2.bx, e2.by, 1, 1]
      ];
      for (var i = 0; i < 4; i++) {
        var p = pairs[i];
        var dx = p[0] - p[2], dy = p[1] - p[3];
        if (dx * dx + dy * dy > tol2) continue;
        var e1End = p[4], e2End = p[5];
        var v1x, v1y, v2x, v2y;
        if (e1End === 0) { v1x = e1.bx - e1.ax; v1y = e1.by - e1.ay; }
        else { v1x = e1.ax - e1.bx; v1y = e1.ay - e1.by; }
        if (e2End === 0) { v2x = e2.bx - e2.ax; v2y = e2.by - e2.ay; }
        else { v2x = e2.ax - e2.bx; v2y = e2.ay - e2.by; }
        var dot = v1x * v2x + v1y * v2y;
        var m1 = Math.sqrt(v1x * v1x + v1y * v1y), m2 = Math.sqrt(v2x * v2x + v2y * v2y);
        if (m1 < 1e-6 || m2 < 1e-6) return true;
        var cosA = dot / (m1 * m2);
        if (cosA < -1) cosA = -1; if (cosA > 1) cosA = 1;
        return cosA <= -0.5; // straight continuation: >120deg apart from the joint
      }
      return false;
    }
    while (queue.length && out.length < limit) {
      var id = queue.shift();
      var e1 = grid.ends[id];
      if (!e1) continue;
      var cand = {};
      var ep = [[e1.ax, e1.ay], [e1.bx, e1.by]];
      for (var i = 0; i < 2; i++) {
        var gx = Math.floor(ep[i][0] / gs), gy = Math.floor(ep[i][1] / gs);
        for (var dx = -1; dx <= 1; dx++) for (var dy = -1; dy <= 1; dy++) {
          var arr = grid.map[(gx + dx) + "," + (gy + dy)];
          if (arr) for (var a = 0; a < arr.length; a++) cand[arr[a]] = true;
        }
      }
      for (var nid in cand) {
        if (visited[nid]) continue;
        var e2 = grid.ends[nid];
        if (!e2) continue;
        if (continuation(e1, e2)) {
          visited[nid] = true;
          queue.push(nid);
          out.push(nid);
          if (out.length >= limit) break;
        }
      }
    }
    return out;
  }

  var brushLastDiag = 0;
  function brushPaintAt(sx, sy, mark) {
    try {
      var now = Date.now();
      if (now - brush.lastPaint < 30) return;
      brush.lastPaint = now;
      if (!brush.enabled) return; // panel toggle and this guard must agree
      var ss = window.__OPTIFINE_SAVE_STATE__;
      if (!ss) {
        if (now - brushLastDiag > 5000) { brushLastDiag = now; modLog("brush: no saveState (not in a game?)"); }
        return;
      }
      var ls = ss.laneSections;
      if (!ls) {
        if (now - brushLastDiag > 5000) { brushLastDiag = now; modLog("brush: no laneSections (save not loaded?)"); }
        return;
      }
      var w = brushScreenToWorld(sx, sy);
      if (!w) {
        if (now - brushLastDiag > 5000) { brushLastDiag = now; modLog("brush: no camera (screen->world failed) at " + sx + "," + sy); }
        return;
      }
      var marks = window.__OPTIFINE_HIGHWAY_MARKS__;
      if (!marks) {
        if (now - brushLastDiag > 5000) { brushLastDiag = now; modLog("brush: marks store missing"); }
        return;
      }
      // Try progressively larger radii so brushing "next to" a road still works.
      var attempts = [brush.radius, brush.radius * 2.5, brush.radius * 6];
      var bestId = null, bestD = 1e9, lanesSeen = 0;
      for (var ai = 0; ai < attempts.length; ai++) {
        var r = attempts[ai];
        bestId = null; bestD = r;
        for (var id in ls) {
          var sec = ls[id];
          if (!sec) continue;
          lanesSeen++;
          var d = brushDistToSection(sec, w.x, w.y);
          if (d < bestD) { bestD = d; bestId = id; }
        }
        if (bestId !== null) break;
      }
      var changed = false;
      var ids = null, prevStates = null;
      if (bestId !== null) {
        ids = (cfg.brushWholeRoad === false) ? [String(bestId)] : brushConnectedIds(ls, bestId, 120);
        prevStates = [];
        for (var bi = 0; bi < ids.length; bi++) {
          var bid = ids[bi]; prevStates.push(marks[bid] ? 1 : 0);
          if (mark) { if (!marks[bid]) { marks[bid] = true; changed = true; } }
          else { if (marks[bid]) { delete marks[bid]; changed = true; } }
        }
      }
      if (changed) {
        if (prevStates) { brushUndoStack.push({ ids: ids, prev: prevStates }); if (brushUndoStack.length > 40) brushUndoStack.shift(); }
        var hm = {}; for (var k in marks) if (marks[k]) hm[k] = true;
        ss.__optifineHighway = hm; brushPushMarks(); brushEnsureDraw();
        modLog("brush " + (mark ? "mark" : "unmark") + " road=" + ids.length + " (from section " + bestId + ") total=" + Object.keys(hm).length);
      } else if (now - brushLastDiag > 5000) {
        brushLastDiag = now;
        var nls = 0; for (var z in ls) nls++;
        modLog("brush miss at world " + Math.round(w.x) + "," + Math.round(w.y) + " lanes=" + nls + " nearest=" + (bestD >= 1e9 ? "far" : Math.round(bestD)) + " radius=" + brush.radius);
      }
    } catch (e) {
      try { modLog("brushPaintAt error: " + ((e && e.stack) || e)); } catch (_) {}
    }
  }

  function brushMouseDown(e) {
    try {
      if (!brush.enabled) return;
      if (brushOnPanel(e)) return;
      if (e.button === 0 || e.button === 2) {
        try { var aeM = document.activeElement; if (aeM && aeM !== document.body && aeM.blur) aeM.blur(); } catch (e4) {}
        brush.dragging = true;
        brush.paintMode = (e.button === 0);
        modLog("brush mousedown " + e.clientX + "," + e.clientY + " mode=" + (e.button === 0 ? "mark" : "unmark"));
        brushPaintAt(e.clientX, e.clientY, brush.paintMode);
        e.preventDefault();
        e.stopPropagation();
      }
    } catch (e2) {
      try { modLog("brushMouseDown error: " + ((e2 && e2.stack) || e2)); } catch (_) {}
    }
  }

  function brushMouseMove(e) {
    try {
      brush.mouse.x = e.clientX;
      brush.mouse.y = e.clientY;
      brush.mouse.inside = true;
      if (!brush.enabled || !brush.dragging) return;
      brushPaintAt(e.clientX, e.clientY, brush.paintMode);
      e.preventDefault();
      e.stopPropagation();
    } catch (e2) {}
  }

  function brushContextMenu(e) {
    try {
      if (!brush.enabled) return;
      if (brushOnPanel(e)) return;
      e.preventDefault();
      e.stopPropagation();
    } catch (e2) {}
  }

  var _bpCache = null, _bpCacheMarksCount = -1, _bpCacheLs = null, _bpLastDrawAt = 0;

  function brushGetSectionBBox(sec) {
    var pts = sec.points, n = brushPointCount(pts), x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (var i = 0; i < n; i++) { var xy = brushGetXY(pts, i); if (!xy) continue; var x = xy[0], y = xy[1]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    return { n: n, x0: x0, y0: y0, x1: x1, y1: y1, pts: pts };
  }

  function brushDraw() {
    try {
      var ov = brush.overlay, ctx = brush.ctx; if (!ov || !ctx) return;
      var W = ov.width, H = ov.height; ctx.clearRect(0, 0, W, H);
      var cam = window.__OPTIFINE_CAMERA__, marks = window.__OPTIFINE_HIGHWAY_MARKS__, ss = window.__OPTIFINE_SAVE_STATE__;
      if (cam && marks && ss && ss.laneSections) {
        var count = 0; for (var mk in marks) if (marks[mk]) count++;
        if (count !== _bpCacheMarksCount || _bpCacheLs !== ss.laneSections || _bpCache === null) {
          var items = [];
          for (var id in marks) { if (!marks[id]) continue; var sec = ss.laneSections[id]; if (!sec || !sec.points) continue; var bb = brushGetSectionBBox(sec); if (bb.n && isFinite(bb.x0)) items.push({ bb: bb, n: bb.n }); }
          _bpCache = items; _bpCacheMarksCount = count; _bpCacheLs = ss.laneSections;
        }
        var z = cam.z || 1, cw = W / 2, ch = H / 2;
        var vx0 = cam.x - (cw + 80) / z, vx1 = cam.x + (cw + 80) / z, vy0 = cam.y - (ch + 80) / z, vy1 = cam.y + (ch + 80) / z;
        ctx.strokeStyle = 'rgba(255,205,70,0.9)'; ctx.lineWidth = 5; ctx.lineJoin = 'round'; ctx.lineCap = 'round'; ctx.beginPath();
        var any = false;
        for (var k = 0; k < _bpCache.length; k++) {
          var it = _bpCache[k], bb = it.bb;
          if (bb.x1 < vx0 || bb.x0 > vx1 || bb.y1 < vy0 || bb.y0 > vy1) continue;
          for (var i = 0; i < it.n; i++) { var xy = brushGetXY(bb.pts, i); if (!xy) continue; var sx = cw + (xy[0] - cam.x) * z, sy = ch + (xy[1] - cam.y) * z; if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy); any = true; }
        }
        if (any) ctx.stroke();
      }
      if (brush.enabled && brush.mouse.inside) {
        var cam2 = window.__OPTIFINE_CAMERA__, r = brush.radius * (cam2 ? (cam2.z || 1) : 1), mx = brush.mouse.x, my = brush.mouse.y;
        ctx.strokeStyle = 'rgba(120,225,255,0.95)'; ctx.lineWidth = 1.5; ctx.setLineDash([7, 5]); ctx.beginPath(); ctx.arc(mx, my, r, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
        ctx.strokeStyle = 'rgba(120,225,255,0.6)'; ctx.beginPath(); ctx.moveTo(mx - 6, my); ctx.lineTo(mx + 6, my); ctx.moveTo(mx, my - 6); ctx.lineTo(mx, my + 6); ctx.stroke();
      }
    } catch (e) {}
  }
  function brushDrawLoop() {
    // v2.32: when the brush is off, stop drawing AND clear the overlay so no
    // yellow highway marks linger on screen. Saved marks stay in memory and
    // come back when the brush is re-enabled (or H is pressed).
    if (!brush.enabled) {
      brushDrawRunning = false;
      try { if (brush.ctx) brush.ctx.clearRect(0, 0, brush.overlay.width, brush.overlay.height); } catch (e) {}
      return;
    }
    var _nw = performance.now();
    if (_nw - _bpLastDrawAt >= 50) { _bpLastDrawAt = _nw; brushDraw(); }
    requestAnimationFrame(brushDrawLoop);
  }

  function brushEnsureDraw() {
    if (brushDrawRunning) return;
    brushDrawRunning = true;
    requestAnimationFrame(brushDrawLoop);
  }

  // ------------------------------------------------------------------
  // Boot
  // ------------------------------------------------------------------
  try {
    window.__TRAFFICITY_MOD__ = { version: 235 };
    publish();
    loadStaticConfig();
    startPeriodicGc();
    startPerfProbe();
    setupHotkey();
    brushInit();
    // Build the panel lazily on first F6 press.
    setTimeout(function () {
      try { buildPanel(); } catch (e) {}
    }, 5000);
    console.log("[TrafficityMod] v2.28 tuning panel + highway brush ready (press F6 in game)");
  } catch (e) {
    /* never break the game */
  }
})();
