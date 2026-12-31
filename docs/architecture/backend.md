# 后端结构、修复记录与剩余风险

[返回结构总览](README.md) · [前端对应模块](frontend.md) · 基线 [342cc66](https://github.com/SW0rds233/TerraiNav/commit/342cc660ae056acbcd508626cf873c3cf088f8a6)

2026-12-31 更新。第 1 节说明当前实现，第 2、3 节保留原 C 轮的复现证据和风险清单。旧行号固定指向 C 轮提交。当前进展和未验证范围见[前置整理](../pre-c1/README.md)、[C.1 杭州报告](../round-c1/README.md)、[C+ 杭州报告](../round-c-plus/README.md)、[D 杭州报告](../round-d/README.md)、[E 杭州报告](../round-e/README.md)和[F 杭州报告](../round-f/README.md)。

## 1. 从哪个入口读起

[本地启动脚本](../../start_dev.py#L103)运行 `backend/api.py`。[Procfile](../../backend/Procfile) 与 [Railway 配置](../../backend/railway.toml) 都使用 `api:app`，仓库中设置一个 Gunicorn worker，超时 600 秒。生产环境实际进程数和持久卷配置未核验。

| 文件 | 当前负责的行为 | 迁移时要保留的接口或规则 |
|---|---|---|
| [api.py](../../backend/api.py) · 1,470 行 | Flask 初始化、数据库启动、模型会话、任务线程、地图采集、分析、补查、历史、上传和导出 | 首先保留入口，逐组注册蓝图。将图像读取、任务调度、计分与序列化移出路由 |
| [inspection.py](../../backend/inspection.py) | 投影与格号、瓦片范围、缺图掩膜、像素裁切、设施巡查快照 | 地图两种模式共用 `capture_region`。保留行优先、像素窗与固定边界，区分影像缺失和其他缺项 |
| [terrain_evidence.py](../../backend/terrain_evidence.py) | 视觉提示词、字段校验、DEM 邻域、坡度、按字段补查与元数据 | [scoring.py](../../backend/terrainav/terrain/scoring.py) 从字段生成状态、允许动作和分项贡献。按稳定的 key 合并，保留原有有效值和拒判 |
| [agent.py](../../backend/agent.py) | 模型客户端、单格请求、选配地表分类和旧上传分析 | 使用公开的 `observe_cell` 传入裁图与提示词。保留离线替身，评分不读取模型密钥 |
| [path.py](../../backend/path.py) | ACO、插值、Matplotlib 出图以及旧选点入口 | [candidates.py](../../backend/terrainav/planning/candidates.py) 单独计算候选和入选原因。旧上传继续使用不带绝对门槛的坐标接口 |
| [maps.py](../../backend/terrainav/adapters/maps.py) 与 [contours.py](../../backend/terrainav/rendering/contours.py) | 分别处理瓦片、地名和高程网络请求，以及底图、单张瓦片与透明叠加图 | 渲染接收高程获取函数。TLS 默认校验，失败瓦片不缓存。三种绘图均在投影像素空间内采样 |
| [storage](../../backend/terrainav/storage) | 报告读写、文件摘要与归属、独立副本及其修订 | 业务操作在调用方的事务中执行。旧版报告仍按账户和历史 ID 读取，原档保持只读。写入由复核蓝图调用，保留旧的逐格数组读取方式 |
| [复核路由](../../backend/terrainav/review/routes.py)、[服务](../../backend/terrainav/review/service.py)、[存储](../../backend/terrainav/review/repository.py) | 副本、草稿、提交重放、版本回看与撤销 | 基准版本、预览编号、请求编号分别校验。草稿用独立版本号控制并发 |
| [判据](../../backend/terrainav/review/edits.py)与[影响计算](../../backend/terrainav/review/projection.py) | 校验来源、时相确认、字段取值、锁定项及岸线一致性，按原模板重算 | 分数不变时复用规划。变更时重新筛选全区候选，路线按需重算并随修订保存 |
| [定向重判](../../backend/terrainav/review/rejudge.py) | 核对范围、裁图与摘要，逐格请求、复用结果并隔离失败 | 同一账户的模型会话，实际发送不能超出清单。完成重判不会写入采用版本 |
| [区域几何](../../backend/terrainav/detail/geometry.py)、[区域记录](../../backend/terrainav/detail/regions.py)、[采用层级](../../backend/terrainav/detail/layers.py) | 地理边界、计算交集、排除和新网格匹配 | 复用复核预览与采纳。局部意见只附在相交子格，不写入事实 |
| [采样计划](../../backend/terrainav/detail/studies.py)、[执行](../../backend/terrainav/detail/runs.py)、[采集](../../backend/terrainav/detail/sampling.py)、[选点](../../backend/terrainav/detail/planning.py) | 明示调用与采样范围，逐个子格推进，子格替代父格参与统计 | detail_studies 表保存进度和图片。外部调用不占用数据库事务，采纳后按有分面积加权并保留实际路线落点 |
| [terrainav/handoff](../../backend/terrainav/handoff) | catalog 读取归档或已采用证据并匹配本人设施，decisions 核对选择，records 保存清单，routes 提供接口 | `inspection_handoffs` 按账户隔离，引用期间保留源报告。上线前需明确保留期 |
| [planning/records.py](../../backend/terrainav/planning/records.py) → [solver.py](../../backend/terrainav/planning/solver.py) → [tours.py](../../backend/terrainav/planning/tours.py) | 账户和范围核对、全访与限时选择、必查约束、返程成本和预算档位 | 12 点内精确求解，大点集使用有界启发式。共用预览和冻结口径 |
| [inspection_history.py](../../backend/inspection_history.py) | 登录会话签发和校验、设施库、v1/v2 快照与 v3 冻结、到期预约与版本化回填 | 抽出账户模块，保留设施归属、重复创建保护、同一任务同一点的版本冲突处理 |
| [terrainav/field](../../backend/terrainav/field) | 任务与事项的关系、逐项核验、到期合并、设施档案、实绩、报告 | 新增四张表。复查复用原事项，操作历史与冻结记录分开。原地形及模型结果不受影响 |
| [database.py](../../backend/database.py) 与 [models.py](../../backend/models.py) | 连接选择、建表、用户与历史、压缩报告、设施及巡查记录 | 把连接选择移到显式初始化。新增复核表时提供迁移与回退方案，既有报告保持可读 |
| [assess.py](../../backend/assess.py)、[main.py](../../backend/main.py)、[heatmap.py](../../backend/heatmap.py) | 旧 FAHP、命令行分析、绘图示例 | 核实外部调用后再收纳进兼容目录，避免将新旧模板分数混在一起 |
| [app.py](../../backend/app.py) | 另一套 Flask 应用，包含灰度分块、演示上传及维护入口 | 与主工作台分离。确认用途后单独保留开发入口，不将维护路由自动注册进正式应用 |

### 当前请求链

| 入口 | 数据流与状态归属 |
|---|---|
| `/api/auth/login`、`/api/init` | 登录签发数据库会话，Bearer 用于账户归属。模型连接用独立的 X-Session-Token。文本连通不证明可以判读图像 |
| `/api/analyze_map_region` → `/api/task_status/<id>` | 先取图、保存原图，再发任务号。后台按 surface、shore 或 relief 处理。浏览器轮询，完成后校验格号、边界、版本和证据 |
| `/api/analyze_map_region/<id>/retry` | 当前任务内按格号、操作和基准版本补图、重试模型或补 DEM。每个快照有进程内锁，最近一次相同操作可以复用结果。矩阵未变时复用原路线与导出 |
| `/api/analyze_map_region/<id>/archive` → `/api/history/<id>/terrain` | 前者使用任务号，后者使用历史 ID。服务端按快照与版本归档压缩 JSON，图片通过 URL 引用。历史版本只读 |
| `/api/reviews/<branch>/regions` 下的 `sources`、`match` | 同一账户读取来源及地理交集，确认时用原始边界重算。保存和移除走副本预览、采纳 |
| `/api/reviews/<branch>/refinements` 下的 `plan`、`start`、`step`、`pause`、`<key>/image` | [局部路由](../../backend/terrainav/detail/routes.py)检查账户、版本、请求及模型归属。前端逐格请求，临时结果与采用版分离 |
| `POST /api/inspection_handoffs/catalog` | 按证据和本人设施生成候选，区分整格、实际交集和子格。恢复最近确认的组合 |
| `POST /api/inspection_handoffs` → `GET /api/inspection_handoffs/<key>` | 校验后保存独立清单并复用归档图片。v2 任务可附清单引用与解除必查理由，服务端复核归属与必查保留情况，旧记录按原格式读取 |
| `POST /api/inspection_runs/plan` → `POST /api/inspection_runs` | 预览不传影像。冻结时核对本人设施及清单、原证据范围、临时点和方案标识，过期输入返回 409。v3 在原压缩记录中保存实际方案 |
| `/api/inspection_snapshot` → `/api/inspection_runs` | 采图与格心高程，按需做背景分类。客户端提交巡查参数和快照，服务端核对网格、检查点与设施归属。巡查图像随记录压缩保存 |
| `/api/inspection_runs/facilities`、`/scheduled`、`/<run>/results` | 设施登记和定位、预约查询、结果读取。写回到 `/<run>/results/<point>`，只兼容可安全处理的单事项。下列相对路径均以 `/api/inspection_runs` 为前缀 |
| `GET/POST /<run>/field`、`PUT /<run>/issues/<n>` | 读取任务下各项、历次处置和实绩。POST 为旧任务显式建索引。写入按账户、任务关联与版本核对。重复提交同一内容幂等，冲突返回 409 与当前值 |
| `GET /field/queue`、`GET /facilities/<id>/archive`、`GET /field/evidence/<id>` | 读取当前队列、指定设施和报告相关记录。按报告、快照、复核副本及版本匹配，保留区域与子格引用 |
| `POST /<run>/temporary/<point>/promote` | 以原坐标登记临时点，只关联原任务的该点，重复请求不新建设施 |
| `PUT /<run>/execution` | 提交版本、操作、北京时间、可选点位与说明。返回进度和实绩。过期步骤返回 409 和当前进度，重新读取可用 `GET /<run>/field` |
| `PUT /<run>/timing`、`GET /<run>/report` | 按冻结顺序验证北京时间，另存实绩版本。导出 HTML 包含可用的 PNG、计划、实绩与处置 |
| `/api/tile/…`、`/api/map_overlay`、`/api/geocode` | 瓦片、等高线及地名定位。等高线底图、单张瓦片、叠加图共用渲染模块，不能将显示颜色作为判读依据 |
| `/api/get_heatmap`、`/api/get_threat_data`、`/api/get_pathmap` | 前两个走旧上传分析，后者接受矩阵。与正式工作台的目的、评分规则和起点约束分别维护 |

v3 的设施使用正整数，临时点使用任务内负整数。新增 `inspection_run_temporary_points` 只索引任务、临时点和保存时格号，预约查询无需解压图片。v3 回填限定为冻结路线中的到访点，顺延点保留在历史中。旧客户端无法解释 v3，回退时保留新表与记录。

F 轮沿用启动时追加表的机制。每个来源建立一条 `field_issues`，在 `field_assignments` 保留本次站点和来源基准版本。新任务冻结和关联在同一事务中完成。`field_events` 追加核验版本，旧汇总无可靠时间时保留空值。`inspection_timing` 另存实绩。试算与冻结都验证本人复查编号、日期、版本和必查约束。旧 `inspection_results` 留存供按需导入，已有分项的任务不再重复列出旧预约。升级前应保留数据库和归档文件备份。旧版无法读取 F 轮事件，回退期间应避免两版客户端并行写入。

F+ 增加两张表。[`field_dispatches`](../../backend/terrainav/field/dispatch.py)以事项编号为主键，只保存当前派查。冻结从队列带入的事项时同事务写入，发生冲突则整批回滚。旧复查单首次出发时按冻结版本检查，已有其他处置或派查时提示核对。取消、返回或整程补录释放本单的占用，`field_assignments` 保留历史。

[`inspection_execution_events`](../../backend/terrainav/field/execution.py)以任务、版本为联合主键，追加执行步骤。相同版本重试同一步可返回最近结果。首次整程补录写入方式标记，互相禁止覆盖。按[步骤重建进度](../../backend/terrainav/field/progress.py)，[登记返程时计算实绩](../../backend/terrainav/field/elapsed.py)。总时长包括暂停，行进与检查各自扣除暂停。未按计划完整到访时保留预算比较，隐藏不对应的分段和整程偏差。见[F+ 回归范围](../round-f-plus/README.md)。

## 2. C 轮基线的三个问题与修复

以下复现描述保留修复前的行为，三个问题均已修复。巡查使用单独的 `classification_status`。候选选择统一合并聚类代表与高分格。补查按 `retry_actions` 逐项开放，模型返回整格时只更新失败字段，再用采纳后的组合检查岸线冲突。

### 优先一 · 选配分类失败会阻断设施巡查

**复现。** 在杭州 3×5 边界使用完整的内存瓦片和固定高程。关闭分类时 15 格可用。让可选分类函数逐格抛出超时，图像仍存在，但 15 格都被写为「地表识别缺失」，按 `missing` 判定可用的格子变为 0。

**原因与影响。** [巡查快照](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/inspection.py#L120)把地表类别请求失败和缺图复用为同一字段。[设施工作台](../../frontend/src/components/dashboard/InspectionWorkspace.vue)据此筛选可见设施、重划后保留的点及起点，[保存校验](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/inspection_history.py#L112)也拒绝相应位置。已有设施存在从当前草稿中消失的风险。本次没有操作真实设施库。

**修改建议。** 分开记录影像可用性、地表分类状态、DEM 状态和业务可用性。分类失败只标注缺项，重新划区时列出将移出的设施，交由用户确认。旧快照按原版本读取。

**验收。** 完整影像下，关闭分类和分类全失败都能使用同一批已有设施。真实缺图继续按旧规则提示。核对同格两处设施、到期事项和起点在重划前后的身份。

### 优先二 · 高分保留规则与提前返回冲突

**复现。** 直接调用 [detect_keypoints](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/path.py#L101)，三个样例均已通过地图模式的 50 分门槛。下表按格分列出候选。

| 输入矩阵的一行 | 65% 分位数 | 修复前返回 | 按函数中“所有 ≥70 分均保留”应返回 |
|---|---:|---|---|
| 70、100 | 89.5 | 100 | 70、100 |
| 80、100 | 93 | 100 | 80、100 |
| 50、80、100 | 86 | 100 | 80、100 |

**原因与影响。** [第 130 行](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/path.py#L130)在分位筛选后不足两点时直接返回，跳过[后续高分合并](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/path.py#L166)。人工仅修订一个格，也可能改变全局分位数及其他候选资格。不能只比较被改格的分数。

**修改建议。** 保留 C 轮 50 分入围、分位数筛选和 70 分补入三个不同概念。先按现有规则让所有分支走同一个去重合并步骤，记录入选原因。若后续改为严格限制候选数量，作为独立的策略版本评估。

**验收。** 上表三例、全空、只有一个有效格、同分、低于 50 分和成片高分分别有断言。检查格号无重复、空洞不会成为候选，并对比候选变化与路线变化。

### 优先三 · 同格既拒判又失败时丢失补查入口

**复现。** 让主类有效、交界因阴影拒判、人工地物字段格式错误，并让两个 DEM 项缺失。[整格状态选择](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/terrain_evidence.py#L174)输出 `abstained`，分数为空，`retry` 为空。各字段原因仍保留。

**原因与影响。** 单个整格状态和单个动作无法同时表达多个问题。[结果面板](../../frontend/src/components/dashboard/MapResultPanel.vue)只在存在该动作时提供重试。[补查合并](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/terrain_evidence.py#L263)依赖来源显示名，按“原值是否成功”选择覆盖范围，后续加入人工证据还需处理锁定和冲突。

**修改建议。** 分开输出展示状态、字段问题与允许动作。显式拒判仍等待新证据，用户可以独立补 DEM，格式失败只修复目标字段。上游若只能按整张图发请求，界面要说明调用粒度，合并时仅写入允许字段。

**验收。** 同一格同时列出拒判原因和可补查项。补高程新增模型调用为 0。解决失败项后仍缺必需证据时维持空分，已经确认或锁定的字段不变。

## 3. C 轮静态风险与当前处理状态

已恢复地图外部请求的 TLS 校验。正式报告图片、统计与旧任务轮询已核对归属。新存储按账户、来源归档与副本版本定位，支持相同请求重放、冲突拒绝及事务回滚。评分不再改写原始字段。浏览器可对当前结果重新归档。

仍需在共享部署前处理旧版非地形报告文件、跨域配置、演示账户和生产数据库回退。活动任务、模型会话和补查锁仍在进程内。下表保留修复前的定位依据，不能据此判断新实现仍有同一缺陷。

以下为源码与部署文件中的观察，未在生产环境进行故障注入、权限探测或压力测试。

| 优先时点 | 证据与潜在影响 | 建议及验收方法 |
|---|---|---|
| 共享部署前 | [外部请求配置](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L36)关闭了部分外部调用的证书和主机名校验。地图采图使用的 `_inspection_tile` 与此路径不同 | 恢复默认验证，按服务配置可信证书。模拟证书验证失败时该来源报错，不将响应当成有效观测 |
| 共享部署前 | [上传和静态产物](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L800)、[统计查询](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L1180)与[旧上传任务轮询](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L776)没有统一采用地形报告的账户校验。全局跨域配置允许任意来源 | 对私有图片、导出、统计和旧任务统一归属检查。旧图链接提供兼容读取。前端按受控方式加载图片，跨域配置按部署来源收敛 |
| 共享部署前 | [测试账户分支](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/database.py#L212)构造临时用户，而[登录](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L894)仍会创建数据库会话。模型客户端保存在进程字典，现有清理线程只处理任务 | 演示账户只在明确的本地配置启用并使用有效用户记录。增加注销、到期回收和并发限额。核对注册用户与演示数据隔离 |
| 保存复核结果前 | [数据库初始化](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/database.py#L93)在主、备库不可用时退回本机 SQLite。[应用启动](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L63)记录建表失败后继续，健康接口只报告进程存活 | 开发和生产分开配置。生产写入失败要明确报错。增加就绪检查、显式迁移及旧数据恢复演练，避免历史被写到另一份库 |
| C.1 前 | [任务与清理](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L94)位于内存。终态任务按创建时间过期，模型会话、锁和最近一次重试结果都依赖进程。归档与计算为两个请求 | 先让归档可独立派生副本，提供保存失败重试。跨进程前把任务状态和幂等键持久化，验证重启、并发采纳、迟到响应与锁超时 |
| C.1 前 | [报告唯一键](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/models.py#L101)为快照与版本。两个副本从同一基准各自生成下一版会争用编号。报告引用文件，巡查记录则内嵌图片 | 复核分支使用独立身份和父版本引用。文件记录归属、摘要与引用关系。删除一个报告不能误删其他版本共用的图片 |
| C.1 前 | [评分函数](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/terrain_evidence.py#L179)直接向传入字段写入贡献，原始状态、模型状态和采用结果共存在格记录里 | 预览使用独立值对象，从当前有效证据重建贡献。原始事实只读。校验取消后原版不变，撤回必需证据后不残留上次分数 |
| C+ 前 | [采图发生在发任务号之前](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L1391)，[重试持锁期间](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/api.py#L1525)会访问外部服务并可能生成图片。浏览器取消等待不等于服务器停止计算 | 先登记任务，再异步执行耗时步骤。短事务校验版本并发布结果。补查超时、客户端重连和取消均保留最新确认版本 |
| D / E 前 | [ACO](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/path.py#L277)使用随机采样和格距。[巡查回放](../../frontend/src/components/dashboard/InspectionWorkspace.vue)用保存的输入及最新回填重新计算。当前两种结果的可复现程度不同 | 保存实际访问序列、单位、策略版本、顺延和返程。地形只改说明或候选集合不变时优先复用原路线，当前预约另列 |
| 数据量上升前 | [巡查任务列表](https://github.com/SW0rds233/TerraiNav/blob/342cc660ae056acbcd508626cf873c3cf088f8a6/backend/inspection_history.py#L136)未分页，地形记录首批有数量限制。旧记录、备份与图片的保留策略不同 | 列表按游标分页，详情按需读取。以历史记录数、图片体积、查询时间和恢复结果作为是否迁移存储的依据 |

## 4. 建议按下面的顺序拆后端

1. **规则优先，已完成。** 固定以上三个小样例。先抽出无 I/O 的候选选择、评分和字段合并，在原有 URL 下替换调用。行为修复与目录迁移分开提交。
2. **分离外部依赖，已完成本轮范围。** 复用现有 `capture_region` 接收瓦片函数的方式。正式模型、瓦片、DEM 与测试替身在同一位置替换。统一缺失、超时和来源记录，保留各模板的尺度要求。
3. **把复核作为独立操作，C.1 已确认。** 草稿只记意图，预览读取原版和人工判据，采纳才在一个事务内生成新版本并检查基准。禁止复用失败重试接口直接覆盖有效判断。
4. **最后移动路由。** 先拆账户与历史，再拆地图任务、巡查及旧上传。保留 `api:app` 和旧记录读取入口。进入多进程部署前验证数据库与文件存储可共享，不能只提高 worker 数量。
