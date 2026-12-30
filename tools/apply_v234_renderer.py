# -*- coding: utf-8 -*-
"""Apply the v2.34 brush fixes to renderer-mod.js (workspace + deployed).

  1. brushLoadFromSave: load marks for the CURRENT saveState (not just once
     per app run), replace stale marks when switching saves, and request a
     lane sync so workers apply the marks (laneSections _cls=3).
  2. Poll every 1.5s forever (cheap) instead of stopping after first load,
     so reloading/switching saves restores that save's marks.
  3. WASD in brush mode: blur focused inputs (a) on H toggle-on, (b) on the
     panel checkbox toggle-on, (c) on brush mousedown on the map, and (d) in
     capture-phase keydown before the game's handler runs for W/A/S/D.

Preserves CRLF line endings and UTF-8 (no BOM) encoding.
"""

import os
import shutil
import subprocess
import sys

PAIRS = [
    (
        "  var brushLoaded = false;\n",
        "  var brushLoaded = false;\n  var brushLoadedSaveRef = null;\n",
    ),
    (
        """  function brushLoadFromSave() {
    if (brushLoaded) return;
    try {
      var ss = window.__OPTIFINE_SAVE_STATE__;
      if (!ss || !ss.laneSections) return;
      var saved = ss.__optifineHighway;
      if (saved) {
        var marks = window.__OPTIFINE_HIGHWAY_MARKS__;
        for (var k in saved) if (saved[k]) marks[k] = true;
        if (Object.keys(marks).length) modLog("brush loaded " + Object.keys(marks).length + " marks from save");
      }
      brushLoaded = true;
      brushEnsureDraw();
    } catch (e) {}
  }""",
        """  function brushLoadFromSave() {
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
      if (n > 0) {
        // Make workers reclassify marked sections (lane sync) right away.
        window.__OPTIFINE_FORCE_LANE_SYNC__ = true;
        ss.__optifineDirty = 1;
        try { modLog("brush loaded " + n + " marks from save (lane sync requested)"); } catch (e3) {}
      }
      brushEnsureDraw();
    } catch (e) {}
  }""",
    ),
    (
        """        var t = setInterval(function () {
          brushLoadFromSave();
          if (brushLoaded) clearInterval(t);
        }, 1500);""",
        """        setInterval(function () { brushLoadFromSave(); }, 1500);""",
    ),
    (
        """          brush.enabled = !brush.enabled;
          cfg.brushEnabled = brush.enabled;""",
        """          brush.enabled = !brush.enabled;
          if (brush.enabled) { try { var aeB = document.activeElement; if (aeB && aeB.blur) aeB.blur(); } catch (e3) {} }
          cfg.brushEnabled = brush.enabled;""",
    ),
    (
        """      try {
        if (e.key === "F6") {""",
        """      try {
        if (brush.enabled && !e.ctrlKey && !e.metaKey && !e.altKey) {
          var kk = (e.key || "").toLowerCase();
          if (kk === "w" || kk === "a" || kk === "s" || kk === "d") {
            var aeW = document.activeElement;
            if (aeW && aeW.closest && aeW.closest("#" + PANEL_ID) && aeW.blur) aeW.blur();
          }
        }
        if (e.key === "F6") {""",
    ),
    (
        """      brush.enabled = brushInp.checked;
      publish();""",
        """      brush.enabled = brushInp.checked;
      if (brush.enabled) { try { brushInp.blur(); } catch (e3) {} }
      publish();""",
    ),
    (
        """      if (brushOnPanel(e)) return;
      if (e.button === 0 || e.button === 2) {
        brush.dragging = true;""",
        """      if (brushOnPanel(e)) return;
      if (e.button === 0 || e.button === 2) {
        try { var aeM = document.activeElement; if (aeM && aeM !== document.body && aeM.blur) aeM.blur(); } catch (e4) {}
        brush.dragging = true;""",
    ),
]

WS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mod", "renderer-mod.js")
GAME_DIR = os.environ.get("TRAFFICITY_GAME_DIR")
if not GAME_DIR:
    raise SystemExit("请先设置 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录")
DEPLOYED = os.path.join(GAME_DIR, "resources", "mod", "renderer-mod.js")


def main():
    raw = open(WS_FILE, "rb").read()
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n") - crlf
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in PAIRS:
        cnt = text.count(old)
        if cnt != 1:
            raise SystemExit("ERROR: anchor count=%d for: %r" % (cnt, old[:70]))
        text = text.replace(old, new, 1)
        print("patched:", old.strip().splitlines()[0][:70])
    out = text.replace("\n", "\r\n").encode("utf-8")
    bak = WS_FILE + ".bak_v234_pre"
    if not os.path.exists(bak):
        shutil.copy2(WS_FILE, bak)
    open(WS_FILE, "wb").write(out)
    r = subprocess.run(["node", "--check", WS_FILE], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("node --check FAILED:\n" + r.stderr)
    shutil.copy2(WS_FILE, DEPLOYED)
    raw2 = open(WS_FILE, "rb").read()
    print("SYNTAX OK; bytes=%d (was crlf=%d, now crlf=%d, bare lf=%d)" % (
        len(out), crlf, raw2.count(b"\r\n"), raw2.count(b"\n") - raw2.count(b"\r\n")))
    print("deployed ->", DEPLOYED)


if __name__ == "__main__":
    main()
