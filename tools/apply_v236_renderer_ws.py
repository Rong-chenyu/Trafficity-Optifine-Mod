# -*- coding: utf-8 -*-
"""Patch WORKSPACE mod/renderer-mod.js and mod/config.json for v2.36.
Does NOT touch the running game's folder (launcher syncs on next launch)."""
import json
import os
import subprocess

WS = os.environ.get("TRAFFICITY_MOD_DIR")
if not WS:
    WS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def main():
    rm = os.path.join(WS, "mod", "renderer-mod.js")
    raw = open(rm, "rb").read()
    crlf = b"\r\n" in raw
    t = raw.decode("utf-8").replace("\r\n", "\n")

    def rep(old, new, label):
        nonlocal t
        assert t.count(old) == 1, (label, t.count(old))
        t = t.replace(old, new, 1)
        print("ok:", label)

    rep("    restAtHomeMin: 8,\n    restAtHomeMax: 25,",
        "    restAtHomeMin: 8,\n    restAtHomeMax: 25,\n"
        "    extraLegWaitScale: 1,\n    noDestRetryScale: 1,", "DEFAULTS scales")

    old_presets = "\n".join([
        '    presets.appendChild(mkPreset("车流优先", { restAtHomeMin: 4, restAtHomeMax: 12, waitAtDestinationMin: 1, waitAtDestinationMax: 4 }));',
        '    presets.appendChild(mkPreset("平衡", { restAtHomeMin: 20, restAtHomeMax: 60, waitAtDestinationMin: 3, waitAtDestinationMax: 12 }));',
        '    presets.appendChild(mkPreset("流畅优先", { restAtHomeMin: 60, restAtHomeMax: 180, waitAtDestinationMin: 8, waitAtDestinationMax: 30 }));',
    ])
    new_presets = "\n".join([
        '    presets.appendChild(mkPreset("车流优先", { restAtHomeMin: 3, restAtHomeMax: 8, waitAtDestinationMin: 1, waitAtDestinationMax: 3, extraLegWaitScale: 0, noDestRetryScale: 0.15 }));',
        '    presets.appendChild(mkPreset("平衡", { restAtHomeMin: 8, restAtHomeMax: 25, waitAtDestinationMin: 2, waitAtDestinationMax: 8, extraLegWaitScale: 1, noDestRetryScale: 1 }));',
        '    presets.appendChild(mkPreset("流畅优先", { restAtHomeMin: 60, restAtHomeMax: 180, waitAtDestinationMin: 8, waitAtDestinationMax: 30, extraLegWaitScale: 2, noDestRetryScale: 1.5 }));',
    ])
    rep(old_presets, new_presets, "presets")

    rep('    panel.appendChild(el("div", "opf-group", "交通量（调小=更多车在路上）"));',
        '    panel.appendChild(el("div", "opf-group", "交通量 / 居民出行意愿（时间越短车越多）"));',
        "group label")

    rep('    rows.waitMax = sliderRow("停留上限", "waitAtDestinationMax", 0, 120, 1, function (v) { return Math.round(v) + "s"; });',
        '\n'.join([
            '    rows.waitMax = sliderRow("停留上限", "waitAtDestinationMax", 0, 120, 1, function (v) { return Math.round(v) + "s"; });',
            '    rows.legScale = sliderRow("腿间额外等待", "extraLegWaitScale", 0, 2, 0.05, function (v) { return Math.round(v * 100) + "%"; });',
            '    panel.appendChild(rows.legScale.row);',
            '    rows.ndScale = sliderRow("无车位重睡倍率", "noDestRetryScale", 0.1, 2, 0.05, function (v) { return Math.round(v * 100) + "%"; });',
            '    panel.appendChild(rows.ndScale.row);',
            '    panel.appendChild(el("div", "opf-hint", "想车多出门：点“车流优先”，或把“腿间额外等待”调到 0%。正常难度默认额外加10-20s等待，清零后居民明显更愿意出门。"));',
        ]), "sliders for scales")

    rep('      setSlider(rows.tl, "trafficLightPenalty");',
        '\n'.join([
            '      setSlider(rows.tl, "trafficLightPenalty");',
            '      if (rows.legScale) setSlider(rows.legScale, "extraLegWaitScale");',
            '      if (rows.ndScale) setSlider(rows.ndScale, "noDestRetryScale");',
        ]), "syncPanelFromCfg scales")

    out = t.replace("\n", "\r\n") if crlf else t
    open(rm, "wb").write(out.encode("utf-8"))
    r = subprocess.run(["node", "--check", rm], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("node --check failed: " + r.stderr)
    print("renderer-mod.js workspace OK")

    cfgp = os.path.join(WS, "mod", "config.json")
    raw = open(cfgp, encoding="utf-8-sig").read()
    raw = raw.replace('"restAtHomeMin": 20,', '"restAtHomeMin": 8,')
    raw = raw.replace('"restAtHomeMax": 60,', '"restAtHomeMax": 25,')
    raw = raw.replace('"waitAtDestinationMin": 4,', '"waitAtDestinationMin": 2,')
    raw = raw.replace('"waitAtDestinationMax": 12,', '"waitAtDestinationMax": 8,')
    json.loads(raw)
    open(cfgp, "w", encoding="utf-8").write(raw)
    print("config.json workspace OK (rest back to vanilla 8-25, wait 2-8)")

    open(os.path.join(WS, "mod", "VERSION"), "w", encoding="utf-8").write("2.36\n")
    print("VERSION file written: 2.36")


if __name__ == "__main__":
    main()
