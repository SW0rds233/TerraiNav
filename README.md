# TerraiNav - 地形适应无人机巡逻系统

<div align="center">

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![Vue](https://img.shields.io/badge/Vue-3.5-4FC08D.svg)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**按地图分块判读地形、核对证据，并为无人机巡查安排访问顺序。**

[功能](#核心功能) · [快速开始](#快速开始) · [项目结构](#项目结构) · [技术栈](#技术栈)

</div>

---

## 升级计划

[TerraiNav 全面升级计划](TerraiNav-全面升级计划.md)整理了从地形判读到巡查编排的现状、杭州算例、改造顺序和验收方法。A+ 轮提供[连续热力图](demo/index.html)、[单格放大](demo/index.html#focus)、[局部细分示例](demo/index.html#fine)与[设计评审报告](demo/README.md)。直接在浏览器打开本地 HTML 即可预览。原[前端落地方案](TerraiNav-项目评估与前端落地方案.md)保留作迁移参考。A+ 设计已确认，B 轮已迁移正式工作台，见[杭州配准与工作台测试报告](docs/round-b/README.md)。C 轮已接入逐项判读、独立不确定性图层和单格补查，见[杭州证据与补查测试报告](docs/round-c/README.md)。

C.1 已接入人工复核并获确认。从带逐格证据的「历史记录 → 人工复核」创建独立副本，或在分析结果的「本格依据」打开复核。可修正事实、补全拒判、登记必查、选择性地请求模型核对，再预览分数、候选和路线变化。采纳和撤销均保留版本。详见[杭州测试报告与体验步骤](docs/round-c1/README.md)、[代码结构](docs/architecture/README.md)和[前置整理及数据库升级说明](docs/pre-c1/README.md)。

C+ 已接入区域圈选和局部精查并获确认。进入复核副本后，点「圈选」标记跨格意见并逐格排除，点「精查」核对 2×2 或 4×4 采样范围与调用量，再决定是否执行和合并。详见[杭州 C+ 测试报告与体验步骤](docs/round-c-plus/README.md)。

D 轮已接通「审阅候选 → 带入巡查编排」并获确认。可从已归档的初查或最新复核版按位置选择本人设施。多个事项共用一次到访，未定位必查保留在清单。带入后创建独立草稿，保存任务再进入历史。详见[杭州 D 轮测试报告与体验路径](docs/round-d/README.md)。

E 轮已实现限时巡查、必查约束、任务内临时点和方案冻结并获确认。可在巡查编排的空白选区面板点「用杭州五点试算」复现预算表，见[杭州 E 轮报告与体验步骤](docs/round-e/README.md)。

F 轮现场核验与反馈已实现并获确认。见[杭州测试报告](docs/round-f/README.md)与[导出的模拟核验报告](docs/round-f/hangzhou-example.html)。

F+ 已接入预约防重复派查、逐站执行和中断恢复并获确认。见[杭州测试与体验步骤](docs/round-f-plus/README.md)与[逐站报告样例](docs/round-f-plus/hangzhou-example.html)。

## 核心功能

工作台顶部切换「地形分析」和「巡查编排」。桌面端固定地图与右栏，底部摘要可展开，右栏查看格子或设施详情。

**地形分析**　在卫星影像上选择「地表交界初查」或「单期岸线初查」并连接图像模型。选择等高线地形图时仅用高程样本估算坡度。设置行列和起点，点击「固定选区并分析」。点击分块可查看原图、分项依据、缺失原因和分数贡献。放大、切换连续热图、原始分块、等值线或不确定性均不会重新判读。

**补查与回看**　右栏「补查」优先列出未评分格。影像缺失可单格补取，模型或高程请求失败可单格重试。已有影像看不清时显示拒判原因和建议，不重复送判。初查和补查结果自动按版本存入「历史记录 → 地形分析 → 查看判读依据」。历史只读，单格补查在当前活动任务中进行。子格精查在复核副本中进行，采纳后可把对应的设施和事项带入巡查。

**巡查编排**　设定行列数，点击「固定当前视野」获取卫星影像和格心高程，也可从地形分析直接带入归档选区。影像缺失的格子不可落点。地表识别可选，判读失败或高程缺失不影响有图位置的巡查。基础巡查不需要模型密钥。

1. 点击可用格设置共同起点。「选设施」支持登记或选择已登记的 F 编号，同格多处分别保留。「临时点」按点击位置添加任务专用 T 编号，不写入设施库。详情可编辑名称、事项、停留秒数、优先值、必查和到期。重划原选区按经纬度保留点，移出必查点时阻止替换。
2. 「例行全访」不限时。「限时巡查」从全部点选择，「到期复查」合并当前到期与必查点。来自复核的待定位必查可在临时点详情关联，或填明暂缓理由。解除已带入的必查也要说明原因。
3. 展开底部「策略对比」，输入速度和时限，选择覆盖优先或价值优先。对比推荐、录入和就近结果，检查顺延及返程。每处默认检查 60 秒。按球面直连估时，未核实道路。试算只传入规划所需数据，服务端不重新采图或判读。
4. 在顶栏填好名称，点「冻结并保存」。在「历史记录 → 巡查任务」重开，v3 直接读取冻结路线。v1/v2 沿用原参数回放。点「复制并调整」创建独立草稿，旧格心会按保存坐标转为临时点。
5. 点已到访站，按事项分别保存「已完成」「发现异常」「需复查」「无法核实」或「已解决」。单独填写与判读的对照结果。需复查须指定日期，关闭异常须填写处理依据。旧任务可从详情开启逐项核验。
6. 「历史记录 → 今日队列」按北京时间汇总预约。选择已保存快照，将已到期的同一设施合并为一次必查到访。核对未排入的事项，再冻结。只有从队列生成才会继续跟踪原事项。临时点可以手动登记为可复用的设施。
7. 打开已冻结的 v3 任务，在右栏依次登记「出发 → 到站 → 离站 → 返回起点」。可暂停后重开继续。跳过本站、未填完就离站或取消任务须写明原因。确认结束后，未结的到期预约可再排。今日队列的「已安排」可直达执行中的任务。
8. 从「设施档案」查阅各项处置过程，或在原地形版本查看本格现场反馈。尚未开始逐站登记时可整程补录，两种方式不可混用。在右栏导出带时间线、核验与实绩的 HTML 报告。

| 功能模块 | 技术方案 | 说明 |
|---------|---------|------|
| 🗺️ **交互式地图** | Leaflet + Esri 卫星影像 | 球面地图选区域、缩放、等高线叠加，自动计算比例尺 |
| 🤖 **地形识别** | 视觉模型与 DEM | 逐项记录地物、交界、人工地物，高程与坡度独立计算 |
| 📊 **待核查分** | 按初查目的选择规则 | 必需项缺失保留空值，显示各项贡献，旧版上传流程保留 FAHP |
| 🛤️ **路径规划** | ACO 蚁群算法、限时复查策略 | 地形模式估算关键点访问顺序，设施复查比较录入顺序与就近策略 |
| 🎨 **可视化** | Matplotlib + Leaflet | 热力图 + 巡逻路线图 + 等高线叠加 |
| 👤 **用户系统** | JWT + MySQL/SQLite | 登录注册、历史记录管理 |

---

## 快速开始

### 前置条件

- **Python** 3.8+
- **Node.js** 20+
- 视觉判读需配置支持图像输入的模型密钥，例如[阿里云百炼](https://bailian.console.aliyun.com/)。坡度初查和基础巡查无需密钥。

### 一键启动（推荐）

```bash
# Windows
双击 start.bat

# 或命令行
python start_dev.py
```

脚本自动：检查虚拟环境 → 安装依赖 → 启动后端(5000) + 前端(5173)

### 手动启动

```bash
# 1. 后端
cd backend
pip install -r requirements.txt
python api.py                        # Flask API → http://localhost:5000

# 2. 前端
cd frontend
npm install
npm run dev                          # Vite → http://localhost:5173
```

### 配置 API Key

登录后在「地形分析 → 模型设置」中输入密钥并连接。文本连通只说明模型接口可访问，实际图像判读状态见分块详情的「来源与版本」。

**默认测试账户**：`admin` / `123456`

---

## 项目结构

```
TerraiNav/
├── start.bat                 # Windows 一键启动
├── start_dev.py              # 开发环境启动脚本（跨平台）
├── backend/
│   ├── api.py                # Flask Web API（REST 端点）
│   ├── agent.py              # AI 地形分析器（阿里云百炼）
│   ├── terrainav/field/      # 现场核验、复查、实绩和报告
│   ├── terrain_evidence.py   # 逐格证据、拒判、计分与单格补查
│   ├── assess.py             # 历史上传流程的 FAHP 评估器
│   ├── path.py               # ACO 路径规划 + 可视化
│   ├── database.py           # SQLAlchemy 数据库层
│   ├── models.py             # ORM 模型
│   ├── requirements.txt      # Python 依赖
│   ├── .env.example          # 环境变量模板
│   ├── uploads/              # 用户上传图片
│   └── static/output/        # 生成的热力图/路线图
├── frontend/
│   ├── src/
│   │   ├── components/dashboard/
│   │   │   ├── WorkbenchShell.vue   # 双模式工作台外壳
│   │   │   ├── InspectionWorkspace.vue # 巡查与设施编排
│   │   │   ├── MapAnalysis.vue      # 地形分析与选区任务
│   │   │   ├── TerrainMap.vue       # 固定边界、热图和路线叠加
│   │   │   ├── MapSelector.vue      # Leaflet 交互地图组件
│   │   │   ├── MapControls.vue      # 模型连接设置
│   │   │   ├── MapResultPanel.vue   # 原图裁切与逐格分数
│   │   │   ├── History.vue          # 历史记录
│   │   │   ├── Settings.vue         # 系统设置
│   │   │   └── Tutorial.vue         # 使用教程
│   │   ├── features/field/          # 逐项核验、设施档案与今日队列
│   │   ├── features/planning/       # 预算试算、临时点、分段估时与冻结回放
│   │   ├── stores/                  # Pinia 状态管理
│   │   ├── router/                  # Vue Router
│   │   └── views/                   # 页面视图
│   ├── package.json
│   └── vite.config.ts
└── verify_satellite.py       # 卫星瓦片分析质量验证脚本（素材与源码目录）
```

---

## API 端点

工作台登录后使用 `Authorization: Bearer <token>`。初始化视觉模型后还需使用 `X-Session-Token` 指定模型会话。旧上传接口也需明确传入自己的模型会话。历史接口按账户校验，已有客户端需一并更新请求头。启动后端时由 SQLAlchemy 追加新表，包括巡查临时点位置索引 `inspection_run_temporary_points` 以及现场核验表 `field_issues`、`field_assignments`、`field_events`、`inspection_timing`，以及 F+ 的 `field_dispatches` 和 `inspection_execution_events`。数据库账户需具备建表权限。

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/inspection_runs/plan` | POST | 试算 v3 巡查及预算档位，返回可冻结的方案标识 |
| `/api/inspection_runs`、`/api/inspection_runs/<id>` | POST、GET | 校验后保存任务，按原版本回看 |
| `/api/inspection_runs/field/queue`、`/api/inspection_runs/facilities/<id>/archive` | GET | 复查队列和设施档案 |
| `/api/inspection_runs/<id>/field` | GET、POST | 读取分项、执行进度与实绩，显式开启旧任务核验 |
| `/api/inspection_runs/<id>/execution` | PUT | 逐站登记，按任务版本校验，冲突返回 409 |
| `/api/inspection_runs/<id>/issues/<n>`、`/api/inspection_runs/<id>/timing` | PUT | 分别提交核验和实际时刻，版本冲突返回 409 |
| `/api/inspection_runs/<id>/report` | GET | 下载本账户任务的 HTML 报告 |
| `/api/init` | POST | 初始化 AI 分析器（API Key） |
| `/api/analyze_map_region` | POST | 按范围和行列初查，`profile` 可选 `surface`、`shore` 或 `relief` |
| `/api/analyze_map_region/<id>/retry` | POST | 指定版本、格号和操作 `image`、`model` 或 `dem` |
| `/api/analyze_map_region/<id>/archive` | POST | 保存服务端的指定版本 |
| `/api/history/<id>/terrain` | GET | 读取本账户历史版本的判读依据 |
| `/api/task_status/<id>` | GET | 轮询后台任务状态与结果 |
| `/api/map_overlay` | POST | 生成等高线叠加图 |
| `/api/tile/<source>/<z>/<x>/<y>.png` | GET | 瓦片服务（卫星/等高线） |
| `/api/auth/login` | POST | 用户登录 |
| `/api/auth/register` | POST | 用户注册 |
| `/api/history`、`/api/history/<id>` | GET/POST、GET/DELETE | 查看、创建与删除历史记录 |
| `/api/health` | GET | 健康检查 |

---

## 技术栈

| 层次 | 技术 |
|------|------|
| 前端 | Vue 3 + TypeScript + Vite + Pinia + Leaflet |
| 后端 | Flask + SQLAlchemy + Gunicorn |
| AI | 阿里云百炼 DashScope (Qwen VL) |
| 算法 | 分项计分、ACO 蚁群、旧版 FAHP |
| 可视化 | Matplotlib + Leaflet |
| 数据库 | MySQL (Railway) / SQLite (本地) |
| 部署 | Railway + Vercel |

---

## 工作流程

**巡查编排**使用固定选区快照，按设施和临时点坐标或旧版格心估算行程。可选的地表识别提供背景信息，当前复查由手动标记和回填预约决定。

**地形分析**使用独立的评分和选点流程。试行分数用于安排核查顺序，尚未校准为异常概率。可见交界占 60 分，人工地物占 40 分。坡度初查单独计分，40° 及以上取 100 分。仅 50 分及以上进入候选筛选。ACO 的距离以网格行列为单位。

```
用户在地图上选择区域 → 指定分块和起点
  → 后端下载/拼接卫星瓦片（或构造等高线图）
  → 逐项记录影像证据或拒判原因，独立提取 DEM 高程与坡度
  → 按初查目的决定是否评分，保留有效 0 分
  → 展示分值和资料状态，筛选候选点
  → 起点有效且有候选时生成访问顺序 → 按版本保存，可对失败格补查
```

---

## 数据来源与版权

- 卫星影像：© Esri, Maxar, Earthstar Geographics
- 高程数据：Open-Meteo Elevation API (Copernicus DEM)
- 本项目仅用于学术研究与教育目的

---

## 联系方式

📧 2698889584@qq.com
