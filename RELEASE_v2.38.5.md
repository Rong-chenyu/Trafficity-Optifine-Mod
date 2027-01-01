# Trafficity OptiFine Mod v2.38.5 — OOM 兜底 + 泄漏诊断

> 本版对外 release 为 v2.38.5，包含 v2.38.4 之后的全部 OOM 修复
> （节流阶梯真正生效 + worker 软重启兜底 + 泄漏诊断字段）。

## 背景
- 崩溃根因（minidump 定论）：渲染进程提交内存分配失败被杀（0xE0000008 fail-fast，
  param[1]=47.73GB = 系统提交上限）。不是系统物理内存耗尽、不是 JS 堆 OOM。
- 内存增长模式：PM 突发式增长（+1428MB / +813MB），伴随 4 个 car-worker 同时卡顿
  与寻路负载爆炸（hops 50→1700、rePlan 0→70）。PM 有涨有跌（非纯泄漏），净趋势向上。

## 方案1：worker 软重启兜底（止血）
- car-worker 新增 `optifine-gc` 消息分支：收到后调用 `globalThis.gc()` 强制回收
  worker 内 V8 堆（span-tree / route-cache 等原生对象）。
- renderer-mod.js 新增 `_softRestartWorkers(why)`：
  - 调用游戏自带 `window.roundTripCarWorkers()`（dump 所有车 → restore → 重建每个
    worker 的 ParallelPathingManager），这是存档加载同款已验证路径。
  - 完成后向所有 car-worker 发 `optifine-gc`，再对渲染进程 `gc()`。
  - 5 分钟冷却，防止卡顿风暴。
- 触发点：
  - 渲染进程 JS 堆 > GC_HARD_MB（1500MB）时，GC 后追加软重启。
  - 每 10 分钟周期性软重启一次，防止原生内存缓慢爬升。
- 暴露 `window.__trafficitySoftRestartWorkers(why)` 供手动/主进程触发。

## 方案2：泄漏诊断（定位泄漏源）
- car-worker perf 上报（每 120 帧）新增字段：
  - `lanes` = Object.keys(ec.laneSections).length（车道段数）
  - `em` = em.size（实体 Map 大小）
  - `paths` = 所有车 path 长度总和
  - `pmem` = performance.memory.usedJSHeapSize（worker JS 堆，MB）
- Router 的 worker-perf 日志同步记录这些字段到 mod.log。

## 部署
- `launcher\InstallMod.ps1` 已执行，新 modded asar 已写入
  `%TRAFFICITY_GAME_DIR%\resources\app.asar.modded`
  （md5 333DF6DA65BB96772E141A74D6FD9925）。
- renderer-mod.js 已同步到 `resources\mod\renderer-mod.js`。

## 验证
- 游戏未运行，用户可双击 `启动优化版.cmd` 测试。
- mod.log 中 `worker-perf` 行应出现 `lanes= em= paths= pmem=` 字段。
- 内存压力大时 mod.log 应出现 `worker-restart start why=hard|periodic` 与
  `worker-restart done ok=... cars=...`。

## 回滚
- 恢复 `tools/build_modded_asar.py`、`tools/v238_patch.py`、`mod/renderer-mod.js`
  到上一版，重跑 `launcher\InstallMod.ps1`。
