# Minecraft 内存修复模式调研（借鉴到 Trafficity）

> 调研日期：2027-01-01
> 目的：Trafficity（Electron/Chromium/V8）渲染进程 OOM（PM 5.1GB，V8 堆仅 1.6-2GB，3GB+ 堆外内存 GC 管不到）。
> 借鉴 Minecraft 社区验证过的内存优化模式，找出可移植方案。

## 一、Minecraft 内存优化两大流派

### 1. FerriteCore（数据去重/压缩派）
核心思路：**相同数据只存一份，减少对象数量与包装开销**。实测节省 100MB~600MB/项。

| # | 技术 | 原理 | 节省 |
|---|---|---|---|
| 1 | Optional 解包 | 捕获的 Optional 立即解包，让包装对象可被 GC | ~100MB |
| 2 | BlockState 邻居 FastMap | 用多维数组替代 Table<Property,Value,State>，O(状态数×属性值数)→O(状态数) | ~600MB |
| 3 | 属性存储自定义 Map | ImmutableMap → 基于 FastMap 的自研实现 | ~170MB |
| 4 | 模型谓词缓存 | 相同条件的 predicate 复用同一实例（键=属性+值） | 300-400MB |
| 5 | 字符串去重 | ModelResourceLocation 的 variant 字符串复用同一实例 | ~300MB |
| 6 | 模型实例去重 | 等价 multipart 模型共享同一实例（20万→1500） | ~200MB |
| 7 | BlockState 缓存去重 | 相同形状复用 canonical 实例 | ~200MB |
| 8 | Quad 数据去重 | 相同顶点数据的 int[] 共享 | ~150MB |
| 9 | ThreadingDetector 瘦身 | 每 chunk 的检测器用 byte 字段替代对象 | 10-15MB |

**核心洞察**：Minecraft 内存大头是"海量小对象 + 重复数据"，去重后内存骤降且 CPU 几乎无影响。

### 2. ModernFix（主动释放/防泄漏派）
核心思路：**及时释放不再需要的数据 + 修复泄漏点**。

- `release_protochunks`：超出渲染/模拟距离的 chunk 立即卸载（不等到 GC）
- DFU 缓存定期清理：避免永久占用
- 切换世界/维度时清 chunk 数据：缓解其他 mod 泄漏
- 动态资源减少永久加载的模型
- 修复 buffer builder 泄漏（EXCEPTION_ACCESS_VIOLATION 崩溃）
- 修复 Forge 过度内存分配、KubeJS 服务器重载后内存增长
- 配方 ingredient 去重 + 减少大列表复制

**核心洞察**：泄漏往往不是"对象没释放"，而是"数据被永久持有/缓存不清理"。主动清缓存比等 GC 有效得多。

## 二、JVM 层（GC 调优，供参考）

- `-Xmx`/`-Xms`：设堆上限，避免无限增长；**不要给过大堆**（G1GC 大堆性能差）
- G1GC：分代 GC，默认，适合 4-8GB 堆
- ZGC：低延迟（暂停 <1ms），适合超大堆
- `-XX:MaxGCPauseMillis`：GC 暂停目标
- 社区共识：4-8GB 是甜点区，过大反而卡

## 三、对 Trafficity 的可移植借鉴（按优先级）

Trafficity 崩溃本质：**worker 独立 V8 堆 + 共享内存 + 纹理 = 堆外内存持续增长，GC 管不到**。
对应 Minecraft 的"数据被永久持有/缓存不清理"模式。

### P0 已落地（本轮）
1. **pre-crash reload 兜底**（对应 ModernFix"切换世界清数据"）：PM>4600MB 先存档再 reload 渲染进程，重置全部堆外内存。已修复 `_lastPmRescueAt` 未声明 bug + reload 移出级别变化块。
2. **worker 数量削减** 4/2/2→3/2/1：降低堆外基数。
3. **restAtHomeMax 18→14**：限制路上车总量，减少每车 path/lanePointLocators 数据。

### P1 建议（下一轮，借鉴 FerriteCore/ModernFix）
1. **主动清理 worker 路径缓存**（对应 ModernFix 清 DFU 缓存）：
   - 实测 paths 缓存 11700→7642 时内存明显下降（throttle=3 outerTeleport 后）
   - 方案：定期（如每 10 分钟）让 worker dump 并丢弃过期 path/span-tree 缓存，重建
   - 比 roundTripCarWorkers（只往返车数据，不释放 worker 堆）有效
2. **路径数据去重**（对应 FerriteCore 去重）：
   - 检查 lanePointLocators/path 是否有重复对象可共享
   - 相同路线的 path 复用同一实例
3. **限制 V8 堆上限**（对应 -Xmx）：
   - 渲染进程 `--max-old-space-size` 限制，避免 V8 堆无限涨
   - 但主因是堆外，此条为辅
4. **及时释放屏外车数据**（对应 release_protochunks）：
   - 屏外车（zone>0）的 path/lanePointLocators 应降级释放，进视口再重建

### P2 参考（不优先）
- 字符串去重、小对象合并（FerriteCore 风格，需深入游戏内部，风险高）
- GC 参数调优（Electron 里难控制）

## 四、结论

Minecraft 的教训：**"等 GC"永远治不了"数据被永久持有"的泄漏**。必须主动释放。
Trafficity 的 OOM 本质是 worker/缓存数据被永久持有，所以：
- 短期：pre-crash reload 兜底（已修复，把崩溃变重载）
- 中期：主动清理 worker 路径缓存 + 数据去重
- 长期：降低堆外基数（worker 数量、路上车总量）


## 五、已落地实现（v2.38.4 本轮）

### ModernFix（主动释放）— 已实现
1. **worker 新增 `optifine-release-paths` 消息**（build_modded_asar.py L650 注入点）：
   - 遍历 `ef` 车数组：
     - **停靠车**（在车库/停车位，`getParkedInGarageBuildingId`/`getParkedInParkingSpaceLocator` 非空）：完整释放——`eZ(car)` 释放 route 的 lane span trees + 清空 path + `route=[]`/`shiftedRouteNodes=[]`/`brokenAndFixedRoutes=[]`（车不动，安全，等同 teleport home 的清理逻辑）
     - **远离视口**（>2 倍视口范围）的行驶车：只清空 path（`gobbleWithoutTail`），**保留 route**（进视口从 route 重建 path）
     - 视口内及视口边缘 2 倍缓冲内的车：跳过（避免刚出视口就被清、马上又进视口重建的抖动）
   - **不调用** `releaseAllRoutingSpanPoolObjects()`：它会 clear 所有 in-use 的 span tree（含视口内活跃车），正常游玩时调用会破坏活跃车辆的 route 状态（原代码只在出错后调用，因为出错后整个 worker 状态重建）
   - `em` Map（pathfindingWorldGeneration 缓存）>2000 条时清空
   - 释放了车才 `gc()`
   - 回报 `{type:"optifine-release-paths-done", released, parked}`
2. **渲染进程触发**（renderer-mod.js）：
   - `_postWorkerReleasePaths(why)`：2 分钟冷却，向所有 car worker postMessage
   - 触发点：硬 GC 压力（hard）、每 2 分钟周期（periodic）、主进程 PM 压力（pm）
   - 暴露 `window.__trafficityReleasePaths`
3. **主进程触发**（main-mod.js）：PM>3.5GB（throttle>=1）时 executeJavaScript 调 `__trafficityReleasePaths('pm')`

### FerriteCore（去重/瘦身）— 部分落地
- `em` 缓存上限清理（>2000 清空）— 对应"缓存去重/瘦身"
- path 引用共享（相同起终点复用同一实例）**未做**：path 是 ResidentCarPath，含 residentId 等每车状态，共享会破坏状态机，风险高，不建议。

### 验证
- 构建成功，deployed worker 含 optifine-release-paths / releaseAllRoutingSpanPoolObjects / gobbleWithoutTail
- 部署成功：%TRAFFICITY_GAME_DIR%\resources\mod
