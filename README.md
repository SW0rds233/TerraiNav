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

## 核心功能

工作台顶部切换「地形分析」和「巡查编排」。桌面端固定地图与右栏，底部摘要可展开，右栏查看格子或设施详情。

**地形分析**　在卫星影像上选择「地表交界初查」或「单期岸线初查」并连接图像模型。选择等高线地形图时仅用高程样本估算坡度。设置行列和起点，点击「固定选区并分析」。点击分块可查看原图、分项依据、缺失原因和分数贡献。放大、切换连续热图、原始分块、等值线或不确定性均不会重新判读。

**补查与回看**　右栏「补查」优先列出未评分格。影像缺失可单格补取，模型或高程请求失败可单格重试。已有影像看不清时显示拒判原因和建议，不重复送判。初查和补查结果自动按版本存入「历史记录 → 查看判读依据」。历史只读，单格补查在当前活动任务中进行。子格精查在复核副本中进行，采纳后可把对应的设施和事项带入巡查。

**巡查编排**　默认页支持同一选区的例行巡查与到期复查对比。设定行列数后，点击「固定当前视野」获取卫星影像与格心高程。拖动或缩放地图后，快照仍保留在提交时的位置。缺少影像或启用识别后判读失败的格子会保留编号并标灰，高程缺失单独标记。基础巡查无需模型密钥。可在「地形分析 → 模型设置」连接模型，再返回开启地表识别。

点击可用格设置共同起点，按访问顺序添加检查点，再将需要复查的点标为到期。例行任务包含全部检查点。展开底部「策略对比」可比较「按录入顺序」和「就近巡查」在同一时限下的覆盖数、往返里程和预计用时。就近策略从当前停留点优先考虑最近的剩余点，等距时沿用录入顺序。两种策略均预留返程和每点一分钟检查时间。选中的策略决定地图复查线、访问顺序和顺延清单，并随任务保存。旧任务默认按录入顺序。

可在项目根目录用 Node.js 24 运行 `node --test frontend/tests/inspectionPlan.test.mjs frontend/tests/terrainGrid.test.mjs` 复现杭州 3×5 选区的对照样例。测试包含原来的两点清单，以及在同一选区扩充到五个到期点的情形。

固定选区后，用「设置起点」点选出发格。系统随后切换到「添加检查点」。点击地图上的设施位置，在侧栏用「登记设施」记录名称和默认检查事项。每处设施有独立的 F 编号和经纬度，登记后可在同一账户的其他任务中使用。点击网格可分别选择格内多处设施，也可通过「设施库」跨格选取。任务内可以单独调整显示名、事项和到期标记，或移除设施。点击「收起」或按 Esc 返回列表。

调整行列数后点击「重新划分原选区」，地图按原边界分格，仍落在可用格内的设施会保留选择顺序和到期标记。起点使用出发格的格心，新任务按设施坐标估算往返里程。历史中的旧版任务仍按原格心、原检查点和保存的策略回放。在底部「策略对比」输入可用时限和速度，预计用时包括行进、检查和返程。

在顶栏填写任务名称并点击「保存任务」。在「历史记录 → 双任务巡查」可以只读打开当时的影像、网格、点位事项和任务，或选择「复制并调整」另存新任务。回看从账户数据库加载快照，按保存的版本和参数还原两条路线，无需重新获取高程或调用模型。升级前已登录的用户首次保存前需要重新登录一次。

打开已保存的任务，点选检查点，可回填「已完成」「发现异常」或「需复查」，填写备注并保存。需复查必须指定日期，其余结果可按需预约。「历史记录 → 到期复查清单」按北京时间汇总本人任务中当天及逾期的预约，点击可直接回到点位。任务内尚未回填的点沿用手动标记；回填后按最新预约日期生成复查计划。选择已完成会清空旧预约，可另选下次日期。复制任务沿用当前到期点，新任务独立回填。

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
│   │   ├── stores/                  # Pinia 状态管理
│   │   ├── router/                  # Vue Router
│   │   └── views/                   # 页面视图
│   ├── package.json
│   └── vite.config.ts
└── verify_satellite.py       # 卫星瓦片分析质量验证脚本（素材与源码目录）
```

---

## API 端点

工作台登录后使用 `Authorization: Bearer <token>`。初始化视觉模型后还需使用 `X-Session-Token` 指定模型会话。旧上传接口也需明确传入自己的模型会话。历史接口按账户校验，已有客户端需一并更新请求头。启动后端时由 SQLAlchemy 创建新增的 `terrain_reports` 表，数据库账户需具备相应权限。

| 端点 | 方法 | 说明 |
|------|------|------|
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

**巡查编排**使用固定选区快照，按设施坐标或旧版格心估算行程。可选的地表识别提供背景信息，当前复查由手动标记和回填预约决定。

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
