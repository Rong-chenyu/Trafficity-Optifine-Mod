# Trafficity OptiFine Mod

> **English**: A Forge-style performance & QoL mod for the Steam game *Trafficity*. Launch the optimized build with one click; the vanilla game is restored automatically on exit.
>
> **中文**：面向 Steam 游戏《Trafficity》的 Forge 式性能优化与体验增强模组。双击运行优化版，退出自动还原原版。

---

## English

### About

Trafficity OptiFine Mod is an unofficial Forge-inspired mod for *Trafficity* (an Electron + Pixi.js traffic simulator). Rather than modifying `app.asar` in place, it builds a separate patched archive (`app.asar.modded`) from a pristine local copy (`app.asar.original`). A launcher swaps the active archive only for the modded session and restores vanilla when the game exits — launching directly from Steam always gives you the vanilla game.

It targets mid/late-game stutters, deadlocked/frozen traffic, reluctant residents, memory pressure and save/crash issues, and ships with a live tuning panel (F6), a highway brush (H) and a dedicated Highway Console (U).

### Features

**Forge-style launch & auto-restore**
- Double-click a `.cmd` to play the optimized build; launching from Steam always gives vanilla.
- The launcher reads the Steam path from the registry, resolves `libraryfolders.vdf` and `appmanifest_5185750.acf`, and supports any drive / any Steam library.
- Automatically installs/syncs external mod files and rebuilds `app.asar.modded` only when the build-input fingerprint changes (fast skip normally, auto rebuild after source updates).

**Stutter & simulation-freeze mitigation**
- Every maintenance loop (route repair, junction-lock cleanup, stranded-car replanning) runs under wall-clock budgets and iteration caps, so a single frame can no longer freeze the whole city's `gameTime` for seconds.
- Span-tree BFS and candidate scans for random-turn pathfinding are time-boxed, eliminating rare millisecond spikes when traffic is sparse.
- Async buffered batch logging removes the main process's high-frequency synchronous disk writes ("the more it stutters, the more it writes; the more it writes, the more it stutters"); snapshot backups run on a `worker_threads` child thread with zero main-process blocking.
- Viewport culling, render-area scaling and road hardening (no road edits while running, to avoid full-city recompute) are all adjustable from the F6 panel.

**ModernFix-style proactive memory release**
- The renderer's OOM came from off-heap memory (worker V8 heaps + shared memory + textures) that a plain `gc()` can never free. Instead of only waiting for GC, the mod now **actively evicts** car path/route data — the same idea as ModernFix's `release_protochunks`.
- The `car-worker`'s new `optifine-release-paths` handler fully releases parked cars (despawn + path cleared + route emptied); driving cars more than 2x outside the viewport only clear their path (route kept, rebuilt lazily on re-entry); cars inside the viewport or the 2x buffer are skipped; the entity map is cleared when it exceeds 2000; then `gc()` runs inside the worker.
- It does **not** call `releaseAllRoutingSpanPoolObjects()` (that would break active cars' routes), and conservatively skips cars in or near the viewport.
- **Router fix**: the `carWorkers` array is created and exposed as `window.__optifineCarWorkers` before workers are pushed into it, so the renderer can always reach the workers.
- **Triggers**: the renderer releases on a 2-minute cooldown, and on hard GC, periodic checks, or process pressure (`pm`); the main process also triggers release when process memory is under pressure (PM > 3.5GB).
- **Verified in game**: `release-paths sent to 3 workers why=periodic` (no more `skipped`); PM oscillates around 1.4–2.5GB instead of climbing into the crash zone.

**Traffic behavior & resident travel QoL**
- Freeways (≥3 lanes) and secondary freeways (2 lanes) are distinguished by real lane count, with adjustable multipliers.
- Traffic-light penalties, queue-congestion re-routing, park-full → nearest same-category building or home, deadlock and stall repair.
- **Stronger resident travel willingness**: directly controls the "extra wait at home" and "no-parking retry" multipliers (the F6 "Traffic-first" preset zeroes extra wait), combined with rest/stay sliders to genuinely raise how often residents leave home; a built-in pathfinding-wait watchdog prevents lost replies from keeping residents stuck at home forever.

**Highway brush & Highway Console**
- Press `H` to toggle the brush: left-click marks highway, right-click unmarks; supports painting a whole connected route at once (BFS endpoint + direction expansion) or a single segment, with undo (up to 40 steps).
- Press `U` to open the dedicated Highway Console: live highway multiplier, brush radius, mark-boost toggle, one-click push/clear, and a live "marked segments vs segments received by car workers" counter.
- Marks are pushed to car workers as lightweight messages that participate in speed-up without invalidating the whole city's paths; marks are saved with the savegame and re-applied on load.

**Crash rescue & backups**
- Saves are backed up automatically; a child thread generates a `roadnet` snapshot ("keep road network/buildings, clear respawnable traffic") that you can restore manually with `RestoreRoadnet.ps1` after a crash — it never overwrites your live save automatically.

### Quick Start

**Requirements**
- Windows 10 / 11
- Steam version of *Trafficity* (AppID `5185750`)
- Python 3 (only needed for the first build or after source updates; tick **Add to PATH** during install)

**One-click launch**
1. Download or clone this repository.
2. **Double-click `Start-TrafficityMod.cmd`** (or `启动优化版.cmd`).
3. The launcher does everything: locate Steam and the game → back up `app.asar.original` on first run → sync external mod files and build `app.asar.modded` as needed → switch to the optimized build and launch via Steam → restore vanilla automatically when the game exits.

To point at a specific game directory (when auto-detection fails):

```powershell
powershell -ExecutionPolicy Bypass -File launch-modded.ps1 -GameDir "X:\SteamLibrary\steamapps\common\Trafficity"
```

To install/build without launching the game:

```powershell
powershell -ExecutionPolicy Bypass -File launcher\InstallMod.ps1
```

### In-game Controls

| Key | Function |
| --- | --- |
| **F6** | Tuning panel (traffic volume / travel willingness, speed, render culling, road hardening, traffic-light penalty, brush entry) |
| **H** | Highway brush toggle (left-click mark, right-click unmark) |
| **U** | Highway Console window |
| **Space** | Pause/resume (pause first before road edits when road hardening is on) |

Presets:
- **Traffic-first**: rest 3–8s, stay 1–3s, extra wait at home 0%, no-parking retry 15% — residents go out more (for a busy city).
- **Balanced**: close to vanilla pacing (rest 8–25s, stay 2–8s, extra wait 100%).
- **Smoothness-first**: longer rest/stay times, fewer concurrent cars for higher FPS.

### Environment Variables (for tools / QA scripts)

The `tools/` scripts read machine-specific paths from environment variables, so no personal paths are stored in the repository:

| Variable | Purpose |
| --- | --- |
| `TRAFFICITY_GAME_DIR` | Trafficity game folder (contains `Trafficity.exe` and `resources\`) |
| `TRAFFICITY_STEAM_EXE` | Path to `steam.exe` (used by QA scripts to launch the game through Steam) |
| `TRAFFICITY_MOD_DIR` | This repository folder (optional; scripts default to the repo root) |
| `TRAFFICITY_SAVE` | Path to the test save file (`.sav`) |
| `TRAFFICITY_BACKUP_DIR` | Optional local backup folder referenced by docs |
| `TRAFFICITY_MINIDUMP_PARSER` | Optional path to a `parse_minidump.py` helper referenced by docs |

PowerShell example:

```powershell
$env:TRAFFICITY_GAME_DIR = "X:\Steam\steamapps\common\Trafficity"
$env:TRAFFICITY_STEAM_EXE = "X:\Steam\steam.exe"
$env:TRAFFICITY_SAVE = "$env:APPDATA\trafficity\saves\test.sav"
python tools\run_growth_diag.py
```

### Repository Layout

```text
Trafficity_optifinemod/
├── Start-TrafficityMod.cmd      # one-click launcher (pure-ASCII filename)
├── 启动优化版.cmd                # one-click launcher (Chinese filename)
├── launch-modded.ps1            # launcher main script
├── launcher/
│   ├── TrafficityLocator.ps1    # Steam/game locating + install & build logic (UTF-8 BOM)
│   ├── InstallMod.ps1           # install/rebuild the mod only
│   ├── RestoreVanilla.ps1       # manually restore vanilla app.asar
│   └── RestoreRoadnet.ps1       # manually restore a roadnet snapshot save
├── mod/                         # external mod files (read at runtime)
│   ├── main-mod.js              # main process: async batch logging, auto backup, worker-thread roadnet snapshot, memory watchdog
│   ├── renderer-mod.js          # renderer: F6 panel, Highway Console (U), brush (H), GC & perf probes
│   └── config.json              # static config & build parameters
├── tools/                       # Python build & modular patch scripts
│   ├── build_modded_asar.py     # builds a modded asar with SHA256 integrity check
│   └── v233_patch.py / v234_patch.py / v236_patch.py
├── docs/                        # debugging & mechanism analysis docs
└── README.md             # this readme (English & Chinese)
```

### Restore & Uninstall

- **Normal exit**: the launcher copies `app.asar.original` back to `app.asar`.
- **After a forced close or abnormal exit**: run the launcher once more and it cleans up; or run manually:
  `powershell -ExecutionPolicy Bypass -File launcher\RestoreVanilla.ps1`
- **Full uninstall**: restore vanilla, then delete the `mod` directory, `app.asar.modded` and `app.asar.original` under the game's `resources`, or verify game files in Steam.

### Disclaimer

- Unofficial community work, not affiliated with the developers of *Trafficity*.
- This repository contains **no game files** (no `.asar`, no saves, no unpacked game code). All patches are built locally on your own vanilla files.
- Keep a save backup before use (the mod also backs up automatically to the game's `resources\mod\backups\`). Use at your own risk.

---

## 中文

### 项目简介

Trafficity OptiFine Mod 是一个非官方的 Forge 式模组：它在**不破坏原始游戏文件**的前提下，于本地用原版副本构建一份打过补丁的 `app.asar.modded`，由启动器临时切换并通过 Steam 启动游戏，游戏退出后自动还原 `app.asar.original`。所以从 Steam 直接启动始终是纯净原版，双击脚本启动才是优化版。

模组针对中后期大城市常见的**周期性卡顿、车辆堵死不动、居民不出门、内存压力与保存/黑屏崩溃**做了专项治理，并内置实时调参面板（F6）、高速公路刷子（H）和高速公路控制台（U）。

### 核心特性

**Forge 式一键运行与自动还原**
- 双击 `.cmd` 即玩优化版；Steam 直接启动始终为原版。
- 启动器自动从注册表读取 Steam 路径、解析 `libraryfolders.vdf` 和 `appmanifest_5185750.acf`，支持游戏装在任意盘符/任意 Steam 库。
- 自动安装/同步外部模组文件，并按构建输入指纹判断是否需要重新构建 `app.asar.modded`（平时快速跳过，源码更新后自动重建）。

**流畅度与卡顿治理**
- 所有维护循环（路线修复、路口锁清理、搁浅车重规划）带墙钟预算与次数上限，杜绝单帧十几秒卡死全城 `gameTime`。
- 随机转弯寻路的跨度树 BFS 与候选扫描限时，消除车少时偶发的毫秒级大尖峰。
- 异步缓冲批量日志，消除主进程高频同步写盘造成的"越卡越写、越写越卡"；快照备份放到 `worker_threads` 子线程执行，主进程零阻塞。
- 视口裁剪、渲染区缩放、道路硬化（运行中禁修路防全城重算）等策略均在 F6 可调。

**ModernFix 式主动内存释放**
- 渲染进程 OOM 的根源是堆外内存（worker V8 堆 + 共享内存 + 纹理），普通 `gc()` 永远释放不了。本模组不再只等 GC，而是**主动驱逐**车辆 path/route 数据——与 ModernFix 的 `release_protochunks` 同一思路。
- car-worker 新增 `optifine-release-paths` 处理：停靠车完整释放（despawn + 清 path + route 清空）；视口 2 倍外行驶车只清 path（保留 route，重新进入时惰性重建）；视口内及 2 倍缓冲内跳过；实体 Map 超 2000 清空；随后在 worker 内 `gc()`。
- 不调用 `releaseAllRoutingSpanPoolObjects()`（会破坏活跃车 route），视口内/附近车保守跳过。
- **Router 暴露修复**：先创建并暴露 `window.__optifineCarWorkers` 数组，再把 worker 陆续 push 进同一数组，渲染进程总能找到 worker。
- **触发**：renderer 2 分钟冷却，硬 GC / 周期 / 进程压力（`pm`）时；主进程在进程内存有压力（PM > 3.5GB）时也触发释放。
- **真机验证**：`release-paths sent to 3 workers why=periodic`（不再 `skipped`），PM 在 1.4–2.5GB 间波动，不再冲向崩溃区。

**交通流与出行体验**
- 按真实车道数区分快速路（≥3 车道）与次快速（2 车道），倍率可调。
- 红绿灯惩罚、排队拥堵惩罚重选路、车位满就近改停或回家、死锁与停滞修复。
- **居民出行意愿增强**：直接控制"额外在家等待"和"无车位重试"倍率（F6「车流优先」预设自动把额外等待清零），配合休息/停留滑条真实提升出门频率；内置寻路等待超时看门狗，避免回复丢失导致居民永远窝在家里。

**高速公路刷子 & 控制台 UI**
- 按 `H` 开关刷子：左键标记高速、右键取消；支持**整条连通路一次刷通**（BFS 端点+方向扩展）或**只刷单段**，支持**撤销**（最多 40 步）。
- 按 `U` 打开独立「高速公路控制台」：实时调高速倍率、刷子半径、开关标记提速、一键推送/清除，实时显示"已标记段数 vs 车辆线程已收到段数"。
- 标记以轻量消息直接下发给车辆 worker 参与提速，不触发全城路径失效；标记随存档保存，读档后自动恢复并重新下发。

**崩溃救急与备份**
- 自动备份存档；子线程生成"保留路网/建筑、清空可重生车流"的 `roadnet` 快照，崩溃后可用 `RestoreRoadnet.ps1` 手动救回路网（**绝不自动覆盖你的 live 存档**）。

### 快速开始

**环境要求**
- Windows 10 / 11
- Steam 正版《Trafficity》（AppID `5185750`）
- Python 3（首次构建或源码更新构建 asar 时需要；安装时勾选 **Add to PATH**）

**一键运行**
1. 下载或克隆本仓库到本地。
2. **双击 `Start-TrafficityMod.cmd`**（或 `启动优化版.cmd`）。
3. 启动器自动完成：寻找 Steam 与游戏目录 → 首次备份 `app.asar.original` → 同步外部模组文件并按需构建 `app.asar.modded` → 切换优化版并调用 Steam 启动 → 关闭游戏后自动还原原版。

手动指定游戏目录（当自动查找失败时）：

```powershell
powershell -ExecutionPolicy Bypass -File launch-modded.ps1 -GameDir "X:\SteamLibrary\steamapps\common\Trafficity"
```

只安装/构建而不启动游戏：

```powershell
powershell -ExecutionPolicy Bypass -File launcher\InstallMod.ps1
```

### 游戏内快捷键

| 快捷键 | 功能 |
| --- | --- |
| **F6** | 综合调参面板（交通量/出行意愿、速度、渲染裁剪、道路硬化、红绿灯惩罚、刷子入口） |
| **H** | 高速公路刷子开关（左键标记高速，右键取消） |
| **U** | 高速公路控制台独立窗口 |
| **空格** | 暂停/继续游戏（道路硬化开启时需先暂停再修路） |

预设说明：

- **车流优先**：在家休息 3–8s、停留 1–3s、额外在家等待 0%、无车位重试 15%，居民更愿意出门（适合追求车流繁华度）。
- **平衡**：接近原版节奏（在家 8–25s、停留 2–8s、额外等待 100%）。
- **流畅优先**：拉长休息与停留时间，减少同时在途车辆数换取帧率。

### 环境变量（tools / QA 脚本用）

`tools/` 下的脚本通过环境变量读取本机路径，仓库里不保存个人路径：

| 变量 | 用途 |
| --- | --- |
| `TRAFFICITY_GAME_DIR` | Trafficity 游戏目录（含 `Trafficity.exe` 和 `resources\`） |
| `TRAFFICITY_STEAM_EXE` | `steam.exe` 路径（QA 脚本通过 Steam 启动游戏用） |
| `TRAFFICITY_MOD_DIR` | 本仓库目录（可选；脚本默认取仓库根目录） |
| `TRAFFICITY_SAVE` | 测试存档（`.sav`）路径 |
| `TRAFFICITY_BACKUP_DIR` | 文档中提到的本地备份目录（可选） |
| `TRAFFICITY_MINIDUMP_PARSER` | 文档中提到的 `parse_minidump.py` 路径（可选） |

PowerShell 示例：

```powershell
$env:TRAFFICITY_GAME_DIR = "X:\Steam\steamapps\common\Trafficity"
$env:TRAFFICITY_STEAM_EXE = "X:\Steam\steam.exe"
$env:TRAFFICITY_SAVE = "$env:APPDATA\trafficity\saves\test.sav"
python tools\run_growth_diag.py
```

### 目录结构

```text
Trafficity_optifinemod/
├── Start-TrafficityMod.cmd      # 一键启动优化版（纯 ASCII 文件名）
├── 启动优化版.cmd                # 一键启动优化版（中文文件名）
├── launch-modded.ps1            # 启动器主脚本
├── launcher/
│   ├── TrafficityLocator.ps1    # Steam/游戏定位 + 安装与构建逻辑（UTF-8 BOM）
│   ├── InstallMod.ps1           # 仅安装/重建模组
│   ├── RestoreVanilla.ps1       # 手动还原原版 app.asar
│   └── RestoreRoadnet.ps1       # 手动恢复路网快照存档
├── mod/                         # 外部模组文件（运行时直接读取）
│   ├── main-mod.js              # 主进程：异步批量日志、自动备份、子线程路网快照、内存看门狗
│   ├── renderer-mod.js          # 渲染进程：F6 面板、高速控制台(U)、刷子(H)、GC 与性能探针
│   └── config.json              # 静态配置与构建参数
├── tools/                       # Python 构建与模块化补丁脚本
│   ├── build_modded_asar.py     # 生成带 SHA256 完整性校验的 modded asar
│   └── v233_patch.py / v234_patch.py / v236_patch.py
├── docs/                        # 调试与机制分析文档
└── README.md             # 本说明（中英文）
```

### 回滚与卸载

- **正常退出**：启动器自动把 `app.asar.original` 复制回 `app.asar`。
- **强制关窗或异常退出后**：再运行一次启动器会自动处理残留；也可手动运行：
  `powershell -ExecutionPolicy Bypass -File launcher\RestoreVanilla.ps1`
- **彻底卸载**：还原原版后，删除游戏 `resources` 下的 `mod` 目录、`app.asar.modded`、`app.asar.original`，或在 Steam 中验证游戏文件完整性。

### 免责声明

- 非官方社区作品，与 Trafficity 开发商无任何关联。
- 本仓库**不包含任何游戏本体文件**（不分发 `.asar`、存档或解包后的游戏代码）。所有补丁均在你自己电脑的原版文件上本地构建生成。
- 使用前建议自行保留存档备份（模组也会自动备份到游戏 `resources\mod\backups\`）。使用风险自负。
