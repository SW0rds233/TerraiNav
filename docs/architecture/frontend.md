# 工作台拆分与调试计划

[结构总览](README.md) · [后端对应行为](backend.md) · [产品计划](../../TerraiNav-全面升级计划.md)

## 1. C.1 前已拆出的模块

以 C 轮提交为起点，保留 [DashboardView](../../frontend/src/views/DashboardView.vue) 的工作台缓存、[路由入口](../../frontend/src/router/index.ts)、[WorkbenchShell](../../frontend/src/components/dashboard/WorkbenchShell.vue)、原 Logo 和现有样式。下表保留前置整理时的行数。C.1 的复核模块列于表后。

| 页面 | C 轮 → 前置整理行数 | 留在页面的工作 | 抽出的模块 |
|---|---:|---|---|
| [MapAnalysis.vue](../../frontend/src/components/dashboard/MapAnalysis.vue) | 388 → 151 | 页面装配、选中格与地图联动 | [TerrainMapStage.vue](../../frontend/src/features/terrain/TerrainMapStage.vue) 和 [useTerrainLayers.ts](../../frontend/src/features/terrain/useTerrainLayers.ts) 管图层，[TerrainSetupPanel.vue](../../frontend/src/features/terrain/TerrainSetupPanel.vue) 管选区与模型连接，[useTerrainTask.ts](../../frontend/src/features/terrain/useTerrainTask.ts) 管等待、重试、归档与只读恢复 |
| [InspectionWorkspace.vue](../../frontend/src/components/dashboard/InspectionWorkspace.vue) | 552 → 265 | 地图、列表、焦点、保存跳转与重划确认 | [useInspectionRun.ts](../../frontend/src/features/inspection/useInspectionRun.ts) 管任务和回填，[useFacilitySelection.ts](../../frontend/src/features/inspection/useFacilitySelection.ts) 管设施与选择工具，[PointDetails.vue](../../frontend/src/features/inspection/PointDetails.vue) 管详情，[useInspectionPlans.ts](../../frontend/src/features/inspection/useInspectionPlans.ts) 与 [InspectionStrategyPanel.vue](../../frontend/src/features/inspection/InspectionStrategyPanel.vue) 管旧版策略，[planning](../../frontend/src/features/planning) 管 v3 |
| [terrainService.ts](../../frontend/src/components/dashboard/terrainService.ts) | 82 → 89 | 地形请求、版本和配准校验 | [共享 HTTP](../../frontend/src/shared/http/client.ts) 管服务地址和凭据，[useReportMedia.ts](../../frontend/src/shared/http/useReportMedia.ts) 按需取图、复用并释放本地图片地址 |

**图层接口。** 页面传入固定选区、当前视野、格子、起点和结果，接收视野、选格与错误事件。地图内部管理透明度、对照、模式和路径开关。父页只在需要时请求回到全局、聚焦单格或显示路线。没有可评分格时自动打开不确定性图。同一快照的新版本保留用户手动隐藏的路线。重新选区或卸载时取消等高线请求，晚到响应不能覆盖新结果。

**旧版巡查接口。** 页面先将 v1 格号或 v2 设施编号解析为带坐标的访问点，再交给策略模块。输入是起点、按录入顺序排列的全部点和当前到期点。模块复用 [plan](../../frontend/src/components/dashboard/inspectionPlan.ts)，例行计划访问全部点，复查计划按时限筛选。切换策略无须访问地图、账户或模型。面板只传回速度、预算和策略选择。只读回看锁定参数。

### C.1 复核工作台

[MapAnalysis.vue](../../frontend/src/components/dashboard/MapAnalysis.vue) 现为 258 行，负责编排地图、当前格、只读来源与右栏插槽。历史和本次归档均使用服务端返回的历史编号。原报告、采用版及临时预览分开，切换版本不重新选区。

| 职责 | 当前文件 | 单独检查 |
|---|---|---|
| 副本、待审和采纳 | [useReview.ts](../../frontend/src/features/review/useReview.ts)、[verifyReview.ts](../../frontend/src/features/review/verifyReview.ts)、[reviewService.ts](../../frontend/src/features/review/reviewService.ts) | [副本用例](../../frontend/tests/manualReview.test.mjs)核对初判、取消、响应丢失、旧草稿与切换历史 |
| 依据及操作 | [ReviewPanel.vue](../../frontend/src/features/review/ReviewPanel.vue)、[FieldEvidence.vue](../../frontend/src/features/review/FieldEvidence.vue)、[ReviewEditor.vue](../../frontend/src/features/review/ReviewEditor.vue)、[ReviewSelection.vue](../../frontend/src/features/review/ReviewSelection.vue) | 区分事实、待核实线索和必查事项，逐项决定是否预览 |
| 定向重判 | [ModelReview.vue](../../frontend/src/features/review/ModelReview.vue)、[useRejudge.ts](../../frontend/src/features/review/useRejudge.ts) | [发送清单用例](../../frontend/tests/rejudge.test.mjs)覆盖发送确认、会话与选格变化、迟到响应 |
| 差异、回看与导出 | [ReviewDiff.vue](../../frontend/src/features/review/ReviewDiff.vue)、[RevisionHistory.vue](../../frontend/src/features/review/RevisionHistory.vue)、[ReviewExports.vue](../../frontend/src/features/review/ReviewExports.vue) | [地图用例](../../frontend/tests/reviewMap.test.mjs)验证拖动分隔线的裁切与空值标记。实际布局及下载仍需浏览器验证 |

各项结果见[杭州 C.1 定向报告](../round-c1/README.md)。

### C+ 区域和精查

[useLocal.ts](../../frontend/src/features/detail/useLocal.ts) 在页面内共享当前副本和选格，右栏、地图与预览共享同一临时结果。原 Logo 与工作台外壳不变。

| 职责 | 当前文件 | 单独检查 |
|---|---|---|
| 圈选与排除 | [RegionSketch.vue](../../frontend/src/features/detail/RegionSketch.vue)、[RegionEditor.vue](../../frontend/src/features/detail/RegionEditor.vue)、[useRegion.ts](../../frontend/src/features/detail/useRegion.ts) | [区域用例](../../frontend/tests/regions.test.mjs)核对绘制方向、排除、过期响应 |
| 采样和证据 | [RefineEditor.vue](../../frontend/src/features/detail/RefineEditor.vue)、[useRefinement.ts](../../frontend/src/features/detail/useRefinement.ts)、[ChildEvidence.vue](../../frontend/src/features/detail/ChildEvidence.vue) | [精查用例](../../frontend/tests/localAnalysis.test.mjs)核对预算、停止、范围、像素窗和子格中心 |
| 地图与差异 | [LocalMap.vue](../../frontend/src/features/detail/LocalMap.vue)、[localSurface.ts](../../frontend/src/features/detail/localSurface.ts)、[LocalDiff.vue](../../frontend/src/features/detail/LocalDiff.vue) | [采样用例](../../frontend/tests/localSurface.test.mjs)检查边界、空值和粗细格过渡。[杭州报告](../round-c-plus/README.md)列出跨端核对及待验证的交互 |

### D 轮候选与编排

[候选面板和地图](../../frontend/src/features/handoff)从原报告或最新采用版读取事项。[useCandidates.ts](../../frontend/src/features/handoff/useCandidates.ts)管理加载、撤销和版本切换，[selection.ts](../../frontend/src/features/handoff/selection.ts)处理关联与必查状态。只在用户确认带入后跳转，网址使用清单编号。

[useTransfer.ts](../../frontend/src/features/handoff/useTransfer.ts)负责恢复来源和事项，[transfer.ts](../../frontend/src/features/handoff/transfer.ts)按设施编号创建独立的 v2 草稿。[选点和草稿用例](../../frontend/tests/handoff.test.mjs)覆盖同格多设施与移出必查，[审阅控制用例](../../frontend/tests/candidateBoard.test.mjs)覆盖迟到响应和重复操作。体验路径和未测交互见[杭州 D 轮报告](../round-d/README.md)。

### E 轮预算、点位与冻结

[useDraft.ts](../../frontend/src/features/planning/useDraft.ts)合并人工必查、来源约束和临时点。[usePlanner.ts](../../frontend/src/features/planning/usePlanner.ts)为当前工作台提供计划状态。[usePreview.ts](../../frontend/src/features/planning/usePreview.ts)合并连续输入，丢弃旧响应。冻结按钮只接受与当前请求对应的可行结果。

[BudgetPanel.vue](../../frontend/src/features/planning/BudgetPanel.vue)展示策略和增时档位。[PlanMode.vue](../../frontend/src/features/planning/PlanMode.vue)组合分段、对照与约束提示。[PointOptions.vue](../../frontend/src/features/planning/PointOptions.vue)处理每处时间和临时绑定。[restore.ts](../../frontend/src/features/planning/restore.ts)从保存顺序还原地图，旧版格心复制成临时点。见[前端规划用例](../../frontend/tests/planning.test.mjs)、[回放用例](../../frontend/tests/frozenPlan.test.mjs)及[杭州报告](../round-e/README.md)。

### F 轮现场与反馈

- [工作台状态](../../frontend/src/features/field/useField.ts)按当前任务保存事项草稿与冲突版本。[点位核验](../../frontend/src/features/field/PointChecks.vue)和[事项表单](../../frontend/src/features/field/FieldItem.vue)切换时保留输入。409 只替换对应事项的服务器值，保留本地输入，选择核对后仍需显式保存。[实绩](../../frontend/src/features/field/RunTiming.vue)独立核对版本。
- [今日队列](../../frontend/src/features/field/TodayQueue.vue)与[设施档案](../../frontend/src/features/field/FacilityArchive.vue)按需读取。[复查草稿](../../frontend/src/features/field/useToday.ts)复用归档选区，[合并与来源匹配](../../frontend/src/features/field/work.ts)只按设施编号合并到访。预览和冻结携带同一组事项版本。[本格反馈](../../frontend/src/features/field/EvidenceChecks.vue)复用 D 轮来源键，按已保存的证据版本展示。
- [巡查历史](../../frontend/src/features/field/InspectionHistory.vue)按名称和北京时间筛选，地形记录单独加载。回看已有快照时地图跳过外部瓦片和位置搜索。无登录凭据时保留站内目标地址，登录后返回。未提交内容留在当前页面内存。见[杭州验收边界](../round-f/README.md)。

### F+ 轮逐站执行

- [现场摘要](../../frontend/src/features/field/FieldSummary.vue)复用工作台右栏。由[执行面板](../../frontend/src/features/field/ExecutionPanel.vue)定位当前站并打开原点位详情。[操作表单](../../frontend/src/features/field/StepEntry.vue)和[时间线](../../frontend/src/features/field/StepLog.vue)单独维护，区分已离站数、跳站数和本次回填项数。
- [点序规则](../../frontend/src/features/field/execution.ts)从冻结顺序及已确认步骤推导下一步。[执行状态](../../frontend/src/features/field/useExecution.ts)保存待确认输入。409 时显示服务器最新状态，原输入可见，需关闭并核对下一步。页面刷新只恢复已提交内容。逐站模式与整程补录互斥。
- [今日队列](../../frontend/src/features/field/TodayQueue.vue)单列「已安排」并跳到相应任务的点位和事项。未派查且已到期的其余事项才进入草稿。现场时间以北京时间登记，核验的服务器保存时间单列。见[F+ 杭州验收](../round-f-plus/README.md)。

## 2. 下一步按职责迁移

| 优先位置 | 建议拆出 | 单独调试时给什么输入 | 必须能观察到什么 |
|---|---|---|---|
| [MapResultPanel.vue](../../frontend/src/components/dashboard/MapResultPanel.vue) | `EvidenceList.vue`、`CellQueue.vue` | 0 分、缺图、混合缺项、已评分与只读报告 | 分项来源、评分贡献和可用动作互相一致。补查、清单与复核选中同一格 |
| [History.vue](../../frontend/src/components/dashboard/History.vue) | `TerrainReportList.vue`、`ReportOverlay.vue` | 两类历史各自为空、加载失败、无原图和旧报告 | 一类失败不影响另一类。保留旧版下载、删除、回看与复制入口 |
| [workbench.css](../../frontend/src/components/dashboard/workbench.css) · 418 行 | 保留颜色、外壳和响应式规则，分离业务专属图例、抽屉和列表 | 桌面低高度、窄屏抽屉、展开摘要 | 顶栏和地图固定，右栏独立滚动，折叠摘要 48px。迁移样式时再做针对性视觉检查 |

**拆分判断。** 当一个 Vue 文件同时决定请求顺序、业务取舍和 DOM 行为时，优先把能用样例数据单独验证的逻辑抽出。页面承担模块组合与导航。表单管理输入，组合函数管理状态变化，纯函数负责可重算结果。单个页面接近 300 行时建议复查职责，行数只作提示，不为达标增加透传文件。

**避免形成新的大文件。** 复核模块只拥有草稿、字段锁定、冲突与采纳状态。当前采用的报告按快照和版本只读传入。预览由后端按规则生成，前端显示差异与核对版本，避免两套评分公式。切换页面时明确区分缓存停用和真正卸载，过期任务不可覆盖已打开的其他版本。

## 3. 还要理顺的公共依赖

- **账户与请求。** [main.ts](../../frontend/src/main.ts#L76) 和 [router/index.ts](../../frontend/src/router/index.ts#L72) 都有鉴权导航逻辑，分别依赖 Pinia 与浏览器存储。共享 HTTP 已集中账户请求头。后续需统一身份恢复和过期处理。正式报告图片按服务端相对路径取回，不向第三方图片地址发送账户凭据。
- **模型设置。** [Settings.vue](../../frontend/src/components/dashboard/Settings.vue#L243) 调用 [userStore](../../frontend/src/stores/userStore.ts#L149) 持久保存配置，[MapControls.vue](../../frontend/src/components/dashboard/MapControls.vue) 则交换模型会话。应统一为可见的连接状态，停止在持久配置中保存明文密钥，兼容旧配置并明确何时需要重新连接。
- **地图和类型。** [terrainGrid.ts](../../frontend/src/components/dashboard/terrainGrid.ts) 同时声明证据、生成格子、插值和校验。先把 Position、Bounds、投影与格号放入 shared/geo，再将地形证据校验保留在 terrain。地形格与巡查格都叫 missing，但会阻止的操作不同，不能通过共享一个布尔值决定全部动作。
- **旧代码。** 静态搜索只看到 [dashboardStore.ts](../../frontend/src/stores/dashboardStore.ts) 定义 `useDashboardStore`，未发现工作台在使用它。另有空的 TaskList、UploadPanel、ResultsPanel 等文件。先核实路由和外部依赖，再单独清理。帮助、教程、登录等长文件按各自需求处理，避免扩大本次改动范围。

## 4. C.1 前置整理的检查

[地形任务用例](../../frontend/tests/terrainTask.test.mjs)覆盖停止等待后的旧响应、原版重新归档、历史起点与只读状态。停止等待会终止浏览器请求，服务器仍可能继续计算。[重划预览](../../frontend/src/features/inspection/regrid.ts)按坐标计算保留项，[重划用例](../../frontend/tests/regrid.test.mjs)分别检查同格两设施、到期项、起点和旧格号。[文件读取用例](../../frontend/tests/reportPaths.test.mjs)覆盖路径限制和过期请求。[本次检查清单](../pre-c1/README.md)单列了未覆盖的浏览器行为。

## 5. 保留的初次试拆记录

以下结果对应初次拆出图层和巡查策略时的状态。

从仓库根目录运行新增的[模块用例](../../frontend/tests/workbenchModules.test.mjs)。使用现有 Node 24、Vue 和项目依赖，不需要启动 Flask、浏览器或外部地图。

```powershell
node --test frontend/tests/workbenchModules.test.mjs
```

| 检查项 | 本次结果 |
|---|---|
| 无分、修订和换区 | 通过。无分显示不确定性。修订保留手动隐藏，换区恢复默认模式 |
| 等高线竞态 | 通过。重复点击只发一次，请求取消后旧响应不能覆盖新图层或提前结束新请求的加载状态 |
| 杭州五点 | 通过。格 01 出发，4 km/h，58 分钟。录入顺序访问 15，用时 57.3 分钟。就近访问 06 → 07 → 02 → 03，用时 41.3 分钟，顺延 15。均含返程 |
| 同格两设施和无效参数 | 通过。两个设施 ID 独立，只有到期点进入复查。无起点、预算或速度无效时没有误画路线 |
| 独立视图检查 | 使用 Vue 编译器和服务端渲染临时加载两个视图，替换地图依赖。可编辑与只读策略控件、选区和两类图例符合预期。此检查未覆盖真实浏览器交互 |
| 构建 | vue-tsc 与 Vite 生产构建通过。现有环境文件的 NODE_ENV 提示仍在，构建配置未调整 |

初次试拆未运行全量或端到端测试，没有重拍工作台截图。后续若改动投影、插值、距离或预算算法，分别追加 [terrainGrid.test.mjs](../../frontend/tests/terrainGrid.test.mjs) 或 [inspectionPlan.test.mjs](../../frontend/tests/inspectionPlan.test.mjs)。只有触及真实地图事件、页面几何或样式时，再安排相应的浏览器验收。
