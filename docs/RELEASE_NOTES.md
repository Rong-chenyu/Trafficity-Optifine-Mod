## Trafficity OptiFine Mod v2.36.0 — 首个正式发布 / First Public Release

**Trafficity** 非官方 Forge 式性能优化与体验增强模组。一键通过 Steam 启动优化版，游戏退出后自动还原原版；游戏直接从 Steam 启动始终为纯净原版。
Unofficial Forge-style optimization & QoL mod for **Trafficity** (Steam AppID 5185750). Launch modded via Steam in one click; vanilla is restored automatically on game exit.

### 主要特性 / Highlights
- **自动寻找 Steam 与游戏目录**：支持任意盘符与多 Steam 库，首次自动备份原版 `app.asar.original` 并构建 `app.asar.modded`，后续按构建指纹增量跳过。
  Auto-detects Steam & game folder on any drive/library; builds locally on first run and skips rebuilds when unchanged.
- **卡顿与冻结治理**：维护循环墙钟预算、转弯寻路限时、异步缓冲批量日志、子线程备份快照（主进程零阻塞）。
  Stutter/freeze mitigation via budgeted maintenance loops, time-capped turning BFS, async batched logging and worker-thread snapshots.
- **居民出行意愿增强**：可控腿间额外等待、无车位重睡倍率；内置寻路等待超时看门狗（12s 自动恢复重试），避免居民卡在家里不出门。
  Resident travel willingness controls (extra leg wait & no-destination retry scales) plus a 12s pathfinding-wait watchdog.
- **交通流增强**：真实车道数快速路加速、红绿灯惩罚、拥堵排队重选路、车位满就近改停或回家、死锁/停滞修复。
  Lane-count-aware highway boosts, signal & congestion penalties, full-parking relocation, deadlock repair.
- **高速公路系统 UI**：按 `H` 刷子（整路/单段、撤销、随存档持久化、直推车辆线程提速），按 `U` 打开独立「高速公路控制台」调倍率并实时查看同步状态；按 `F6` 打开综合调参面板。
  Highway brush (H) with whole-road BFS marking, undo and save persistence; dedicated Highway Console (U) and tuning panel (F6).
- **崩溃救急**：自动备份存档 + 子线程路网快照（保留路网建筑、清空可重生车流，绝不自动覆盖 live 存档）。
  Automatic save backups and non-destructive roadnet rescue snapshots.

### 安装与运行 / Installation & Usage
1. **环境要求 / Requirements**：Windows 10/11，Steam 正版 Trafficity（AppID `5185750`），Python 3（首次构建 asar 用，安装时勾选 **Add to PATH**）。
2. 下载下方附件 **`Trafficity-OptiFine-Mod-v2.36.0.zip`**（或直接下载 GitHub 自动打包的 Source code zip），解压到一个文件夹。
3. **双击 `Start-TrafficityMod.cmd`**（或 `启动优化版.cmd`）：自动找 Steam 游戏目录 → 自动配置/构建模组 → 启动游戏。关闭游戏后自动还原原版。
4. 游戏内快捷键：**F6** 综合调参、**H** 高速刷子、**U** 高速控制台。想让居民多出门，点 F6 面板的「车流优先」。
5. 手动还原原版：运行 `powershell -ExecutionPolicy Bypass -File launcher\RestoreVanilla.ps1`（正常退出启动器会自动还原）。

### 已知说明 / Notes
- 本 Release **不包含任何游戏本体文件**（所有补丁均在你本机的原版文件上本地生成）。
  No game binaries are distributed; all patches are built locally from your own game files.
- 详细文档见仓库首页中英文 `README.md`。
