# patches/ 补丁定义

每个补丁 = 一对文本文件：
- `pX_old.txt` — 原字符串（必须全局唯一）
- `pX_new.txt` — 新字符串

用法：
```powershell
# 先验证 old 唯一性
python tools/analyze_js.py _extract\car-worker.js count:<old内容>

# 打补丁
python tools/asar_patch.py "<app.asar>" "dist/car-worker.bc2585ab.js" patches\pX_old.txt patches\pX_new.txt
Copy-Item "<app.asar>.patched" "<app.asar>" -Force
```

## 已归档补丁（参考）

| 补丁 | old | new | 目标文件 |
|---|---|---|---|
| pB1 死锁检查间隔 | `eD=1,eF=1024` | `eD=5,eF=1024` | car-worker.js |
| pB2 停车传送帧数 | `eu=28,eh=250,ep=5e3` | `eu=28,eh=120,ep=5e3` | car-worker.js |
| pB3 休息时长 | `let i=8,r=25,o=2,a=8` | `let i=20,r=60,o=2,a=8` | car-worker.js |
| pD 休息/停留 | `let i=20,r=60,o=2,a=8` | `let i=40,r=120,o=4,a=16` | car-worker.js |
| pE 堆上限 | （main.js 注入块） | `--max-old-space-size=12288` | electron/main.js |

> 注意：补丁是**累积**的，pD 的 old 依赖 pB3 已应用。新补丁必须基于当前 asar 状态。
