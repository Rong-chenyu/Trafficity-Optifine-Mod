## v2.38.0（2026-12-30）主线程 Router 跨度树泄漏根治（保存/退出 OOM）

- 崩溃转储 `87f3f97c`（18:49:49 保存/退出 OOM）：栈 `join → r → S → c → f → $` 全在主线程 Router；`v8-oom-last-few-messages` 显示 GC 压缩后 JS 堆仍在 1033MB，转储里 2112 块 COMMIT（3377.5MB）、1-16MB×1088 块（≈车辆数）均为 256KB 整数倍的中等外部缓冲 → **外部缓冲泄漏，不是堆泄漏**。
- 根因：v2.39 只修了 pathfinding-worker / car-worker 的 `k=e=>{}`，**主线程 Router 的 `releaseReachableLaneSpanTreesFromRoute` 仍是空函数 `w=e=>{}`**；主线程每次 `planJourney` 建的 `ReachableLaneSpanTree` 从不归还本模块 `b` 池，池强引用永久持有树与 `laneSectionIds` 数组，外部缓冲持续累积直至 COMMIT 耗尽。
- `v241_patch.py`（仅 Router）：实现真实 `w(route)` 去重归还 `b.release(_tr)`；`eu` 缓存上限 `ed.size>=5e4` → `500`。`node --check` 通过，锚点唯一性验证通过。
- 部署：`app.asar.modded` 688125980 字节（备份 v240 为 `app.asar.modded.bak_v241_pre`）。

## v2.37.2（2026-12-30）跨度池硬泄漏根治 + 寻路队列去重 + 新居民跨区域解锁

- 跨度树释放函数 `k=e=>{}` 原为 no-op 导致池强引用永久持有树与跨度；实现真实去重归还 `L.release`，`planJourney` `finally` 归还 `s.route` 树，`ed` 缓存 5e4→500。
- `v238_patch.py`：寻路 MessagePort 收件批内按 `requestId` 去重 + 15ms/6000 节点附近 BFS 预算 + 20s 超时 1.5~3.5s 随机退避；`worker-perf` 增 `pw/pr/tfms` 监控。
- `v237_patch.py` 增加新居民首次出行 30% 跨区域选择，打破只试附近的死循环；`noDestRetryScale` 默认 0.4。

## v2.37.1（2026-12-30）保存分块 Blob 序列化 + 防 0 车守卫 + 非破坏性恢复路网

- Crashpad dump 显示 17:21 保存崩溃为 `v8-oom-stack = stringify`、`main-cage ran out of reservation`（剩余 672MB 空闲但最大连续块仅 8MB），与 JS 堆使用量无关。
- `saveGame` 的 `JSON.stringify(o.saveObject)` 改为递归分块序列化 + 256KB 合并 `new Blob`（V8 笼子外的原生存储），用 MessageChannel 按 25ms 让出；已用真实 `5.sav` 验证与 `JSON.stringify` 逐字节一致。
- 写盘前守卫：`cars.length === 0` 或 `carPaths.data` 为空时中止保存抛错，杜绝车 worker 异常时把 0 车写进 live 存档。
- `RestoreRoadnet.ps1` / `恢复路网.cmd` 默认恢复成新槽位（列出快照列表选择），`last_good.txt` 只指向最近修改槽位，崩溃快照覆盖最近 3 个槽位。

## v2.36.1（2026-12-30）OOM 崩溃修复（V8 堆上限 6GB）与救急快照修复

- 17:04 崩溃日志确认 `render-process-gone reason: oom`（exitCode -536870904），当时物理内存空闲 16GB、页面文件峰值 179MB——根因是 `maxOldSpaceSizeMb=2048`（JS 堆 limit 2432MB）被人为顶破。
- `config.json` `maxOldSpaceSizeMb` 2048→6144 并重建 `app.asar.modded`（验证 `--max-old-space-size=6144` 已写入 `electron/main.js`）。
- 修复 `main-mod.js` 的 `RN_WORKER_SRC` 子线程换行转义 SyntaxError（改用 `String.fromCharCode(10)`），已用真实存档端到端验证通过；快照成功日志改为 worker 回调确认后才输出。
- F6 文案去直译：改为「额外在家等待」「无车位重试等待」「在家最久」「停留最久」。

﻿# Trafficity Optifine Mod

针对 Steam 游戏 **Trafficity**（Electron + Pixi.js v8，AppID 5185750）的性能优化
**Forge 式模组**：用启动器运行 = 优化版；直接运行（Steam/双击）= 原版。

> 架构：`app.asar.modded`（原版 + 全部补丁构建）由启动器临时切换为活动 `app.asar`，
> 游戏退出后自动还原 `app.asar.original`。原版文件永不被破坏。

## 快速开始

```powershell
# 1. 安装/重建模组（从原版 + config.json 构建 app.asar.modded）
powershell -ExecutionPolicy Bypass -File launcher\InstallMod.ps1

# 2. 玩优化版（自动切 modded → Steam 启动 → 退出后还原原版）
powershell -ExecutionPolicy Bypass -File launcher\LaunchModded.ps1

# 3. 玩原版（Steam 直接启动即可；或）
powershell -ExecutionPolicy Bypass -File launcher\LaunchVanilla.ps1
```

## 目录结构

```
Trafficity_optifinemod/
├── README.md               # 本文件
├── 启动优化版.cmd / .ps1    # 双击即玩优化版（切 modded → Steam 启动 → 退出还原）
├── docs/
│   ├── DEBUGGING.md        # 调试指南（日志/探针/崩溃定位/回滚）
│   ├── PAGEFILE.md         # OOM 根治：加大页面文件
│   ├── EXPERIENCE.md       # 逆向调优经验（根因分析）
│   └── VIEWPORT_CULLING.md # 视口裁剪/区带 LOD 设计文档
├── mod/                    # 模组本体（安装时复制到 resources\mod\）
│   ├── config.json         # ★ 所有可调参数（改完重跑 InstallMod.ps1）
│   ├── main-mod.js         # 主进程模组：存档备份/崩溃日志/内存监控
│   ├── renderer-mod.js     # 渲染进程模组：阈值 GC
│   ├── backups/            # 存档自动备份（崩溃不丢当天进度）
│   └── logs/               # 运行时日志（mod.log）
├── launcher/
│   ├── InstallMod.ps1      # 构建 app.asar.modded + 安装 mod 文件夹
│   ├── LaunchModded.ps1    # 切 modded 启动，退出后还原原版
│   ├── LaunchVanilla.ps1   # 确保原版并启动
│   ├── RestoreVanilla.ps1  # 手动还原原版
│   └── IncreasePagefile.ps1# 加大页面文件（管理员+重启，治 OOM）
├── patches/                # 旧补丁定义归档（参考）
├── tools/                  # ★ Python 工具链（模组的"编译器"）
│   ├── build_modded_asar.py# ★★ 核心：原版+config → modded asar（多文件多补丁）
│   ├── asar_read.py        # asar 读取/提取
│   ├── asar_patch.py       # 旧版单补丁工具（归档）
│   ├── analyze_js.py       # JS bundle 分析
│   ├── save_stats.py       # 存档统计（Python 版）
│   └── extract_around.py   # 提取某段代码上下文（逆向用）
├── cpp/                    # ☆ 辅助：C++ 存档分析器（VS2022 + vcpkg）
│   ├── CMakeLists.txt      # zlib + nlohmann-json
│   └── src/main.cpp        # 解压 .sav（gzip+JSON）→ 统计车辆/居民/建筑数
└── java/                   # ☆ 辅助：Java 存档分析器（IDEA + Maven）
    ├── pom.xml             # Java 17 + Jackson + shade 打包
    ├── src/main/java/com/trafficity/optifine/SaveStats.java  # 同样的 .sav 解析
    └── target/optifine-tools-0.1.0.jar  # Maven 打出的可执行 jar
```

### 各语言/目录职责（为什么有 jar 又有 py？）

| 语言 | 角色 | 说明 |
|---|---|---|
| **Python** | **主力（模组本体）** | 补丁构建、asar 解析、JS 逆向。`tools/build_modded_asar.py` 是模组的"编译器"：读原版 asar + `mod/config.json` → 对游戏 JS 打补丁 → 重算 SHA256 → 输出 `app.asar.modded` |
| **Java** (jar) | 辅助分析 | 你电脑有 JDK + IDEA，所以写了 `SaveStats.java` 用 Jackson 解析 `.sav` 存档（gzip+JSON），数车辆/居民/建筑规模。`target/optifine-tools-0.1.0.jar` 是 Maven shade 打包的可执行 jar，运行：`java -jar target/optifine-tools-0.1.0.jar <存档.sav>` |
| **C++** | 辅助分析 | 同样的存档解析，用 VS + vcpkg 的 zlib/nlohmann-json，用于验证"保存崩溃 = 提交内存超限"等结论 |
| **PowerShell** | 启动器 | `launcher/*.ps1` + `启动优化版.cmd`：构建、切换 asar、Steam 启动、退出还原 |
| **JavaScript** | 运行时模组 | `mod/main-mod.js`（主进程）、`mod/renderer-mod.js`（渲染进程）在游戏内被加载执行 |

> **关键**：jar 和 cpp **不参与游戏运行**，只是开发时分析存档的工具。
> 真正影响游戏的是：① `tools/build_modded_asar.py` 构建出的 `app.asar.modded`；② `mod/` 文件夹。

### 运行时文件流（改配置后怎么生效）

```
改 mod\config.json
   → 跑 launcher\InstallMod.ps1（或 python tools\build_modded_asar.py）
   → 生成新的 resources\app.asar.modded
   → 双击 启动优化版.cmd
   → 临时把 app.asar 切换成 modded → Steam 启动游戏
   → 游戏退出后自动还原 app.asar.original（原版永不被破坏）
```

## 模组当前内容（v2）

| 优化 | 原版 → modded | 解决什么 |
|---|---|---|
| 车辆模拟线程 `CAR_WORKER_COUNT` | 3 → 4 | 24 线程只用了 3 个 → PPT 卡顿（4 是 FPS 与内存折中） |
| 寻路/幸福度线程 | 2 → 2 | 保持原版（worker 越多内存越大） |
| 死锁检查间隔 | 1s → 5s | 每秒遍历 1024 辆车的卡顿 |
| 停车死锁传送帧数 | 250 → 120 | 堵车减半 |
| 回家休息时长 | 8-25s → 40-120s | 路上车辆数减半（治本） |
| 目的地停留 | 2-8s → 4-16s | 同上 |
| V8 老年代堆 | 默认 → 12GB | 大存档 OOM |
| V8 年轻代 | 16MB → 64MB | 0.5-1s 规律卡顿 |
| `--expose-gc` + 渲染进程定期 GC | 无 → 每 60s | 压缩 V8 堆，防长时间游玩内存膨胀撞提交上限 |
| 保存前强制 GC | 无 → 序列化前 gc() | 降低保存内存尖峰 |
| 自动保存间隔 | 5 分钟 → 10 分钟 | 减少保存尖峰次数 |
| 存档自动备份 | 无 → 每 5 分钟 | 崩溃不丢当天进度 |
| 崩溃/内存日志（含渲染进程） | 无 → mod.log | 诊断黑屏/OOM |
| **渲染侧视口裁剪** | 无 → 只画视口内车辆 | 每帧只更新/渲染视口内的车辆精灵，屏外车辆不画（省主线程 GPU+CPU） |
| **Worker 侧视口感知模拟** | 无 → 屏外车辆"路径传送" | 视口外车辆跳过寻路/换道/污染噪音沉积，只沿路径移动 → worker 每帧模拟量降 ~70-90%，主线程不再被拖住 → 消除"一顿一顿" |
| **区带 LOD（8~14 预渲染区）** | 无 → 分级模拟 | zone0=全模拟+渲染；zone1..8=路径传送（不堵车）；最外圈可"传送回家停车"。相机移动时按速度前移区带，提前预计算 |
| **修复屏外车堵在窗口边缘** | 无 → 屏外车忽略路口锁 | 屏外车不再因拿不到路口锁停在第一个路口（根因：跳过寻路循环导致锁永不释放） |
| **可选 1x 内部分辨率** | 2x → 1x（默认关） | 高 DPI 屏上内部渲染 5120x3200 → 2560x1600，GPU 负载降 4 倍（GPU 瓶颈时开启） |
| **红绿灯惩戒（v2.8）** | 无 → 有红绿灯路口 +8s 成本 | 寻路优先绕开红绿灯、选快速路（哪怕更远） |
| **快速路识别+提速（v2.8）** | 无 → 快速路最高速 ×1.2 | 无路口/交叉口/环岛的直行路段识别为快速路，同等条件下开得更快 |
| **停车满不堵路（v2.8）** | 堵路 → 就近同类/回家 | 车位满时先找最近同类建筑空位直接停过去，同类全满则传送回家，杜绝停车排队堵路 |
| **5s 卡顿根治（v2.9）** | 同步爆发 → 随机抖动+链长封顶 | 死锁检测错开各车时间点、单次遍历 1024→64，消除 5s 周期性 O(N²) 卡顿 |
| **排队惩罚（v2.9）** | 拥堵成本 ×4 → ×8 | 寻路更愿意绕开堵车路段 |
| **实时改道（v2.9）** | 死等 → 停 6s 自动改道 | 车在路上停超 6s 触发 reroute，绕开长队（30s 冷却防横跳） |
| **变道更积极（v2.9）** | 检测间隔 ×1.0 → ×0.5 | 变道检测频率翻倍，更早发现堵道并绕行 |

所有数值都在 `mod\config.json` 可调，改完重跑 `InstallMod.ps1`。

### v2 新增配置项（config.json）

```jsonc
"viewportCulling": { "enabled": true, "margin": 120 },
"workerViewportCulling": { "enabled": true, "marginMult": 1.5, "zones": 8, "zoneStep": 0.5, "outerTeleport": false, "lookaheadMs": 400, "outerStationaryMs": 60000 },
"renderer": { "resolution1x": false }
```

- `viewportCulling.margin`：渲染侧视口外的世界单位缓冲（防车辆在屏幕边缘弹入/弹出）。
- `workerViewportCulling.marginMult`：zone0（全模拟区）= 视口 × marginMult。
- `workerViewportCulling.zones` / `zoneStep`：预渲染区数量（8~14）与每区宽度。zone>0 车辆只沿路径移动（路径传送，不做寻路/换道/停车锁/污染，不堵车）。
- `workerViewportCulling.outerTeleport`：最外圈车辆传送回家停车（沙盒/30 级以上用）。相机静止 ≥ `outerStationaryMs` 后触发。
- `workerViewportCulling.lookaheadMs`：按相机移动速度把区带中心前移，提前预计算。
- `renderer.resolution1x`：高 DPI 屏强制 1x 内部分辨率（画面略糊但 GPU 负载降 4 倍）。默认关。

**工作原理**：主线程每帧把相机位置/缩放/速度/区带配置写入共享缓冲（SharedArrayBuffer），car worker 读取后按区带分级模拟：zone0 全模拟，预渲染区只沿路径移动（路径传送），最外圈可传送回家停车；渲染循环 `syncCarGraphicsFromMetadata` 只更新视口内的精灵。车辆总数不变、存档不变，只是"看不见的地方从简"。

## v2.36 启动器修复（PowerShell 返回值污染）

- 修复 `Invoke-PythonBuildAsar` 中 Python 的 stdout 被 PowerShell 并入函数返回值、导致构建成功却被误判为失败的 bug。
- Python 输出现在捕获并写入游戏 `resources/mod/logs/build-last.log`，若构建失败会在控制台直接打印真实报错末尾。

## v2.36（2026-12-30）居民出行意愿 + 寻路等待看门狗 + GitHub 发布版自动查找 Steam 启动器

**注意：v2.36 的游戏侧改动已构建并暂存验证，但因用户当时正在游戏，未覆盖运行中的游戏文件。**
下次关闭游戏后双击 `Start-TrafficityMod.cmd` 或 `启动优化版.cmd` 启动时，启动器会自动同步外部文件并按需构建 v2.36 asar 后启动（自动配置）。

### 1. 出行意愿（居民不出门）根因与修复
- 查明 `i,r,o,a` 常量确实是 `REST_AT_HOME_MIN/MAX_SECONDS` 与 `WAIT_AT_DESTINATION` 的底层变量（getter 直读 `i/r/o/a`），`__optifineRestUpd` 有效。
- 真正压低出行意愿的三个来源：
  1. `config.json` 里 rest 仍是 20–60s、wait 4–12s（v2.23 为 OOM 调的），面板启动会把它推给 worker 覆盖原版 8–25/2–8。**已改回原版 8–25 / 2–8**。
  2. 常量模块里 `getExtraLegWaitSeconds` 在 normal 难度额外加 **10–20s（乘舒适度系数）** 的腿间等待，之前的 F6 滑条和「车流优先」预设完全管不到它；找不到目的地/车位时还要按 `NO_DESTINATION_RETRY`（5–20s）重睡。
     **v2.36 给这两处各加了一个倍率旋钮**（`_cb[17]` = `extraLegWaitScale`、`_cb[18]` = `noDestRetryScale`），F6 新增对应滑条，「车流优先」预设改为 rest 3–8、wait 1–3、`extraLegWaitScale=0`、`noDestRetryScale=0.15`。
  3. **`pathfindingWait` 没有超时机制**：车点出门后向 pathfinding-worker 发 `pickDest`/`planJourney` 并置 `pathfindingWait`，而 parked 车处理函数 `v()` 第一句就是 `if(carIsWaitingForPathfinding(t)) return;`——回复一旦丢失/未到，该车**永远卡在家里连倒计时都不再减**。
     **修复**：发出请求时记录 `__opfWaitStartMs`，`v()` 中若等待超过 12 秒则 `clearPathfindingWait` 并把 rest 剩余压到 ≤0.5s 让它重试（迟到的回复会被原版 `requestId` 校验安全忽略）。

### 2. 车很少时的少量卡顿
- 日志（v2.35）显示 car-worker 大部分时间空闲，偶发 `worker-slow p1≈500-1170ms` 全部来自 `sub` 第 5 项（stranded 循环）。该循环里 `serviceRerouteNeedingTurning` 会调用 `getRouteNodesWithManoeuvresOnPath` 全程扫描车辆 path，单次调用不受外层 4ms 预算约束。
- 修复：给 `getRouteNodesWithManoeuvresOnPath` 加 3ms 墙钟上限（超时返回 `null`，所有调用方原生支持 null）。
- 同时关闭 3 处高频/大对象 `console.warn`（把整条 route 对象打到控制台的 `new route for car`、每次传送回家的 `Teleported car home`、每次找车位失败的 `Re-resting ...s` 长串日志），减少 worker 控制台 IPC 开销。

### 3. GitHub 发布准备（自动找 Steam 启动器）
- 新增 `launcher/TrafficityLocator.ps1`：注册表找 Steam、解析 `libraryfolders.vdf` + `appmanifest_5185750.acf` 找任意盘符库里的游戏；`Install-TrafficityMod` 统一负责原版备份、外部文件同步、按构建指纹增量构建 asar。
- 重写 `launch-modded.ps1`：自动找 Steam/游戏 → 同步/构建模组 → 切换 asar → Steam 启动 → 退出自动还原原版。
- 新增 `Start-TrafficityMod.cmd`（纯 ASCII 文件名），`启动优化版.cmd` 同样可用；重写 `launcher/InstallMod.ps1` 与 `RestoreVanilla.ps1`、`RestoreRoadnet.ps1` 去掉所有硬编码路径。
- **安全细节**：已存在的 `app.asar.original` 绝不被自动覆盖（防止旧 modded 残留被误当成 Steam 更新写进原版基准）；只有显式 `-RefreshOriginal` 才刷新。所有含中文的 `.ps1` 均保存为 **UTF-8 with BOM**（避免 Windows PowerShell 5.1 把无 BOM UTF-8 当 GBK 解析吞引号导致闪退）。`.cmd` 保持纯 ASCII。
- 新增 `README_GITHUB.md`（中英文项目简介 + 可直接粘贴到 GitHub About 的短简介），更新 `.gitignore` 屏蔽游戏二进制、存档备份、日志与临时分析文件。

## v2.35（2026-12-30）高速真正提速 + 独立高速控制台 UI + 卡顿回潮根因治理

**为什么之前刷出的高速不提速（已根治）**
- v2.32~v2.34 把标记转成「改主进程 `laneSections.lanes` 数组长度再同步 laneSections」，但
  `flushWorkerWorldSyncUnlessBatching` 走 `_roadNetwork` 的**增量指纹同步**（`update world delta`），
  车道分类注入代码只在初次 `update world` 构建里，增量分支根本不带 `_cls=3` → **标记从未生效到 worker 的速度判定**。
- v2.35 改为**专用轻量消息直推 car-worker**：渲染层标记变更时递增 `window.__OPTIFINE_HW_DIRTY_REV__`，
  n7 主循环节流（150ms）收集标记 id 列表直接 `postMessage({type:"optifine-highway-marks", ids})` 给所有 car-worker。
  worker 存成哈希表 `globalThis.__optifineHwIds`，在 `speed_new` 里**直接按标记集合判定提速**（倍率取 `_cfg[6]` = `highwaySpeedMult`），
  **不碰 laneSections、不碰 `lanes` 数组、不触发 `bumpPathfindingWorldGeneration`、不使任何路径失效**。
  同步状态可在高速控制台实时看到（已标记段数 vs 车辆线程已收到段数）。

**卡顿回潮 + 车长时间不动 —— 找出的 3 个 mod 自身根因（均已修）**
1. **增量同步指纹被永久破坏（我 v2.30/v2.33 引入的副作用）**：n7 的脏检查块执行
   `workerSyncedFingerprints = null` 想「强制全量同步车道」。但 `recordWorkersReceivedFullWorld()` 只在初次世界下发调用一次，
   指纹表变 null 后**整局都无法恢复**，后续每次 `requestWorkerWorldSync` 都退化成全量 `update world`（10818 段 laneSections
   全量序列化给全部 worker），并触发 `bumpPathfindingWorldGeneration` → 全城车辆路径失效 → 路径修复风暴。
   **修复**：n7 里彻底删除 `__optifineDirty`/`workerSyncedFingerprints=null` 块，恢复原版增量指纹同步。
   同时 `requestWorkerWorldSync` 的道路硬化过滤只在**运行中**（`_ps===0`）生效；之前**暂停时**也会丢弃 laneSections 同步 →
   暂停修的路永远传不到 worker，车辆按旧路网寻路导致卡死不动。现在**暂停修路会正常同步给 worker**（恢复原版行为）。
2. **主进程同步写日志风暴**：`main-mod.js` 的 `log()` 每行都 `mkdirSync` + `appendFileSync`（同步打开/写入/关闭文件）。
   而 `config.json` 设了 `workerGapMs=30`（worker 间隔 >30ms 就每 worker 写一行）、`frameGapMs=50`（渲染帧 >50ms 写一行）→
   高峰期每秒上百次**同步磁盘写**卡在 Electron 主进程事件循环上，越卡越写、越写越卡。
   **修复**：日志改为**内存缓冲 + 每 2 秒异步批量写**（`fs.promises.appendFile`），启动只 `mkdir` 一次，日志 >32MB 自动截断轮转；
   `workerGapMs` 30→150、`frameGapMs` 50→120，并对 perf 类 IPC 日志限流（≤25 条/秒，溢出合并计数）。
3. **主进程上的全量备份 + 路网快照重活**：`writeRoadnetSnapshot` 每 4 分钟把目录里**所有** `.sav` 在主进程同步
   `gunzipSync` → `JSON.parse` → 拼大对象 → `gzipSync(level 9)` → 写盘，单轮几秒主进程阻塞（gameTime 冻结）。
   **修复**：快照移到 **Node `worker_threads` 子线程**执行（主进程零阻塞），gzip 级别 9→1，gzip 写入，并且
   **只对自上次快照后 mtime 变化过的存档**生成快照；普通 `.sav` 复制改 `fs.promises.copyFile` 异步；间隔放宽（2→10 分钟全量备份，4→15 分钟路网快照）。
   已用真实 Worker 跑 gzip 存档端到端验证：输出 `cars:[]`、路网与地形完整保留、`last_good.txt` 格式正确。
4. **刷子高亮每帧千万次数组分配 + 手动全量 GC 太频繁**：
   - `brushDraw` 原来每帧对所有标记段每个点 `return [x, y]` 新建数组（6000 段 = 每秒上千万临时对象）。现在**多边形缓存只在标记集合/存档变化时重建**，
     绘制时按视野 bbox 裁剪可见段，并限帧 20fps 重绘。
   - 手动全量 `gc()` 阈值从 850/1050MB 提到 **1700/1850MB**，主进程看门狗触发线从 1000/1300MB 提到 **1600/1850MB**（上限 2432MB），避免正常游戏中反复停服 GC。

**新增：高速公路控制台 UI**
- **快捷键 U** 打开/关闭独立窗口「高速公路控制台」，也可按 **F6** 在面板里点「高速控制台(U)」按钮。
- 功能：
  - 启用/禁用刷子标记提速（`_cb[16]`，立即生效）
  - **高速速度倍率**滑条 1.0x–4.0x（默认 2.5x，实时写 `_cb[6]`）、**次快速(2车道)倍率** 1.0x–2.5x
  - 刷子模式开关（同步 H）、刷子半径（5–160m）、**整条连刷 / 只刷单段**切换（`brushWholeRoad`）
  - 按钮：撤销上次涂抹（最多 40 步）、清除全部标记、立即推送标记、开关刷子
  - 实时同步状态：显示已标记段数与**车辆线程实际收到的段数**，方便确认已生效
- 快捷键 H（刷子）与 U（高速控制台）均避开了游戏默认键位。

**生效方式**：全部在 mod 外部文件 + 重新构建的 `app.asar.modded`（本次从 `app.asar.original` 全新构建并 `node --check` 校验），
下次双击 `启动优化版.cmd` 启动即生效。原版 `app.asar` 与 `app.asar.original` 哈希一致未动。

**备份路径**：
- `resources\app.asar.modded.bak_v235_pre`（v2.35 前的 modded asar）
- `mod\renderer-mod.js.bak_v235_pre`、`mod\main-mod.js.bak_v235_pre`
- `tools\build_modded_asar.py.bak_v235_pre`

## v2.34（2026-12-30）三个修复：车不动（真正元凶）+ 刷子保存/读档 + 刷子下 WASD 失效

**1. 车不动 —— 元凶是 `pickRandomNextTurning`（stranded 循环）**
- v2.33 的子计时给出铁证：`sub=0/1/0/0/25092` —— p1 里的 **s5（stranded-route-repair 循环）单帧耗时 25 秒**，
  其它子项全是 0~2ms。v2.33 的断路器之所以拦不住，是因为 4 个 worker 各自独立计时，且跳过维护只跳"部分循环"，
  任何时刻总有 worker 在做 10 秒级的循环，主进程又得等全部 worker 才能推 gameTime。
- 根因代码：`serviceRerouteNeedingTurning` → `pickRandomNextTurning` 对每个候选路口再跑一遍 `expandTurningsFrom`
  （= `getCarRouteNodeNeighbours` 的全图可达跨度树 BFS），最坏 **1+N 次完整 BFS**；它自带的"每帧最多 16 次/4ms"预算
  只在**调用前**检查，第一次慢调用就已经 10 秒。
- 修复（`tools/v234_patch.py`）：
  - `getCarRouteNodeNeighbours` 新增可选第 10 参 `_bMs`：跨度树 BFS 的墙钟预算，超预算 `break`（`finally` 已有
    池对象回收，安全）。**只有 `expandTurningsFrom` 传 4ms**，主寻路的另一处调用不受影响。
  - `pickRandomNextTurning`：候选扫描加 6ms 墙钟预算；死路探测（额外 BFS）最多做 2 次（原代码最多 N 次，找到 3 个
    有效才停）。挑到的第一个可用转弯仍然会作为兜底返回，车的转弯重规划功能保留。

**2. 刷子标记"刷完能存、重进没了"**
- 实测真机测试存档里**确实有** `__optifineHighway`（保存白名单补丁生效了）。问题在**读档**：游戏读档不是 spread，
  而是逐字段显式拷贝（`eu.congestionSweepCursor=r.congestionSweepCursor` 那一串），漏了 `__optifineHighway`。
- 修复：Router 读档补 `eu.__optifineHighway = r.__optifineHighway ?? {}`；渲染层 `brushLoadFromSave` 改为
  **按 saveState 对象身份跟踪**（换存档/重进会自动重载该存档的标记，不再只跑一次），加载后自动请求 lane 同步
  让 worker 重新把这些路段当 3 车道高速处理。

**3. 刷子模式下 WASD 无法平移视角**
- 游戏 `keydown` 里 `eX()` 检查 `document.activeElement` 若是 INPUT/TEXTAREA/SELECT 就忽略除 Esc 外所有按键；
  而刷子的 `mousedown` 又 `preventDefault()` 阻止焦点转移 → 焦点卡在 F6 面板 checkbox 上，WASD 全被吞。
- 修复：① 按 H 开启刷子、② 勾选面板刷子开关、③ 在地图上点刷子 这三处都会主动 `blur()` 当前聚焦输入框；
  ④ capture 阶段 keydown 里若正在刷子模式且按 W/A/S/D 而焦点在我们面板内，先 blur 再让事件到达游戏处理器。

**生效方式**：无需关游戏编程；下次启动游戏生效。`app.asar.modded` 已原地更新，且验证与
`build_modded_asar.py` 从 `app.asar.original` 全新构建的 8 个补丁文件**全部字节级一致**。
备份：`app.asar.modded.bak_v234_pre`、`mod/renderer-mod.js.bak_v234_pre`。

## v2.33（2026-12-30）修复「点击开始后车一直不动」+ p1 精确定位计时

**症状**：点击开始后路上车几乎不动，直到关游戏都不动。
**日志证据**（`mod.log` 13:36 那一局）：`worker-slow gt=8152 el=10349ms p1=10343 p2=1 p3=4 p4=1ms` ——
每帧 p1 阶段耗时 10~11 秒，而 speed/pathing/movement 三段加起来只有几毫秒；gameTime 长时间卡在同一个数
（gt 卡在 6766 / 7916 / 8152 上千毫秒不动）。**主线程要等所有 car-worker 回 `"done"` 才推进 gameTime**
（`0==--pendingWorkers && n4()`），所以 p1 每慢一帧，全城时间就冻结一次——这就是"车完全不动"的直接机制。

**p1 包含哪些循环**（`_t0` 到 `_n1` 之间）：world-gen 变化后的 `tl(), td()` 清理 → route-fix 循环
（预算 8ms，但只在循环顶部检查，单次调用内部无上限）→ `processGarbageCrossableLocks()`（**完全无预算**）
→ junction-override 循环（15ms 预算）→ stranded-route-repair 循环（**预算失效**：`_srDone` 只在最后一个分支
自增，遇到 `continue` 不增，且自增位置在昂贵的 `serviceRerouteNeedingTurning` 之后）。

**v2.33 改动**（定义在 `tools/v233_patch.py`，构建脚本与原地补丁共用一份）：
1. **子计时**：slow-frame 上报新增 `sub=s1/s2/s3/s4/s5`（依次为 tl/td、route-fix、garbage-locks、
   junction-override、stranded-repair 的毫秒数）、`rfMax`（单次 fixPathAndRoute 最长耗时）、`sk`（本帧是否跳过维护）。
2. **维护断路器**：某帧 p1 > 60ms → 接下来跳过上述维护循环 2 秒（`sk=1`），让 speed/pathing/movement 每帧都跑；
   冷却结束再试一次维护，若又超时则冷却翻倍（2→4→8…最长 60 秒），一旦干净帧立即恢复 2 秒基准。
   这样即使维护循环本身有病，车流移动也不会被拖死。
3. **预算修正**：stranded-route-repair 改为每轮循环顶部查 `4ms` 墙钟预算 + 20 条上限；route-fix 与 junction
   预算统一收紧到 4ms；garbage-locks 只在非跳过时执行并用 try 包裹。

**部署方式**：`tools/apply_v233_to_asar.py` 直接对部署中的 `app.asar.modded` 原地打补丁（先 `node --check`
校验两个 JS，再重算 SHA256 integrity 重打包并原子替换，自动备份 `.bak_v233_pre`）。
已验证：原地补丁结果与 `build_modded_asar.py` 从原版全新构建的结果**字节级完全一致**。
备份：`resources\app.asar.modded.bak_v233_pre`（回滚时改名覆盖回 `app.asar.modded` 即可）。

## v2.31（2026-12-30）修复「点击开始后车全消失」

**症状**：进入游戏加载存档、点击开始后，路上长时间一辆车都没有。

**根因（已定位，不是 worker 的问题）**：
- car-worker 里 `e5()`（清空全部车辆数组）只在 `"restore partition cars"` 消息处理器里调用，且随后立即用 `e4()` 从 `t.cars` 恢复——这是正常的「先清空再恢复」加载流程，本身没问题。
- 真正的问题在 **v2.30 的 `restoreCrashSnapshot()` 崩溃救急**：它每次启动读 `last_good.txt`（一个 0 车快照）并**自动覆盖 live 存档** → 游戏实际加载到 0 车存档 → 传给 worker 的 `t.cars` 为空 → 清空后恢复 0 辆车 → 全城无车。

**修复（v2.31）**：
1. `restoreCrashSnapshot()` **彻底禁用自动覆盖**：只在日志里记录快照路径并删除 marker，绝不改写 live 存档。要手动恢复路网请双击 `恢复路网.cmd`。
2. `last_good.txt` 已改名 `last_good.disabled`，防止旧逻辑再触发。
3. 存档验证干净：自动存档 949 车 / 0 悬空引用；真机测试存档 1071 车 / 0 悬空引用。
4. 自动存档里 52 辆引用已删除路段的车已中和（备份：`resources\mod\backups\presave_rescue_203_*.sav`）。

**生效方式**：修复在外部文件 `resources\mod\main-mod.js`（modded asar 主进程运行时 require 它），**无需重建 asar**，双击 `启动优化版.cmd` 即生效。

## v2.32（2026-12-30）高速公路刷子三问题修复

**1. 识别道路不够好（分段建设时刷子只标单段）→ 一次刷整条连通路网**
- 新增 `brushConnectedIds()`：以刷到的路段为起点做 **BFS flood-fill**，沿路网端点
  （端点距离 <3 世界单位 + 方向延续判定，夹角 >120° 视为直线延续）把**整条连通道路**一次性
  标记/取消，不再一段一段刷。
- 性能：40m 空间网格缓存（`brushEnsureGrid`）避免每次刷都全量扫描；连通上限 120 段防失控。
- **修复关键 bug**：存档里 `laneSections` 的 `points` 是 `{coords:[...]}` 格式（每 5 个一组，
  不是普通数组），旧代码用 `pts.length` 取点数得到 `undefined` → 距离检测永远返回 1e9 →
  刷子完全找不到路。新增 `brushPointCount()` 统一推导点数（数组 / coords / Float64Array 三种格式），
  距离检测、端点探测、高亮绘制三处全部改用。

**2. 痕迹滞留（关闭刷子后黄色高亮不消失）→ 关闭即清屏**
- `brushDrawLoop` 改为：刷子关闭时停止绘制循环并 `clearRect` 清空 overlay，黄色标记立即消失。
- 已保存的标记数据保留在内存（`__OPTIFINE_HIGHWAY_MARKS__`），再次开启刷子（或按 H）会重新显示，
  存档里的 `__optifineHighway` 不受影响。

**3. 键位冲突 → 用快捷键 H 打开/关闭刷子**
- 检查过游戏默认键位（WASD / XZ / ERF / 空格 / 1 / 2 / Shift，调试键 z/i/./l/n/j/b），H 空闲。
- 游戏内按 **H** = 开关刷子模式（= 面板里刷子开关联动，F6 面板 checkbox 同步）。
- 焦点在面板输入框时 H 不触发（防止打字时误开刷子）。

**生效方式**：改动全在 `resources\mod\renderer-mod.js`（渲染进程外部文件，modded asar 运行时 require），
**无需重建 asar**，双击 `启动优化版.cmd` 即生效。

**测试要点**：① 对一段段建的路，左键刷一下是否整条路一起变黄；② 右键是否整条取消；
③ 关闭刷子（H 或面板开关）后黄色痕迹是否立即消失；④ 垂直交叉路不会被误连（只沿直线方向扩展）；
⑤ 存档里 `__optifineHighway` 标记保存重载后仍在。

## v2.24（2026-12-29）三问题修复：p1 卡顿预算 + 卡死兜底 + 车道识别重写

**1. 偶尔卡顿（worker-slow p1 600ms）→ junction-override 循环加预算**
- mod.log 铁证：v2.23 的 `worker-slow` 全部是 `p1=580~775ms`，且**无 GC 事件**（GC 不是来源）。
- 根因：p1 段包含 route-fix（5ms 预算）+ **junction-override 循环（无预算）** + stranded（50 预算）。
  junction-override 每帧遍历所有车的 crossableLockSet.entries（O(车×锁)），车多锁多时 600ms+。
- 修复：junction-override 循环加 **15ms 时间预算**，超时下帧继续。p1 段现在最多 ~20ms。

**2. 车流卡死（每辆车卡在同一位置，不走不传送）→ 双保险**
- 屏外车 `_e6r` 原来在"等待寻路 / 路径 <3 点 / 卡 32 帧"时返回 `stop` → 屏外车永远定住。
- 修复：屏外车**永不 stop**（除停车倒车逻辑），始终沿路径走。
- 兜底：屏外车 `stoppedTime>30s` 且不在停车状态 → **强制传送回家**（`PARKING_DEADLOCK`），
  杜绝"卡死在一个位置"。

**3. 车道识别错误（3 车道龟行 / 2 车道飙车 / 变道停思）→ 重写分类**
- 根因：v2.20 用"胶合链里 laneSection 数量"当车道数（`_sd`），laneSection ≠ 车道！
  一条 4 车道路可能只有 1 个 laneSection（含 4 条 lanes），被算成 1-2 → 龟行；
  反之 2 车道路被算成 3 → 飙车。
- 修复：**直接读 laneSection 的 `lanes` 数组**，统计同向车道数（`!oppositeDirection`）：
  - 同向 ≥3 → 快速路 2.5x
  - 同向 ==2 → 次快速路 1.5x
  - 同向 ==1 → 不加速
- 变道时不再因"车道数突变"触发速度跳变（`_lc` 现在稳定反映真实车道数）。

**测试要点**：① 3 车道/4 车道快速路是否明显提速（2.5x）；② 2 车道是否 1.5x 不再飙车；
③ 变道是否不再"停下来思考"；④ 屏外车是否不再卡死（mod.log 无新增 `worker-slow p1>100ms`）；
⑤ 卡死 30s 的车是否自动传送回家。

## v2.25（2026-12-29）道路重叠卡顿根治 + OOM 缓解

**1. 道路重叠/修路卡死 12-27 秒的根因（主线程，非 worker）**
- mod.log 铁证：`frame 12530ms / 27475ms / 13819ms`（渲染主线程卡死，无 worker-slow），heap +224MB。
- 根因一：**车道分类补丁用 `Object.assign({}, laneSection, ...)` 复制每个 laneSection**——路网几万条时
  O(N) 大对象创建 + GC 压力 → 卡 + 内存尖峰（OOM 诱因）。
- 根因二：修路（暂停时）触发 `requestWorkerWorldSync` → `computeWorkerSyncDelta` **遍历所有 laneSection
  算指纹**（O(N×points)）→ 每次修路都卡 12-27 秒。
- 修复：
  - 车道分类**直接改原对象** `_l.lanes=new Array(_cls)`（幂等，不再复制）→ 消除 O(N) 复制。
  - `requestWorkerWorldSync` **暂停时也过滤路网字段** + 设 `__optifineDirty` 标记 → 暂停修路不立即 sync。
  - n7（每帧）检测 **unpause**（`pauseStateBuffer` 1→0）且 dirty → `workerSyncedFingerprints=null`
    强制**全量 update world 一次**（跳过 delta 指纹扫描）→ 恢复运行时一次性同步，不再每次修路都卡。

**2. OOM 缓解**
- 消除修路卡顿 = 消除卡顿期间的堆外内存尖峰（之前 heap +224MB × 多次）。
- 渲染进程 OOM（`render-process-gone: oom`，V8 堆仅 1.58GB）主因是修路卡顿时大量对象分配；
  本版消除后 OOM 概率大幅下降。页面文件 16GB/32GB 已生效（提交上限 51GB）。

**测试要点**：① 暂停修路（含重叠回退）是否不再卡死数秒；② 恢复运行时是否只卡一次（全量同步）；
③ 3/4 车道是否仍 2.5x；④ 保存/退出是否不再崩溃。

## v2.26（2026-12-29）车道分类改用「总车道数」识别

**问题**：用户实测「3 和以上车道识别不准确」——3 车道/4 车道路仍被当普通路，2 车道反而飙车。

**根因**：v2.24/25 统计的是**同向车道数**（`_fwd`，非 oppositeDirection 的 lanes）。但游戏里
「Four lane road」= 双向共 4 条车道，同向只有 2 条 → 被算成 2 → 只给 1.5x，而不是用户期望的
快速路 2.5x。用户期望按**总车道数**分类。

**修复**：不再数 lanes 数组，改用 `lanePointMetadata.getBoundariesInSection(id)` 拿每个 boundary
的 `locators.length`（= 该断面总车道数），取最大值；`lanes` 数组仅作兜底。
分类规则（按总车道数）：
- 总车道 ≥3 → 快速路 **2.5x**
- 总车道 ==2 → 次快速路 **1.5x**
- 总车道 ==1 → 不加速

**测试要点**：① 4 车道（双向）路是否 2.5x 明显提速；② 3 车道是否 2.5x；③ 2 车道是否 1.5x 不再飙车；
④ 1 车道不加速；⑤ 变道不出现速度突跳。

## v2.29（2026-12-29）OOM 根因修复 + 崩溃救急（路网保留）

**上一版本 v2.28 崩溃复盘**：v2.28 虽然把 GC 阈值调低了，但 **GC 根本没执行**。mod.log 末尾：

```
08:37:30 heap=1480MB → 08:39:08 heap=1843MB → render-process-gone(oom)
```

**根因（v2.28 的 `_queueGc()` 死锁）**：v2.27 把手动 `gc()` 改成了
`requestIdleCallback({timeout:3000})`——本意是让 stop-the-world 全量回收落在浏览器空闲段。
但 **Trafficity 的渲染进程永远不空闲**（每帧都在跑车流/画 Pixi 场景），`requestIdleCallback`
的回调**从不触发**，连 3s 的 timeout 兜底也没生效（因为主循环持续占用，浏览器认为"不空闲"）。
结果：手动 GC 形同虚设，V8 堆在 ~98 秒内从 1480MB 一路爬到 1843MB，突破提交内存上限被系统杀死。

**v2.29 改动 1 —— 修好 GC（三层防线）**：

| 防线 | 触发条件 | 说明 |
|---|---|---|
| 周期检查（渲染进程） | 每 15s 检查，heap>850MB | `_queueGc` 改用 **`setTimeout(0)`**——保证在当前任务/帧结束后的下一个时机执行，游戏再忙也能跑，且落在帧间不打断渲染 |
| 硬阈值（渲染进程） | heap>1050MB（4s 冷却） | 紧急全量回收 |
| 泄漏检测（渲染进程） | 45s 内堆增长>120MB 且当前>600MB | 捕捉 1480→1843MB 这种慢爬升，在到提交上限前提前回收 |
| 主进程远程触发 | 主进程每 30s 看渲染堆，>1000MB / >1300MB | 调 `window.__trafficityForceGc()` 让渲染进程立即执行帧安全 GC（互不干扰的双保险） |

**v2.29 改动 2 —— 崩溃救急（路网保留快照）**：
- 每 2 分钟完整备份一次存档（v2.28 是 15 分钟）。
- 每 4 分钟额外生成一个 **roadnet-only 快照**：`backups/roadnet_<存档>_<时间>.sav`。
  它保留 `version/world/parallelStores`（路网、建筑、居民、路口全都在），只清空 `cars:[]`
  和空的 carPaths blob（已用游戏加载器逻辑验证：`cars:[]` + count=0 可正常加载）。
- **渲染进程崩溃（OOM / 黑屏）时立即写一个 roadnet 快照**。即使最新存档在保存中途被写坏，
  玩家也保住了整个路网，车流清空后会重新生成——车是可再生的，路网不是。
- `backups/last_good.txt` 记录最近一次成功快照的路径，崩溃后照着恢复。

**v2.29 改动 3 —— 备份频率**：`intervalMinutes` 15→2、扫描 30s→10s（崩溃救急优先）。

**测试要点**：① 长游玩（≥30 分钟）mod.log 是否出现 `manual-gc ... reclaimed=xxxMB`；
② heap 是否稳定 <1.1GB（不再爬向 1843MB）；③ 手动保存/退出是否还崩溃；
④ backups/ 下是否有 `roadnet_*.sav`；⑤ 把 roadnet 快照复制回 saves 目录当存档能否正常读入。

## v2.28（2026-12-29）崩溃治理：渲染进程 OOM + 高速公路刷子

**崩溃情况**：保存/退出游戏时崩溃。mod.log 末尾确认是**渲染进程内存耗尽（OOM）**：

```
08:39:01.024Z frame 52ms heap=1679MB noGC heapDelta=57MB
08:39:06.650Z frame 262ms heap=1843MB noGC heapDelta=164MB
08:39:08.885Z render-process-gone: {"reason":"oom","exitCode":-536870904}
```

**根因**：渲染进程 V8 堆持续攀升、GC 跟不上，单帧分配尖峰 164MB，最终突破提交内存上限被系统杀死。

**v2.28 改动 1 —— GC 调优（防 OOM）**：

| 配置项 | v2.27 | v2.28 | 理由 |
|---|---|---|---|
| `jsFlags.maxOldSpaceSizeMb` | 2560 | **2048** | V8 在 ~1.8GB 就启动主动增量 GC，防堆涨到提交上限引发 OOM |
| `rendererGc.thresholdMb` | 1400 | **1100** | 更早兜底回收，避免单帧尖峰直接顶到上限 |
| `rendererGc.intervalSeconds` | 60 | **30** | 手动 GC 检查频率提高，及时清掉分配尖峰 |

**v2.28 改动 2 —— 高速公路刷子（UI 直接标记高速路）**：
- 进入游戏后按 **F6** 打开优化面板，找到「高速公路刷子」分组。
- 开启**刷子模式**，调整半径（5~40，默认 15）。
- **左键**在道路上涂抹 = 标记为高速公路（按 cfg 的 `highwaySpeedMult` 提速，默认 2.5x）；**右键** = 取消标记。
- 被标记的道路以**黄色折线**显示，标记存入存档（`__optifineHighway`），保存后重载仍然生效。
- 面板上还有「清除全部标记」和「立即同步路况」按钮。

**实现方式**（与渲染解耦，不影响帧率）：
- overlay canvas 单独绘制标记层；屏幕↔世界坐标用 n7 相机数据换算。
- 点到线段距离命中检测，无需逐车计算。
- 存档白名单 Patch D 追加 `__optifineHighway` 字段；加载端 spread 展开保留该字段。
- worker sync 强制标志：标记/清除后强制同步一次路况，车道分类立即按标记执行（>=3 判定为快速路）。

**测试要点**：① 保存/退出是否还崩溃；② 长游玩 heap 是否稳定 <1.8GB（看 mod.log）；③ 涂抹道路后是否 2.5x 明显提速；④ 重载存档后黄色标记是否保留。

## v2.27（2026-12-29）GC 调优：让 V8 增量回收主导，手动 GC 降为兜底

**问题**：仍有「数分钟一卡」的偶发卡顿。mod.log（51454 行）分析确认卡顿源是**渲染进程 V8 堆**：
- 每帧 heap Delta 100~500MB（渲染进程疯狂分配/释放临时对象）。
- 所有帧尖峰（200~700ms）都标 `noGC`，`PerformanceObserver` 捕获 **0 条 GC 记录**——说明尖峰
  不是 GC 停顿本身，而是**堆涨满后 V8 被迫做一次超大全量回收**（一次 18098ms 冻结：heap 1452→1114MB）。
- 昨天实测 heap 曾涨到 **2443MB** 后 GC 降至 866MB —— 峰值 ≥2.4GB。

**根因**：`--max-old-space-size=6144` 设得太大 → V8 认为老年代空间充足、自动 GC 触发太晚，
只能靠手动 `gc()` 兜底，而每次手动 `gc()` 是 stop-the-world 全量回收（200ms+），且阈值 900MB
太低导致每 20s 就全量一次。

**v2.27 改动**：

| 配置项 | v2.26 | v2.27 | 理由 |
|---|---|---|---|
| `jsFlags.maxOldSpaceSizeMb` | 6144 | **2560** | 略高于实测峰值 2525MB（防 OOM），迫使 V8 在 ~1.8-2GB 就启动**增量式+并发标记**主动回收，停顿远小于全量 `gc()` |
| `rendererGc.thresholdMb` | 900 | **1400** | heap 稳态 1114~1773MB，900 太低导致频繁全量；1400 让手动 GC 只在真正超压时触发 |
| `rendererGc.intervalSeconds` | 20 | **60** | 手动 GC 检查频率降为兜底 |

**renderer-mod.js 手动 GC 改造**（`startPeriodicGc`/`schedule`）：
- 手动 `gc()` 改用 `requestIdleCallback`（带 `timeout:3000` 兜底）——在浏览器空闲时段执行，
  stop-the-world 不再落在游戏帧中间；游戏从不空闲时 3s 后照常执行。
- 加 20s 冷却：两次全量手动 GC 之间至少间隔 20s，防止连发。
- 手动 GC 触发时会向 mod.log 写一条 `manual-gc heap=xxxMB`，便于核验。

**预期**：稳态下 V8 增量 GC 承担主要回收（停顿几十 ms、不打断帧），手动 `gc()` 几乎不再触发；
只有 heap 真的突破 1.4GB 时兜底回收一次。若仍有卡顿，看 mod.log 里 `manual-gc` 的频率与
`worker-slow` 段耗时即可定位下一层。

**测试要点**：① 长时间游玩（≥30min）卡顿是否降到「几乎不可感知」；② 5s 周期卡顿是否消失；
③ 保存后是否仍流畅；④ 若 OOM 崩溃（render-process-gone oom），说明 2560MB 上限太低，回退到
`_backup_deploy\app.asar.v226.modded` 并把 `maxOldSpaceSizeMb` 调到 3200 重建。

### v2.24 保存/退出崩溃补充（2026-12-29 实测）

**崩溃：保存+退出时 OOM（`render-process-gone: {"reason":"oom"}`），但真正的元凶是保存触发的 p1 风暴**
- mod.log 铁证：保存时 **12 次 `worker-slow p1=5~11s`**（gt=7119 冻结），随后 OOM。
- 根因一：**ty() 的暂停检查在 route-fix 循环之后**——保存时（暂停中）worker 仍先跑全量路由修复，
  然后才遇到暂停检查 return。修复：**暂停检查移到 ty() 最开头**，暂停时 worker 完全不跑模拟/修复。
- 根因二：route-fix 的 5ms 预算只限制循环迭代，**单次 `fixPathAndRouteAndSayWhetherWeShouldTeleportHome`
  可能耗时秒级**（巨型路径深遍历）。修复：**path >20000 点的车直接传送回家**，跳过深遍历。
- 根因三（OOM 本身）：保存序列化 + 12 个 worker 同时修复 → 内存尖峰撞 33.7GB 提交上限
  （物理 31.7GB + 页面文件 2GB）。**根治：重启电脑**让 16GB/32GB 页面文件生效。

## v2.23（2026-12-29）建筑摆放不再触发全车路由重建 + 硬化强化

**1. 根治 p1 卡顿的最大来源：建筑摆放引发的全车路由重建**
- mod.log 实测：v2.22 的 `worker-slow` 已从 4-9s 降到 592ms，但 p1（路由修复段）仍是唯一大头。
- 根因：car-worker 收到任何 `update world`（**包括建筑摆放的 buildings/parkingGarageCrossables 同步**）都无条件
  `bumpPathfindingWorldGeneration()` → 所有车路由过期 → 一帧内全量修复 → 数百 ms 卡顿。
- v2.23 修复：**只有路网结构字段（laneSections/junctions/intersections）变化才 bump world gen**。
  建筑摆放、停车位变化、驾驶侧变化不再让全城车重新寻路。`update world` 和 `update world delta` 都改。
- 效果：运行中摆放建筑不再引发全车路由修复，p1 卡顿来源基本消除。

**2. 道路硬化强化（运行中彻底冻结路网）**
- 原有：修路被前端拦截（`confirmDraftConstruction` 运行中 return）。
- 新增：`requestWorkerWorldSync` 在硬化时（运行中 + worker 已存在）**丢弃 laneSections/junctions/intersections
  字段**，只同步 buildings/parkingGarageCrossables。这样 keep-clear 编辑、红绿灯结构编辑也不会让 worker
  重建路由 → world gen 完全稳定 → 无 p1 卡顿。
- 建筑摆放仍可运行中进行（buildings 照常同步）；红绿灯相位切换仍有效（只改 SharedArrayBuffer）。
- 硬化条件：未暂停 + gameTime>minGameTime + 非教程 + worker 已创建（加载期自动放行）。

**3. 丝滑度微调**
- 路由修复预算默认 8ms → **5ms**（F6 面板仍可调）。

**4. 启动器行为（cmd=优化版，Steam=原版）**
- `启动优化版.cmd` → 切 `app.asar.modded` → Steam 启动 → 退出后还原 `app.asar.original`。
- 直接 Steam 启动 = 原版（当前 `app.asar` 已还原为原版）。
- 若上次崩溃残留 modded，启动器会先检测并还原原版再切 modded。

**测试要点**：① 运行中摆放建筑是否不再卡顿；② 运行中 keep-clear/红绿灯结构编辑是否被拦（需暂停）；
③ 建筑摆放仍生效；④ mod.log 里 `worker-slow` 是否进一步减少。

### v2.23 OOM 崩溃补充（2026-12-29 实测）

**两次崩溃（v2.23 视角移动 + 原版保存）都是同一根因：OOM（系统提交内存超限）**
- mod.log 铁证：`render-process-gone: {"reason":"oom","exitCode":-536870904}` = 0xE0000008（提交内存超限）。
- 系统状态：物理 31.7GB + **页面文件 2GB** = 提交上限 33.7GB。保存序列化 / 移动视角时 Trafficity 瞬间申请超过上限 → OOM。
- 注册表里页面文件已设为 **16GB 初始 / 32GB 最大**（你运行过 `launcher\IncreasePagefile.ps1`），
  但**还没重启**，所以实际页面文件还是 2GB。
- **根治：重启电脑**，让 16GB/32GB 页面文件生效（提交上限升到 ~45GB+）。
- **缓解（本版）**：v2.22 我把车流量恢复成原版水平（rest 8-25，路上车太多 → worker/渲染堆压力大），
  恢复到平衡值 **rest 20-60 / wait 4-12**，减少基础内存占用，降低 OOM 概率。F6 面板仍可调。

## v2.22（2026-12-28）游戏内调参面板（F6）+ 实时配置 + 默认恢复车流

**1. 游戏内 UI 调参面板（按 F6 开关）**
- 新增 `mod/renderer-mod.js` 注入一个可拖动的深色面板，实时调节（无需重启）：
  - **交通量**：在家休息时间、目的地停留时间（调小=更多车在路上）
  - **速度**：快速路(≥3车道)、次快速路(2车道)、屏外巡航倍率
  - **渲染**：视口裁剪开关/边距、激进裁剪(更小视口)、区带倍率、外圈传送回家
  - **路网**：道路硬化开关、硬化最小游戏时间
  - **路由与性能**：路由修复预算(ms)、寻路修复预算、红绿灯惩罚、拥堵惩罚
  - **一键预设**：车流优先 / 平衡 / 流畅优先
- 所有改动立即生效，写入 `window.__TRAFFICITY_MOD_CFG__` → Router 每帧同步到
  `optifineCfgBuffer`（SharedArrayBuffer）→ car worker 每帧读取。

**2. 默认恢复接近原版车流量（不再把居民关在家里）**
- `restAtHomeMin/Max` 40-120s → **8-25s**（原版）
- `waitAtDestinationMin/Max` 4-16s → **2-8s**（原版）
- 想要更流畅就按 F6 调大或点"流畅优先"；想要更热闹就点"车流优先"。

**3. 实时配置链路（架构）**
```
F6 面板 → window.__TRAFFICITY_MOD_CFG__（renderer-mod.js）
        → Router n7() 每帧写入 optifineCfgBuffer[0..15]（SharedArrayBuffer）
        → car-worker 每帧读取：rest/wait 更新器、快速路倍率、路由修复预算、stranded 预算
```
- car-worker 的 `REST_AT_HOME_*`/`WAIT_AT_DESTINATION_*` 常量改为 getter + 全局更新器
  `__optifineRestUpd`，ty() 每帧用 configBuffer 覆盖，所有引用点实时生效。
- 道路硬化、视口裁剪直接读 `window.__TRAFFICITY_MOD_CFG__`，无需 buffer。

**测试要点**：① 进游戏按 F6 打开面板；② 拖滑块看车流/速度是否立即变化；
③ 点"车流优先"路上是否明显变热闹；④ 道路硬化开关是否生效（开=运行中不能修路）。

## v2.21（2026-12-28 深夜）道路硬化 + p1 卡顿根治（回退 v2.20 截断）

**1. 回退 v2.20 的路径截断（dropLast）——它就是 5s 卡 4s 的元凶**
- 用户实测 v2.20：5s 正常 4s 卡顿，且卡顿时长增加，明显负优化。
- mod.log 铁证：`worker-slow gt=6766 el=4057ms p1=4041 p2=1 p3=12 p4=2ms`，21 次停顿里 **p1（路由修复段）占 99%+**，p2/p3/p4 全是 0-12ms。
- 根因：`dropLast()` 删掉路径尾部后，游戏把截断点当成"已删除的车道点"，触发全量路由重建 → `pathfindingWorldGeneration` 变化 → 所有车路由过期 → 路由修复段（p1）洪水 → 4-9s 卡死。汇入口/出口减速也是车在截断点重新寻路导致的。
- **修复：完全移除 dropLast 补丁**，恢复 v2.6 的"屏外车只跳过污染沉积"行为。

**2. 路由修复循环加预算（根治 p1 卡顿）**
- 原版路由修复循环在 world generation 变化后**一帧内修复所有车**（几千辆 × 每辆 O(路径长)）→ 4-9s 冻结。
- v2.21：循环加 **8ms/帧 时间预算** + **屏外车跳过**（屏外车路由保留，进入视口时才懒修复）。
- 效果：即使路网变化，每帧最多花 8ms 修路由，游戏不再冻结；屏外车在接近视口时才修复，肉眼无感。

**3. 道路硬化（你选的方案）**
- 点击开始/运行中（`pauseStateBuffer[0]===0` 且 `gameTime>30`）：**禁止修建/删除道路**，必须先暂停才能编辑路网。
- 实现：在 `confirmDraftConstruction`（Router `er`）入口拦截，运行中直接 return null + 控制台警告。教程世界不受限。
- 目的：运行中路网不再变化 → 不再触发全量路由重建 → 从源头消除 p1 卡顿。建筑摆放仍可运行中进行（走独立流程，只会造成轻微单帧负担）。
- 配置：`roadHardening.enabled` / `roadHardening.minGameTime`（默认 30）。

**4. 顺带修复**
- stranded-route-repair 每帧最多 50 次（防止大量空路由车惊群刷新寻路）。
- 删掉 stranded 修复里每辆车的 `console.warn`（一次性打几百个大对象也是卡顿来源之一）。

**测试要点**：① 汇入口/出口是否不再异常减速；② 5s 卡 4s 是否消失（mod.log 里 `worker-slow` 应大幅减少）；③ 运行中修路是否被拦（需先暂停）；④ 建筑摆放是否仍正常。

## v2.20（2026-12-28 深夜）1车道飙车修复 + 思路3路径截断 + 停顿定位

**1. 1车道飙车修复（车道分类重做）**
- 根因：v2.18 的车道 BFS 把"单方向1车道"的路（如 Two lane road）在路口和宽路合并成大组（如 lane 1299 自己方向只有1条车道，被算成3车道 → 2.5x 飙车）。
- 修复：改为**按单方向车道数 + 是否双向**分类：`同向>=2且双向`=3车道(2.5x)；`同向1且双向`=2车道(1.5x)；`单向1车道`=1车道(不加速)。已在真实存档验证：1车道 9-10%、2车道 16-27%、3车道+ 64-74%。
- 屏外巡航也按路宽：1车道 0.5x、2车道 0.7x、3车道+ 1.0x（再吃 2.5x 提速）。窄路不再飙车。

**2. 思路3：屏外车路径截断（你选的方案）**
- 屏外车的路径超过 400 点就截断到 300 点（用 Path.dropLast() 安全移除尾部，同步清理锁）。路径用完时走游戏自带的"空路径修复"重新寻路。
- 目的：减少 worker 内存（路径点是内存大头），让偶发 4-5 秒 GC 停顿变小变少。

**3. 卡顿定位（探针升级）**
- 上一轮数据终于正常：`worker-slow el=4255ms` 等 5 次 4-5 秒停顿，且 `worker-perf` 显示 worker 平均只要 1-2ms —— 说明是**罕见的大操作**（疑似 worker GC 或某段路径操作）。
- v2.20 的 `worker-slow` 现在带每段耗时：`p1=路由修复 p2=停车+速度 p3=路径 p4=移动`。下次测试后把这几行发我，就能一锤定音停顿在哪一段。

**测试要点**：① 1车道/2车道窄路是否不再飙车；② 4/6车道快速路是否仍 2.5x；③ mod.log 里 `worker-slow ... p1=.. p2=.. p3=.. p4=..` 的新数据。

## v2.19（2026-12-28 深夜）变道减速修复 + 卡顿探针修复

**1. 变道突然减速修复**
- 根因：快速路 2.5x 提速在变道时与游戏自带的"变道减速曲线"叠加，车从 2.5x 直接掉到 0.6x，感觉"突然"。
- 修复：提速倍率现在按 `laneSwitchPressure`（变道压力 0→1）**平滑过渡**——没变道 2.5x，开始变道逐渐降到 1.0x（用游戏原生的变道速度），变道完成回到 2.5x。不再有突兀的急刹。

**2. 卡顿探针修复（重要）**
- 发现 v2.10 以来的 `worker-slow`/`worker-perf` 探针**从来没生效**：渲染进程的消息处理器写的是 `"slow-frame"===e.data`，但 worker 发的是对象 `{type:"slow-frame",...}`，永远不匹配 → 探针静默失效，之前几轮"worker-slow=0"其实是假象。
- v2.19 修复为 `e.data&&"slow-frame"===e.data.type`，并新增 **worker-msg-slow 事件循环探针**：worker 里每 100ms 检查一次事件循环，若被阻塞 >1s（GC 或大消息）就上报 `worker-msg-slow mt=eventloop el=XXXXms`。
- 这轮测试后 mod.log 会首次出现真实的 `worker-slow`/`worker-perf`/`worker-msg-slow` 数据，能精确定位 2-3s 停顿到底发生在 worker 的哪一段。

**测试要点**：① 变道是否不再急刹；② mod.log 里 `worker-slow`/`worker-perf`/`worker-msg-slow` 三行数据（这是下一轮优化的关键）。

## v2.18（2026-12-28 晚）三老问题修复：提速真正生效 + 17级卡顿 + 堵车疏解

**1. 快速路提速终于生效（根因修复）**
- v2.17 用 `roadDefinition.lanes[i].laneSectionId` 注入车道数，但该字段**根本不存在**（只有 `type`/`oppositeDirection`），导致所有路段都被算成 1 车道、提速从未生效。
- v2.18 改为**胶合链 BFS**：laneSection 有 `leftGluedLaneSectionId`/`rightGluedLaneSectionId`/`oppositeDirectionGluedLaneSectionId`（同向相邻车道 + 对向车道），沿这些链做连通分量计数 = 真实车道数。已在真实存档验证：17级 76%、54级 78% 的路段 ≥3 车道。
- 提速规则（按你要求）：**≥3 车道 = 2.5x**，**==2 车道 = 1.5x**（config `highway.speedMult=2.5` / `secondarySpeedMult=1.5`）。

**2. 17级卡顿（根因：17级有 3980 居民，54级只有 949）**
- 屏外车不再做锁计数速度计算（`updateSpeedFromLevel2LockCount`），改为**巡航速度**（`maxSpeed × offScreenCruiseMult=1.0`），配合快速路 2.5x 实现"路径传送"——屏外车更快到达目的地、更快离开道路。
- 屏外车跳过**换道周期检查**（`runLaneSwitchingPeriodicCheck`），减少每帧负载。
- 新增 **worker-perf 计时探针**：每 120 帧把 car-worker 各段耗时（p1 路由修复/p2 停车+速度/p3 路径/p4 移动）写入 mod.log，用于下一轮定位剩余卡顿。

**3. 堵车疏解（恢复 stuck-reroute，但极低频率防卡顿）**
- `queue.rerouteStoppedSeconds=60`（停 60 秒才改道），预算 1 次/60 帧（约每秒 1 辆），不会出现 v2.9 的"改道雪崩"。
- 配合 `congestionPenaltyMult=6`：改道时新路径自动避开拥堵路段。

**config 变更**：`highway.speedMult 1.75→2.5`、`secondarySpeedMult 1.3→1.5`、`queue.rerouteStoppedSeconds 9999→60`、新增 `workerViewportCulling.offScreenCruiseMult=1.0`。

**测试要点**：重点看 ① 4/6 车道快速路上车速是否明显变快；② 17级存档卡顿是否减轻（mod.log 里 `worker-perf` 各段数值）；③ 堵点车辆 60 秒后是否开始绕行/离开。

## v2.3 新增（2026-12-28 早）—— 车流"路径传送"修复

**解决**：① 车流堵在一处 ② 窗口内没有新车流进入

### 根因
1. **屏外车堵在区带边缘**：v2.2 让所有 zone>0 车跳过寻路循环 → 路径用完无法补充 → `0===i.path.length` 时车停 → 堵在边缘
2. **窗口内没新车**：屏外车不动（路径用完停）+ 60% 速度太慢 → 不进入视口

### v2.3 修复（car-worker）
| 改动 | 效果 |
|---|---|
| **寻路循环只跳过 zone>N**（`>0`→`>_zc`） | zone1..zones 预渲染区车**正常寻路**，路径用完自动补充，持续流动 |
| **移动距离放大 ×teleportMult**（`o=n*r*(_z>0?_zp:1)`） | 屏外车以 4 倍速"路径传送"快速接近视口 → 窗口内持续有新车流 |
| **屏外车忽略 "stop"**（`"walk"===n\|\|_z>0`） | 屏外车始终沿路径走（不因等待寻路/锁不足停）→ 不堵在边缘 |
| **zone>N 车传送回家**（`_z>_zc` 时 `tt(...)`） | 最外圈不渲染区车直接回家停车，退出模拟，不堵车 |

### 新增配置（config.json）
```jsonc
"workerViewportCulling": {
  "teleportMult": 4   // 屏外车移动距离放大倍数（路径传送速度）
}
```
调大=屏外车更快进入视口（更"传送"）；调小=更接近真实移动。默认 4。

### 区带分工（最终）
- **zone0**（视口×1.5）：全模拟 + 渲染，正常红绿灯/走停
- **zone1..zones**（8~14 预渲染区）：正常寻路 + 4 倍速路径传送 + 忽略路口锁 → 快速流动，窗口移动时车已就位
- **zone>zones**（大量不渲染区）：传送回家停车，不参与模拟 → 彻底不堵

## v2.2 新增（2026-12-27 晚）

### 1. 边缘堆积修复（屏外车不再堵在窗口边缘）
**根因**：`updateSpeedFromLevel2LockCount` 里 `y=L<=r?0:...`（r=4）——硬锁数 L≤4 时速度直接归零。
屏外车（zone>0）跳过寻路循环 → 不获取新硬锁 → 移动时释放旧锁 → L 降到 ≤4 → 速度 0 → 停在区带边缘。

**修复**（car-worker 速度更新循环，`_en`/`_zone` 在 `ty()` 作用域内可用）：
- zone>0 屏外车：速度下限 = 最高速 × `offScreenSpeedFloor`（默认 0.6）→ 持续移动、"匀散"边缘车流
- zone0 屏内车：若硬锁数 ≤4（刚进视口、锁还没补齐）给 `zone0RecoverySpeedFloor`（默认 0.4）下限 → 防"刚进视口就定住"

### 2. 保存 OOM 根治（"彻底清空实体，只保留道路建筑"）
**原理**：`ParallelResidentMetadata.toJSON()` 只序列化 `exists=1` 的车辆（`if(0===this.exists[n])continue`）。
保存流程 = `serializeParallelStores`（道路/建筑/居民元数据）+ `dumpAllPartitionCarsForSave`（所有车辆完整状态 = 最大内存尖峰）。

**保存时**（Router.js `en` 函数）：
1. 临时清空所有车辆 `exists` 标志 → `serializeParallelStores` 得到**空车辆元数据**（存档只含道路+建筑+居民）
2. 恢复 `exists`（游戏继续运行不受影响）
3. 跳过 `dumpAllPartitionCarsForSave` → `cars=[], carPaths=[]`

**加载时**（Router.js `er` 函数）：
1. 若存档 `cars=[]`：`residentsToRespawn` = 所有居民（从 `world.residents`）
2. 跳过 `eu.residents` 恢复（避免 respawn 重复）
3. `respawnResidentAtHome` 为每个居民生成车辆 → 城市自动恢复

**效果**：保存序列化不再包含任何车辆数据 → 保存内存尖峰大幅下降 → 不再撞 36GB 提交上限。代价：加载后车辆重新生成（居民在、车从建筑重新出发）。

### 3. 阈值 GC（防渲染进程内存膨胀 OOM）
**mod.log 实测**：渲染进程 JS 堆从 516MB 一路涨到 1533MB 后 `render-process-gone: oom`。
10~20s 周期性卡顿与 V8 major GC（堆膨胀到阈值后触发）高度相关。

**改进**（renderer-mod.js + config.json）：
- 每 `rendererGc.intervalSeconds`（20s）检查一次 `performance.memory.usedJSHeapSize`
- 仅当超过 `rendererGc.thresholdMb`（900MB）才强制 `gc()` —— 提前压缩堆，避免 major GC 大卡顿，且健康堆上不做无谓 GC

### 3. 新增配置项（config.json）
```jsonc
"carWorker": {
  "offScreenSpeedFloor": 0.6,        // 屏外车速度下限 = 最高速 × 此值
  "zone0RecoverySpeedFloor": 0.4     // 视口内锁不足车速度下限
}
```

## v2.4 新增（2026-12-28）—— 保存峰值"压缩"方案（替代 v2.2/v2.3 激进清空）

**问题**：v2.2 的"彻底清空实体"在保存时删掉所有车辆、加载时重生，实测出现
**点击开始瞬间所有车消失、长时间不再出现**的严重 bug（重生逻辑在部分存档上不触发）。

**v2.4 方案（用户建议）**：不删车，改成**压缩车流信息**，抚平保存内存尖峰。

### 原理（Router.js `en` 保存函数）
保存流程：`serializeParallelStores(e)` → `i`（含 `parallelStores.residents.cars` 车辆元数据）
→ `encodeSaveObject({parallelStores:i, cars:r, carPaths:o})`。

压缩补丁在 `serializeParallelStores` 之后、`encodeSaveObject` 之前执行：
```js
globalThis.gc&&globalThis.gc();                       // 序列化前先压缩堆
let i=(0,C.serializeParallelStores)(e);
if(i.residents&&i.residents.cars){                    // 只压缩车辆元数据
  let _rc=i.residents.cars,_n=_rc.length;
  for(let _j=0;_j<_n;_j++){let _c=_rc[_j];
    _rc[_j]={id,x,y,a,visualA,elevation,colorIndex,speed,maxSpeed,workerIndex,
             indicationMode,isGivingWay,intersectionTicketPriority,
             distanceToNextCrossableLockBid,
             parkedInGarageBuildingId,parkedInParkingSpaceLocator};
  }
}
globalThis.gc&&globalThis.gc();                       // 压缩后回收旧对象
```

**安全性**：`ParallelResidentMetadata.fromJSON` 对缺失字段有默认值
（`visualA??a`、`jamGraceSeconds??默认`、`parked*??-1`、`newness??0` 等）。
压缩保留全部"无默认值"字段（`id,x,y,a,elevation,colorIndex,speed,maxSpeed,workerIndex`）
和路口竞价字段（`intersectionTicketPriority`、`distanceToNextCrossableLockBid`，缺失会变 NaN），
只丢弃有默认值的瞬态字段（`jamGraceSeconds,newness,lockedParkingSpaceLocator,
nextPendingCrossableLockId,parkingDeadlockBlockedByCarId,trailer`）。
**`id` 必须保留**——`fromJSON` 里 `s(e)=Number.isInteger(e)&&e>0` 校验失败的车会被跳过（这就是"车消失"的机制）。

**效果**：存档中每辆车从 ~26 字段压到 16 字段（约 -40%），车辆不消失、位置/速度/转向灯/停车状态全保留；
保存尖峰被"先 GC → 压缩 → 再 GC"三步摊平。`dumpAllPartitionCarsForSave` 之后也补了一次 `gc()`。

### 本次修复的构建 bug
v2.4 补丁初版缺少一个 `}`（`if` 块未闭合），导致 `app.asar.modded` 语法错误、游戏白屏。
已修复并新增**构建后语法自检**：`tools/build_modded_asar.py` 构建后提取补丁文件跑 `node --check`。

## v2.5（2026-12-28）—— 安全基线（移除视口裁剪，回到纯原版模拟+纯原版保存）

**实测回归**：v2.4 真机测试出现 **① PPT 式卡顿 ② 所有居民在家、路上一辆车都没有**；
而**不用模组（原版）反而丝滑且能正常保存**。结论：问题全在模组自身，必须回退到安全基线。

### 诊断发现
1. **v2.4 压缩补丁实际是空操作**：`parallelStores.residents` 在真实存档里是
   `{v:1, fmt:"rm2", data:"..."}` 压缩格式（不是 `{cars:[...]}`），
   补丁的 `if(i.residents&&i.residents.cars)` 恒为假 → 从不执行。它既没帮上忙也没破坏存档。
2. **存档本身正常**：`5.sav` 有 `cars:3908`（完整车辆对象），`mod.log` 无崩溃、无 OOM。
3. **嫌疑集中在 worker 视口裁剪补丁**：car-worker 的区带跳过/传送回家/4 倍速补丁
   改变了模拟行为，与"原版丝滑"对比可确认是它们导致"无车+卡顿"。

### v2.5 做法（安全第一）
| 保留（被反复验证安全） | 移除（有风险） |
|---|---|
| 车辆线程 3→4 | **worker 视口裁剪**（区带跳过/传送回家/4 倍速/忽略 stop） |
| 休息 8-25s→40-120s、停留 2-8s→4-16s | **Router 视口缓冲**（SharedArrayBuffer 写入/传递） |
| 死锁检查 1s→5s、停车传送 250→120 | **渲染侧视口裁剪**（em 只画窗口内） |
| 自动保存 5min→10min | **保存压缩 + 保存前 GC + dump 后 GC**（回到原版保存） |
| js-flags 6GB/64MB/--expose-gc | |
| 渲染进程阈值 GC（>900MB 才 gc） | |
| 存档自动备份 / 崩溃日志 | |
| 可选 1x 内部分辨率（默认关） | |

**结果**：模组现在 = 原版模拟 + 原版保存 + 安全常量。车辆照常流动、保存照常工作，
流畅度靠"路上车辆减半（休息/停留拉长）+ 4 线程 + GC 管理"提升，不再有"无车/传送"副作用。

> 视口裁剪（只渲染窗口、屏外路径传送）是导致"无车+卡顿"的根源，已整体下线。
> 若以后要重新引入，必须逐项 A/B 测试，先确认模拟不受影响，再加渲染裁剪。


## v2.6（2026-12-28）—— 算法方案 3 + 方案 2（用户选定）

**背景**：用户澄清——原版"丝滑"是因为上次 modded 清空了车流（存档里没车），
大城 + 几千辆车的卡顿问题依然存在。用户从 3 套算法方案中选定 **方案 3（渲染 LOD+裁剪）
+ 方案 2（视口外粗步进）**。

### 方案 3：渲染侧视口裁剪 + LOD（Router.js，纯渲染层，零模拟风险）
- 主线程每帧把相机写入 **4 个 float 的 SharedArrayBuffer**（cx,cy,hw,hh），并传给 car worker。
- `em`（车辆精灵更新循环）：只更新/绘制**视口内**（含 120 世界单位缓冲）的车辆精灵，
  屏外精灵不更新、不挂载 → 每帧精灵处理量降 ~80-90%。
- **LOD**：视口外带（距中心 >0.7×裁剪半径）的卡车**不渲染拖挂**（少 4 个精灵/辆）。
- 安全兜底：取相机失败时 `_en=0` → 全部照常绘制。

### 方案 2：视口外"粗步进"（car-worker，保持正常速度）
视口外车辆（`_zone=1`）：
- **跳过污染/噪音沉积**（`if(_z===0){...}` 才沉积）。
- **跳过路口竞价**：用轻量 `_e6r`（只看路径状态）代替完整 `e6`（路口锁竞价）。
- **强制"walk"**（`"walk"===n||_z>0`）：不排队等灯，沿路径正常速度前进。
- **关键区别（吸取 v2.3 教训）**：**不传送回家、不加 4 倍速、不跳过寻路**——
  路径用完照常补寻路 → 车流不断、不堵边缘、不消失。

### 预期效果
| 项 | 效果 |
|---|---|
| worker 单帧成本 | 视口外车从 ~100 次操作降到 ~5 次（纯路径推进） |
| 主线程渲染 | 每帧精灵处理量降 80-90% |
| 车流 | 照常流动（正常速度、正常补路、不传送） |
| 保存 | 完全原版（无任何保存补丁） |

> 若 v2.6 仍不够顺，下一步可叠加**方案 1（时间分片）**：视口外车每 2/4/8 帧才模拟一次。

## v2.8（2026-12-28）—— 红绿灯惩戒 + 快速路提速 + 停车满不堵路

针对用户 4 个需求的实现（①② 在 v2.7，③④ 在本版）：

### ① 卡顿原因（v2.7 已查清）
`mod.log` 显示渲染进程堆在**自动保存时**从 ~950MB 飙到 **1116-1428MB**
（保存+备份时间点）。"数分钟一卡" = 自动保存序列化内存尖峰。
**v2.7 已加 `autosaveEnabled` 开关**，`false` 即关闭自动保存（手动保存仍可用）。

### ② 允许关闭自动保存（v2.7 已实现）
```jsonc
"autosaveEnabled": false   // 关掉周期性自动保存（手动保存 Ctrl+S 仍可用）
```

### ③ 停车位满 → 就近同类 → 回家（本版实现）
**问题**：办公楼/商业楼停车位满时，车拿不到停车锁就停在路上排队 → 交通堵塞。
**改法**（car-worker `tryAcquireParkingSpaceLock`）：拿锁失败时——
1. 找**最近同类建筑**（同 `buildingCategory`，即 office→office、commercial→commercial）
   且**有空车位**的，直接把车"传送"到该车位（位置/停车状态/计划全部正确重置）；
2. 同类全满 → **传送回家**（走游戏自带的 teleport-home 死锁逃生机制）。

> 车被挪到同类建筑后会正常"等待→开车回家"，不会卡死、不会消失、不堵路。
> 配置：`parkingRelocate.enabled`（默认 true）。

### ④ 红绿灯惩戒 + 快速路识别提速（本版实现）
**红绿灯惩戒**（Router.js Dijkstra 边成本）：给**有红绿灯的路口**
（`phaseIds.length>0`）的 token 额外加 `penaltySeconds`（默认 8 秒）成本，
让寻路**优先绕开红绿灯、选哪怕更远的快速路**。无红绿灯路口不受影响。

**快速路识别**（复用游戏自身的"through road"判定）：
车道段**无路口/无交叉口/无环岛/无左右 junction** = 快速路。
**提速**（car-worker 速度更新）：车在快速路上最高速度 = 原最高速 × `speedMult`
（默认 1.2），即同等条件下快速路开得更快。

配置：
```jsonc
"trafficLight": { "enabled": true, "penaltySeconds": 8 },
"highway":      { "enabled": true, "speedMult": 1.2 },
"parkingRelocate": { "enabled": true }
```

> 若红绿灯绕行太狠（车都挤到快速路上），调小 `penaltySeconds`；
> 若快速路还不够快，调大 `speedMult`（1.0 = 不加速）。

## v2.9（2026-12-28）—— 5s 卡顿根治 + 排队惩罚 + 实时改道 + 变道提速

针对用户三个问题：

### ① 5s 一次卡顿的根因与修复
**根因**：游戏死锁检测 `findWaitForCycle` 每 5s 对每个排队中的车做一次**链式遍历**
（上限 1024 辆）。红绿灯/堵车时大量车同时停下，它们的检测时间点对齐在同一个 5s 边界，
于是每 5s 所有排队车同时做 O(N²) 遍历 → 周期卡顿。

**修复**（car-worker）：
1. **随机抖动**：`waitForCycleNextCheckGameTime` 加 `(0.5+random*0.5)` 随机系数，
   把各车的检测时间错开，不再同步爆发；
2. **链长上限**：`WAIT_FOR_CYCLE_MAX_CHAIN_LENGTH` 1024 → 64（`waitForCycle.maxChainLength`），
   单次遍历封顶，长排队不再 O(N²)。

### ② 排队惩罚 + 实时改道（排长队不再死等）
- **排队惩罚**（Router.js）：寻路时拥堵路段成本放大倍数 4 → 8
  （`queue.congestionPenaltyMult`），车更愿意绕开堵车路段。
- **实时改道**（car-worker）：车在路上**停超过 6s**（非红绿灯头车、非停车、非等待寻路）
  就触发游戏自带的 reroute 机制，重新规划一条避开拥堵的新路径；
  同一辆车 30s 内只改道一次（`queue.rerouteCooldownSeconds`），防反复横跳。

### ③ 变道更积极
变道检测间隔倍率 1.0 → 0.5（`laneChange.checkIntervalMult`），
检测频率翻倍，车更早发现前方堵道并变道绕行。

配置：
```jsonc
"queue":       { "congestionPenaltyMult": 8, "rerouteStoppedSeconds": 6, "rerouteCooldownSeconds": 30 },
"waitForCycle":{ "maxChainLength": 64 },
"laneChange":  { "checkIntervalMult": 0.5 }
```

> 若改道太频繁（车乱绕），调大 `rerouteCooldownSeconds`；若排队惩罚太狠（全城绕远），
> 调小 `congestionPenaltyMult`；若觉得变道还不够积极，调小 `checkIntervalMult`（0.3 更激进）。

## v2.10（2026-12-28）—— 3-5s 卡顿诊断 + 年轻代扩容

**v2.9 的 5s 修复效果不佳**（实测仍 3-5s 卡一次），本版：

1. **年轻代 64MB → 128MB**（`jsFlags.maxSemiSpaceSizeMb`）：3-5s 卡顿与
   **minor GC**（V8 年轻代 scavenge）高度吻合——64MB 半空间在 ~15-20MB/s 分配速率下
   每 3-5s 填满一次，stop-the-world 暂停造成卡顿。翻倍到 128MB 把 GC 频率减半。
2. **性能探针**（`perfLog`）：渲染进程检测到单帧 >50ms、worker 往返 >30ms 时，
   把**时间点 / 堆内存 / 是否刚发生 GC / GC 类型和耗时**写入
   `resources/mod/logs/mod.log`，用于确认卡顿是否由 GC 引起、发生在渲染线程还是 worker。
   若探针显示卡顿与 GC 无关，下一步再针对 worker 模拟或主线程渲染做减法。

> 测试后把 `resources/mod/logs/mod.log` 里 `[renderer]` 开头的行发我，
> 我根据"卡顿时是否伴随 GC / 堆是否在涨 / worker 是否慢"精确定位并继续修。

## v2.11（2026-12-28）—— 回退 v2.9 惊群效应，恢复 v2.5 级流畅（卡顿根治）

### 用户反馈
v2.10 卡顿异常严重，v2.5 是比较好的版本。

### mod.log 诊断（resources/mod/logs/mod.log）
- `worker-frame` 频繁 200-600ms（最高 678ms），全部 `noGC`，heap 900-1200MB
- **结论：不是 GC/内存问题，是主线程被占满 200-600ms**

### 根因：v2.9 stuck-reroute 的"惊群效应"
1. 堵车时几百辆车同时停满 6s → 同时触发 `beginRerouteNeedingTurning`
2. 每个改道请求发给寻路 worker → 结果回传主线程处理（更新路由/释放锁）
3. 几百个改道结果同时涌回 → 主线程每帧处理耗时 200-600ms
4. 恶性循环：越堵 → 越多改道 → 主线程越忙 → 帧率越低 → 越堵

### 本次改动（config.json，v2.11）
| 配置项 | 原值 | 新值 | 说明 |
|---|---|---|---|
| `queue.rerouteStoppedSeconds` | 6 | **9999（禁用）** | 消灭惊群效应主因。注意：不能设 0（会变成每帧触发） |
| `laneChange.checkIntervalMult` | 0.5 | **1.0** | 恢复原版变道检测频率，降低 car-worker 每帧负载 |
| `queue.congestionPenaltyMult` | 8 | **6** | 排队惩罚保留但降档，减少寻路绕行负担 |

### 保留（安全且有效）
- v2.8 红绿灯惩戒（Router 寻路成本）、快速路提速（O(1) 检查）、停车满就近同类/回家
- v2.9 死锁检测随机抖动 + 链长封顶（eD=5, eF=64，减少工作）
- v2.10 性能探针（perfLog，诊断用）
- autosave 关闭（autosaveEnabled=false）

### 构建/部署
```powershell
cd $env:TRAFFICITY_MOD_DIR
python tools\build_modded_asar.py \"$env:TRAFFICITY_GAME_DIR\resources\app.asar\" \"_build\app.asar.modded\" mod\config.json
python _check\_extract_final.py
node --check _check\final-dist_Router.2fbef894.js
node --check _check\final-dist_car-worker.bc2585ab.js
Copy-Item \"_build\app.asar.modded\" \"$env:TRAFFICITY_GAME_DIR\resources\app.asar.modded\" -Force
Copy-Item \"mod\main-mod.js\" \"$env:TRAFFICITY_GAME_DIR\resources\mod\main-mod.js\" -Force
Copy-Item \"mod\renderer-mod.js\" \"$env:TRAFFICITY_GAME_DIR\resources\mod\renderer-mod.js\" -Force
Copy-Item \"mod\config.json\" \"$env:TRAFFICITY_GAME_DIR\resources\mod\config.json\" -Force
```

> 若后续想恢复实时改道，不要直接改回 6。正确做法：在 build_modded_asar.py 的 stuck 补丁里
> 加"每帧改道预算"（如每 worker 每帧最多 1-2 次），并配合 30s 冷却，防止惊群。

## 关键路径

| 用途 | 路径 |
|---|---|
| 游戏目录 | `%TRAFFICITY_GAME_DIR%\` |
| 活动 asar | `...\resources\app.asar`（平时=原版） |
| 原版 asar | `...\resources\app.asar.original` |
| modded asar | `...\resources\app.asar.modded` |
| mod 文件夹 | `...\resources\mod\`（config/main-mod/backups/logs） |
| 存档目录 | `%APPDATA%\trafficity\saves\` |
| 崩溃转储 | `...\trafficity\Crashpad\reports\*.dmp` |
| 历史备份 | `%TRAFFICITY_BACKUP_DIR%\` |

## 开发/调试

看 **`docs\DEBUGGING.md`**：改配置、看日志、游戏内探针、崩溃定位、回滚。

构建原理（`tools\build_modded_asar.py`）：
1. 读原版 asar + `mod\config.json`
2. 对 5 个文件打补丁（main.js / car-worker / Router / pathfinding-worker / happiness-worker）
3. 校验每个锚点字符串唯一，重算 SHA256 integrity
4. 输出 `app.asar.modded`，原版不动

## 经验总结（2026-12-25/27 实测）

### 卡顿根因（等级 50：3589 车 / 1389 建筑）
1. 车辆数超引擎上限 → 停车死锁风暴 + 每秒死锁链检查 + 模拟/渲染线程满载 → ~11 FPS
2. GC 卡顿：年轻代默认 16MB → 每 0.5-1s minor GC
3. 渲染层补丁（FPS 上限/阴影/UI 节流）无效——瓶颈在模拟线程

### 崩溃根因（保存/修桥黑屏）
- 不是 V8 堆问题（8GB→12GB 无效）
- 是**系统提交上限**：32GB 内存 + 2GB 页面文件 ≈ 33.7GB；保存序列化需 ~36GB → 超限崩溃
- 特征：`0xE0000008`、`KERNELBASE.dll+0xC56CA`、param[0]=0x86EBDE000
- 根治：加大页面文件（`launcher\IncreasePagefile.ps1`，管理员+重启）

### 游戏自带调试工具（Ctrl+Shift+J ×5）
```js
carStutterProbe(10)   // 卡顿探针：frozen/double-step 百分比
window.fps            // FPS 面板
window.cheat          // 作弊菜单
```

## 回滚

```powershell
powershell -ExecutionPolicy Bypass -File launcher\RestoreVanilla.ps1
```
