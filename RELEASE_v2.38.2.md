# Trafficity OptiFine Mod v2.38.2

## 中文更新内容

**1. 加宽车流跨度（车流优先下更多车）**
- 「车流优先」预设更密：在家休息 1–4 秒、目的地停留 1–2 秒，路上车明显变多。
- 「流畅优先」预设更稀：在家休息 120–360 秒，几乎无车、最省内存。
- F6 面板滑杆范围放宽（休息 0–600/0–1200，停留 0–120/0–240），可调出更大跨度。

**2. 路口死锁更快救援**
- 死锁判定阈值 20000ms → 12000ms，卡在路口的车更快被传送回家。
- 重新寻路更早触发（18s），拥堵惩罚更强（x7）。

**3. 进程级内存看门狗（根治保存/渲染 OOM）**
- 主进程现在直接读渲染进程的「工作集内存」（WorkingSet），不再只看 JS 堆。
- 内存攀升时按 0–3 级节流；紧急态只临时强制「外圈传送回家」20 秒，之后自动恢复玩家自己的开关，不再永久劫持。
- 路网快照改为串行（同一时刻只跑 1 个 worker），避免页文件抖动和 OOM。
- 退出/保存扫描不再一次性复制 12 个文件，避免保存即崩溃。

## English

**1. Wider traffic span (more cars under Car-Flow priority)**
- "Car-Flow" preset is denser: rest at home 1–4s, wait at destination 1–2s → noticeably more cars on the road.
- "Smooth-Flow" preset is sparser: rest 120–360s → almost no cars, lowest memory.
- F6 slider ranges widened (rest 0–600/0–1200, wait 0–120/0–240) for an even larger span.

**2. Faster intersection deadlock rescue**
- Deadlock threshold 20000ms → 12000ms; stuck cars are teleported home sooner.
- Reroute triggers earlier (18s); congestion penalty stronger (x7).

**3. Process-level memory watchdog (root-fixes save/render OOM)**
- The main process now reads the renderer's actual WorkingSet memory, not just the JS heap.
- Throttling escalates 0–3 as memory climbs; emergency only forces outer-teleport for 20s, then restores the player's own toggle — no more permanent hijack.
- Roadnet snapshots are now serialized (one worker at a time) to avoid pagefile thrash and OOM.
- Save/exit scans no longer copy 12 files at once, fixing save-then-crash.

---
Install: run the launcher cmd (auto-detects Steam Trafficity) or `launcher/InstallMod.ps1` to rebuild app.asar.modded.
