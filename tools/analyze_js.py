#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""analyze_js.py - 通用 JS bundle 分析器（Trafficity mod 开发用）

用法:
  python analyze_js.py <文件.js> grep:<正则>        # 全文搜索并打印上下文
  python analyze_js.py <文件.js> <数字>              # 打印该字节偏移附近的代码
  python analyze_js.py <文件.js> module:<模块名>     # 定位 webpack 模块（r("xxx", ...)）
  python analyze_js.py <文件.js> count:<模式>        # 统计某模式出现次数

示例:
  python analyze_js.py dist/car-worker.js grep:WAIT_FOR_CYCLE_CHECK_INTERVAL
  python analyze_js.py dist/car-worker.js 433045
  python analyze_js.py dist/Router.js module:iJiq0
"""
import re
import sys
import bisect


def module_at(src, pos, n=900):
    ms = list(re.finditer(r'[rd]\("([A-Za-z0-9]+)",function\(t,n\)', src))
    starts = [m.start() for m in ms]
    if not starts:
        print("no modules found")
        return
    idx = bisect.bisect_right(starts, pos) - 1
    print(f"=== module {ms[idx].group(1)} at {starts[idx]} contains {pos}")
    print(src[starts[idx]:starts[idx] + n])


def show_module(src, name, n=1600):
    for q in ['"', "'"]:
        pat = 'r(' + q + name + q
        i = src.find(pat)
        if i >= 0:
            print(f"=== module {name} at {i}")
            print(src[i:i + n])
            return
    print("not found", name)


def grep(src, pat, n=160, limit=25):
    try:
        rx = re.compile(pat)
    except re.error as e:
        print("bad regex:", e)
        return
    for m in list(rx.finditer(src))[:limit]:
        s = max(0, m.start() - 60)
        print(m.start(), "|", src[s:m.end() + n].replace("\n", " ")[:220])


def count(src, pat):
    print(pat, "count=", src.count(pat))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    path = sys.argv[1]
    src = open(path, encoding="utf-8", errors="replace").read()
    print(f"# {path} ({len(src)} bytes)")
    for arg in sys.argv[2:]:
        if arg.isdigit():
            module_at(src, int(arg))
        elif arg.startswith("grep:"):
            grep(src, arg[5:])
        elif arg.startswith("module:"):
            show_module(src, arg[7:])
        elif arg.startswith("count:"):
            count(src, arg[6:])
        else:
            print(__doc__)


if __name__ == "__main__":
    main()
