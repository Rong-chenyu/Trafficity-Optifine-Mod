## Trafficity OptiFine Mod v2.37.2 — 内存硬泄漏根治 + 寻路积压清理 + 新居民出行修复 / Leak & Traffic-Flow Fix

本版本从崩溃转储（Crashpad `.dmp`）定位并根治了导致 4GB V8 地址笼子耗尽（`ran out of reservation`）的**跨度树对象池硬泄漏**，同时解决了寻路线程被重复/超长请求打满导致的**新居民不出门、剩余车辆卡住**问题，并保留上一版的分块保存与防 0 车守卫。
This release fixes a native hard memory leak in route span-tree pools (the root cause of V8 4GB main-cage exhaustion and OOM crashes), relieves pathfinding-worker saturation that kept new residents stuck at home, and retains chunked save serialization and the 0-car overwrite guard.

### 核心修复 / Key Fixes

1. **跨度树对象池硬泄漏根治（OOM 根因） / Hard span-pool leak fix (OOM root cause)**
   - 崩溃证据：`.dmp` 中 `electron.v8-oom.stack` 指向寻路 `planJourney -> addAllowedLanes -> getCarRouteNodeNeighbours -> createSpan`，`main-cage` 大量空闲但最大连续块只有几 MB，GC 回收为 0。
   - 根因：原版导出的 `releaseReachableLaneSpanTreesFromRoute` 是**空函数 `k = e => {}`**，`planJourney` 也从未归还 `fastPlanJourney` 过程产生的跨度树；池的 `this.pool` 数组强引用持有所有树对象 → 数百万个 `laneSectionIds` 数组永久存活无法 GC，塞爆 4GB 地址笼子。
   - 修复：实现真实的 `k(route)` 归还逻辑（去重后调 `L.release` 归还树与跨度，池自带 `inUse`/归属保护），并在 `planJourney` 生成最终路线后用 `finally` 强制归还中间跨度树（已验证输出路线不含跨度树引用）；可达子段缓存上限 `50,000` 降到 `500`。

2. **寻路队列去重与搜索预算（解决线程 100% CPU 饱和） / Pathfinding queue dedupe & BFS budgets**
   - 附近搜索 Dijkstra 原本没有最大距离/时间上限（附近匹配候选不足 30 个时搜全城）；加 **15ms / 6000 节点预算上限**，用已找到的候选列表兜底返回。
   - 寻路 worker 收件改为 `MessageChannel` 批处理去重：**同一车的积压请求只算最新 `requestId` 那一份**，过时请求直接回空包跳过 BFS（已通过单元测试：20 条积压只执行最新 1 条，19 条零成本跳过）；每批最多 8ms 后异步让出。
   - 寻路超时改为 **20s + 1.5~3.5s 随机退避重试**，消除超时重发风暴。

3. **新居民首次出行死循环修复 / First-trip deadlock fix**
   - 原版新居民（`lastResidentialJourneyType == null`）首次出行只挑近商业/近工业，附近失败就无限重睡循环。现在首次出行含 **30% 全城跨区域**（35% 近商业 / 35% 近工业 / 30% 跨区域），默认「无车位重试等待」倍率调至 40%。

4. **保存防崩与 0 车防覆盖（保留自 v2.37.1） / Save stability & 0-car guard**
   - 分块 `Blob` 序列化（不占 V8 连续大字符串空间，输出 JSON 与原版逐字节一致）；写盘前拦截 `0 辆车` 或空路径数据，绝不覆盖你的城市存档。
   - 非破坏性路网恢复（默认新建 `Rescue_...` 独立槽位）、`last_good.txt` 只指向最近修改槽位、崩溃快照覆盖最近 3 个槽位。

### 安装与升级 / Install & Upgrade
- 要求：Windows 10/11，Steam 正版 Trafficity（AppID `5185750`），Python 3（首次或源码更新构建 asar 用，安装勾选 Add to PATH）。
- 下载 **`Trafficity-OptiFine-Mod-v2.37.2.zip`**，解压后**先关闭正在运行的游戏**，再双击 `Start-TrafficityMod.cmd`（或 `启动优化版.cmd`）即可自动构建/切换并启动；退出游戏自动还原原版。
- 快捷键：**F6** 调参面板（「车流优先」提升出行意愿）、**H** 高速刷子、**U** 高速控制台。
- 本压缩包不包含任何游戏本体文件。
