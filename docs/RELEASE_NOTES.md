## Trafficity OptiFine Mod v2.36.1 — OOM 崩溃修复与稳定性补丁 / OOM & Crash-Rescue Fix Release

本版本修复了移动视角/缩放时偶发 OOM 黑屏崩溃、崩溃救急快照子线程报错，以及 F6 面板文案优化和启动器构建误报问题。
This hotfix release addresses renderer OOM crashes during camera movement/zoom, fixes the background crash-rescue snapshot worker, polishes F6 UI labels, and fixes a false-positive build-failure report in the launcher.

### 修复内容 / Fixes & Improvements
1. **修复移动视角时 OOM 崩溃（根本原因） / Fix renderer OOM on camera move**
   - 根因：机器物理内存与页面文件充裕（32GB 内存大量空闲、页面文件峰值极低），但 V8 引擎堆上限被设为 `--max-old-space-size=2048`（JS 堆上限约 2.4GB）。大城市常态堆基线已达 1.4–1.7GB，移动视角触发道路/场景图形瞬时分配时撞破人为上限，导致 V8 主动终止渲染进程（`render-process-gone: oom`）。
   - 修复：将 `maxOldSpaceSizeMb` 从 `2048` 提高到 **`6144`（6GB）**，并把对应启动参数重新写入 `app.asar.modded`。
   - Root cause: V8's own heap cap (`max-old-space-size=2048` -> ~2.4GB limit) was killing the renderer even with 24GB+ virtual memory free. Raised to 6144MB (6GB) so large cities have headroom during camera-move graphic spikes.
2. **修复崩溃救急路网快照子线程报错 / Fix roadnet rescue snapshot worker**
   - 修复 `worker_threads` 子线程模板内换行转义导致的 `SyntaxError: Invalid or unexpected token`（改用 `String.fromCharCode(10)`，已用真实 10MB 存档端到端验证：车流清空、路网保留、`last_good.txt` 格式正确）。
   - 日志改为**子线程真正写完文件后才报成功**，不再提前谎报快照已保存。
3. **F6 面板文案优化 / Clearer Chinese UI labels**
   - 「腿间额外等待」→「额外在家等待」，「无车位重睡倍率」→「无车位重试等待」，并补充白话说明与「在家最久/停留最久」命名。
4. **启动器健壮性 / Launcher robustness**
   - 修复 PowerShell 函数把 Python stdout 混入返回值导致"构建成功被误判为失败"的 bug；Python 构建输出保存到游戏 `resources/mod/logs/build-last.log`，失败时直接打印真实错误末尾。
   - 绝不自动覆盖已有原版基准 `app.asar.original`；所有中文 PowerShell 脚本带 UTF-8 BOM，`.cmd` 纯 ASCII。

### 安装与升级 / How to install or upgrade
1. 确保游戏未运行，安装 **Python 3**（首次构建 asar 时需要，安装勾选 **Add to PATH**）。
2. 下载下方附件 **`Trafficity-OptiFine-Mod-v2.36.1.zip`**，解压后**双击 `Start-TrafficityMod.cmd`**（或 `启动优化版.cmd`）即可自动寻找 Steam 游戏目录、按需重建并启动优化版；退出游戏自动还原原版。
   - 之前用过旧版的玩家：直接用本新版压缩包解压运行一次即可，它会自动检测源码变更并重建新版 `app.asar.modded`。
3. 快捷键：**F6** 调参面板（「车流优先」提升出行意愿）、**H** 高速刷子、**U** 高速控制台。
4. 本压缩包不含任何游戏本体文件；所有补丁均在你本机原版 `app.asar.original` 上本地构建。
