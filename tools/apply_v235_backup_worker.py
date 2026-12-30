# -*- coding: utf-8 -*-
"""Move roadnet snapshots + save backups off Electron's main thread (v2.35)."""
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


def rep(t, old, new, label):
    c = t.count(old)
    if c != 1:
        raise SystemExit("FAIL [%s] anchor count=%d" % (label, c))
    print("ok:", label)
    return t.replace(old, new, 1)


def main():
    p = os.path.join(WS, "mod", "main-mod.js")
    t, crlf = read_lf(p)

    # Async copy in backupOne + record mtime for roadnet filter
    t = rep(t,
        """      fs.copyFileSync(src, dst);
      log("save backup:", dst, `(${stat.size} bytes)`);""",
        """      fs.promises.copyFile(src, dst).then(() => {
        log("save backup:", dst, `(${stat.size} bytes)`);
      }).catch((err) => { log("save copy failed for", name, String(err)); });""",
        "async copyFile")

    # Roadnet trigger: pass stat.mtimeMs so unchanged saves are skipped
    t = rep(t, "writeRoadnetSnapshot(app, name, stat.size);",
            "writeRoadnetSnapshot(app, name, stat.size, stat.mtimeMs);", "rn trigger mtime")

    i = t.index("function writeRoadnetSnapshot(app, name, fileSize) {")
    j = t.index("// ---- Crash guard / diagnostics", i)
    new_fn = "\n".join([
        "const RN_WORKER_SRC = `",
        "const { parentPort, workerData } = require('worker_threads');",
        "const fs = require('fs');",
        "const path = require('path');",
        "const zlib = require('zlib');",
        "try {",
        "  const { src, dst, backupDir, safeName, stamp, emptyBlob, lastGood } = workerData;",
        "  const buf = fs.readFileSync(src);",
        "  let raw = buf;",
        "  if (raw.length >= 2 && raw[0] === 0x1f && raw[1] === 0x8b) raw = zlib.gunzipSync(raw);",
        "  const obj = JSON.parse(raw.toString('utf8'));",
        "  const out = { version: obj.version, world: obj.world, parallelStores: obj.parallelStores, cars: [], carPaths: { v: 1, fmt: 'cpp1', data: emptyBlob } };",
        "  fs.mkdirSync(backupDir, { recursive: true });",
        "  fs.writeFileSync(dst, zlib.gzipSync(Buffer.from(JSON.stringify(out), 'utf8'), { level: 1 }));",
        "  if (lastGood) fs.writeFileSync(lastGood, dst + '\\\\n' + new Date().toISOString() + '\\\\n');",
        "  const prefix = 'roadnet_' + safeName + '_';",
        "  const files = fs.readdirSync(backupDir).filter((f) => f.startsWith(prefix) && f.endsWith('.sav')).sort();",
        "  while (files.length > 6) { try { fs.unlinkSync(path.join(backupDir, files.shift())); } catch (_) {} }",
        "  parentPort.postMessage({ ok: true, dst: dst });",
        "} catch (e) { parentPort.postMessage({ ok: false, err: String(e) }); }",
        "`;",
        "",
        "const _rnLastMtime = new Map();",
        "function writeRoadnetSnapshot(app, name, fileSize, mtimeMs) {",
        "  try {",
        "    const mtime = mtimeMs || 0;",
        "    const prevM = _rnLastMtime.get(name) || 0;",
        "    if (mtime && prevM === mtime) return null; // unchanged since last snapshot",
        "    _rnLastMtime.set(name, mtime);",
        "    const { Worker } = require('node:worker_threads');",
        "    const savesDir = getSavesDir(app);",
        "    const src = path.join(savesDir, name);",
        "    const safeName = name.replace(/[^A-Za-z0-9._-]/g, '_');",
        "    const dst = path.join(BACKUP_DIR, 'roadnet_' + safeName + '_' + roadnetStamp() + '.sav');",
        "    const w = new Worker(RN_WORKER_SRC, {",
        "      eval: true,",
        "      workerData: { src, dst, backupDir: BACKUP_DIR, safeName, stamp: roadnetStamp(), emptyBlob: EMPTY_CAR_BLOB, lastGood: path.join(BACKUP_DIR, 'last_good.txt') },",
        "    });",
        "    w.on('message', (m) => {",
        "      try {",
        "        if (m && m.ok) log('roadnet snapshot:', m.dst, '(worker thread, cars cleared)');",
        "        else log('roadnet snapshot failed for', name, m && m.err);",
        "      } catch (_) {}",
        "      try { w.terminate(); } catch (_) {}",
        "    });",
        "    w.on('error', (err) => { try { log('roadnet worker error:', String(err)); } catch (_) {} });",
        "    return dst;",
        "  } catch (e) {",
        "    log('roadnet snapshot dispatch failed:', String(e));",
        "    return null;",
        "  }",
        "}",
        "",
        "",
    ])
    t = t[:i] + new_fn + t[j:]
    print("ok roadnet worker-thread rewrite")

    out = t.replace("\n", "\r\n") if crlf else t
    open(p, "wb").write(out.encode("utf-8"))
    r = subprocess.run(["node", "--check", p], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("node --check failed:\n" + r.stderr)
    shutil.copy2(p, os.path.join(GAME_MOD, "main-mod.js"))
    print("main-mod.js OK & deployed")

    for cfgp in [os.path.join(WS, "mod", "config.json"), os.path.join(GAME_MOD, "config.json")]:
        raw = open(cfgp, encoding="utf-8-sig").read()
        raw = raw.replace('"intervalMinutes": 2,', '"intervalMinutes": 10,')
        raw = raw.replace('"roadnetIntervalMinutes": 4,', '"roadnetIntervalMinutes": 15,')
        json.loads(raw)
        open(cfgp, "w", encoding="utf-8").write(raw)
        print("config intervals updated:", cfgp)

    # Quick functional test of the worker snippet on a tiny dummy payload? Verify
    # worker_threads loads and the template parses by running node with a stub.
    test_js = (
        "const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');"
        "const m=s.match(/const RN_WORKER_SRC = `([\\s\\S]*?)`;/);"
        "if(!m)throw new Error('template not found');"
        "const {Worker}=require('worker_threads');"
        "const src=m[1];"
        "// syntax check via new Function body inside Function('require',...)"
        "new Function('require','workerData','parentPort', src.replace(/parentPort\\.postMessage\\([^)]*\\)/g,'')); "
        "console.log('worker script syntax OK');"
    )
    tf = os.path.join(WS, "_check", "rn_worker_syntax.js")
    open(tf, "w", encoding="utf-8").write(test_js)
    r3 = subprocess.run(["node", tf, p], capture_output=True, text=True)
    print(r3.stdout.strip(), r3.stderr.strip()[:200])
    try:
        os.remove(tf)
    except Exception:
        pass


if __name__ == "__main__":
    main()
