# TerraiNav 前端重构方案 · 方向 A「作战指挥台」

> 适用场景：中国大学生计算机设计大赛（省赛 / 国赛）作品，现场演示 + 评委浏览 + 作品文档配图
> 文档版本：v1.0（2026-12）
> 范围：只重构 `frontend/`，后端契约、算法（FAHP / ACO / 巡查调度）、数据表结构均不改动

---

## 0. 一页结论

- **视觉方向**：深色「作战指挥台」——卫星底图铺满全屏，信息以浮层、抽屉、状态条呈现，青色单一强调色，数据用等宽字体。
- **技术路线**：**保留 Vue 3.5 + Vite 8 + TS 6 + Pinia 3**，引入 **Naive UI 2（暗色主题）+ Tailwind CSS v4（只做布局工具类）+ lucide 图标 + 自托管字体**。不换 React（理由见 §7.1）。
- **结构动作**：删掉顶部 70px 渐变 header 与 Dashboard 侧栏的重复导航，改为 **64px 图标栏 + 48px 上下文条 + 全屏地图**；`InspectionWorkspace` 与 `MapAnalysis` 合并为一个「工作台」的两种模式。
- **工期**：单人约 4 周；2–3 人并行约 2.5 周；极限冲刺版 10 天（§8.2）。
- **不改**：`inspectionPlan.ts`、`inspectionHistory.ts`、`inspectionResults.ts`、所有 `/api/*` 调用语义。

---

## 1. 目标与成功标准

### 1.1 使用场景

| 场景 | 特征 | 设计要求 |
|---|---|---|
| 现场答辩演示（投影） | 1920×1080、环境光强、评委 3–5 米外看 | 对比度优先、字号下限 14px、动效克制 |
| 评委自行浏览 | 笔记本 13–16 寸、可能断网 | 瓦片降级、空状态完整、无控制台报错 |
| 作品文档截图 | 需要 16:9 高质量截图 | 每屏有"可截图"的完整状态 |

### 1.2 可量化目标（验收时逐条打勾）

| 指标 | 现状 | 目标 |
|---|---|---|
| 首屏可交互（本地） | 未测 | < 1.5s |
| 生产包体积（gzip） | 未测 | < 1.6 MB（含 Leaflet） |
| Lighthouse Performance | 未测 | ≥ 85（桌面） |
| 颜色对比度 | 大量 12px 灰字 | 正文 ≥ 4.5:1，大字 ≥ 3:1 |
| 硬编码色值 | 405 个 | < 40 个（全部在 tokens 中） |
| 字号档位 | 13 档 | 6 档 |
| 导航层级 | 3 层（header + 侧栏 + 页标题） | 1 层（rail）+ 上下文条 |
| 演示动线 | 需讲解者手动找入口 | 3 分钟讲完 6 步，无死路 |

### 1.3 非目标

- 不做移动端 App（只保证 1024px 以上可用，768px 降级为可读）
- 不重写后端、不换数据库、不改鉴权模型
- 不做国际化

---

## 2. 现状诊断（为什么现在"不够好看"）

代码事实（已实测）：

1. **三套视觉语言并存**：全局渐变蓝 `#1a2980 → #26d0ce`（`App.vue:96`、`DashboardView.vue:123`）；地图工作台自成一派青灰 `#155478 / #19364a / #aebfc9`（`InspectionWorkspace.vue`）；`main.css` 里还有第三套 `--primary-color` 变量但几乎没人用（全站仅 16 处 `var()`）。
2. **双层导航 + 重复品牌**：`App.vue` 顶部 70px header（主界面/关于/帮助）+ `DashboardView` 侧栏（地图分析/历史/设置/教程）+ 每页大标题；两处各放一次 Logo。
3. **地图被当卡片**：地图区 `clamp(400px, 55vh, 640px)`，外面套白色圆角卡片 + `padding: 1.5rem`，GIS 产品最贵的地图只占半屏。
4. **没有组件体系**：`input, select, button { padding: .4rem }` 一把梭；图标是手写 SVG path；8 个 0 字节组件（`ResultsPanel.vue`、`TaskList.vue`、`AppHeader.vue`、`common.css` 等）。
5. **逻辑重复**：`router/index.ts` 与 `main.ts` 各写了一份路由守卫；`API_BASE_URL` 在 5–6 个文件里各自 `import.meta.env` 兜底。
6. **细节噪音**：`transition: all .3s` 到处是；`console.log` 遍布 `main.ts`；`index.html` 的 `lang=""`；整站挂 1.35MB 照片背景但 dashboard 又被纯色盖住。

> 结论：这不是"配色丑"，是**结构、尺度、层级**的问题。所以本方案先改骨架，再改皮肤。

---

## 3. 设计概念：「作战指挥台 / Tactical Deck」

### 3.1 三个关键词

**夜间 · 卫星 · 数据密度**

### 3.2 三条结构原则

1. **地图是画布，不是卡片**：地图占满 `100vh - 48px`，所有操作以浮层形式压在地图上。
2. **浮层是工具，抽屉是细节**：常驻操作 ≤ 3 个浮层（任务卡 / 检查点抽屉 / 结果条），其余收进抽屉与弹层。
3. **一层导航**：左侧 64px 图标栏永久存在，页面内不再出现第二套导航。

### 3.3 参考气质

Palantir Gotham（信息密度、深色 + 单强调色）、Anduril Lattice（地图 + 状态条）、Linear（克制、细节）、Vercel Dashboard（卡片与边框的克制用法）。

**明确不要**：渐变按钮、玻璃拟态滥用、发光描边堆叠、满屏动效、彩色图标。

---

## 4. 设计系统（Design Tokens）

> 落地为 `frontend/src/styles/tokens.css`，Tailwind v4 通过 `@theme` 映射，Naive UI 通过 `themeOverrides` 读取同一批变量。改一处，三处生效。

### 4.1 色彩

| Token | 值 | 用途 |
|---|---|---|
| `--tn-bg` | `#060b14` | 应用底色（比纯黑略亮，投影不显脏） |
| `--tn-surface` | `#0d1626` | 面板、抽屉底色 |
| `--tn-surface-2` | `#131f33` | 悬浮、选中、输入框 |
| `--tn-surface-3` | `#1a2942` | 强调块、表头 |
| `--tn-border` | `#22334e` | 1px 常规描边 |
| `--tn-border-strong` | `#2f4566` | hover / 聚焦描边 |
| `--tn-text-1` | `#e9f0fb` | 主文本 |
| `--tn-text-2` | `#a9b9d0` | 次级文本 |
| `--tn-text-3` | `#6d809a` | 辅助说明（仅 ≥13px） |
| `--tn-accent` | `#22d3ee` | 唯一强调色：选中、主按钮、关键数据 |
| `--tn-accent-hover` | `#67e8f9` | hover |
| `--tn-accent-soft` | `rgba(34,211,238,.12)` | 选中底、图表填充 |
| `--tn-warn` | `#f5a524` | 到期复查、超时 |
| `--tn-danger` | `#f43f5e` | 错误、删除 |
| `--tn-ok` | `#34d399` | 完成、已回填 |
| `--tn-info` | `#60a5fa` | 提示、链接 |
| `--tn-scrim` | `rgba(6,11,20,.78)` | 浮层底（配 `backdrop-filter: blur(14px)`） |
| `--tn-grid-line` | `rgba(34,211,238,.35)` | 地图网格线 |

**用色规则（写进代码评审 checklist）**

- 一屏最多出现 **1 个强调色 + 1 个状态色**；`warn/danger/ok` 只用于状态，不做装饰。
- 大面积底色只用 `--tn-bg`；面板一律 `surface` 级，不透明玻璃仅用于浮在地图上的元素。
- 渐变只允许出现在"进度条 / 热力图图例 / 登录页 hero"，**按钮禁止渐变**。

### 4.2 字体与排版

| 角色 | 字体 | 字重 |
|---|---|---|
| 中文 + 拉丁正文 | `Inter Variable` + `Noto Sans SC` | 400 / 500 / 600 |
| 数字、坐标、里程、代码 | `JetBrains Mono` | 400 / 500 |
| 品牌标题 | `Inter` 600，字距 `-0.01em` | — |

自托管（比赛现场可能断网，**禁止 Google Fonts CDN**）：

```
@fontsource-variable/inter
@fontsource/noto-sans-sc
@fontsource-variable/jetbrains-mono
```

**字号阶梯（6 档，替代现在的 13 档）**

| Token | 值 | 用途 |
|---|---|---|
| `--tn-fs-xs` | 12px | 仅限标签、单位、图例（不承载关键信息） |
| `--tn-fs-sm` | 13px | 辅助说明、表格次要列 |
| `--tn-fs-base` | 14px | 正文、表单、按钮（**中文正文默认**） |
| `--tn-fs-lg` | 16px | 面板标题、强调数字 |
| `--tn-fs-xl` | 20px | 区块标题 |
| `--tn-fs-2xl` | 28px | 页面主标题（仅登录/关于页） |

规则：正文行高 1.6；标题 1.3；所有数字加 `font-variant-numeric: tabular-nums`；中文标题不加 `letter-spacing`。

### 4.3 间距 · 圆角 · 层级 · 阴影

```
间距：4 / 8 / 12 / 16 / 24 / 32 / 48
圆角：6（控件） / 10（面板） / 14（大浮层） / 999（标签）
层高：地图 0 · 浮层 20 · rail/顶栏 40 · 抽屉 60 · 弹窗 100 · toast 200
```

阴影几乎不用——暗色下用 **1px 边框 + 轻微内发光** 表达层级：

```css
--tn-panel-shadow: 0 1px 0 rgba(255,255,255,.03) inset, 0 18px 40px rgba(0,0,0,.45);
```

### 4.4 图标与插图

- 图标：`lucide-vue-next`，统一 16px（控件内）/ 20px（导航），线宽 1.75。
- 空状态：不用插画大图，用「大号 lucide 图标 + 一句解释 + 一个主操作」。
- 状态点：8px 圆点 + 文字，颜色只取 `ok/warn/danger`。

### 4.5 地图视觉（关键）

- **底图**：继续用 Esri World Imagery（现行），但统一调色，避免卫星图偏亮跳出界面：
  ```css
  .leaflet-tile-pane { filter: saturate(.88) brightness(.86) contrast(1.06); }
  ```
- **备用底图**：CARTO `dark_all`、Esri `World_Dark_Gray_Canvas`；后端已有 `/api/tile/<source>/<z>/<x>/<y>.png` 代理，可新增 `source=dark` 走服务端缓存（同时解决赛场网络问题）。
- **网格**：线 `--tn-grid-line` 1px；已分析格填充 `--tn-accent-soft`；缺失/识别失败格用 45° 斜线 pattern + `rgba(148,163,184,.18)`。
- **热力图**：沿用后端生成图，但改色带为 **inferno/turbo 的提亮版**（暗底上 viridis 的深紫端会糊成一片），叠加透明度 0.72，并补**图例条**（低→高 + 数值）。
- **标注**：检查点用「圆形编号 + 状态环」，起点用菱形；标签深色底 + 白字，避免直接压在地形上。
- **控件**：右下角竖排 `+ / − / 定位`；左下角等宽字体显示 `lat, lng · 格 (r,c) · 比例尺`；右上角图层切换（卫星 / 暗色 / 地形）。

### 4.6 动效

| 场景 | 时长 | 曲线 |
|---|---|---|
| hover / 按压 | 120ms | ease-out |
| 面板滑入 / 抽屉 | 200ms | `cubic-bezier(.2,.8,.2,1)` |
| 地图 flyTo / fitBounds | 400ms | ease-in-out |
| 数字变化 | 250ms | 计数动画（仅关键指标） |

强制 `@media (prefers-reduced-motion: reduce)` 关闭非必要动效；禁止 `transition: all`。

### 4.7 无障碍与投影可读性

- 正文 ≥ 14px；辅助文字 13px 且颜色 ≥ `--tn-text-2`。
- 焦点环：`outline: 2px solid var(--tn-accent); outline-offset: 2px`（现有着色 `#167bab` 可保留语义，改色即可）。
- 状态变化用 `aria-live="polite"` 播报（分析进度、保存结果）。
- 地图操作提供键盘替代：方向键平移、`+/-` 缩放、`Esc` 关闭面板（现有 Esc 逻辑保留）。
- **投影备用主题**：提供 `light` 主题一键切换（同一套 token 的另一组值），答辩现场若投影发灰立即切浅色。

---

## 5. 信息架构与导航

### 5.1 新 AppShell

```
┌──────┬───────────────────────────────────────────────────────────────┐
│ 64px │ 48px 上下文条： 任务名 · 状态点 · 步骤指示      [切换模式] [?] │
│ rail ├───────────────────────────────────────────────────────────────┤
│      │                                                               │
│  🗺   │   ┌──────────────────┐                        ┌─────────────┐ │
│  🕘   │   │ 任务卡（可折叠）  │                        │ 检查点抽屉   │ │
│  ⚙   │   │ 行/列 · 识别开关  │        MAP             │ 列表 / 详情  │ │
│  📖   │   │ [固定视野并分析]  │      (full-bleed)      │ 结果回填     │ │
│      │   └──────────────────┘                        └─────────────┘ │
│      │   ┌─────────────────────────────────────────────────────────┐ │
│  👤   │   │ 结果条：方案 A / 方案 B 对比 · 覆盖 4/5 · 41.3 min · 4.2km│ │
│      │   └─────────────────────────────────────────────────────────┘ │
└──────┴───────────────────────────────────────────────────────────────┘
```

- **Rail**：图标 + tooltip，仅 4 项：工作台 / 历史 / 设置 / 文档；底部头像菜单（关于、退出）。
- **上下文条**：显示当前任务名、保存状态（已保存 / 有未保存修改）、模式切换（巡查编排 ↔ 地形分析）、帮助入口。
- **面板**：桌面 320–360px，可折叠为图标；`< 1280px` 默认折叠，`< 1024px` 变底部抽屉。

### 5.2 路由表（旧 → 新）

| 旧路由 | 新路由 | 处理 |
|---|---|---|
| `/login` | `/login` | 重做视觉，逻辑不变 |
| `/dashboard/map-analysis` | `/workbench?mode=inspection` | **主入口**，巡查编排模式 |
| `/dashboard/terrain-analysis` | `/workbench?mode=terrain` | 旧 MapAnalysis 并入同页第二模式（保留全部功能，导航不再单列） |
| `/dashboard/history` | `/history` | 重做卡片列表 |
| （新增） | `/missions/:id` | 历史只读回看（替代现在 `locked` 状态混在工作台里） |
| `/dashboard/settings` | `/settings` | 重做，模型配置并入 |
| `/dashboard/tutorial` + `/help` | `/docs` | 合并为文档页（左侧锚点导航） |
| `/about` | `/about` | 重做排版 |

- 守卫只保留一份（`router/index.ts`），删掉 `main.ts` 里的重复实现。
- 深链接：`/workbench?mode=inspection&copy=<runId>` 保留现有"复制并调整"能力；`/history?status=due` 支持筛选。
- 旧路径保留 301 式重定向，避免文档/书签失效。

### 5.3 全局状态模型

| Store | 职责 |
|---|---|
| `useSessionStore` | 登录态、token、用户偏好（主题、autoSave） |
| `useMissionStore` | 选区 bounds、网格 cells、检查点、起点、速度、预算、两套方案结果 |
| `useSettingsStore` | AI 服务商、baseURL、model、密钥（沿用现有两套 localStorage 的**迁移合并**） |
| `useHistoryStore` | 列表、分页、筛选、revision |

---

## 6. 逐屏设计

### 6.1 登录页

**目标**：3 秒建立"专业军事系统"印象，同时不拖慢评委进入演示。

- 布局：左 55% 品牌区（深色 + 等高线/地形网格纹理 + 一句话定位 + 版本号），右 45% 表单卡。
- 表单：`n-input` 大尺寸、`n-button` 主按钮贯通宽度；登录/注册用 `n-tabs` 切换，不再做"翻转卡片"。
- 移除 `background1.jpg` 照片背景。
- 演示便利：预填 `admin / 123456` 的"演示账号"提示（先与后端确认是否保留该弱口令，见风险表）。
- 验收：断网可登录（本地校验/后端可用时）、错误提示不抖动、Tab 顺序正确。

### 6.2 巡查工作台（核心屏）

三种状态，对应现在散落在页面里的表单：

**状态 A · 选区（未分析）**
- 任务卡：行 × 列（步进器 + 预设 3×5 / 5×5）、"地表识别"开关、主按钮「固定视野并分析」。
- 地图上显示半透明选区框 + 尺寸提示。
- 主按钮下方一行说明：预计调用模型次数、预计耗时。

**状态 B · 编辑（已分析）**
- 顶部上下文条变成步骤条：`① 固定视野 ✓ → ② 标点（0/5）→ ③ 方案对比`。
- 地图工具改为分段控件（`n-radio-group` 按钮型）：设置起点 / 添加检查点 / 标记到期。
- 检查点抽屉：列表项 = 编号圆点 + 名称 + 到期标记 + 状态；点击展开详情（名称、检查事项、移除）。
- 结果条：两套方案并排卡片——覆盖 `4/5`、里程 `4.2 km`、用时 `41.3 min`、超时顺延列表；用**横向条形对比**替代 `<table>`。
- 底部固定操作条：任务名 + 「保存到历史记录」（主按钮）+ 未保存提示。

**状态 C · 锁定（历史回看）**
- 进入即只读；顶部显示任务名 + 时间；抽屉里是「结果回填」表单（已完成 / 发现异常 / 需复查 + 备注）。
- 保留 `KeepAlive` 行为：切换检查点不丢未提交输入。

**验收**：1024px 下不出现横向滚动；地图 ≥ 60% 屏宽；所有状态可用键盘完成；Esc 逐层关闭。

### 6.3 历史记录

- 卡片网格（1/2/3 列自适应），每卡：任务名、创建时间、`3×5`、覆盖 `4/5`、状态标签（进行中/已完成/有异常/到期）、缩略图（地图截图或热力图）。
- 顶部：搜索框 + 状态筛选 + 时间范围；右侧「新建任务」。
- 点击卡片 → `/missions/:id`；卡片操作菜单：复制并调整、删除、导出。
- 空状态：图标 + "还没有巡查任务" + 主按钮。

### 6.4 设置

- 左侧分组：**AI 模型** / 地图 / 账户 / 实验特性。
- AI 模型：服务商选择（DashScope / DeepSeek / Moonshot / 自定义）→ baseURL、model、API Key、并发数；右侧「测试连接」按钮返回延迟与模型名。
- 明确"密钥只存在浏览器本地"的说明文案（现在有两套 key 存储，重构时合并为一份并做迁移）。
- 保存即生效，无"保存"按钮的歧义：用"自动保存 + 已保存状态点"。

### 6.5 文档页（帮助 + 教程合并）

- 左侧目录锚点（快速开始 / 选区与网格 / 检查点 / 两种策略 / 历史与回填 / 常见问题），右侧 72ch 正文。
- 内嵌 3 张截图/GIF（选中、对比、回填），全部使用新 UI 截图。

### 6.6 全局状态

| 状态 | 设计 |
|---|---|
| 加载 | 骨架屏（面板 3 行 shimmer），不用全屏遮罩转圈 |
| 空 | lucide 图标 + 一句话 + 主操作 |
| 错误 | 顶部 `n-alert` 条 + 重试按钮，保留已输入数据 |
| 离线/瓦片失败 | 地图角标"底图离线" + 切备用底图 + 提示可继续操作 |
| 保存冲突 | 抽屉式提示（revision 冲突时展示"服务器版本 / 你的版本"） |

---

## 7. 技术选型

### 7.1 框架：保留 Vue 3（不建议换 React）

| 维度 | 保留 Vue 3 | 换 React |
|---|---|---|
| 现有代码 | 0 行重写 | 全部页面 + 逻辑重写（约 6–8k 行） |
| Leaflet 集成 | 已验证的 `MapSelector` 直接复用 | 需重写命令式地图生命周期 |
| 生态匹配 | Naive UI 是 Vue 原生 | shadcn/ui 更成熟，但需重搭 |
| 工期 | 4 周 | 8–10 周 |
| 评分收益 | 无差异（评委看产品，不看框架） | 无 |

**结论**：换框架纯亏。若团队强烈想练 React，建议赛后再做，不与比赛抢时间。

### 7.2 UI 层：Naive UI + Tailwind v4（分工明确）

| 层 | 用什么 | 规则 |
|---|---|---|
| 组件（按钮/输入/表格/抽屉/弹窗/消息） | **Naive UI** | 只用基础组件，不整页套用它的布局 |
| 布局（flex/grid/间距） | **Tailwind v4** | 只写布局与排版工具类，不写颜色（颜色走 token） |
| 主题 | `n-config-provider` + `darkTheme` + `themeOverrides` + CSS 变量 | 单一来源 `tokens.css` |
| 图标 | `lucide-vue-next` | 禁止再手写 path |

注意事项：

- Tailwind 的 preflight 会重置 `button/input` 样式，与 Naive UI 的 CSS-in-JS 基本不冲突，但需要把 Tailwind 的 `base` 层放在 Naive 之前；若冲突，关闭 preflight（`@import "tailwindcss" layer(base)` 或 `corePlugins.preflight=false`）。
- 按需引入：`unplugin-vue-components` + `NaiveUiResolver`，避免整包 400KB。
- 禁止再用 scoped CSS 堆颜色；页面样式只允许布局与个别微调。

### 7.3 图表

- **方案对比/威胁分布/巡查用时**：ECharts 6（按需引入 `BarChart`、`LineChart`、`RadarChart`、`GraphicComponent`），约 +90KB gz。
- **微型指标（覆盖率、用时）**：纯 SVG/CSS 条，不引入图表库。
- 热力图仍用后端生成图片 + 前端叠加图层（保持现状，避免重复造轮子）。

### 7.4 地图

- 保留 Leaflet 1.9.4，封装为 `composables/useLeafletMap.ts`：创建、图层、fitBounds、flyTo、销毁、ResizeObserver。
- 瓦片源抽象为 `tileSources.ts`：`satellite | dark | terrain`，全部走统一 `{z}/{x}/{y}` 模板；暗色源可复用后端 `/api/tile` 代理以规避 CORS/断网。
- 网格、检查点、路径、热力图拆成独立 Layer 模块，用 store 驱动，避免组件里 500 行命令式代码。
- 评估项（非必须）：MapLibre GL 可做 3D 地形，但比赛收益/风险比不划算，本期不做。

### 7.5 字体与资源

```bash
pnpm add @fontsource-variable/inter @fontsource/noto-sans-sc @fontsource-variable/jetbrains-mono
```

- 只引入 400/500/600 三个字重；中文用 `unicode-range` 自动子集化（Fontsource 已处理）。
- 删除 `public/pictures/background*.jpg` 等 3.4MB 无用图；Logo 换 SVG（现为 124KB PNG + CSS 反色）。
- `index.html`：`lang="zh-CN"`、`theme-color`、`<link rel="preload">` 首屏字体。

### 7.6 API 层收敛

新增 `src/lib/api.ts`：

```ts
export const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000' })
// 统一：超时、错误归一化、X-Session-Token 注入、401 跳登录
```

- 删除 5–6 处重复的 `API_BASE_URL` 定义（`userStore.ts`、`inspectionHistory.ts` 等改为引用）。
- 保留现有端点语义：`/api/analyze_map_region`、`/api/map_overlay`、`/api/geocode`、`/api/history`、`/api/auth/*`、`/api/inspection_runs/*`、`/api/tile/*`。
- 请求层加 `AbortController`，切页取消在途请求（现在快速切换会串数据）。

### 7.7 目录结构

```
src/
├─ styles/
│  ├─ tokens.css          # 唯一颜色/字号/间距来源
│  └─ base.css            # reset + 字体 + 滚动条
├─ components/
│  ├─ ui/                 # 薄封装：TButton, TPanel, TStat, TEmpty, TStatusDot
│  ├─ shell/              # AppShell, RailNav, ContextBar
│  └─ map/                # MapCanvas, GridLayer, PointLayer, HeatLayer, MapHud
├─ features/
│  ├─ workbench/          # 巡检编排 + 地形分析两模式
│  ├─ history/
│  ├─ settings/
│  └─ docs/
├─ stores/                # session / mission / settings / history
├─ lib/                   # api.ts, format.ts, tileSources.ts
└─ router/
```

### 7.8 关键代码示例

**tokens.css**

```css
:root {
  --tn-bg: #060b14; --tn-surface: #0d1626; --tn-surface-2: #131f33; --tn-surface-3: #1a2942;
  --tn-border: #22334e; --tn-border-strong: #2f4566;
  --tn-text-1: #e9f0fb; --tn-text-2: #a9b9d0; --tn-text-3: #6d809a;
  --tn-accent: #22d3ee; --tn-accent-hover: #67e8f9; --tn-accent-soft: rgba(34,211,238,.12);
  --tn-warn: #f5a524; --tn-danger: #f43f5e; --tn-ok: #34d399; --tn-info: #60a5fa;
  --tn-scrim: rgba(6,11,20,.78);
  --tn-fs-xs: 12px; --tn-fs-sm: 13px; --tn-fs-base: 14px; --tn-fs-lg: 16px; --tn-fs-xl: 20px;
  --tn-r-sm: 6px; --tn-r-md: 10px; --tn-r-lg: 14px;
  --tn-sp-1: 4px; --tn-sp-2: 8px; --tn-sp-3: 12px; --tn-sp-4: 16px; --tn-sp-6: 24px; --tn-sp-8: 32px;
  --tn-panel-shadow: 0 1px 0 rgba(255,255,255,.03) inset, 0 18px 40px rgba(0,0,0,.45);
}
```

**Naive UI 主题覆盖**

```ts
// lib/theme.ts
import { darkTheme, type GlobalThemeOverrides } from 'naive-ui'

export const theme = darkTheme
export const overrides: GlobalThemeOverrides = {
  common: {
    primaryColor: '#22d3ee',
    primaryColorHover: '#67e8f9',
    primaryColorPressed: '#06b6d4',
    bodyColor: '#060b14',
    cardColor: '#0d1626',
    modalColor: '#0d1626',
    popoverColor: '#0d1626',
    borderColor: '#22334e',
    textColorBase: '#e9f0fb',
    textColor2: '#a9b9d0',
    textColor3: '#6d809a',
    borderRadius: '10px',
    fontSize: '14px',
    fontFamily: "'Inter Variable','Noto Sans SC',system-ui,sans-serif",
  },
  Button: { borderRadiusMedium: '8px', heightMedium: '34px' },
  Input: { borderRadius: '8px' },
  DataTable: { thColor: '#131f33', tdColor: '#0d1626' },
}
```

**浮层面板组件骨架**

```vue
<template>
  <section class="tn-panel" :class="{ 'is-floating': floating }">
    <header v-if="$slots.title" class="tn-panel__head">
      <h2 class="tn-panel__title"><slot name="title" /></h2>
      <slot name="actions" />
    </header>
    <div class="tn-panel__body"><slot /></div>
  </section>
</template>

<style scoped>
.tn-panel { background: var(--tn-surface); border: 1px solid var(--tn-border); border-radius: var(--tn-r-md); }
.is-floating {
  position: absolute; z-index: 20; backdrop-filter: blur(14px);
  background: var(--tn-scrim); box-shadow: var(--tn-panel-shadow);
}
.tn-panel__head { display: flex; align-items: center; justify-content: space-between; padding: 10px 14px; border-bottom: 1px solid var(--tn-border); }
.tn-panel__title { margin: 0; font-size: var(--tn-fs-base); font-weight: 600; color: var(--tn-text-1); }
.tn-panel__body { padding: 14px; color: var(--tn-text-1); }
</style>
```

---

## 8. 迁移路线图

### 8.1 标准版（单人 ~4 周 / 3 人并行 ~2.5 周）

| 阶段 | 内容 | 产出 | 验收 | 单人 |
|---|---|---|---|---|
| S0 基建 | tokens、字体、Tailwind、Naive、lucide、`api.ts`、删除全局冲突样式与空组件 | 可运行的"空壳" | `build` 通过；旧页面仍可访问 | 2–3 天 |
| S1 外壳 | AppShell（Rail + ContextBar）、路由迁移与重定向、登录页 | 新壳 + 新登录 | 6 条路由可达，守卫只一份 | 3–4 天 |
| S2 地图内核 | `useLeafletMap`、瓦片源抽象、网格/检查点/热力图图层、HUD 坐标条 | 地图组件库 | 选区/缩放/瓦片切换/网格渲染正确 | 3–4 天 |
| S3 工作台 | 选区/编辑/锁定三态、任务卡、检查点抽屉、方案对比、保存 | 核心屏 | 全流程可跑通、键盘可操作 | 5–7 天 |
| S4 其余页 | 历史卡片、设置、文档、关于、错误/空/加载 | 全部页面 | 无死链、无控制台报错 | 4–5 天 |
| S5 打磨 | 投影主题、动效、a11y 复检、性能、截图与演示脚本 | 可演示版本 | §11 DoD 全绿 | 3 天 |

**3 人分工建议**：A = S0 + S1 + S5（设计系统与外壳）；B = S2 地图内核；C = S3/S4 业务页面；S3 开始后 A/C 结对做工作台。

### 8.2 冲刺版（10 天，只求"明显变好看且能演示"）

| 天 | 任务 |
|---|---|
| D1–D2 | tokens + 字体 + Naive 接入 + AppShell（先不做 Tailwind 全量迁移） |
| D3–D4 | 登录页 + 历史页（卡片化，最快见效） |
| D5–D7 | 工作台重排：地图全屏 + 两个浮层 + 底部结果条（功能不动，只搬家） |
| D8 | 设置页换组件 + 文档页合并 |
| D9 | 对比度/字号/空状态/错误态 |
| D10 | 演示脚本 + 录屏 + 截图 + 回归 |

**降级策略**：Tailwind 可整体跳过（只用 Naive + 手写少量布局 CSS）；ECharts 可跳过（方案对比用 CSS 条）。

### 8.3 并行与回滚

- 新壳走 `feat/ui-v2` 分支，旧路由在新壳里用 `<component :is>` 临时包一层，逐页替换。
- 每阶段结束打 tag（`ui-v2-s0` …），演示前冻结。
- 不做"大爆炸"式一次性替换：任何时刻 `main` 都能跑。

---

## 9. 竞赛专项

### 9.1 3 分钟演示脚本

| 时间 | 画面 | 讲解点 |
|---|---|---|
| 0:00–0:20 | 登录 → 工作台 | "面向复杂地形的无人机巡查系统，深色指挥台界面" |
| 0:20–0:50 | 框选 3×5 区域 → 固定视野并分析 | "切块并行调用视觉大模型，识别高程/坡度/地表类型" |
| 0:50–1:30 | 热力图 + 威胁评分 + ACO 路径 | "FAHP 六因子加权，蚁群算法规划航线" |
| 1:30–2:10 | 添加检查点 → 两种策略对比 | "同一时限下，录入顺序 vs 就近巡查，覆盖 1/5 vs 4/5" |
| 2:10–2:40 | 保存 → 历史 → 回填结果 | "结果回填、到期复查清单、只读回看" |
| 2:40–3:00 | 设置页多服务商切换 | "不绑定单一模型，可切换 DashScope/DeepSeek/Moonshot" |

### 9.2 投影与离线

- 现场默认深色；准备 `?theme=light` 一键切换（投影发灰时用）。
- 瓦片：提前在赛场网络下预加载演示区域，或依赖后端 `/api/tile` 缓存；再准备 1 段 60s 录屏兜底。
- 演示数据：预置 2 条历史任务（一条含到期复查），避免现场"从零造数据"。

### 9.3 评分点映射

| 评分维度 | 对应设计动作 |
|---|---|
| 创新性 | 多服务商 AI 切换、双策略调度对比、结果回填闭环——在 UI 上"看得见" |
| 完成度 | 三态完整（选区/编辑/锁定）、空/错/载、历史回看 |
| 界面设计 | 统一 token、地图全屏、信息层级、投影可读 |
| 技术难度 | ACO/FAHP 可视化、热力图图例、实时指标 |

### 9.4 交付物

- 1920×1080 截图 8 张（登录、选区、热力图、路径、对比、回填、历史、设置）
- 30s 演示 GIF（放作品文档首页）
- 1 页"设计说明"（配色/字体/布局三张图 + 一段话），可直接进文档

---

## 10. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| Naive UI + Tailwind 样式冲突 | 控件变形 | 先接 Naive 再接 Tailwind；关闭 preflight 或限定 `@layer`；只允许 token 颜色 |
| 包体积膨胀 | 首屏变慢 | 组件按需引入；ECharts 按需；字体子集；`manualChunks` 拆 Leaflet |
| 暗色投影发灰 | 评委看不清 | 备用 light 主题 + 现场预演；避免纯黑与 1px 浅灰字 |
| 赛场断网 | 地图空白 | 后端瓦片代理缓存 + 离线演示图 + 录屏 |
| 工期失控 | 比赛前没做完 | 冲刺版 10 天路径；每阶段可交付；S3 之后随时可冻结 |
| 双份 UI 并存期 bug | 演示翻车 | 新壳内旧页面原样嵌入；不做跨页状态共享改造 |
| 密钥页面被评委看到 | 尴尬 | 设置页密钥默认打码，仅本地存储，演示前清空 |
| 团队不熟 Naive | 拖慢 | S0 用 1 天做"组件样例页"，统一用法后再铺开 |

---

## 11. 验收清单（Definition of Done）

- [ ] 全站无硬编码颜色（除 tokens 与地图图层）；字号只用 6 档
- [ ] 6 条路由全部可达，旧路由 301 重定向
- [ ] 工作台三态（选区/编辑/锁定）完整，键盘可完成全流程
- [ ] 地图 ≥ 70% 屏宽，1024px 无横向滚动
- [ ] 空/错/载/离线四类状态有设计
- [ ] 对比度：正文 ≥ 4.5:1（用 Lighthouse/axe 复查）
- [ ] `npm run build` 通过；首屏 < 1.5s；gzip < 1.6MB
- [ ] 控制台零报错、零 404（字体/图片/瓦片）
- [ ] light 主题可切换且可读
- [ ] 演示脚本 3 分钟走通两遍，含断网降级

---

## 附录 A · 旧值 → 新值映射速查

| 旧 | 新 |
|---|---|
| `#1a2980`（主蓝，51 次） | `--tn-accent`（青）或 `--tn-text-1` |
| `#26d0ce`（渐变青） | `--tn-accent` |
| `#4a6cf7` | `--tn-info` |
| `#f8fafc` / `#f9fafb` | `--tn-bg` / `--tn-surface` |
| `#e5e7eb`（边框，51 次） | `--tn-border` |
| `#4b5563` / `#6b7280` / `#9ca3af` | `--tn-text-1/2/3` |
| `#155478` / `#19364a` / `#aebfc9`（工作台青灰） | 统一到 `--tn-accent` / `--tn-text-*` / `--tn-border` |
| `background1.jpg` 照片背景 | 删除 |

## 附录 B · 组件清单（新建）

| 组件 | 职责 |
|---|---|
| `AppShell` | rail + context bar + 内容槽 |
| `RailNav` | 4 个图标项 + 账户菜单 |
| `ContextBar` | 任务名、保存状态、模式切换、帮助 |
| `MapCanvas` | Leaflet 容器 + 图层注册 + HUD |
| `GridLayer` / `PointLayer` / `HeatLayer` | 地图图层 |
| `TaskCard` | 行/列、识别开关、分析按钮 |
| `PointDrawer` | 检查点列表/详情/回填 |
| `PlanCompare` | 两方案对比卡片 + 条形图 |
| `StatusBar` | 底部结果条（覆盖/里程/用时） |
| `TEmpty` / `TError` / `TSkeleton` | 状态组件 |
| `ProviderForm` | 服务商 + 密钥 + 测试连接 |

## 附录 C · 一期不做（防止范围蔓延）

- 3D 地形 / MapLibre
- 移动端专属布局
- 国际化
- 主题编辑器（只做 dark/light 两套）
- 后端接口调整（含新增鉴权）
