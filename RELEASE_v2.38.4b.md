# Trafficity OptiFine Mod v2.38.4b — pathfinding throughput fix (cache-build guard)

> 版本号保持 v2.38.4。本轮为独立热修复，基于 2026-12-31 真机采样定位并验证。

## 问题（真机探针实测，非推断）

用带计数的诊断构建（`build_stage_diag.py` + `run_stg_test.py`，真机测试存档哈希全程不变、结束还原原版）采样到决定性数据：

```
修复前（v2.38.4 原预算）:
  fCnt=41 fNull=38   → 寻路失败率 93%（几乎全军覆没）
  fAvg=757ms fMax=899ms   → 单条寻路平均 757ms
  ewHit=1392 ewMiss=273  → 节点展开缓存命中率 84%（缓存本身没问题）
  missAvg=148ms missMax=880ms missZ(unit)=1571 zMax=8643
  → 但每次 cache miss 的"节点展开建图"（eS span-tree 全量构建）平均 148ms、
    最坏 880ms、单图触及 8643 个车道段
  eaN_avg=23 cut800=38  → ea 主循环平均只展开 23 个节点就被 150ms 预算掐断
```

**因果链**：每次 `planJourney` 开始的头几个节点展开几乎必遇一次 `ew` cache miss；
而那次 miss 的建图（`eA`→`eS`，对整条车道做 span-tree BFS，`m` 触及上千个车道段）就要
148/880ms，**一次就把 `ea` 的 150ms 预算烧穿** → 主 Dijkstra 根本没机会跑 → 返回 null →
93% 出行失败 → 路网车辆持续减少（road 391→300，住户全部滞留）。

## 修复（v2385_pathfix.py 追加三处护栏）

1. **`ea` 预算与"建图豁免"解耦**：预算从 `1500 次 / 150ms` 放宽为
   `前 2 次展开免检 + 3000 次 / 400ms`。前两次展开不计预算，让"首节点建图"
   这种不可避免的一次性成本不掐断整个寻路；400ms 足够完成若干次合理建图 + 真正展开。
2. **`eS` 建图限幅**：span-tree 构建循环加 `z >= 1200 || 耗时 > 100ms` 即停止，
   把"单图 8643 段 / 880ms"的巨图压缩到 ≤1200 段 / ≤100ms。路况允许、路径稍长，
   但绝不会一把烧穿预算。
3. `EH`（span 长度拦截 `C[t]>32`）保持不变，继续防组合爆炸。

（探索中发现 v2385 的 `PF_BFS`（选点 BFS 2500/15ms）锚点在该 worker 版本里本就不存在，
从未生效——无害，保留不动以免破坏构建链。）

## 效果（同环境真机对比采样，探针一致）

| 指标 | 修复前 | 修复后 | 变化 |
|---|---|---|---|
| 寻路失败率 fNull/fCnt | 93% (38/41) | **12%** (10/84) | **-81pp** |
| 单条寻路 fAvg | 757ms | **71ms** | **-91%** |
| 最大单条 fMax | 899ms | 464ms | -48% |
| 路网车辆 road | 300（持续坠降） | **429（回升）** | 车流恢复 |
| 主循环展开 eaN_avg | 23 | 34 | Dijkstra 真正跑起来 |
| miss 建图平均 | 148ms | **6ms** | 巨图被掐断 |
| miss 建图最坏 | 880ms | 84ms | -90% |
| 建图规模 zMax | 8643 段 | 1204 段 | 限幅生效 |
| 真机测试存档 | 不变 | 不变 | 存档零风险 |

**已知下一步优化点（本轮未动，防回归扩散）**：寻路成功后
`addAllowedLanesToFastPlanJourneyResult`（`x.eh` 后处理）从 1ms 升到 476ms——
这是"寻路终于成功"后暴露出的下一处耗时，独立于本轮的失败率问题，留待下轮单独采样验证。

---

## 2026-12-31 18:25 追加（v2.38.4c）— allowed-lanes 后处理限幅（eh 476ms → 19ms）

**问题（真机探针定位）**：上轮修复后寻路成功率回升，`x.eh`
（`addAllowedLanesToFastPlanJourneyResult`）后处理成为新瓶颈：`ehAvg=476ms / ehMax=952ms`。
细分探针（`build_eh_diag.py` + `run_eh_test.py`）定位：`getJourneyTokensForTransition`
（`eS`）几乎免费（esAvg=0ms），**大头是 `eu`（allowedLaneSubsections 计算）**——
每次 `eh` 调用的第一个节点必触发一次 `eu`，其内部 `getCarRouteNodeNeighbours`（M 函数）
做无预算 BFS 建 span-tree，单次最坏 ~900ms；12ms 预算只保护 `_ehT0>12` 之后的节点，
拦不住第一个节点。

**修复（v2385_pathfix.py 追加 PF_M 限幅）**：给 `getCarRouteNodeNeighbours` 的 BFS
主循环加 `performance.now()-_mT0>60` 即停止（60ms 预算），单次 allowed-lane 建图
不可能再烧穿整个 eh 后处理。

**真机对比（同环境同存档，探针一致，真机测试存档哈希全程不变）**：

| 指标 | v2.38.4b（上轮） | v2.38.4c（本轮） | 变化 |
|---|---|---|---|
| ehAvg（allowed-lanes 后处理） | 476ms | **19ms** | **-96%** |
| ehMax | 952ms | 484ms（偶发 2308ms 为 x 递归残留） | -49% |
| 寻路失败率 fNull/fCnt | 12% (10/84) | **4.3%** (24/561) | 不回升反降 |
| 单条寻路 fAvg | 71ms | **12ms** | -83% |
| 路网车辆 road | 429 | **1070** | 车流大增 |
| worker 平均处理 wAvg | 262-324ms | **22ms** | -92% |
| worker 积压 avgPw | 154-171 | **0** | 清零 |
| 真机测试存档 | 不变 | 不变 | 存档零风险 |

**涉及文件（完整路径）**：
- `%TRAFFICITY_MOD_DIR%\tools\v2385_pathfix.py`（生产补丁：新增 PF_M_HEAD/PF_M_LOOP 限幅）
- `%TRAFFICITY_MOD_DIR%\tools\build_eh_diag.py`（新增：eh 内部 es/eu 细分探针诊断构建）
- `%TRAFFICITY_MOD_DIR%\tools\run_eh_test.py`（新增：ehdiag 包真机采样）
- 生产验证：`python tools/build_modded_asar.py --verify-only` 全目标 OK，patched pf `node --check` 通过且无探针
- 部署：`launcher\InstallMod.ps1` 重建 `app.asar.modded`（688138336 字节，与 `_build_tmp\app.asar.modded.prodb` md5 一致）

**回滚**：恢复 `tools\v2385_pathfix.py.bak-20261231-1748` 后重跑
`launcher\InstallMod.ps1` 即可回到 v2.38.4b（无 M 限幅）。

## 涉及文件（完整路径）

- `%TRAFFICITY_MOD_DIR%\tools\v2385_pathfix.py`（生产补丁：新增 PF_ES 限幅、改 PF_EA 预算）
- `%TRAFFICITY_MOD_DIR%\tools\build_stage_diag.py`（诊断构建：同步探针锚点 + ew 命中/未命中计数）
- 备份：`%TRAFFICITY_MOD_DIR%\tools\v2385_pathfix.py.bak-20261231-1748`
- 验证产物：`%TRAFFICITY_MOD_DIR%\_build_tmp\app.asar.modded.stg`（诊断包，带探针）
- 生产验证：`python tools/build_modded_asar.py --verify-only` 全目标 OK，patched pf `node --check` 通过且无探针

## 回滚

恢复备份文件后重跑 `launcher\InstallMod.ps1` 重建即可回到 v2.38.4 原状。
