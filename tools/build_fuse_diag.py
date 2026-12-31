#!/usr/bin/env python3
"""Build diagnostic modded asar with loop fuses + /__opf_log sink (temp diagnostic only)."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_modded_asar as b

GAME_DIR = os.environ.get("TRAFFICITY_GAME_DIR")
if not GAME_DIR:
    raise SystemExit("请先设置 TRAFFICITY_GAME_DIR 为 Trafficity 游戏目录")
ORIG = os.path.join(GAME_DIR, "resources", "app.asar.original")
OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_build_tmp", "app.asar.modded.fuse"))
CFG = os.path.join(os.path.dirname(__file__), "..", "mod", "config.json")
ACORN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "_build_tmp", "npmdeps", "node_modules", "acorn"))

cfg = json.load(open(CFG, encoding="utf-8-sig"))
spec = b.build_patch_spec(cfg)
changed = b.apply_patches(ORIG, spec)

# Add /__opf_log POST route to electron/static-server.js
ss_key = "electron/static-server.js"
ss = changed[ss_key].decode("utf-8")
anchor = 'const url = new URL(req.url || "/", "http://127.0.0.1");'
assert ss.count(anchor) == 1, f"ss anchor count {ss.count(anchor)}"
route = (
    anchor + '\n            if (url.pathname === "/__opf_log") {\n'
    '                let _body = "";\n'
    '                req.on("data", c => { _body += c.toString("utf8"); if (_body.length > 65536) _body = _body.slice(0, 65536); });\n'
    '                req.on("end", () => {\n'
    '                    try { fs.appendFileSync(path.join(process.resourcesPath, "mod", "logs", "fuse.log"), _body + "\\n\\n"); } catch (e) {}\n'
    '                    res.statusCode = 200; res.end("ok");\n'
    '                });\n'
    '                return;\n'
    '            }'
)
changed[ss_key] = ss.replace(anchor, route).encode("utf-8")

for target, tag in [
    ("dist/pathfinding-worker.5992fecf.js", "PF"),
    ("dist/happiness-worker.9776af5d.js", "HAP"),
]:
    inp = os.path.abspath(os.path.join("_build_tmp", f"fuse_{tag}_in.js"))
    outp = os.path.abspath(os.path.join("_build_tmp", f"fuse_{tag}_out.js"))
    with open(inp, "wb") as f:
        f.write(changed[target])
    subprocess.run(
        ["node", os.path.abspath(os.path.join("tools", "inject_loop_fuses.js")), inp, outp, tag, ACORN],
        check=True,
    )
    with open(outp, "rb") as f:
        changed[target] = f.read()

size = b.rebuild_asar(ORIG, OUT, changed)
print("built fuse asar:", OUT, size)
