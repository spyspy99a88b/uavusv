# 艇机协同反潜任务推演与效能评估原型软件交接文档

> 最后更新：2026-06-14  
> 工作区：`C:\Users\孙培源\Documents\无人机仿真`  
> 权威顺序：实际代码 > 本文档 > 历史聊天  
> 默认前端：`http://127.0.0.1:5173`  
> 默认后端：`http://127.0.0.1:8001`  
> 运行环境：PowerShell 7.6.2，Conda 环境 `asw_sim`

本文档已按当前代码整体重写。旧版本中的“3 艘探潜艇、12/13 架无人机、岸基机默认出动、每艇固定 3 架、最近 180 点航迹”等说明均已废止。

---

## 0. 新对话接手指令

新开 Codex 对话后可直接发送：

```text
请先完整阅读项目根目录 HANDOFF.md，并检查当前工作区实际代码。
这是艇机协同反潜任务推演与效能评估原型软件。
沿用 Python + FastAPI + WebSocket 后端和 Vue 3 + Vite + Leaflet 前端架构。
核心运动、探测、融合、跟踪和攻击逻辑必须留在后端，前端只显示状态帧。
不要删除 SQLite 历史记录，不要回退用户已有修改，所有文本保持 UTF-8。
修改 UI 后执行前端构建和浏览器视觉验证；修改后端后使用 asw_sim Python 做行为验证。
```

接手约束：

- 当前工作区可能包含大量未提交或未跟踪文件；
- 禁止使用 `git reset --hard`、`git checkout --` 回退用户文件；
- 不删除 `data/simulation_records.sqlite3`；
- 不把真实目标位置用于前端任务判定；
- 图标中心、圈圆心、轨迹末端必须始终使用同一平台经纬度；
- 实际代码与本文冲突时，以实际代码为准并同步更新本文。

---

## 1. 项目定位

项目名称：

**艇机协同反潜任务推演与效能评估原型软件**

用途：

- 教学与科研原型演示；
- 水面艇、无人机协同反潜流程验证；
- 声纳、磁探、融合、持续跟踪和攻击占位演示；
- 前后端解耦和统一状态帧验证；
- 任务航迹记录与 PNG 航迹图导出。

所有位置、装备参数、传感器范围和攻击参数均为虚拟仿真数据。

架构边界：

- 后端负责平台运动、传感器、融合、跟踪、任务调度、攻击和评估；
- 前端负责参数输入、WebSocket 状态接收、Leaflet 绘图和结果导出；
- 前端不得自行推进平台或重算任务状态；
- 所有实时信息通过统一 JSON 状态帧输出。

---

## 2. 技术栈与环境

### 后端

- Python 3；
- FastAPI；
- Uvicorn；
- WebSocket；
- SQLite；
- Pydantic。

### 前端

- Vue 3；
- Vite；
- Leaflet；
- Canvas 2D 航迹图导出；
- 原生 CSS 响应式 HUD。

### 本机 Python

系统默认 `python` 可能指向旧 Anaconda Python 3.6，不能用于本项目验证，曾出现：

```text
ModuleNotFoundError: No module named 'dataclasses'
```

项目可用解释器：

```text
C:\Users\孙培源\AppData\Local\conda\conda\envs\asw_sim\python.exe
```

后端检查应使用：

```powershell
& 'C:\Users\孙培源\AppData\Local\conda\conda\envs\asw_sim\python.exe' -m compileall backend
```

---

## 3. 启动与端口

### 一键启动

```powershell
.\start_all.bat
```

或：

```powershell
pwsh -ExecutionPolicy Bypass -File .\scripts\start_all.ps1
```

启动脚本会：

1. 检查后端和前端端口；
2. 尝试停止属于本项目的旧服务；
3. 被其他程序占用时自动选择后续端口；
4. 设置实际 `VITE_SIM_WS_URL`；
5. 启动后端、前端并执行健康检查；
6. 打开实际前端地址。

首选端口：

- 前端 `5173`；
- 后端 `8001`。

回退范围：

- 前端 `5173-5182`；
- 后端 `8001-8010`。

终端显示的实际地址才是本次运行地址：

```text
Done. Open http://127.0.0.1:<前端端口>
Backend API: http://127.0.0.1:<后端端口>
WebSocket: ws://127.0.0.1:<后端端口>/ws/simulation
```

### 端口串线注意

本机出现过以下情况：

- `8001` 上仍有旧后端；
- 新后端运行在 `8002` 或 `8003`；
- `5173` 的旧 Vite 仍连接 `8001`；
- 页面 UI 是新代码，但状态帧来自旧后端。

典型现象是 UI 显示“共 2 架”，状态面板却报告“9 待命”。这不是仿真配置错误，而是前后端连接到了不同版本。

排查：

```powershell
Get-NetTCPConnection -State Listen |
  Where-Object LocalPort -In 5173,5174,5175,8001,8002,8003 |
  Select-Object LocalAddress,LocalPort,OwningProcess

Get-CimInstance Win32_Process |
  Where-Object CommandLine -Match 'backend\.main:app|vite' |
  Select-Object ProcessId,ParentProcessId,Name,CommandLine
```

不要将某次测试端口硬编码进源码。

---

## 4. 目录结构

```text
backend/
  main.py
  sim/
    db.py
    cooperative_search.py
    entities.py
    evaluator.py
    fusion.py
    magnetic.py
    motion.py
    scenario.py
    simulation.py
    sonar.py
    submarine.py
    tracker.py
    uav_planner.py
    websocket.py

frontend/
  src/
    App.vue
    components/
      ControlPanel.vue
      MapDisplay.vue
      PlatformLayer.vue
      TrackLayer.vue
      SonarRangeLayer.vue
      SonarContactLayer.vue
      MagneticLayer.vue
      ProbabilityAreaLayer.vue
      MissileLayer.vue
      PhasePanel.vue
      ConfidencePanel.vue
      MetricsPanel.vue
      RecordsPanel.vue
    services/
      recordsApi.js
      simulationSocket.js
      trackExport.js
    styles/
      app.css
  public/assets/icons/

scenarios/
  scenario.json
  templates/
    strait_blockade.json
    breakthrough_encirclement.json

scripts/
  start_all.ps1
  start_backend.ps1
  start_frontend.ps1

data/
  simulation_records.sqlite3

HANDOFF.md
README.md
start_all.bat
```

本轮新增的重要文件：

```text
backend/mission_track_export.py
backend/sim/cooperative_search.py
backend/test_cooperative_search.py
frontend/src/services/trackExport.js
航迹图样例.png
```

---

## 5. 当前默认编组

当前默认架构已改为：

- 2 艘探潜艇；
- 1 艘攻潜艇；
- 1 艘敌方潜艇；
- 4 架舰载无人机；
- 默认不生成岸基无人机。

默认载荷：

| 母艇 | 无人机类型 | 数量 |
| --- | --- | ---: |
| 探潜艇1 | 中型可回收多旋翼无人机 | 2 |
| 探潜艇2 | 小型一次性磁探无人机 | 1 |
| 攻潜艇 | 小型一次性磁探无人机 | 1 |

对应后端实体：

```text
detect_boat_1_uav_1/2 -> medium -> recoverable=true
detect_boat_2_uav_1   -> small  -> recoverable=false
attack_boat_uav_1     -> small  -> recoverable=false
```

实际后端构建验证：

```text
detect_boats=2
attack_boats=1
uavs=4
loadout=[
  ('detect_boat_1', 'medium', True),
  ('detect_boat_1', 'medium', True),
  ('detect_boat_2', 'small', False),
  ('attack_boat', 'small', False)
]
```

UI 中每艘艇的无人机类型和数量可独立修改，数量不再固定为 3。

大型岸基固定翼无人机的参数、代码和 PNG 资源仍保留，但：

- `shore_support_count=0`；
- 当前默认场景不创建岸基机；
- UI 资源统计默认显示“岸基 0 架”。

---

## 6. 场景与坐标

### 海域

中心：

```json
{ "lat": 23.80, "lon": 122.257278 }
```

训练区：

```text
south 23.44
west  121.867278
north 24.16
east  122.647278
```

约 `80 km × 80 km`。整体已向西平移约 40 km，所有平台、网格、封控线和边界保持相对关系。

### 场景一：海峡封控巡逻

模板：

```text
strait_blockade
scenarios/templates/strait_blockade.json
```

当前两艇部署：

- 探潜艇1：`[24000,42000]`；
- 探潜艇2：`[56000,42000]`；
- 巡逻段：`[12000,42000]-[36000,42000]`；
- 巡逻段：`[44000,42000]-[68000,42000]`；
- 攻潜艇：`[40000,54000]`；
- 潜艇：南侧 `x=20000-60000, y=5000-12000` 随机向北。

发现后：

- 根据最后已知位置、速度、航向和信息老化时间生成逃逸区；
- 三艘水面平台先保持横向间隔前往逃逸区后缘集结；
- 全艇到齐后按艇数量划分搜索分区并执行割草机搜索；
- 疑似目标发现艇侧向跟踪，其余艇向预测逃逸方向拦截补盲；
- 目标丢失后生成新代次逃逸区并重新规划艇机任务。

### 场景二：目标突防围捕

模板：

```text
breakthrough_encirclement
scenarios/templates/breakthrough_encirclement.json
```

当前两艇部署：

- 探潜艇1：`[26000,44000]`；
- 探潜艇2：`[54000,44000]`；
- 巡逻段：`[16000,44000]-[36000,44000]`；
- 巡逻段：`[44000,44000]-[64000,44000]`；
- 攻潜艇：`[40000,60000]`；
- 潜艇：`x=30000-50000, y=25000-35000` 向北突防。

场景强调快速接触、逃逸方向拦截、无人机近区确认、持续锯齿跟踪和攻击解。

### 模板接口

```text
GET /api/scenarios
GET /api/scenario?template=strait_blockade
GET /api/scenario?template=breakthrough_encirclement
WS  /ws/simulation?scenarioId=<模板ID>
```

---

## 7. 逃逸区与艇机协同任务

### 7.1 统一任务类型

无人机当前支持：

- `FORWARD_ESCAPE_SEARCH`：前出至逃逸区及目标可能逃逸方向扫掠；
- `FINE_SWEEP`：精细扫掠；
- `SUPPLEMENT_SWEEP`：补测；
- `WIDE_AREA_SUPPORT`：岸基大范围搜索与远程支援；
- `TARGET_CONFIRM`：疑似目标局部确认；
- `TARGET_TRACK`：确认后持续锯齿跟踪；
- `TRACK_RELAY`：岸基机持续监视和通信中继。

普通扫掠使用 `plan_sweep()` 生成带状、网格或扇形路线。

### 7.2 逃逸区

实现：

```text
backend/sim/cooperative_search.py
calculate_escape_area()
```

输入最后已知位置、航向、速度和 `aging_time`。逃逸区中心沿目标航向预测前移，半径由基础误差、目标速度、机动不确定性和信息老化共同增长，置信度随老化衰减。

每次首次发现或失联重获都会增加 `escapeAreaGeneration`。状态帧输出：

```text
escapeArea
escapeAreaGeneration
targetInformationAgeS
cooperativeMode
usvSearchAssignments
```

### 7.3 无人艇分区搜索与协同跟踪

- 三艘水面平台先以横向展开队形前往逃逸区后缘集结点；
- 全艇到达各自集结点后才开始扫掠；
- 按艇数量自动切分互不重叠的横向搜索分区；
- 每艇在所属分区执行割草机航线；
- 航行引导含最小艇间距预测避碰；
- 发现艇执行目标侧向跟踪；
- 其余艇在目标预测逃逸方向前方形成拦截和补盲；
- 信息超时后生成新一代逃逸区并重排艇机航线。

### 7.4 锯齿路线

实现：

```text
backend/sim/uav_planner.py
plan_tracking_zigzag()
```

默认几何：

- 左右横向偏移约 `±480 m`；
- 沿目标估计航向每段前推约 `420 m`；
- 每轮生成 14 个交替航点；
- 路线用目标估计位置和估计航向动态重建。

几何单测示例：

```text
(500,-800)
(-500,-400)
(500,0)
(-500,400)
(500,800)
...
```

即横向符号持续交替，纵向持续前进。

### 7.5 确认与跟踪切换

不能在确潜瞬间、无人机仍远离目标时直接切换低速锯齿，否则会导致无人机长距离低速飞行。

当前逻辑：

1. 无人机先按原任务和巡航速度接近；
2. 系统进入疑似目标确认或持续跟踪阶段；
3. 有目标估计位置；
4. 无人机处于 `TRANSIT_TO_AREA` 或 `TASK_SWEEP`；
5. 优先选择已接近目标的无人机；若尚无近距无人机，则从最大约 `45 km`
   响应范围内调度最近可用无人机执行确认。

疑似接触后无人机切换为 `TARGET_CONFIRM`，并按最新估计位置周期性刷新确认航线。
系统配置最长确认保持窗为 `1500 s`；获得有效磁异常后可提前完成确认并切换
`TARGET_TRACK`。无人机任务切换依据协同任务状态，而不是底层跟踪器的单一布尔值。

### 7.6 持续性

- 到达第一条锯齿路线后进入 `TASK_SWEEP`；
- 锯齿模式使用巡航速度，保证约 1 km 宽航迹在 20 s 步长下仍可见；
- 路线走完时围绕最新目标估计继续生成下一组锯齿；
- `TARGET_CONFIRM`、`TARGET_TRACK` 和 `TRACK_RELAY` 不受普通扫掠工作时限提前终止；
- 可回收机仍受总续航和返航储备约束；
- 一次性机仍可能因续航耗尽进入 `CRASH_USED`；
- 航迹跨起降架次累计，不再在每次出动时清空。

后端三轮行为验证中，可回收机分别完成 12、10、5 个锯齿航段。

### 7.7 航迹起始索引

`UAV` 状态新增：

```text
trackingStartIndex
```

它在无人机真正到达第一条锯齿路线、进入 `TASK_SWEEP` 时记录，用于航迹图局部放大，不包含此前的长距离直线接近段。

---

## 8. 航迹保存与 PNG 导出

### 8.1 使用方法

控制台操作区新增：

```text
保存航迹图
```

有状态帧后按钮可用。可在：

- 仿真运行中；
- 暂停后；
- 仿真结束后；
- 加载历史最终帧后

导出当前累计航迹。

默认文件名：

```text
反潜航迹图_<仿真秒数>s.png
```

### 8.2 导出内容

实现：

```text
frontend/src/services/trackExport.js
```

输出尺寸：

```text
1800 × 1200 PNG
```

包含：

- 探潜艇1完整航迹；
- 探潜艇2完整航迹；
- 攻潜艇完整航迹；
- 目标潜艇真实航迹；
- 所有已产生航迹的无人机；
- 当前平台位置圆点；
- 经纬度网格；
- 仿真时间；
- 生成时间；
- 固定颜色图例；
- 无人机锯齿跟踪局部放大窗。

### 8.6 后端直接导出

实现：

```text
backend/mission_track_export.py
```

该脚本直接运行 `backend.sim.Simulation`，无需启动前端，也不依赖
Matplotlib 或 Pillow。输出：

```text
data/mission_track_export/cooperative_asw_tracks.png
data/mission_track_export/cooperative_asw_tracks.svg
data/mission_track_export/cooperative_asw_summary.json
```

运行命令：

```powershell
& 'C:\Users\孙培源\AppData\Local\conda\conda\envs\asw_sim\python.exe' `
  -m backend.mission_track_export `
  --scenario strait_blockade `
  --seed 20260614
```

后端导出图只绘制平台实际航迹、当前位置、最终逃逸区和图例，不绘制灰色
规划搜索路线。SVG 包含中文标题和任务摘要；PNG 使用标准库直接编码生成。

### 8.3 固定颜色

| 平台 | 颜色 |
| --- | --- |
| 探潜艇1 | 深蓝 `#0284c7` |
| 探潜艇2 | 浅蓝 `#38bdf8` |
| 攻潜艇 | 橙色 `#ea580c` |
| 目标潜艇 | 红色 `#dc2626` |
| 一次性无人机 | 绿色 `#16a34a` |
| 可回收无人机 | 紫色 `#7c3aed` |
| 岸基无人机 | 青绿色 `#0f766e` |

实时地图上的无人机航迹也改为按机型固定颜色，不再使用随状态变化的 `colorStatus` 作为航迹颜色。

### 8.4 自动取景

导出图按实际航迹范围自动取景，不强制包含完整 80 km 海域，以提高轨迹可读性。

全局图仍可能压缩约 1 km 宽的锯齿，因此右侧额外绘制 `TARGET_CONFIRM/TARGET_TRACK` 航段局部放大窗。

### 8.5 样例

项目根目录：

```text
C:\Users\孙培源\Documents\无人机仿真\航迹图样例.png
```

该图由实际浏览器点击“保存航迹图”生成，不是手工绘制。

---

## 9. 航迹数据保留

`PlatformState.snapshot()` 当前最多输出：

```text
最近 1200 个航迹点
```

旧版本的 180 点限制已废止。

目的：

- 保留完整任务航迹；
- 支持锯齿段复盘；
- 支持 PNG 导出；
- 避免每次无人机再次出动时丢失历史航迹。

前端实时地图仍会按 zoom 和最大点数下采样显示，避免 Leaflet 图层过重；PNG 导出直接使用状态帧中的累计轨迹。

---

## 10. 图标、轨迹和探测圈对齐

同一平台必须满足：

```text
平台经纬度
= PNG 图标锚点
= PNG 有色主体中心
= 声纳/无人机/攻击圈圆心
= 航迹最后一点
```

### 图标

`PlatformLayer.vue` 使用 Leaflet 原生 `L.icon`：

```javascript
iconAnchor: [width / 2, height / 2]
```

平台 PNG 已规范化为 `512 × 512` 透明画布，有色主体包围盒中心与画布中心误差不超过 `0.5 px`。

### 探测圈

`SonarRangeLayer.vue` 直接使用：

```javascript
L.latLng(platform.position.lat, platform.position.lon)
```

所有圆使用真实后端物理半径，不做最小视觉半径扩圈。

### 航迹末端

`TrackLayer.vue` 每次绘制都强制将最后一点设为当前平台位置，保证轨迹连接图标中心。

当前轨迹连接几何中心，不是视觉船尾。若以后需要接到旋转后的真实船尾，必须先实现图标旋转和逐图标船尾锚点。

### 层级

- 无人机最低；
- 船艇中间；
- 估计目标在船艇上方；
- 真实潜艇最高。

---

## 11. 地图与 UI

默认底图为普通地图，可切换：

- 普通地图：OpenStreetMap；
- 海深海图：Esri World Ocean Base；
- 海深标注：World Ocean Reference；
- 航标：OpenSeaMap。

右侧可随时手动开关：

- 声纳圈；
- 无人机圈；
- 攻击圈。

自动关闭规则：

- 执行任务的 UAV 与真实潜艇距离 `<100 m` 时，一次性把无人机圈开关切为关闭；
- 任一船艇与真实潜艇距离 `<1000 m` 时，一次性把声纳圈开关切为关闭；
- 用户之后仍可手动重新打开，不会被持续强制关闭。

UI 使用 `clamp()` 和 viewport 单位响应式缩放。地图图标随 Leaflet zoom 连续缩放，不是固定远/中/近三档。

控制按钮：

- 开始仿真；
- 一键重启；
- 暂停/继续；
- 保存航迹图。

暂停由后端 `run_event + step_lock + controlAck` 控制，不只是前端停止刷新。

---

## 12. 后端模块职责

### `entities.py`

定义平台、声纳平台、无人机、潜艇和目标估计。

本轮关键变化：

- 状态帧航迹从 180 点扩大到 1200 点；
- UAV 新增 `tracking_start_index`；
- 状态帧输出 `trackingStartIndex`。

### `scenario.py`

负责读取配置和创建初始实体。

当前默认创建：

- 2 艘探潜艇；
- 1 艘攻潜艇；
- 1 艘潜艇；
- 探潜艇1的两架可回收机；
- 探潜艇2的一架一次性机；
- 攻潜艇的一架一次性机；
- 0 架岸基机。

### `uav_planner.py`

负责：

- 平行带状扫掠；
- 网格扫掠；
- 扇形扫掠；
- 持续前进锯齿路线。

### `cooperative_search.py`

负责：

- 基于信息老化计算逃逸区；
- 按艇数量划分搜索分区；
- 生成水面艇集结点和割草机航线；
- 生成无人机扩展方形、局部锯齿和环绕确认航线。

### `simulation.py`

主循环顺序：

1. 推进时间；
2. 更新潜艇；
3. 引导船艇；
4. 声纳搜索；
5. 更新概率区并融合已有声磁信息；
6. 更新逃逸区和协同任务代次；
7. 调度无人机并推进磁探；
8. 融合本帧新增磁异常；
9. 更新跟踪器和确认状态；
10. 将响应无人机切换为确认、跟踪或中继，并周期刷新远距确认航线；
11. 更新攻击和导弹；
12. 更新评估、库存和结果；
13. 输出状态帧。

两艇编队算法已解除“必须存在三艘探潜艇”的硬编码：

- 主艇始终生成；
- 有一艘剩余艇时生成单侧夹持；
- 只有确实存在第二艘剩余艇时才生成另一侧夹持。

### `websocket.py`

无人机载荷覆盖参数当前包括：

```text
detectBoat1UavType
detectBoat1UavCount
detectBoat2UavType
detectBoat2UavCount
attackBoatUavType
attackBoatUavCount
```

数量不再强制写死为 3。

### `trackExport.js`

负责 Canvas 航迹图生成、颜色图例、自动取景、局部锯齿放大和 PNG 下载。

---

## 13. 当前默认参数摘要

### 探潜艇

- 数量：2；
- 默认速度：10 kn；
- 拖曳声纳速度：6 kn；
- 最大速度：18 kn；
- 细线阵最大范围：22 km；
- 有效范围：16 km；
- 稳定跟踪：10 km。

### 攻潜艇

- 数量：1；
- 默认速度：18 kn；
- 最大速度：28 kn；
- 粗线阵最大范围：15 km；
- 有效范围：10 km；
- 稳定跟踪：8 km；
- 攻击范围：8 km；
- 推荐占位：6 km。

### 潜艇

- 速度：6 kn；
- 大致向北；
- 规避概率：0.25；
- 隐蔽系数：0.66。

### 一次性无人机

- 默认数量：2；
- 母艇：探潜艇2和攻潜艇各1架；
- 巡航：35 m/s；
- 扫掠：22 m/s；
- 航时：1800 s；
- 磁探时间：800 s；
- 探测半径：650 m。

### 可回收无人机

- 默认数量：2；
- 母艇：探潜艇1；
- 巡航：25 m/s；
- 扫掠：15 m/s；
- 航时：4800 s；
- 磁探时间：1800 s；
- 探测半径：550 m；
- 支持返航、着陆、充电和再次出动。

### 仿真

```json
{
  "stepS": 40,
  "maxTimeS": 10800,
  "fastPushIntervalS": 0.01,
  "uavPushIntervalS": 0.06,
  "attackPushIntervalS": 0.35,
  "realtime": false
}
```

无人机活动时当前步长自动减半，例如 `40 s -> 20 s`。

---

## 14. 状态机

### 无人机

```text
READY_HOME
-> LAUNCHING
-> TRANSIT_TO_AREA
-> TASK_SWEEP
-> RETURN_HOME / CRASH_USED
-> LANDING
-> CHARGING
-> READY_HOME
```

搜索、确认、跟踪和中继通过 `taskType` 表示，飞行生命周期仍由上述状态枚举统一管理。

### 攻潜艇

典型状态：

```text
AREA_STANDBY
FORMATION_TRANSIT_TO_ESCAPE_AREA
FORMATION_HOLD_AT_STAGING
ASSIGNED_SECTOR_LAWNMOWER_SEARCH
LATERAL_CONTACT_TRACK
FORWARD_ESCAPE_INTERCEPT
ATTACK_SOLUTION_READY
```

### 任务阶段

包括：

```text
BARRIER_DEPLOYMENT
BARRIER_SEARCH
SONAR_CONTACT
AIR_FIRST_FORWARD_SEARCH
ESCAPE_AREA_SWEEP
SUSPECT_CONFIRMATION
CONTINUOUS_COOPERATIVE_TRACK
LOST_CONTACT_REPLAN_SEARCH
MAGNETIC_ANOMALY_UPDATE
FINE_SWEEP
ACOUSTIC_MAGNETIC_FUSION
SUPPLEMENT_SWEEP
ATTACK_SOLUTION
ASSESSMENT
```

---

## 15. 数据库与记录

数据库：

```text
data/simulation_records.sqlite3
```

支持：

- 自动保存仿真最终帧；
- 手动重启前保存；
- 查看和加载历史最终帧；
- 编辑名称和备注；
- 删除单条记录。

不得删除数据库或批量清空用户记录。

历史最终帧可能来自旧编组，加载时显示旧数量是正常的，不代表当前默认配置回退。

---

## 16. 本轮修改文件

```text
backend/sim/entities.py
backend/sim/cooperative_search.py
backend/sim/scenario.py
backend/sim/simulation.py
backend/sim/uav_planner.py
backend/sim/websocket.py
backend/mission_track_export.py
backend/test_cooperative_search.py

frontend/src/App.vue
frontend/src/components/ControlPanel.vue
frontend/src/components/TrackLayer.vue
frontend/src/services/trackExport.js
frontend/src/styles/app.css

scenarios/scenario.json
scenarios/templates/strait_blockade.json
scenarios/templates/breakthrough_encirclement.json

HANDOFF.md
```

---

## 17. 验证结果

### 前端构建

已通过：

```powershell
Set-Location .\frontend
npm run build
```

结果：

```text
35 modules transformed
build success
```

### 格式检查

已通过：

```powershell
git diff --check
```

### 后端实体验证

已验证默认实体为：

```text
2 探潜艇
1 攻潜艇
4 无人机
```

### 锯齿几何验证

已验证：

- 左右偏移符号逐点交替；
- 沿目标航向持续前进；
- 路线完成后可继续重生成；
- 多轮随机仿真完成多个锯齿航段。

### 浏览器验证

使用独立测试端口：

```text
后端 8003
前端 5175
```

验证内容：

- 页面显示 `2 探潜 + 1 攻潜`；
- 资源显示“一次性2、可回收2、岸基0、共4”；
- 四架舰载无人机实体正确创建；
- 暂停按钮切换为“继续”；
- 保存航迹图成功下载；
- PNG 包含颜色图例、全局航迹和锯齿局部放大窗。

### 协同任务与后端导出验证

- 7 项后端单元测试通过；
- 覆盖逃逸区扩张、艇区划分、全艇集结、失联重规划、可回收机再次出动；
- 固定种子验证确认无人机进入约 `900 m` 目标确认区；
- 4 架无人机均实际出动，近区确认机和外围搜索机分工运行；
- 后端 PNG/SVG/JSON 轨迹文件生成成功；
- 后端轨迹图不再绘制规划 `SEARCH ROUTE`。

测试端口只是验证用途，不是新的默认端口。

---

## 18. 样例图

当前样例：

```text
C:\Users\孙培源\Documents\无人机仿真\航迹图样例.png
C:\Users\孙培源\Documents\无人机仿真\data\mission_track_export\cooperative_asw_tracks.png
```

样例图展示：

- 两艘探潜艇蓝色航迹；
- 攻潜艇橙色航迹；
- 潜艇红色航迹；
- 可回收无人机紫色航迹；
- 一次性无人机绿色航迹；
- 所有平台当前位置圆点；
- 右侧颜色图例；
- 前端导出图含无人机跟踪局部放大图；
- 后端导出图含最终逃逸区，不含规划搜索路线。

---

## 19. 已知风险

### 端口残留

Windows 上可能存在无法访问 PID 的残留监听。优先使用一键启动自动回退，并核对实际 WebSocket 地址。

### Uvicorn reload

`--reload` 会产生父子进程，修改代码时可能重启并短暂失去响应。长时间浏览器验收应使用不带 `--reload` 的独立测试后端。

### 锯齿受续航约束

“持续跟踪”表示在可用续航内持续重生成锯齿，不代表忽略能源：

- 可回收机需要保留返航时间；
- 一次性机耗尽后停止；
- 若必须无限跟踪，应另加接力调度，而不是取消能源模型。

### 目标估计移动

当前每组锯齿基于生成时的最新估计位置和航向。路线组内不会每帧重算，避免航点不断跳动；完成一组后再围绕新估计重生成。

### 实时地图与导出图不同

- 实时地图为性能会裁剪和下采样航迹；
- PNG 导出使用状态帧累计航迹；
- 两者线条长度可能不同，这是预期行为。

### 旧历史记录

数据库里可能保存三艇、多机旧最终帧。加载旧记录会显示旧编组。

### 图标不随航向旋转

当前 PNG 几何中心完全正确，但视觉船头不代表 `headingDeg`。轨迹连接图标中心而非视觉船尾。

### 在线底图

OSM、Esri 和 OpenSeaMap 需要网络。底图失败不影响仿真状态和航迹 PNG 导出。

---

## 20. 后续建议

1. 为新的协同任务阶段增加中文状态文字；
2. 增加无人机接力跟踪，第一架返航前派第二架接替；
3. 导出图增加任务阶段关键时间点标记；
4. 增加 SVG/PDF 航迹报告；
5. 导出图提供“全局/局部/二者同时”选项；
6. 为历史记录增加编组版本号；
7. 平台 PNG 按航向旋转；
8. 定义每种图标的真实船尾锚点；
9. 增加记录分页；
10. 增加离线海图方案。

---

## 21. 常用命令

前端构建：

```powershell
Set-Location .\frontend
npm run build
```

后端编译：

```powershell
Set-Location C:\Users\孙培源\Documents\无人机仿真
& 'C:\Users\孙培源\AppData\Local\conda\conda\envs\asw_sim\python.exe' -m compileall backend
```

启动：

```powershell
.\start_all.bat
```

健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:<实际后端端口>/health
```

差异格式检查：

```powershell
git diff --check
```

搜索过时编组描述：

```powershell
rg "3 艘探潜艇|3艘探潜艇|12 架|13 架|每艇 3 架|岸基支援" HANDOFF.md README.md
```

---

## 22. 最终交接结论

当前项目已经具备：

- 两个可切换典型任务场景；
- 默认 `2 探潜艇 + 1 攻潜艇 + 1 潜艇 + 4 无人机`；
- 探潜艇1搭载2架可回收无人机；
- 探潜艇2搭载1架一次性无人机；
- 攻潜艇搭载1架一次性无人机；
- 目标信息老化驱动的逃逸区预测；
- 全艇集结后按数量自动分区的割草机搜索；
- 最小艇间距预测避碰；
- 发现艇侧向跟踪与其余艇前向拦截补盲；
- 目标丢失后新代次逃逸区和艇机航线重建；
- 声纳发现、概率区、无人机补测和声磁融合；
- 无人机机先艇后的前出搜索；
- 疑似目标局部确认、确认后持续锯齿跟踪；
- 岸基机大范围搜索、持续监视和中继任务；
- 锯齿路线动态重生成；
- 航迹跨架次累计；
- 最多 1200 点状态帧航迹；
- 实时地图固定机型颜色航迹；
- 一键 PNG 航迹图保存；
- 全局航迹、颜色图例和锯齿局部放大；
- 暂停/继续后端确认；
- 地图/海图切换；
- 传感器圈手动开关和距离触发自动关闭；
- 图标、圈圆心、轨迹终点严格同坐标；
- 动态端口启动；
- SQLite 历史记录。

下一位开发者应直接在当前实现上继续，不要恢复旧的三艇十三机默认配置。
