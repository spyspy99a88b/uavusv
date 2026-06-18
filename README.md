# 艇机协同反潜任务推演与效能评估原型软件

完整功能、架构、参数、已知问题和后续开发说明请阅读：

- [HANDOFF.md](HANDOFF.md)

这是一个 Python + FastAPI + WebSocket 后端、Vue 3 + Vite + Leaflet 前端的可扩展原型。后端负责全部仿真计算，前端只接收统一 JSON 状态帧并显示态势，后续可替换为 CesiumJS 或 Unity 3D 前端。

## 目录结构

```text
backend/
  main.py
  sim/
    entities.py        # 平台对象
    motion.py          # 运动模型
    submarine.py       # 潜艇随机机动
    sonar.py           # 声纳探测
    magnetic.py        # 磁异常模拟
    uav_planner.py     # 无人机扫掠航迹
    fusion.py          # 声磁融合
    tracker.py         # 持续跟踪
    evaluator.py       # 效能评估
    scenario.py        # 场景加载
    simulation.py      # 仿真主循环
    websocket.py       # 状态帧推送
frontend/
  src/
    components/
    services/
scenarios/scenario.json
```

## 后端启动

```powershell
.\scripts\start_backend.ps1
```

后端地址：`http://127.0.0.1:8001`  
WebSocket：`ws://127.0.0.1:8001/ws/simulation`

启动脚本默认激活 Conda 环境 `asw_sim`。如需使用其他命名环境，可先设置：

```powershell
$env:ASW_CONDA_ENV = "你的环境名"
.\scripts\start_backend.ps1
```

## 前端启动

```powershell
.\scripts\start_frontend.ps1
```

前端默认地址：`http://127.0.0.1:5173`

## 一键启动

```powershell
.\scripts\start_all.ps1
```

也可以双击根目录的 `start_all.bat`。页面打开后点击“开始仿真”才会建立 WebSocket 并开始推演；点击“一键重启”会保存当前状态并重新随机生成 3 艘探潜艇、1 艘攻潜艇和目标潜艇初始位置。

## 仿真记录

后端使用 SQLite 保存仿真记录，数据库位于 `data/simulation_records.sqlite3`。前端“仿真记录”面板支持查看、编辑、删除记录，并可将历史记录加载回地图显示。

## 场景参数

关键参数集中在 `scenarios/scenario.json`：

- 海峡区域和地图中心；
- 多艇编队初始阵位、细/粗线阵声纳范围和精度；
- 潜艇初始区域、逃逸航速、航向、机动参数；
- 无人机数量、速度、续航、扫掠模式；
- 磁探阈值、噪声和探测半径；
- 融合、跟踪、攻击解和任务成功阈值。

## 状态帧

后端每步推送统一 JSON 状态帧，包含仿真时间、任务阶段、多艇编队状态、无人机状态、潜艇真实状态、潜艇估计状态、声纳接触、磁异常点、目标概率区和任务评估指标。前端不参与仿真计算。

当前默认场景：

- 3 艘探潜艇，10 kn，细线阵声纳 20 km，稳定跟踪圈 10 km；
- 1 艘攻潜艇，18 kn，粗线阵声纳 15 km，攻击距离 8 km；
- 1 艘目标潜艇，6 kn 逃逸并随机规避；
- 每艘友方艇默认挂载 3 架无人机，共 12 架；
- 无人机按母艇编号命名，例如 `无人机1-1`、`无人机1-2`。

## 纯后端归一化航迹仿真

独立运行“2艘探潜艇 + 1艘攻潜艇 + 6架无人机”归一化坐标场景：

```powershell
python -m backend.trajectory_backend
```

默认输出：

- `data/trajectory_backend/trajectory_result.json`：全部平台航迹、探测点和疑似区；
- `data/trajectory_backend/trajectory_map.svg`：可直接打开的航迹图。

可通过 `--seed` 复现实验或生成不同的潜艇随机逃逸轨迹：

```powershell
python -m backend.trajectory_backend --seed 42
```

## 主仿真后端直接输出轨迹图

基于 `backend.sim.Simulation` 的当前艇机协同任务逻辑直接生成 PNG、SVG
和任务摘要，不需要启动前端，也不依赖 Matplotlib/Pillow：

```powershell
& 'C:\Users\孙培源\AppData\Local\conda\conda\envs\asw_sim\python.exe' `
  -m backend.mission_track_export `
  --scenario strait_blockade `
  --seed 20260614
```

默认输出：

```text
data/mission_track_export/cooperative_asw_tracks.png
data/mission_track_export/cooperative_asw_tracks.svg
data/mission_track_export/cooperative_asw_summary.json
```

可选参数：

```text
--scenario strait_blockade|breakthrough_encirclement
--duration 仿真秒数
--step 仿真步长
--seed 随机种子
--output 输出目录
```
