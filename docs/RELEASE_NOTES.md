## Trafficity OptiFine Mod v2.38.1 — 崩溃救急同步兜底，快照周期加密 / Synchronous Crash Rescue

本次针对"崩溃瞬间没有留下新快照"的问题：之前的快照写入是**异步 worker 派发**，主进程在 OOM 退出时 worker 来不及写完，`last_good.txt` 只能指向崩溃前 2 分钟（甚至更旧）的快照。

### 核心修复 / Key Fixes

1. **同步崩溃救急（不依赖事件循环存活）**
   - 新增 `emergencySyncRescue()`：用 `fs.copyFileSync` **同步**复制「最新原始 `.sav`」+ 「最近一次完整备份（`backups/<slot>_<timestamp>.sav`，排除 `roadnet_` 前缀）」到 `resources\mod\rescues\`。
   - `render-process-gone`（渲染进程崩溃/OOM）处理器在派发异步快照**之前**先执行同步兜底，即使主进程随后立即退出也能留下救急文件。
   - 崩溃后检查 `resources\mod\rescues\emergency_*.sav`，用 `恢复路网.cmd` 可安全恢复（不覆盖现有存档）。
2. **路网快照周期加密 4 分钟 → 2 分钟**
   - `roadnetIntervalMinutes` 默认值下调，缩短「路网信息保留」与「实际崩溃」之间的窗口，降低丢失风险。
3. **保留上一版全部稳定性修复**
   - v2.38.0 主线程 Router 跨度树泄漏根治（保存/退出 OOM 根因）。
   - v2.37.2 跨度池硬泄漏、寻路去重与预算、首次出行跨地图解锁。
   - v2.37.1 分块 Blob 保存（不占 V8 连续大字符串）、0 车写盘守则、非破坏性路网恢复。
   - v2.36.1 V8 堆上限 6GB + 定期 GC 兜底。

### 安装与升级 / Install & Upgrade
- 要求：Windows 10/11，Steam 正版 Trafficity（AppID `5185750`），Python 3（首次或源码更新构建 asar 用，安装时勾选 Add to PATH）。
- 下载 **`Trafficity-OptiFine-Mod-v2.38.1.zip`**，解压后**先关闭正在运行的游戏**，再双击 `Start-TrafficityMod.cmd`（或 `启动优化版.cmd`）即可自动构建/切换并启动；退出游戏自动还原原版。
- 快捷键：**F6** 调参面板（「车流优先」提升出行意愿）；**H** 高速刷子；**U** 高速控制台。
- 本压缩包不包含任何游戏本体文件。

---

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
