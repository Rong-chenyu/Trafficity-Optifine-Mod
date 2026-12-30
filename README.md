# Trafficity OptiFine Mod（优化版模组）

> **中文**：面向 Steam 游戏《Trafficity》的 Forge 式性能优化与体验增强模组。双击运行优化版，退出自动还原原版。
>
> **English**: A Forge-style optimization & QoL mod for the Steam game *Trafficity*. One-click modded launch via Steam; automatically restores vanilla on game exit.

---

## 一、项目简介 / About

**中文版**

Trafficity OptiFine Mod 是一个非官方的 Forge 式模组：它在**不破坏原始游戏文件**的前提下，于本地用原版副本构建一份打过补丁的 `app.asar.modded`，由启动器临时切换并通过 Steam 启动游戏，游戏退出后自动还原 `app.asar.original`。所以从 Steam 直接启动始终是纯净原版，双击脚本启动才是优化版。

模组针对中后期大城市常见的**周期性卡顿、车辆堵死不动、居民不出门、内存压力与保存/黑屏崩溃**做了专项治理，并内置实时调参面板（F6）、高速公路刷子（H）和高速公路控制台（U）。

**English Version**

Trafficity OptiFine Mod is an unofficial Forge-inspired mod for *Trafficity* (an Electron + Pixi.js traffic simulator). Rather than modifying `app.asar` in place, it builds a separate patched archive (`app.asar.modded`) from a pristine local copy (`app.asar.original`). A launcher swaps the active archive only for the modded session and restores vanilla when the game exits — launching directly from Steam always gives you the vanilla game.

It targets mid/late-game stutters, deadlocked/frozen traffic, reluctant residents, memory pressure and save/crash issues, and ships with a live tuning panel (F6), a highway brush (H) and a dedicated Highway Console (U).

---

## 二、核心特性 / Features

- **Forge 式一键运行与自动还原 / Forge-style launch & auto-restore**
  - 双击 `.cmd` 即玩优化版；Steam 直接启动始终为原版。
  - 启动器自动从注册表读取 Steam 路径、解析 `libraryfolders.vdf` 和 `appmanifest_5185750.acf`，支持游戏装在任意盘符/任意 Steam 库。
  - 自动安装/同步外部模组文件，并按构建输入指纹判断是否需要重新构建 `app.asar.modded`（平时快速跳过，源码更新后自动重建）。
- **流畅度与卡顿治理 / Stutter & simulation-freeze mitigation**
  - 所有维护循环（路线修复、路口锁清理、搁浅车重规划）带墙钟预算与次数上限，杜绝单帧十几秒卡死全城 `gameTime`。
  - 随机转弯寻路的跨度树 BFS 与候选扫描限时，消除车少时偶发的毫秒级大尖峰。
  - 异步缓冲批量日志，消除主进程高频同步写盘造成的"越卡越写、越写越卡"；快照备份放到 `worker_threads` 子线程执行，主进程零阻塞。
  - 视口裁剪、渲染区缩放、道路硬化（运行中禁修路防全城重算）等策略均在 F6 可调。
- **交通流与出行体验 / Traffic behavior & resident travel QoL**
  - 按真实车道数区分快速路（≥3 车道）与次快速（2 车道），倍率可调。
  - 红绿灯惩罚、排队拥堵惩罚重选路、车位满就近改停或回家、死锁与停滞修复。
  - **居民出行意愿增强**：直接控制"额外在家等待"和"无车位重试"倍率（F6「车流优先」预设自动把额外等待清零），配合休息/停留滑条真实提升出门频率；内置寻路等待超时看门狗，避免回复丢失导致居民永远窝在家里。
- **高速公路刷子 & 控制台 UI / Highway brush & Highway Console**
  - 按 `H` 开关刷子：左键标记高速、右键取消；支持**整条连通路一次刷通**（BFS 端点+方向扩展）或**只刷单段**，支持**撤销**（最多 40 步）。
  - 按 `U` 打开独立「高速公路控制台」：实时调高速倍率、刷子半径、开关标记提速、一键推送/清除，实时显示"已标记段数 vs 车辆线程已收到段数"。
  - 标记以轻量消息直接下发给车辆 worker 参与提速，不触发全城路径失效；标记随存档保存，读档后自动恢复并重新下发。
- **崩溃救急与备份 / Crash rescue & backups**
  - 自动备份存档；子线程生成"保留路网/建筑、清空可重生车流"的 `roadnet` 快照，崩溃后可用 `RestoreRoadnet.ps1` 手动救回路网（**绝不自动覆盖你的 live 存档**）。

---

## 三、快速开始 / Quick Start

### 环境要求 / Requirements

- Windows 10 / 11
- Steam 正版《Trafficity》（AppID `5185750`）
- Python 3（首次构建或源码更新构建 asar 时需要；安装时勾选 **Add to PATH**）

### 一键运行 / One-click launch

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

---

## 四、游戏内快捷键 / In-game Controls

| 快捷键 / Key | 功能 / Function |
| --- | --- |
| **F6** | 综合调参面板（交通量/出行意愿、速度、渲染裁剪、道路硬化、红绿灯惩罚、刷子入口） |
| **H** | 高速公路刷子开关（左键标记高速，右键取消） |
| **U** | 高速公路控制台独立窗口 |
| **空格** | 暂停/继续游戏（道路硬化开启时需先暂停再修路） |

预设说明 / Presets：

- **车流优先**：在家休息 3–8s、停留 1–3s、额外在家等待 0%、无车位重试 15%，居民更愿意出门（适合追求车流繁华度）。
- **平衡**：接近原版节奏（在家 8–25s、停留 2–8s、额外等待 100%）。
- **流畅优先**：拉长休息与停留时间，减少同时在途车辆数换取帧率。

---

## 五、目录结构 / Repository Layout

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
└── README_GITHUB.md             # 本说明（中英文）
```

---

## 六、回滚与卸载 / Restore & Uninstall

- **正常退出**：启动器自动把 `app.asar.original` 复制回 `app.asar`。
- **强制关窗或异常退出后**：再运行一次启动器会自动处理残留；也可手动运行：
  `powershell -ExecutionPolicy Bypass -File launcher\RestoreVanilla.ps1`
- **彻底卸载**：还原原版后，删除游戏 `resources` 下的 `mod` 目录、`app.asar.modded`、`app.asar.original`，或在 Steam 中验证游戏文件完整性。

---

## 七、免责声明 / Disclaimer

- 非官方社区作品，与 Trafficity 开发商无任何关联。
- 本仓库**不包含任何游戏本体文件**（不分发 `.asar`、存档或解包后的游戏代码）。所有补丁均在你自己电脑的原版文件上本地构建生成。
- 使用前建议自行保留存档备份（模组也会自动备份到游戏 `resources\mod\backups\`）。使用风险自负。

---

## GitHub「About」简介（可直接粘贴到仓库右上角 About）

**中文：**
Trafficity 非官方 Forge 式优化模组：自动寻找 Steam 游戏目录一键构建/安装，双击即玩优化版、退出自动还原原版。治理周期性卡顿、车堵死与保存崩溃，增强居民出行意愿，附 F6 实时调参、高速刷子(H)与高速控制台(U)。

**English:**
Unofficial Forge-style optimization mod for Trafficity: auto-detects Steam & game folder, builds & installs locally, launches modded in one click and restores vanilla on exit. Reduces stutters, traffic deadlocks and save crashes, boosts resident travel willingness, and adds an F6 tuning panel, highway brush (H) and Highway Console (U).
