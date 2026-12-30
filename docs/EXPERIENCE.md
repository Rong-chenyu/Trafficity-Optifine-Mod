# 调优经验详细记录（Trafficity）

> 2026-12-25 实测，按时间线记录。所有结论来自 minidump 解析、代码逆向、游戏内探针。

## 时间线

| 时间 | 事件 | 结论 |
|---|---|---|
| 14:25 | 首次黑屏崩溃（自动存档时） | OOM，异常码 0xE0000008，KERNELBASE.dll+0xC56CA |
| 14:35–17:05 | v1–v3 补丁（FPS 120、阴影、autosave 15min、堆 12GB） | 渲染层优化，卡顿依旧 |
| 18:36 | Patch A（UI 节流 100ms） | 掐断 React 重渲染风暴 |
| 19:0x | Patch B（死锁 5s、停车 120 帧、休息 20–60s） | 卡顿周期拉长，帧率仍 ~11 |
| 19:1x | Patch C（年轻代 64MB） | 0.5–1s 规律卡顿改善 |
| 19:4x | 探针 carStutterProbe(10) | **动画 0 跳帧，帧率 11fps** → 纯负载问题 |
| 20:08 | 修桥黑屏 | OOM（同 14:25 特征） |
| 20:12 | Patch E（堆 12GB） | 无效 |
| 20:17 | 保存存档黑屏 | OOM（同特征，param[0] 恒 36GB）→ 定位为提交上限问题 |

## 诊断方法（可复用）

1. **崩溃定位**：解析 `Crashpad\reports\*.dmp`
   ```powershell
   python "$env:TRAFFICITY_MINIDUMP_PARSER" <文件.dmp>
   ```
   看 Exception code + 崩溃地址所在 DLL。0xE0000008 + KERNELBASE.dll = 内存分配失败。
2. **卡顿定位**：游戏内 `carStutterProbe(10)`。frozen/double-step 高 = 模拟/渲染不同步；都为 0 但 ticks 少 = 帧率低（负载问题）。
3. **存档规模**：`save_stats.py` 统计车辆/建筑/居民数，对比等级 30 vs 50 存档。

## 关键代码位置（asar 提取后）

### car-worker.bc2585ab.js
- `433045`：常量块（`eh=250` 停车死锁传送帧数、`eD=1` 死锁检查间隔等）
- `433208`：`eD=1`（WAIT_FOR_CYCLE_CHECK_INTERVAL_SECONDS）
- `481413`：bSSEG 模块 `let i=8,r=25,o=2,a=8`（REST_AT_HOME / WAIT_AT_DESTINATION）
- `369335`：`maybeTeleportWaitForCycle`（每秒死锁链检查入口）
- `372776`：`recordParkingDeadlockHardCollision`（停车死锁传送）
- `1342011`：`ParallelBucketedLockSetPool is full`（锁池耗尽告警）

### Router.2fbef894.js
- `3172165`：iJiq0 模块（SAB 池饱和度统计，右上角 FPS 面板）
- `3169749`：2j6ba 模块（TopRightFpsDisplay，300ms 重渲染 + 1s 扫描）
- `71800`：主渲染循环（`n7`，每帧 postMessage 给 3 个 car worker）
- `1334540`：存档序列化 `en`（保存时内存尖峰来源）

### electron/main.js
- `configurePathsEarly()` 后注入 js-flags 的位置（Patch C/E 的挂载点）

## 已打补丁清单（v9_patchE = 全部）

| 补丁 | 文件 | 改动 |
|---|---|---|
| A | Router.js | requestUiRefresh 100ms 节流 |
| B | car-worker.js | eD 1→5、eh 250→120、休息 20–60s |
| C | main.js | 年轻代 --max-semi-space-size=64 |
| D | car-worker.js | 休息 40–120s、目的地 4–16s |
| E | main.js | 堆 --max-old-space-size=12288 |

## 未解决 / 风险

- 等级 50 帧率 ~11fps：引擎上限，非配置问题。治本 = 减少车辆数（休息时间拉到 4 分钟以上，城市近空）。
- 保存 OOM：需增大页面文件（系统级，需管理员+重启）。
- `CAR_WORKER_COUNT` 跨 4 文件重复，改 worker 数风险高，未动。

## 2026-12-27 晚：保存 OOM 根治 + 视口裁剪（v2）

### 保存黑屏的根因（已解决）
- Steam 启动选项里残留 `--js-flags="--max-old-space-size=32000"`（32GB），让 V8 提交膨胀 + GC 巨大。
- 系统提交上限 33.7GB（32GB 内存 + 2GB 页面文件），保存序列化需 ~36GB → 超限崩溃
  （`0xE0000008` + `KERNELBASE.dll+0xC56CA` + param[0]=0x86EBDE000）。
- **修复**：清 Steam 启动选项 + 页面文件扩容 + 老年代堆 6GB + 保存前 `gc()`。
  **用户实测：保存不再卡死。**

### 卡顿的根因（本次新发现）
- 主线程 `n7()` 每帧 postMessage 给所有 car worker，**等最慢的 worker 回 "done" 才进下一帧**。
- `getSimDeltaMS` 把单帧模拟 dt 封顶在 33.3ms（`1000/30`）→ worker 慢时不是跳帧而是**慢动作+低 FPS**，
  即"顿和顿之间不丝滑"。
- 3868 辆车 / 4 worker = ~967 辆/worker，每帧跑 10 趟循环（寻路 + 移动是最大头）。

### 视口裁剪（v2 核心，已实现）
- **渲染侧**：`syncCarGraphicsFromMetadata`（Router.js `em`）只更新视口内车辆精灵。
- **Worker 侧**：主线程每帧把相机写入 SharedArrayBuffer；worker 视口外的车
  **跳过寻路/换道/污染噪音**，只沿路径移动（"路径传送"）。
- 效果：worker 每帧模拟量降 ~70-90%，主线程不再被拖住。
- 详见 `docs/VIEWPORT_CULLING.md`。

### 其他发现
- 游戏自带 Frame Perf 面板（`getFramePerfToggles`）：`hideCars` / `disableShadowLod` /
  `capShadowLodAtMid` / `resolutionOne`（高 DPI 屏内部 2x 渲染 → 5120x3200，GPU 负担大）。
- 新增可选 `renderer.resolution1x`（默认关）：GPU 瓶颈时强制 1x，负载降 4 倍。
- `carRenderSnapshot.capture` 每帧拷贝全部车辆位置（O(N) 但快，非瓶颈）。
