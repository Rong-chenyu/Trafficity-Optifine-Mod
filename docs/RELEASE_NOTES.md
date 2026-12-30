## Trafficity OptiFine Mod v2.38.0 — 主线程 Router 跨度树泄漏根治（保存/退出 OOM）/ Main-Thread Span-Tree Leak Fix

本版本从最新崩溃转储（`87f3f97c`，保存/退出时 OOM）定位并补上了上一版**漏掉的主线程泄漏**：
v2.39 只修复了两个 worker（pathfinding-worker / car-worker）里的跨度树释放函数，而**主线程 Router 的 `releaseReachableLaneSpanTreesFromRoute` 仍是空函数 `w=e=>{}`**。
主线程每次 `planJourney` 产生的跨度树从不归还对象池，池强引用永久持有 → 中等大小 TypedArray/ArrayBuffer 外部缓冲不断累积 → 提交内存（COMMIT）逐步耗尽，最终保存/退出时黑屏崩溃。
This release fixes the main-thread leak that v2.39 missed: only the two workers were fixed then, while the Router's `releaseReachableLaneSpanTreesFromRoute` on the main thread was still a no-op `w=e=>{}`. Every main-thread `planJourney` span tree was never returned to the pool, so mid-size ArrayBuffer/TypedArray buffers accumulated until COMMIT memory ran out on save/exit.

### 核心修复 / Key Fixes

1. **主线程 Router 跨度树释放（保存/退出 OOM 根因）/ Router span-tree release (save/exit OOM root cause)**
   - 崩溃证据：`.dmp` 栈 `join → r → S → c → f → $` 全在主线程 Router；`v8-oom-last-few-messages` 显示 GC 压缩后 JS 堆仍在 1033MB——**不是普通堆泄漏**，而是转储里 2112 块 COMMIT（3377.5MB）、其中 1-16MB×1088 块（≈车辆数 1071~1129）全是 256KB 整数倍的**中等外部缓冲**被引用拽住。
   - 根因：Router 的 `w=e=>{}`（`releaseReachableLaneSpanTreesFromRoute`）是空函数，主线程 `planJourney` 建的 `ReachableLaneSpanTree` 从不归还本模块的 `b` 池；池强引用永久持有树与 `laneSectionIds` 数组。
   - 修复：实现真实 `w(route)`——去重后逐树 `b.release(_tr)`（池自带 `inUse`/归属保护），并把 Router `eu` 缓存的可达子段上限 `50,000` 降到 `500`（与 v2.39 对 worker 的处理完全一致）。已 `node --check` 通过。

2. **保留自上一版的所有稳定性修复 / Retained from previous releases**
   - v2.39 跨度池硬泄漏根治（worker 侧 `k=e=>{}` 实现 + `planJourney` `finally` 归还 + `ed` 缓存 5e4→500）。
   - v2.40 寻路 BFS 预算（`eu` 2ms 跨度树上限 + `eh` 40ms 每路线预算），消除 planJourney 后处理爆炸。
   - v2.37 分块 `Blob` 保存序列化（不占 V8 连续大字符串）+ 0 车写盘守卫；非破坏性路网恢复。
   - v2.36 V8 堆上限 6144MB + 定期 GC 兜底。

### 安装与升级 / Install & Upgrade
- 要求：Windows 10/11，Steam 正版 Trafficity（AppID `5185750`），Python 3（首次或源码更新构建 asar 用，安装勾选 Add to PATH）。
- 下载 **`Trafficity-OptiFine-Mod-v2.38.0.zip`**，解压后**先关闭正在运行的游戏**，再双击 `Start-TrafficityMod.cmd`（或 `启动优化版.cmd`）即可自动构建/切换并启动；退出游戏自动还原原版。
- 快捷键：**F6** 调参面板（「车流优先」提升出行意愿）、**H** 高速刷子、**U** 高速控制台。
- 本压缩包不包含任何游戏本体文件。
