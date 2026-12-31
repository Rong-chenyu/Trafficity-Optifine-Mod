#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CDP worker profiler / evaluator for Trafficity diagnosis.
Usage:
  python tools/cdp_diag.py list [--port 9333]
  python tools/cdp_diag.py profile [--port 9333] [--seconds 8] [--match pathfinding]
  python tools/cdp_diag.py eval --url-substr <substr> --expr "<js>"
"""

import argparse
import json
import sys
import time
import urllib.request
from collections import defaultdict
import threading

import websocket

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def http_json(port, path):
    last_err = None
    for _ in range(5):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            last_err = e
            time.sleep(0.4)
    raise last_err


class Cdp:
    def __init__(self, ws_url, timeout=30):
        self.ws = websocket.create_connection(
            ws_url, timeout=timeout, suppress_origin=True, enable_multithread=True
        )
        self._id = 0

    def call(self, method, params=None, timeout=60):
        self._id += 1
        cid = self._id
        self.ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.ws.settimeout(max(1, deadline - time.time()))
            msg = json.loads(self.ws.recv())
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"{method} failed: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(f"CDP timeout on {method}")

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def list_targets(port):
    return http_json(port, "/json/list")


def profile_one(target, seconds, out_json, top_n=25):
    url = target.get("url", "")
    cdp = Cdp(target["webSocketDebuggerUrl"], timeout=max(30, seconds * 2))
    try:
        cdp.call("Profiler.enable", timeout=20)
        cdp.call("Profiler.setSamplingInterval", {"interval": 500}, timeout=10)
        cdp.call("Profiler.start", timeout=20)
        time.sleep(seconds)
        prof = cdp.call("Profiler.stop", timeout=60).get("profile", {})
        nodes = {n["id"]: n for n in prof.get("nodes", [])}
        samples = prof.get("samples", [])
        deltas = prof.get("timeDeltas", [])
        total_us = sum(d for d in deltas if isinstance(d, (int, float)) and d > 0 and d < 1_000_000) or 1
        self_us = defaultdict(int)
        for i, nid in enumerate(samples):
            dt = deltas[i] if i < len(deltas) else 0
            if not isinstance(dt, (int, float)) or dt < 0 or dt > 1_000_000:
                dt = 500
            node = nodes.get(nid)
            if not node:
                continue
            cf = node.get("callFrame", {})
            key = (
                cf.get("functionName") or "(anonymous)",
                cf.get("url") or "",
                cf.get("scriptId", ""),
                cf.get("lineNumber", -1),
                cf.get("columnNumber", -1),
            )
            self_us[key] += dt

        ranked = sorted(self_us.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
        src_cache = {}
        lines_out = []
        cdp.call("Debugger.enable", timeout=15)
        for key, us in ranked:
            fn, surl, sid, ln, col = key
            pct = 100.0 * us / total_us
            snippet = ""
            try:
                if sid not in src_cache:
                    src_cache[sid] = cdp.call(
                        "Debugger.getScriptSource", {"scriptId": sid}, timeout=20
                    ).get("scriptSource", "")
                src = src_cache[sid]
                slines = src.split("\n")
                if 0 <= ln < len(slines):
                    line_txt = slines[ln]
                    if ln == 0 and line_txt.startswith("\ufeff"):
                        line_txt = line_txt[1:]
                    snippet = line_txt[max(0, col - 60): col + 220]
            except Exception as e:
                snippet = f"(source fetch failed: {e})"
            lines_out.append({
                "pct": round(pct, 2),
                "ms": round(us / 1000.0, 1),
                "function": fn,
                "url": surl,
                "scriptId": sid,
                "line": ln,
                "col": col,
                "snippet": snippet,
            })
        result = {
            "targetUrl": url,
            "totalProfiledMs": round(total_us / 1000.0, 1),
            "top": lines_out,
        }
        if out_json:
            with open(out_json, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
        return result
    finally:
        cdp.close()


def run_profiles(port, seconds, match, out_prefix, top_n=25):
    targets = list_targets(port)
    selected = []
    for t in targets:
        if not t.get("webSocketDebuggerUrl"):
            continue
        ttype = t.get("type", "")
        url = t.get("url", "")
        if ttype in ("worker", "node", "service_worker") or "worker" in url:
            if match and match != "any" and match not in url:
                continue
            selected.append(t)
    if not selected:
        for t in targets:
            if t.get("webSocketDebuggerUrl"):
                if match and match != "any" and match not in t.get("url", ""):
                    continue
                selected.append(t)

    results = {}
    threads = []
    lock = threading.Lock()

    def worker(t, idx):
        outp = f"{out_prefix}_{idx}.json" if out_prefix else None
        try:
            res = profile_one(t, seconds, outp, top_n)
        except Exception as e:
            res = {"targetUrl": t.get("url"), "error": str(e), "top": []}
        with lock:
            results[idx] = res

    for idx, t in enumerate(selected):
        th = threading.Thread(target=worker, args=(t, idx))
        th.start()
        threads.append(th)
    for th in threads:
        th.join(timeout=seconds + 60)

    all_res = [results[i] for i in sorted(results.keys())]
    for res in all_res:
        print("=" * 80)
        print("TARGET:", res.get("targetUrl"), "profiledMs=", res.get("totalProfiledMs"), res.get("error", ""))
        for item in res.get("top", [])[:15]:
            print(
                f"{item['pct']:5.1f}% ({item['ms']:.0f}ms) {item['function']} "
                f"L{item['line']}:C{item['col']} {item['url'].split('/')[-1]}"
            )
            if item["snippet"]:
                print("   code:", item["snippet"][:240].replace("\n", " "))
    return all_res


def eval_in_target(port, url_substr, expr, target_type=""):
    targets = list_targets(port)
    for t in targets:
        if (
            (not url_substr or url_substr in t.get("url", ""))
            and (not target_type or t.get("type") == target_type)
            and t.get("webSocketDebuggerUrl")
        ):
            cdp = Cdp(t["webSocketDebuggerUrl"])
            try:
                res = cdp.call(
                    "Runtime.evaluate",
                    {"expression": expr, "returnByValue": True, "awaitPromise": True},
                    timeout=30,
                )
                print(json.dumps(res.get("result", {}).get("value"), ensure_ascii=False, indent=2))
                return
            finally:
                cdp.close()
    print("No target matched", url_substr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "profile", "eval"])
    ap.add_argument("--port", type=int, default=9333)
    ap.add_argument("--seconds", type=float, default=8)
    ap.add_argument("--match", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--url-substr", default="")
    ap.add_argument("--target-type", default="")
    ap.add_argument("--expr", default="")
    args = ap.parse_args()
    if args.cmd == "list":
        for t in list_targets(args.port):
            print(f"{t.get('type'):12s} {t.get('url')}  ws={'yes' if t.get('webSocketDebuggerUrl') else 'no'}")
    elif args.cmd == "profile":
        run_profiles(args.port, args.seconds, args.match, args.out or None)
    elif args.cmd == "eval":
        eval_in_target(args.port, args.url_substr, args.expr, args.target_type)


if __name__ == "__main__":
    main()
