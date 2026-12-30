# 视口裁剪（Viewport Culling）技术文档

> 2026-12-27 实现。目标：消除"车多时一顿一顿"。方案：**只渲染视口内 + 视口外车辆"路径传送"**。

## 1. 为什么卡（逆向结论）

Trafficity 用 **Web Worker + SharedArrayBuffer** 并行模拟车辆：

```
主线程 n7() 每帧:
  carRenderSnapshot.capture(...)      // 拷贝全部车辆位置（O(N)，快）
  for each carWorker: postMessage("frame")
  然后主线程被阻塞，等所有 worker 回 "done"
  → 全部完成后 canStartNextFrame=true，才允许下一帧
```

**帧率 = 最慢 worker 的模拟耗时。** 3868 辆车分到 4 个 worker，每个 worker 每帧要：

1. 路由修复（仅世界版本变化时）
2. junction 锁覆盖检查
3. 搁浅路径修复
4. 停车处理
5. 速度/拥堵更新
6. 行程时间上报（每 6 帧）
7. **寻路循环**（换道检查 `runLaneSwitchingPeriodicCheck` + `updatePathingForCar`）← 贵
8. 调试车道标志（默认关）
9. 一致性检查（默认关）
10. **移动循环**（污染/噪音沉积 + 沿路径走）← 贵

主线程 `getSimDeltaMS` 把单帧模拟 dt 封顶在 **33.3ms**（`1000/30`），所以 worker 慢时
游戏不是跳帧而是**慢动作 + 低 FPS** → 就是用户看到的"顿和顿之间不丝滑"。

**结论**：必须砍 worker 每帧模拟量。视口外 ~97% 的车不需要精细模拟。

## 2. 设计

### 2.1 共享视口缓冲（SharedArrayBuffer，8 个 float）

主线程 `n7()` 每帧写入：

```
[0]=cameraX  [1]=cameraY  [2]=halfW  [3]=halfH  [4]=enabled(0/1)
```

其中 `halfW = screen.width/(2*zoom) * marginMult`（marginMult 默认 1.5），
即 worker 的"全模拟区"是视口的 1.5 倍，避免车在屏幕边缘"弹入"。

创建：`nk().viewportBuffer = new Float32Array(new SharedArrayBuffer(8*4))`
传入：init 消息 `viewportBuffer: nk().viewportBuffer.buffer`

### 2.2 渲染侧裁剪（Router.js `syncCarGraphicsFromMetadata` = `em`）

每帧只把**视口内**（+margin 120 世界单位）的车辆精灵写进 ParticleContainer：

```js
// 注入后的 em() 逻辑
let _m=window.__TRAFFICITY_MOD_CFG__||null, _en=_m&&_m.cullEnabled?1:0, ...;
if(_en){ 计算 _cx/_cy/_hw/_hh = 相机中心 + 视口半宽高 + margin }
for(所有车){
  if(_en && (x<_cx-_hw||x>_cx+_hw||y<_cy-_hh||y>_cy+_hh)) continue;  // 屏外不画
  ...更新精灵...
}
```

ParticleContainer 的 `el()/ed()` 本来就按 count 截断数组，跳过屏外车后容器自动变短，
无需额外清理。

### 2.3 Worker 侧裁剪（car-worker.js `ty()`）

每帧读视口缓冲，然后：

1. **寻路循环**：zone>0 的车 `continue`（跳过换道 + `updatePathingForCar`）。
2. **移动循环**：zone>0 的车跳过污染/噪音沉积（`addPollution`/`deposit*NoiseFromCar`），
   但仍沿路径移动（这就是"路径传送"——车还在动，只是不做精细逻辑）。
3. **路口锁**：zone>0 的车用 `_e6r`（忽略 `lockLevel` 检查）——不会因为拿不到路口锁
   而停在第一个路口（**这是"堵在窗口边缘"的修复**）。

### 2.4 区带 LOD（v2.1 新增）

主线程把区带配置写进共享缓冲（16 个 float）：

```
[0]=cameraX [1]=cameraY [2]=baseHalfW [3]=baseHalfH [4]=enabled
[5]=zoneCount(8) [6]=zoneStep(0.5) [7]=outerEnabled [8]=marginMult(1.5)
[9]=camVX [10]=camVY（相机速度，平滑） [11]=lookaheadMs(400)
[12]=stationaryMs（相机静止时长） [13]=outerStationaryMs(60000)
```

Worker 每帧算每辆车所在区带：

```
zone 0        = 视口 × marginMult      → 全模拟 + 渲染
zone 1..N     = 每 zoneStep 一档        → 只沿路径移动（路径传送，无寻路/换道/停车锁/污染）
zone > N      = 最外圈                  → 若 outerTeleport 开且相机静止 ≥ outerStationaryMs，
                                          传送回家停车，彻底退出模拟（不渲染）
```

**相机速度预判**：主线程每帧算相机速度并平滑写入缓冲，worker 把区带中心前移
`速度 × lookaheadMs`，让"前方"的车提前进入全模拟区，为渲染做准备。

**outerTeleport**（默认关）：针对 30 级以上 / 沙盒模式（不需要满意度、只需要出行）。
开启后，最外圈的车在相机静止一段时间后被传送回家停车（复用游戏原生 `tt()` 传送回家逻辑，
安全、不破坏存档）。该区域道路会变空，新的出行会重新发车。

```js
// ty() 开头
let _v=_vp,_en=0,_cx=0,_cy=0,_hw=1e9,_hh=1e9;
if(_v){_en=_v[4]?1:0;_cx=_v[0];_cy=_v[1];_hw=_v[2];_hh=_v[3]}
let _near=(x,y)=>x>=_cx-_hw&&x<=_cx+_hw&&y>=_cy-_hh&&y<=_cy+_hh;

// 寻路循环
if(_en&&!_near(ek.getCarX(n.residentId),ek.getCarY(n.residentId)))continue;

// 移动循环的污染/噪音块
if(!_en||_near(o,a)){ ...addPollution + 3个噪音沉积... }
```

**为什么安全**：
- 车的位置仍在 SAB 里持续更新 → 存档不坏、回屏不跳。
- 每辆车都包在 try/catch 里，出错只传送该车回家（游戏原生容错）。
- 速度/拥堵更新没被跳过 → 屏外车仍会为前方拥堵减速，不会穿车。

## 3. 补丁清单（tools/build_modded_asar.py）

| 文件 | 补丁 | 作用 |
|---|---|---|
| Router.js | 创建 `nk().viewportBuffer` | 共享缓冲 |
| Router.js | init 消息加 `viewportBuffer` | 传给 worker |
| Router.js | `n7()` 每帧写相机/视口 | 喂数据 |
| Router.js | `em()` 渲染裁剪 | 只画屏内 |
| Router.js | `getPreferredPixiResolution` 可选 1x | 高 DPI GPU 减负 |
| car-worker.js | 模块级 `_vp=null` | 声明 |
| car-worker.js | init 读 `viewportBuffer` | 接缓冲 |
| car-worker.js | `ty()` 读视口 + `_near()` | 每帧视口 |
| car-worker.js | 寻路循环跳过屏外车 | 省最大头 |
| car-worker.js | 移动循环跳过屏外污染/噪音 | 省第二大头 |

## 4. 调参

```jsonc
"viewportCulling": { "enabled": true, "margin": 120 },
"workerViewportCulling": { "enabled": true, "marginMult": 1.5 },
"renderer": { "resolution1x": false }
```

- **屏外车偶尔跳位/卡住** → `workerViewportCulling.marginMult` 调大（2~3），或关掉 worker 侧。
- **屏幕边缘车弹入太明显** → `viewportCulling.margin` 调大（200+）。
- **GPU 是瓶颈（FPS 低但 worker 不慢）** → `renderer.resolution1x: true`（画面略糊，GPU 省 4 倍）。
- **想回原版行为** → 两个 enabled 都改 false。

## 5. 预期收益

- 主线程不再被 3868 辆车的精细模拟拖住 → 帧率从 ~20-30 提到可稳定 60+。
- 渲染侧每帧只更新视口内精灵（几十~几百个），替代全量 3868 个。
- 存档/玩法不变：车还是在路上跑，只是"看不见的地方从简"。

## 6. 后续可做（未实现）

- **屏外车粗步进**：每 K 帧才移动一次屏外车（K×dt），进一步省移动循环（当前移动循环仍对全部车走路径）。
- **按距离 LOD 模拟**：离相机越远，模拟越粗（圆形半径而非矩形视口）。
- **屏外车跳过 `markWaitForCycleHeadAwaitingPathfinding` 等元数据更新**（当前保留，保守）。
