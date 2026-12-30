## Trafficity OptiFine Mod v2.37.1 — 保存 OOM 根治 + 防 0 车覆盖守卫 + 安全恢复 / Save-OOM & Save-Guard Fix

本版本针对**大型城市保存时 `JSON.stringify` 崩溃（V8 地址笼子耗尽）**、**崩溃瞬间空车数组覆盖存档**、以及**恢复路网可能指错/覆盖错误槽位**三大痛点做了根本性修复。
Fixes save-time OOM (`JSON.stringify` V8 cage exhaustion), prevents empty-car arrays from overwriting live saves, and makes road-network rescue non-destructive.

### 修复详情 / Details

1. **根治保存时 `JSON.stringify` OOM 崩溃 / Root fix for save-time OOM**
   - Crashpad `.dmp` 铁证：`v8-oom-stack = stringify`（`saveGame` 中 `JSON.stringify(o.saveObject)`），`main-cage` 剩余空闲 672MB 但最大连续块仅 8MB，`ran out of reservation`——V8 的 4GB 指针压缩地址笼子被大量 ArrayBuffer/SharedArrayBuffer 缓冲占满且碎片化，拼不出一根巨型连续字符串。
   - 修复：改为**递归分块序列化 → 原生 `Blob` 部件合并（字节存放在 V8 笼子之外）→ 直接作为 HTTP 请求体发送**，彻底不再产生巨型连续字符串。用真实 10MB 存档（1576 万字符 JSON）验证与原版 `JSON.stringify` **逐字节一致**，序列化耗时约 150–300ms（用 `MessageChannel` 按 25ms 时间预算轻量让出，无 `setTimeout` 4ms 钳制延迟）。
   - `maxOldSpaceSizeMb` 保持 `6144`（在 64 位 V8 指针压缩下上限封顶 4GB 旧堆，不会再被 2.4GB 旧配置误伤）。

2. **防"0 辆车"覆盖存档守卫 / 0-car Overwrite Guard**
   - 崩溃时车 worker 卡死/无响应可能返回空车辆数组，原版保存流程会把这份 `cars: []` 写进正式存档（实测发生过 54 级城市被清成 0 辆车）。
   - 修复：手动保存与自动保存共用的保存入口增加写盘前守卫——若收集到 **0 辆车**或 **车流路径数据为空**，直接中止保存并抛出提示，**绝不向服务器发出写盘请求**。

3. **路网恢复不再覆盖原档 & 修正 `last_good.txt` 指针 / Non-destructive roadnet rescue**
   - 后台给多个旧存档做快照不再轮流覆盖 `last_good.txt`，它现在只指向**最近修改的槽位**。
   - 游戏崩溃时会为最近改过的**前 3 个槽位**同时生成后台子线程路网快照，确保当前正在玩的槽位一定被覆盖到。
   - **新 `恢复路网.cmd` / `RestoreRoadnet.ps1` 默认绝不覆盖任何现有存档**：交互式列出快照原槽位与时间供选择，恢复后新建一个 `Rescue_<原槽>_HHmmss` 独立新槽位（不影响你现有存档）。只有显式传 `-Overwrite <槽位名>` 才会覆盖，且覆盖前会先自动备份原文件。

### 安装与升级 / Install & Upgrade
- 要求：Windows 10/11，Steam 正版 Trafficity（AppID `5185750`），Python 3（首次或源码更新构建 asar 用，安装勾选 Add to PATH）。
- 下载下方 **`Trafficity-OptiFine-Mod-v2.37.1.zip`**，解压后双击 `Start-TrafficityMod.cmd`（或 `启动优化版.cmd`）即可自动寻找 Steam 游戏目录、按需构建并启动；退出自动还原原版。
- 快捷键：**F6** 调参面板（「车流优先」提升出行意愿）、**H** 高速刷子、**U** 高速控制台。
- 本压缩包不包含任何游戏本体文件。
