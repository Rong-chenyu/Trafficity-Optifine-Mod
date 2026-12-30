# Trafficity Optifine Mod - 调试指南

> 2026-12-27 建立。Forge 式模组：启动器 = 优化版，直接运行 = 原版。

## 0. 一图流：怎么用

```
想玩优化版  -> 双击 launcher\LaunchModded.ps1   （Steam 会自动拉起游戏）
想玩原版    -> 直接 Steam 启动 / 双击 Trafficity.exe
游戏崩了    -> resources\app.asar 可能还是 modded，跑 launcher\RestoreVanilla.ps1
```

启动器原理：`LaunchModded.ps1` 把 `app.asar.modded` 复制为活动 `app.asar`
→ 通过 Steam 启动游戏 → 游戏退出后**自动还原** `app.asar.original`。
所以直接运行永远是原版。

## 1. 改配置（最常用）

编辑 `%TRAFFICITY_MOD_DIR%\mod\config.json`，然后：

```powershell
powershell -ExecutionPolicy Bypass -File "$env:TRAFFICITY_MOD_DIR\launcher\InstallMod.ps1"
```

常用开关：
| 配置项 | 作用 | 原版 | 当前 |
|---|---|---|---|
| `workerCounts.car` | 车辆模拟线程数 | 3 | 4 |
| `workerCounts.pathfinding` | 寻路线程数 | 2 | 2 |
| `workerCounts.happiness` | 幸福度线程数 | 2 | 2 |
| `carWorker.deadlockCheckIntervalSeconds` | 死锁检查间隔 | 1s | 5s |
| `carWorker.parkingDeadlockTeleportFrames` | 停车死锁传送帧数 | 250 | 120 |
| `carWorker.restAtHomeMin/Max` | 回家休息时长 | 8-25s | 40-120s |
| `carWorker.waitAtDestinationMin/Max` | 目的地停留 | 2-8s | 4-16s |
| `jsFlags.maxOldSpaceSizeMb` | V8 老年代堆上限 | 默认 | 6144 |
| `jsFlags.maxSemiSpaceSizeMb` | V8 年轻代 | 16 | 64 |
| `jsFlags.exposeGc` | 暴露 gc() 给渲染进程 | 关 | 开 |
| `autosaveIntervalMs` | 自动保存间隔 | 300000 (5分) | 600000 (10分) |
| `rendererGc.intervalSeconds` | 渲染进程定期 GC | 无 | 60 |
| `saveBackup.enabled` | 存档自动备份 | 关 | 开 |
| `viewportCulling.enabled` | 渲染侧视口裁剪（只画屏内车辆） | 无 | 开 |
| `viewportCulling.margin` | 渲染侧视口外缓冲（世界单位） | 无 | 120 |
| `workerViewportCulling.enabled` | Worker 侧视口感知模拟（屏外路径传送） | 无 | 开 |
| `workerViewportCulling.marginMult` | Worker 全模拟区 = 视口 × 倍数 | 无 | 1.5 |
| `workerViewportCulling.zones` | 预渲染区数量（8~14） | 无 | 8 |
| `workerViewportCulling.zoneStep` | 每区宽度（视口倍数） | 无 | 0.5 |
| `workerViewportCulling.outerTeleport` | 不渲染区车辆传送回家停车（沙盒/30级+） | 无 | 关 |
| `workerViewportCulling.lookaheadMs` | 按相机速度前移区带中心（预判） | 无 | 400 |
| `workerViewportCulling.outerStationaryMs` | 相机静止多久才触发 outerTeleport | 无 | 60000 |
| `renderer.resolution1x` | 高 DPI 屏强制 1x 内部分辨率（GPU 省 4 倍） | 关 | 关 |

> 想完全关闭某项优化 = 把数值改回"原版"列再重装。

## 2. 看日志（诊断一切问题）

所有日志都在游戏目录下：

```
%TRAFFICITY_GAME_DIR%\resources\mod\logs\mod.log
```

包含：模组加载、每次存档备份、崩溃事件（render-process-gone / child-process-gone）、
每 30 秒主进程 + 渲染进程内存。**游戏崩溃/黑屏后先看这个文件最后 30 行。**
`renderer mem:` 行显示游戏窗口 JS 堆使用，能看出长时间游玩内存是否持续上涨（OOM 前兆）。

存档备份在：

```
%TRAFFICITY_GAME_DIR%\resources\mod\backups\
```

每 5 分钟把当前 `.sav` 复制一份（带时间戳），保留最近 30 份/存档。
**崩溃丢进度时，从这里把最新的 .sav 复制回存档目录即可。**

## 3. 游戏内调试（进游戏后 Ctrl+Shift+J ×5 打开控制台）

```js
carStutterProbe(10)   // 10 秒卡顿探针：frozen/double-step 百分比
window.fps            // FPS 面板
window.cheat          // 作弊菜单
```

判断卡顿来源：
- `frozen/double-step` 高 → 模拟/渲染不同步
- 都为 0 但 FPS 低 → 纯负载问题（车太多 / worker 不够）

## 4. 崩溃定位（黑屏 / OOM）

1. 看 `mod.log` 末尾有没有 `render-process-gone` / `child-process-gone`。
2. 崩溃转储在 `%APPDATA%\trafficity\Crashpad\reports\*.dmp`，
   用现成脚本解析：
   ```powershell
   python "$env:TRAFFICITY_MINIDUMP_PARSER" <文件.dmp>
   ```
   特征 `0xE0000008` + `KERNELBASE.dll+0xC56CA` + param[0]≈36GB = **提交内存上限崩溃**。
3. 提交内存上限查看：
   ```powershell
   Get-Counter '\Memory\Commit Limit','\Memory\Committed Bytes'
   ```
   当前 33.7GB 上限（32GB 内存 + 系统托管页面文件）。根治 = 加大页面文件
   （见 `docs/PAGEFILE.md`，需管理员 + 重启）。

## 5. 验证 mod 真的生效

```powershell
# 活动 asar 应该是 modded 的 hash（启动器运行期间）
Get-FileHash "$env:TRAFFICITY_GAME_DIR\resources\app.asar"
# 对照：
#   original = 5048583136F67749130673A22312F893A0C0E7A0DD9CF31DA33C7FB3B06E5AD7
#   modded   = 1B6127C5DBA923ED6F74A496C6E097B4BCD5C08880B65C16A74F73466D8D72B2
```

### 5.1 验证视口裁剪真的在工作

进游戏后 Ctrl+Shift+J ×5 打开控制台，看有没有：

```
[TrafficityMod] viewport culling: render=ON(margin 120) worker=ON(x1.5) zones=8@0.5 outerTeleport=off renderResolution1x=off
```

再手动验证：
1. 把相机拉远（缩到最小），车辆应该仍然显示（屏内车多）。
2. 把相机拉近（放大到街道），FPS 应明显上升——因为屏外 ~97% 的车被"路径传送"（跳过寻路/换道/污染），只有屏内几十~几百辆车全模拟。
3. 快速平移地图，边缘偶尔有车"瞬移/跳位"是正常的（屏外车从简模拟），属预期行为。
4. 若屏外车模拟过粗导致问题（车卡住/飞走），把 `workerViewportCulling.marginMult` 调大（如 2.5）或 `enabled=false` 关掉。
5. **屏外车不再堵在窗口边缘**：zone>0 的车忽略路口锁（只沿路径移动），不会再因为拿不到锁而停在第一个路口。
6. **outerTeleport**（默认关）：沙盒/30 级以上可开。相机静止 ≥ `outerStationaryMs` 后，最外圈的车传送回家停车，彻底退出模拟（该区域道路会变空，新出行会重新发车）。

各开关独立：`viewportCulling` 只管"画不画"，`workerViewportCulling` 只管"模拟精不精细"。
想只省渲染、保留全模拟 → 关 worker 侧；想只省模拟、保留全渲染 → 关渲染侧。

## 6. 回滚 / 恢复

| 场景 | 命令 |
|---|---|
| 游戏没关但想回原版 | 关游戏 → `RestoreVanilla.ps1` |
| mod 有问题 | 改 `config.json` 回原值 → `InstallMod.ps1` |
| 彻底卸载 | `RestoreVanilla.ps1` + 删 `resources\app.asar.modded` + 删 `resources\mod` |
| Steam 更新覆盖了 asar | 重跑 `InstallMod.ps1` |

## 7. 给开发者的调试入口

- 构建：`python tools\build_modded_asar.py --verify-only <原版asar> mod\config.json`
- 提取 asar 内文件：`python tools\asar_read.py <app.asar> extract <路径> <输出>`
- JS 分析：`python tools\analyze_js.py <文件.js> grep:<正则>`
- 存档统计：`python tools\save_stats.py <存档.sav>`
- 修改补丁：改 `tools\build_modded_asar.py` 里的 `build_patch_spec()`，再重装

## 8. 编码注意事项（重要，改文件别弄坏）

- `启动优化版.cmd` 必须保持**纯 ASCII**（cmd.exe 按本地代码页读它，中文文件名会找不到）。
  它用通配符 `for %%f in ("%~dp0*.ps1")` 找同目录唯一的 .ps1，与文件名编码无关。
- 所有含中文的 `.ps1`（启动优化版.ps1 + launcher\*.ps1）必须保存为 **UTF-8 带 BOM**，
  否则 Windows PowerShell 5.1 按 ANSI 读 → 中文乱码。
  用 apply_patch 编辑后若丢了 BOM，重跑一次转换：
  ```powershell
  $u = New-Object System.Text.UTF8Encoding($true)
  foreach($f in @("启动优化版.ps1","launcher\InstallMod.ps1","launcher\LaunchModded.ps1","launcher\LaunchVanilla.ps1","launcher\RestoreVanilla.ps1","launcher\IncreasePagefile.ps1")){
    [System.IO.File]::WriteAllText((Join-Path $env:TRAFFICITY_MOD_DIR $f), [System.IO.File]::ReadAllText((Join-Path $env:TRAFFICITY_MOD_DIR $f), [System.Text.Encoding]::UTF8), $u)
  }
  ```
