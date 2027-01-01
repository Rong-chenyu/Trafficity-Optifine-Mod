// Trafficity Optifine Mod - main process module.
// Loaded by the patched electron/main.js as:
//   require(path.join(process.resourcesPath, "mod", "main-mod.js"))(app)
// Runs ONLY when the modded app.asar is active (launched via LaunchModded.ps1).
// Must never throw uncaught or block the game -> every entry is try/catch'd.
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");
const { execFile } = require("node:child_process");

// v2.29: an empty carPaths blob (deflate of a uint32 count = 0). The vanilla
// loader only checks that carPaths exists and its count matches cars.length,
// so a roadnet-only save with cars:[] + this blob loads cleanly.
const EMPTY_CAR_BLOB = zlib
  .deflateSync(Buffer.from([0, 0, 0, 0]))
  .toString("base64");

const RES = process.resourcesPath; // .../Trafficity/resources
const MOD_DIR = path.join(RES, "mod");
const LOG_DIR = path.join(MOD_DIR, "logs");
const BACKUP_DIR = path.join(MOD_DIR, "backups");
const RESCUE_DIR = path.join(MOD_DIR, "rescues");
const LOG_FILE = path.join(LOG_DIR, "mod.log");

// v2.38.5: renderer JS-heap thresholds for the main-process watchdog. Kept in
// sync with renderer-mod.js (GC_THRESHOLD_MB=1300 / GC_HARD_MB=1500). v2.47
// raised these to 2400/3000 which let the renderer heap hit 2.5GB+ before any
// GC ran -> render-process-gone(oom). Collect early instead.
const GC_HEAP_SOFT_MB = 1300;
const GC_HEAP_HARD_MB = 1500;

let cfg = {};
try {
  // Strip UTF-8 BOM if present (a text editor writing config.json with a BOM
  // would otherwise make JSON.parse throw and silently fall back to defaults).
  const raw = fs.readFileSync(path.join(MOD_DIR, "config.json"), "utf8");
  cfg = JSON.parse(raw.replace(/^\uFEFF/, ""));
} catch (e) {
  // config missing/corrupt -> keep defaults (all features on, safe values)
}

const CFG = Object.assign(
  {
    saveBackup: {
      enabled: true,
      intervalMinutes: 5,
      roadnetIntervalMinutes: 2,
      keepPerSave: 30,
    },
    logging: { enabled: true, memoryMonitorSeconds: 30 },
  },
  cfg
);

const LOG_BUF = [];
let logFlushTimer = null, logDirReady = false, logWriteInFlight = false;
function ensureLogDir() { if (logDirReady) return; try { fs.mkdirSync(LOG_DIR, { recursive: true }); } catch (_) {} logDirReady = true; }
function flushLogBuffer() {
  if (logWriteInFlight || LOG_BUF.length === 0) return;
  ensureLogDir();
  const chunk = LOG_BUF.splice(0, LOG_BUF.length).join("");
  logWriteInFlight = true;
  fs.promises.appendFile(LOG_FILE, chunk, "utf8").catch(() => {}).finally(() => { logWriteInFlight = false; if (LOG_BUF.length > 500) flushLogBuffer(); });
}
function startLogFlusher() {
  if (logFlushTimer) return;
  logFlushTimer = setInterval(flushLogBuffer, 2000);
  if (logFlushTimer && logFlushTimer.unref) logFlushTimer.unref();
  ensureLogDir();
  try { if (fs.statSync(LOG_FILE).size > 32 * 1024 * 1024) fs.truncateSync(LOG_FILE, 0); } catch (_) {}
}
function log(...args) {
  if (!CFG.logging.enabled) return;
  try {
    const line = new Date().toISOString() + " [main-mod] " + args.map(String).join(" ") + "\n";
    LOG_BUF.push(line);
    if (LOG_BUF.length > 2000) LOG_BUF.splice(0, LOG_BUF.length - 2000);
    if (LOG_BUF.length >= 120) flushLogBuffer();
  } catch (_) {}
}

function getSavesDir(app) {
  return path.join(app.getPath("userData"), "saves");
}

// ---- Save backup -----------------------------------------------------------
// Polls the saves dir; whenever a .sav changes (debounced), copies it to
// resources/mod/backups/<save>_<timestamp>.sav and prunes old copies.
function startSaveBackup(app) {
  if (!CFG.saveBackup.enabled) return;
  const savesDir = getSavesDir(app);
  const intervalMs = Math.max(1, CFG.saveBackup.intervalMinutes) * 60 * 1000;
  const roadnetIntervalMs =
    Math.max(1, CFG.saveBackup.roadnetIntervalMinutes || 4) * 60 * 1000;
  const keep = Math.max(1, CFG.saveBackup.keepPerSave);
  const seen = new Map(); // saveName -> {mtimeMs, size, lastBackup}

  const backupOne = (name, stat) => {
    try {
      // v2.30: `now` is used below for the roadnet-snapshot throttle but was
      // only defined in tick()'s scope -> ReferenceError made the scheduled
      // roadnet snapshot never run. Define it here, inside backupOne.
      const now = Date.now();
      const src = path.join(savesDir, name);
      fs.mkdirSync(BACKUP_DIR, { recursive: true });
      const stamp = new Date()
        .toISOString()
        .replace(/[:.]/g, "-")
        .replace("T", "_")
        .slice(0, 19);
      const safeName = name.replace(/[^A-Za-z0-9._-]/g, "_");
      const dst = path.join(BACKUP_DIR, `${safeName}_${stamp}.sav`);
      fs.promises.copyFile(src, dst).then(() => {
        log("save backup:", dst, `(${stat.size} bytes)`);
      }).catch((err) => { log("save copy failed for", name, String(err)); });
      // prune old backups of this save
      const prefix = safeName + "_";
      const files = fs
        .readdirSync(BACKUP_DIR)
        .filter((f) => f.startsWith(prefix) && f.endsWith(".sav"))
        .sort();
      while (files.length > keep) {
        const old = files.shift();
        try {
          fs.unlinkSync(path.join(BACKUP_DIR, old));
        } catch (_) {}
      }
      // v2.29: every roadnetIntervalMs (default 4 min) also write a
      // roadnet-only rescue snapshot (roads/buildings kept, cars cleared).
      // This is the crash-rescue fallback: even if the latest autosave gets
      // corrupted by an OOM mid-save, the road network survives.
      const rk = "roadnetAt:" + name;
      const lastRn = seen.get(rk) || 0;
      if (now - lastRn >= roadnetIntervalMs) {
        seen.set(rk, now);
        writeRoadnetSnapshot(app, name, stat.size, stat.mtimeMs, false);
      }
    } catch (e) {
      log("backup failed for", name, String(e));
    }
  };

  const tick = () => {
    try {
      if (!fs.existsSync(savesDir)) return;
      for (const name of fs.readdirSync(savesDir)) {
        if (!name.endsWith(".sav")) continue;
        const stat = fs.statSync(path.join(savesDir, name));
        const key = name;
        const prev = seen.get(key);
        const now = Date.now();
        if (
          prev &&
          ((prev.mtimeMs === stat.mtimeMs && prev.size === stat.size) ||
            now - prev.lastBackup < 60 * 1000)
        ) {
          continue;
        }
        seen.set(key, { mtimeMs: stat.mtimeMs, size: stat.size, lastBackup: now });
        backupOne(name, stat);
      }
      const allSavs = fs.readdirSync(savesDir).filter((f) => f.endsWith('.sav'))
        .map((f) => ({ f, mt: fs.statSync(path.join(savesDir, f)).mtimeMs }))
        .sort((a, b) => b.mt - a.mt);
      if (allSavs.length && allSavs[0].mt !== _lastMarkerMtime) {
        _lastMarkerMtime = allSavs[0].mt;
        const st = fs.statSync(path.join(savesDir, allSavs[0].f));
        writeRoadnetSnapshot(app, allSavs[0].f, st.size, st.mtimeMs, true);
      }
    } catch (e) {
      log("backup scan error:", String(e));
    }
  };

  tick(); // immediate first pass (backs up whatever exists once)
  setInterval(tick, 10 * 1000); // v2.29: scan every 10s (intervalMinutes gates re-backup)
  app.on("before-quit", () => {
    // v2.38.2: never run a full scan + 12-file copy burst during shutdown.
    try { flushLogBuffer(); } catch (_) {}
  });
  log("save backup started ->", BACKUP_DIR);
}

// ---- Roadnet rescue snapshot (v2.29) -------------------------------------
// A crash (render-process-gone / OOM) can leave the latest save corrupt or
// unreadable. This writes a "roadnet-only" save: full version/world/
// parallelStores (roads, buildings, residents, intersections) but cars:[] and
// an empty carPaths blob. Verified against the game's unpack/loader: it loads
// cleanly, so after a crash the player keeps the whole road network and only
// the cars are gone (they respawn). Cars are disposable; roads are not.
function roadnetStamp() {
  return new Date()
    .toISOString()
    .replace(/[:.]/g, "-")
    .replace("T", "_")
    .slice(0, 19);
}

const RN_WORKER_SRC = `
const { parentPort, workerData } = require('worker_threads');
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');
try {
  const { src, dst, backupDir, safeName, stamp, emptyBlob, lastGood } = workerData;
  const buf = fs.readFileSync(src);
  let raw = buf;
  if (raw.length >= 2 && raw[0] === 0x1f && raw[1] === 0x8b) raw = zlib.gunzipSync(raw);
  const obj = JSON.parse(raw.toString('utf8'));
  const out = { version: obj.version, world: obj.world, parallelStores: obj.parallelStores, cars: [], carPaths: { v: 1, fmt: 'cpp1', data: emptyBlob } };
  fs.mkdirSync(backupDir, { recursive: true });
  fs.writeFileSync(dst, zlib.gzipSync(Buffer.from(JSON.stringify(out), 'utf8'), { level: 1 }));
    if (lastGood) fs.writeFileSync(lastGood, dst + String.fromCharCode(10) + new Date().toISOString() + String.fromCharCode(10));
  const prefix = 'roadnet_' + safeName + '_';
  const files = fs.readdirSync(backupDir).filter((f) => f.startsWith(prefix) && f.endsWith('.sav')).sort();
  while (files.length > 6) { try { fs.unlinkSync(path.join(backupDir, files.shift())); } catch (_) {} }
  parentPort.postMessage({ ok: true, dst: dst });
} catch (e) { parentPort.postMessage({ ok: false, err: String(e) }); }
`;

const _rnLastMtime = new Map();
const _rnQueue = [];
let _rnRunning = false;
let _rendererPmMb = 0; // updated by startRendererMemoryMonitor; 0 = unknown
let _lastMarkerMtime = 0;

// v2.38.2: run at most ONE roadnet snapshot worker at a time. Each worker
// gunzips + JSON.parses a whole save (peak ~600MB-1GB transient memory); 12
// concurrent workers on a memory-tight machine caused pagefile thrash and OOM.
function pumpRoadnetQueue() {
  if (_rnRunning) return;
  if (_rendererPmMb > 3200) {
    // Renderer is under memory pressure: drop queued snapshots (plain .sav
    // file copies still happen in backupOne and cost almost no memory).
    if (_rnQueue.length) _rnQueue.length = 0;
    return;
  }
  const job = _rnQueue.shift();
  if (!job) return;
  _rnRunning = true;
  const finish = () => {
    _rnRunning = false;
    setTimeout(pumpRoadnetQueue, 500);
  };
  try {
    const { Worker } = require("node:worker_threads");
    const w = new Worker(RN_WORKER_SRC, { eval: true, workerData: job });
    const timer = setTimeout(() => {
      try { w.terminate(); } catch (_) {}
      finish();
    }, 60000);
    w.on("message", (m) => {
      clearTimeout(timer);
      try {
        if (m && m.ok) log("roadnet snapshot:", m.dst, "(serialized worker, cars cleared)");
        else log("roadnet snapshot failed for", job.safeName, m && m.err);
      } catch (_) {}
      try { w.terminate(); } catch (_) {}
      finish();
    });
    w.on("error", (err) => {
      clearTimeout(timer);
      try { log("roadnet worker error:", String(err)); } catch (_) {}
      finish();
    });
  } catch (e) {
    log("roadnet worker start failed:", String(e));
    finish();
  }
}

function writeRoadnetSnapshot(app, name, fileSize, mtimeMs, updateMarker) {
  try {
    const mtime = mtimeMs || 0;
    const prevM = _rnLastMtime.get(name) || 0;
    if (mtime && prevM === mtime) return null; // unchanged since last snapshot
    const savesDir = getSavesDir(app);
    const src = path.join(savesDir, name);
    const safeName = name.replace(/[^A-Za-z0-9._-]/g, "_");
    const stamp = roadnetStamp();
    const dst = path.join(BACKUP_DIR, "roadnet_" + safeName + "_" + stamp + ".sav");
    if (_rnQueue.some((j) => j.src === src)) return dst;
    if (_rnQueue.length >= 3) return null;
    _rnLastMtime.set(name, mtime);
    _rnQueue.push({
      src, dst, backupDir: BACKUP_DIR, safeName, stamp,
      emptyBlob: EMPTY_CAR_BLOB,
      lastGood: updateMarker ? path.join(BACKUP_DIR, "last_good.txt") : null,
    });
    pumpRoadnetQueue();
    return dst;
  } catch (e) {
    log('roadnet snapshot dispatch failed:', String(e));
    return null;
  }
}

// ---- Crash guard / diagnostics --------------------------------------------
// v2.31: crash-rescue AUTO-RESTORE IS DISABLED.
// v2.29/v2.30 auto-overwrote the live save with a roadnet-only (cars:[]) crash
// snapshot on launch, which permanently wiped traffic from saves ("cars
// disappeared after pressing Start"). The road-network rescue snapshot is still
// written on a crash (writeRoadnetSnapshot) so nothing is lost, but we NEVER
// overwrite the live save automatically any more. To restore the road network
// after a crash, double-click 恢复路网.cmd (manual fallback only).
function restoreCrashSnapshot(app) {
  try {
    const marker = path.join(BACKUP_DIR, "last_good.txt");
    if (!fs.existsSync(marker)) return;
    const lines = fs
      .readFileSync(marker, "utf8")
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
    const snap = lines[0] || "";
    if (snap && fs.existsSync(snap)) {
      log(
        "crash-rescue snapshot found but auto-restore is DISABLED (v2.31). " +
          "Live save NOT overwritten. To restore the road network manually, " +
          "double-click 恢复路网.cmd. Snapshot:",
        snap
      );
    }
    // Remove the marker so it can't fire again on every launch. The manual
    // restore script falls back to the newest roadnet_*.sav when it's gone.
    fs.unlinkSync(marker);
  } catch (e) {
    log("auto-restore check failed:", String(e));
  }
}

function installCrashGuard(app) {
  app.on("render-process-gone", (_e, wc, details) => {
    log(
      "render-process-gone:",
      JSON.stringify({
        reason: details.reason,
        exitCode: details.exitCode,
        url: wc && wc.getURL ? wc.getURL() : "",
      })
    );
    // v2.29: OOM crash rescue — immediately write a roadnet-only snapshot of
    // the newest save so the road network survives a renderer death.
    // v2.38.1: the async worker snapshot can be lost if the main process exits
    // right after render-process-gone (OOM kill). So we FIRST synchronously
    // copy the newest raw .sav + the newest full backup into RESCUE_DIR, then
    // dispatch the async roadnet snapshot as before. Sync copies never depend
    // on the event loop surviving another tick, so at least one intact save
    // always lands on disk the instant the renderer dies.
    try {
      const savesDir = getSavesDir(app);
      if (fs.existsSync(savesDir)) {
        const savs = fs
          .readdirSync(savesDir)
          .filter((f) => f.endsWith(".sav"))
          .map((f) => ({ f, st: fs.statSync(path.join(savesDir, f)) }))
          .sort((a, b) => b.st.mtimeMs - a.st.mtimeMs);
        if (savs.length) {
          // v2.38.1: synchronous raw-save rescue (fast, survives process exit).
          emergencySyncRescue(app, savs[0].f, savs[0].st.size);
          let snap = writeRoadnetSnapshot(app, savs[0].f, savs[0].st.size, savs[0].st.mtimeMs, true);
          for (let k = 1; k < Math.min(3, savs.length); k++) {
            try { writeRoadnetSnapshot(app, savs[k].f, savs[k].st.size, savs[k].st.mtimeMs, false); } catch (_) {}
          }
          if (snap) log("crash rescue: dispatched roadnet snapshot task ->", snap);
        }
      }
    } catch (e) {
      log("crash rescue failed:", String(e));
    }
  });
  app.on("child-process-gone", (_e, details) => {
    log(
      "child-process-gone:",
      JSON.stringify({
        type: details.type,
        reason: details.reason,
        exitCode: details.exitCode,
        serviceName: details.serviceName,
      })
    );
  });
  process.on("uncaughtException", (err) => {
    log("uncaughtException:", String((err && err.stack) || err));
  });
  process.on("unhandledRejection", (reason) => {
    log("unhandledRejection:", String(reason));
  });
  log("crash guard installed");
}

// ---- v2.38.1: synchronous crash rescue ------------------------------------
// Copies the newest raw .sav AND the newest intact full backup for the same
// slot into resources/mod/rescues/ using fs.copyFileSync. Unlike the async
// roadnet snapshot worker, this completes even if the main process is being
// torn down right after the renderer OOMs. The road network is what the player
// asked to keep; the raw copy is the strongest guarantee we can write.
function emergencySyncRescue(app, name, size) {
  try {
    fs.mkdirSync(RESCUE_DIR, { recursive: true });
    const stamp = new Date()
      .toISOString()
      .replace(/[:.]/g, "-")
      .replace("T", "_")
      .slice(0, 19);
    const safeName = name.replace(/[^A-Za-z0-9._-]/g, "_");
    const savesDir = getSavesDir(app);
    const src = path.join(savesDir, name);
    const dst = path.join(RESCUE_DIR, `emergency_${safeName}_${stamp}.sav`);
    fs.copyFileSync(src, dst);
    log("crash rescue: raw save held ->", dst, `(${size || 0} bytes)`);

    // Also hold the newest INTACT full backup for this slot (the live save may
    // have been mid-write when the renderer died, so its raw bytes can be
    // corrupt). Backups are named <slot>_<timestamp>.sav.
    try {
      const prefix = safeName + "_";
      const fulls = fs
        .readdirSync(BACKUP_DIR)
        .filter((f) => f.startsWith(prefix) && f.endsWith(".sav") && f.indexOf("roadnet_") !== 0)
        .sort()
        .reverse();
      if (fulls.length) {
        const srcB = path.join(BACKUP_DIR, fulls[0]);
        const dstB = path.join(RESCUE_DIR, `backup_${safeName}_${stamp}.sav`);
        fs.copyFileSync(srcB, dstB);
        log("crash rescue: newest intact backup held ->", dstB);
      }
    } catch (_) {}
    return dst;
  } catch (e) {
    try { log("crash rescue sync failed:", String(e)); } catch (_) {}
    return null;
  }
}

// ---- Memory monitor --------------------------------------------------------
function startMemoryMonitor() {
  const secs = Math.max(5, CFG.logging.memoryMonitorSeconds || 30);
  const fmt = (n) => (n / 1024 / 1024).toFixed(0) + "MB";
  const logMem = () => {
    try {
      const mu = process.memoryUsage();
      let parts = [`main rss=${fmt(mu.rss)} heap=${fmt(mu.heapUsed)}/${fmt(mu.heapTotal)}`];
      // app.getAppMetrics() -> per-process memory for main/renderer/gpu/utility/workers
      try {
        const metrics = app.getAppMetrics();
        if (metrics && metrics.length) {
          const byType = {};
          for (const m of metrics) {
            const t = m.type || "unknown";
            const ws = (m.memory && m.memory.workingSetSize) || 0;
            const priv = (m.memory && m.memory.privateBytes) || 0;
            if (!byType[t]) byType[t] = { count: 0, ws: 0, priv: 0 };
            byType[t].count += 1;
            byType[t].ws += ws;
            byType[t].priv += priv;
          }
          for (const [t, v] of Object.entries(byType)) {
            if (t === "main" || t === "Browser") continue;
            parts.push(`${t}x${v.count}=${fmt(v.ws)}ws/${fmt(v.priv)}priv`);
          }
        }
      } catch (_) {
        /* app.getAppMetrics may fail in some contexts; main+renderer still logged */
      }
      log("mem:", parts.join(" "));
    } catch (_) {}
  };
  logMem();
  setInterval(logMem, secs * 1000);
}

// ---- Renderer memory monitor ----------------------------------------------
// Reads the game window's JS heap via webContents (renderer has no fs access).
function startRendererMemoryMonitor(app) {
  const secs = Math.max(5, CFG.logging.memoryMonitorSeconds || 30);
  let win = null;
  app.on("browser-window-created", (_e, w) => {
    win = w;
  });
  // v2.38.2: watch the renderer PROCESS memory (workingSetSize) too, not just
  // the JS heap. The heap stays ~1.2-1.5GB while ~3GB more lives in native
  // TypedArray/ArrayBuffer backing stores, so JS-heap-only monitoring never
  // saw the 4.2GB PM that OOMs the process. We read the OS PID from
  // webContents and query tasklist for its WorkingSet (KB).
  let lastThrottle = 0;
  let lastPmLog = 0;
  let _lastReloadAt = 0;
  let _lastPmRescueAt = 0;
  function readRendererPm(pid) {
    return new Promise((resolve) => {
      try {
        execFile(
          "tasklist",
          ["/FI", "PID eq " + pid, "/FO", "CSV", "/NH"],
          { windowsHide: true, timeout: 5000 },
          (err, stdout) => {
            if (err) return resolve(0);
            // tasklist CSV: "image","pid","session","#","WS(K)"  (WS has ",")
            // v2.38.6 OOM fix: the old regex /"([\d,]+)\s*K?"/ matched the PID
            // (or a stray comma) first, so readRendererPm returned ~0 and the
            // traffic-throttle ladder NEVER engaged -> renderer hit 5.9GB and
            // render-process-gone(oom). Match the LAST CSV field (working set).
            const m = /,"([\d,]+)\s*K?"\s*$/.exec(stdout.trim());
            if (!m) return resolve(0);
            const kb = parseInt(m[1].replace(/,/g, ""), 10);
            resolve(Number.isFinite(kb) && kb > 0 ? kb / 1024 : 0);
          }
        );
      } catch (_) {
        resolve(0);
      }
    });
  }
  function setThrottle(level, pmMb) {
    if (level === lastThrottle) return;
    lastThrottle = level;
    if (!win || win.isDestroyed()) return;
    win.webContents
      .executeJavaScript(
        "window.__trafficitySetThrottle && window.__trafficitySetThrottle(" +
          level +
          ")",
        true
      )
      .catch(() => {});
    log("renderer mem: PM=" + Math.round(pmMb) + "MB -> traffic throttle=" + level);
  }
  setInterval(() => {
    if (!win || win.isDestroyed()) return;
    win.webContents
      .executeJavaScript(
        "({used: performance.memory ? performance.memory.usedJSHeapSize : 0, " +
          "total: performance.memory ? performance.memory.totalJSHeapSize : 0, " +
          "limit: performance.memory ? performance.memory.jsHeapSizeLimit : 0})",
        true
      )
      .then((m) => {
        log(
          "renderer mem:",
          `used=${(m.used / 1048576).toFixed(0)}MB`,
          `total=${(m.total / 1048576).toFixed(0)}MB`,
          `limit=${(m.limit / 1048576).toFixed(0)}MB`,
          `heapThreshold=${GC_HEAP_SOFT_MB}MB`
        );
        // v2.29: the renderer's own GC is frame-safe (setTimeout(0) so it runs
        // between frames). If the heap climbs toward the commit limit, tell the
        // renderer to collect NOW instead of waiting for its periodic check.
        const usedMb = m.used / 1048576;
        if (usedMb > GC_HEAP_HARD_MB) {
          win.webContents
            .executeJavaScript(
              "window.__trafficityForceGc && window.__trafficityForceGc('main-watch-hard')",
              true
            )
            .catch(() => {});
          log("renderer mem: HARD GC triggered by main-watch (used>" + GC_HEAP_HARD_MB + "MB)");
        } else if (usedMb > GC_HEAP_SOFT_MB) {
          win.webContents
            .executeJavaScript(
              "window.__trafficityForceGc && window.__trafficityForceGc('main-watch')",
              true
            )
            .catch(() => {});
          log("renderer mem: GC triggered by main-watch (used>" + GC_HEAP_SOFT_MB + "MB)");
        }
        // v2.38.2: process-level pressure relief (the real OOM driver).
        const pid = win.webContents.getOSProcessId && win.webContents.getOSProcessId();
        if (pid) {
          readRendererPm(pid)
            .then((pmMb) => {
              if (pmMb <= 0) return;
              _rendererPmMb = pmMb;
              const now = Date.now();
              if (now - lastPmLog > 60000) {
                lastPmLog = now;
                log("renderer mem: PM=" + Math.round(pmMb) + "MB (process working set)");
              }
              // Escalation ladder (levels 0-3):
              //   0: PM < 3.0GB -> normal
              //   1: PM > 3.2GB -> force GC + mild throttle (rest x4)
              //   2: PM > 3.8GB -> strong throttle (rest x7)
              //   3: PM > 4.2GB -> emergency: throttle x10 + outerTeleport
              //   release: PM falls back under 3.0GB -> throttle(0)
              let level = 0;
              // v2.38.7: lower the ladder. The renderer OOM'd at ~5.1GB PM
              // while the JS heap was only ~1.6-2.1GB - the rest is native
              // (worker shared memory / textures) that GC cannot free, so we
              // must throttle EARLY to stop the native climb before it hits
              // the crash zone. Normal play (PM ~3-3.5GB) stays untouched:
              //   3: PM > 4.5GB -> emergency (rest x13 + outerTeleport)
              //   2: PM > 4.0GB -> strong (rest x9)
              //   1: PM > 3.5GB -> mild (rest x5)
              //   release: PM falls back under 3.2GB -> throttle(0)
              if (pmMb > 4500) level = 3;
              else if (pmMb > 4000) level = 2;
              else if (pmMb > 3500) level = 1;
              else if (lastThrottle > 0 && pmMb < 3200) level = 0;
              if (level !== lastThrottle) {
                setThrottle(level, pmMb);
                if (level === 3) {
                  // Emergency: also force a GC so we free dead buffers ASAP.
                  win.webContents
                    .executeJavaScript(
                      "window.__trafficityForceGc && window.__trafficityForceGc('pm-emergency')",
                      true
                    )
                    .catch(() => {});
                }
              }
              // v2.38.10 (ModernFix): when process memory is under pressure
              // (level>=1), actively tell the workers to release off-screen
              // car path/route data (the worker-side span-tree pool only
              // shrinks after an error, so this is the proactive eviction).
              if (level >= 1) {
                win.webContents
                  .executeJavaScript(
                    "window.__trafficityReleasePaths && window.__trafficityReleasePaths('pm')",
                    true
                  )
                  .catch(() => {});
              }
              // v2.38.9: rescue save + pre-crash reload are now evaluated on
              // EVERY PM poll (not only when the throttle level changes), so a
              // sustained PM above the danger line can never slip through.
              // v2.38.7: proactive crash-rescue save before the renderer can
              // die - the newest raw .sav is copied to RESCUE_DIR so a later
              // OOM never loses progress (crash rescue on render-process-gone
              // is a last resort; this runs while the process is still alive).
              if (level >= 2 && Date.now() - (_lastPmRescueAt || 0) > 120000) {
                _lastPmRescueAt = Date.now();
                try {
                  const savesDir = getSavesDir(app);
                  if (fs.existsSync(savesDir)) {
                    const savs = fs
                      .readdirSync(savesDir)
                      .filter((f) => f.endsWith(".sav"))
                      .map((f) => ({ f, st: fs.statSync(path.join(savesDir, f)) }))
                      .sort((a, b) => b.st.mtimeMs - a.st.mtimeMs);
                    if (savs.length) {
                      emergencySyncRescue(app, savs[0].f, savs[0].st.size);
                      log("renderer mem: proactive rescue save (PM=" + Math.round(pmMb) + "MB)");
                    }
                  }
                } catch (_re) {
                  log("proactive rescue save failed:", String(_re));
                }
              }
              // v2.38.8: pre-crash renderer reload (the real OOM cure).
              // The renderer OOMs at ~5.1GB PM while its JS heap is only
              // ~2GB - the rest is off-heap (worker V8 heaps + shared
              // memory + textures) that GC can never free. Throttling only
              // delays the climb. So when PM crosses the danger line we
              // SAVE (already done above) then reload the renderer process,
              // which resets ALL memory (heap + off-heap) to a clean state.
              // The game reloads from the save, so the player loses at most
              // a few seconds instead of a hard OOM crash.
              if (pmMb > 4600 && Date.now() - (_lastReloadAt || 0) > 180000) {
                _lastReloadAt = Date.now();
                log("renderer mem: pre-crash reload (PM=" + Math.round(pmMb) + "MB) - reloading renderer to reset off-heap memory");
                try {
                  if (win && !win.isDestroyed()) {
                    win.webContents.reload();
                  }
                } catch (_rl) {
                  log("pre-crash reload failed:", String(_rl));
                }
              }
            })
            .catch(() => {});
        }
      })
      .catch(() => {});
  }, secs * 1000);
}

// ---- Renderer perf log (v2.10) -------------------------------------------
// Renderer (and car workers via the renderer) send perf events over IPC;
// we append them to mod.log so the 3-5s stutter source can be pinpointed.
function startPerfLog() {
  try {
    const { ipcMain } = require("electron");
    let perfTokens = 25, perfDropped = 0;
    setInterval(() => { perfTokens = 25; if (perfDropped > 0) { log('perf logs rate-limited, dropped:', perfDropped); perfDropped = 0; } }, 1000).unref();
    ipcMain.on("mod-log", (_event, msg) => {
      try {
        const s = String(msg);
        if (s.startsWith("frame ") || s.startsWith("worker-frame ") || s.startsWith("worker-perf")) { if (perfTokens <= 0) { perfDropped++; return; } perfTokens--; }
        log("[renderer]", s);
      } catch (_) {}
    });
  } catch (_) {
    /* no electron ipc -> skip */
  }
}

// ---- Entry -----------------------------------------------------------------
module.exports = function mainMod(app) {
  try {
    log("Trafficity Optifine Mod loaded, resourcesPath=", RES);
    // Restore a pending crash-rescue snapshot first, so the recovered road
    // network is what subsequent backups (and the player) actually see.
    restoreCrashSnapshot(app);
    startSaveBackup(app);
    installCrashGuard(app);
    startMemoryMonitor();
    startRendererMemoryMonitor(app);
    startPerfLog();
    startLogFlusher();
  } catch (e) {
    try {
      log("main-mod init error:", String((e && e.stack) || e));
    } catch (_) {}
  }
};
