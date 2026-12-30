# AlphaPilot UI/UX 设计规格（现代金融终端 · 自适应深浅色）

> 版本：v1.1（2026-12-27；覆盖 `/today`、`/settings`、组合工作室全 Tab 与 S01 游客态）
> 适用范围：`frontend/` Next.js 14 App Router + Tailwind CSS 3 + 原生 SVG；**不引入重型 UI 组件库**。
> 关联：`docs/specs/PRODUCT_REQUIREMENTS_DOCUMENT.md`、`docs/ux-design.md`、`AGENTS.md`
> 原则：**视觉升级不改变既有交互语义与测试断言**；信息密度优先、数字对齐优先、语义色克制。

---

## 1. 设计语言总览

AlphaPilot 采用「**低噪声深色终端 + 清爽浅色工作台**」双主题：

- **深色**：近黑蓝底 `#0b0e14`、卡片 `#131722`、极细边框 `#1f2937`、细网格 `rgba(148,163,184,0.12)`；专业行情终端观感。
- **浅色**：冷白底 `#f8fafc`、卡片 `#ffffff`、极细边框 `#e2e8f0`、辅助面 `#f1f5f9`。
- **强调色**：主操作/选中态高对比中性色或克制蓝 `#3b82f6`；避免大面积高饱和。
- **信息层级**：标题紧凑、说明弱化、关键数字放大并使用等宽数字；卡片圆角 12px、内边距 16~20px。

### 1.1 主题切换规则
- 三态：**跟随系统（system） / 浅色（light） / 深色（dark）**，持久化到 `localStorage` key `alphapilot-theme`。
- 实现：`<html data-theme="light|dark">` + Tailwind `darkMode: "class"`（`dark:` 对应 `html.dark` / `[data-theme=dark]`）。
- **首屏防闪烁**：`<head>` 内联极小脚本在 React 水合前读取存储/`prefers-color-scheme` 并设置主题属性。
- 切换入口：顶栏右侧主题开关（循环：跟随系统 → 浅色 → 深色）；切换即时生效、无整页刷新；同步 `color-scheme`。

---

## 2. 颜色令牌（Design Tokens）

| 语义 | 深色 | 浅色 | Tailwind 约定 |
|------|------|------|---------------|
| 页面底色 `bg` | `#0b0e14` | `#f8fafc` | 语义变量 / `bg-[#0b0e14] dark:...` |
| 卡片/面板 `surface` | `#131722` | `#ffffff` | `bg-white dark:bg-[#131722]` |
| 悬浮/次级面 `surface-2` | `#1a1f2b` | `#f1f5f9` | `bg-slate-50 dark:bg-slate-800/60` |
| 极细边框 `border` | `#1f2937` | `#e2e8f0` | `border-slate-200 dark:border-white/10` |
| 主文字 `fg` | `#e5e7eb` | `#0f172a` | `text-slate-900 dark:text-slate-100` |
| 次文字 `fg-muted` | `#94a3b8` | `#64748b` | `text-slate-500 dark:text-slate-400` |
| 强调主色 `accent` | `#3b82f6` | `#2563eb` | `blue-500 / blue-600` |
| A 股上涨/盈利（柔红） | `#ef4444` | `#dc2626` | `text-rose-500` / `text-red-500` |
| A 股下跌/亏损（翡翠绿） | `#10b981` | `#059669` | `text-emerald-500` / `text-emerald-600` |
| 警示/关注 | `#f59e0b` | `#d97706` | `amber-500 / amber-600` |
| 破坏性/错误 | `#ef4444` | `#dc2626` | `rose/red` |

> **A 股语义色**：涨/盈利 = 柔红，跌/亏损 = 翡翠绿；颜色不单独承载语义，必须同时有 `+/-` 符号或文字标签。

### 2.1 图表配色
- 策略净值 `#3b82f6`；基准 `#94a3b8` 虚线；IS `#f59e0b`；OOS `#10b981`。
- 蒙特卡洛扇形带：5%~95% `rgba(59,130,246,0.14)`，25%~75% `rgba(59,130,246,0.26)`，中位数线 `#3b82f6`。
- 相关性矩阵：正相关柔红、负相关蓝、中性 slate；`|r| > 0.7` 橙色高亮。
- 网格线 `stroke="currentColor"` + `opacity=0.10~0.14`；轴标签 10~11px 且等宽数字。

---

## 3. 排版与数字规范
- 基础字体：`system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans SC", sans-serif`。
- **金额、收益率、涨跌幅、价格、代码、比率、指标统一 `tabular-nums`**，避免刷新抖动。
- 页面标题 `text-xl sm:text-2xl font-semibold tracking-tight`；卡片标题 `text-sm font-semibold`；辅助说明 `text-xs text-slate-500 dark:text-slate-400`。
- 数值保留业务既定精度；缺失统一 `--` 或“暂无数据”。
- 主内容容器：`mx-auto w-full max-w-[1400px] px-4 sm:px-6 lg:px-8 py-5 sm:py-6`；桌面端为侧边栏留位。

---

## 4. 导航骨架（信息架构）

### 4.1 桌面端（≥ lg）
- **左侧分组侧边栏**（固定约 240px，可折叠图标态可选）：
  - 品牌区：AlphaPilot 标识 + 副标题“量化投研终端”。
  - 📊 **行情投研**：市场总览 `/`、多因子选股 `/screener`、自选关注 `/watchlist`、每日简报 `/digest`（及标的搜索 `/securities`）。
  - 🧪 **策略验证**：回测实验室 `/backtest`（策略预设嵌入）、告警中心 `/alerts`（未读徽章）。
  - 💼 **资产账本**：组合与多账户 `/portfolio`。
  - ⚙️ **系统与安全**：系统状态 `/system`、安全设置 `/settings/security`。
- **顶部状态栏**（sticky）：
  - 左侧：移动端菜单按钮（仅移动端）+ 当前页面标识/面包屑占位。
  - 右侧：**`Search (⌘K)` 搜索按钮**（点击或快捷键打开命令面板）、数据源徽章、未读提醒入口、主题切换按钮、认证区（用户名/安全设置/退出 或 登录）。
- 激活态：当前项左侧 2px 强调条 + 浅色背景；`aria-current="page"` 保持。
- 保留所有既有 `data-testid`：`provider-badge`、`unread-badge`、`auth-area`、`auth-username`、`auth-logout`、`auth-login-link`、`security-link`（全页仅出现一次）。

### 4.2 移动端（< lg）
- 侧边栏收起为**抽屉**（顶栏菜单按钮打开，遮罩点击/ESC 关闭）；顶栏不换行溢出。
- 表格横向滚动；卡片网格降为 1 列；触控目标 ≥ 36px。

### 4.3 全局命令面板（⌘K）
- `⌘K` / `Ctrl+K` 唤起；`ESC` 关闭；输入框自动聚焦。
- 分组结果：页面跳转（13 路由关键入口）、股票搜索（本地 `/api/v1/market/search`，最多 10 条，防抖）、常用策略预设/每日简报快捷入口。
- 键盘可达：↑/↓ 选择、Enter 执行、点击遮罩关闭；无结果展示“无匹配结果”。

---

## 5. 公共组件规范

| 组件 | 规格 |
|------|------|
| `Card` | `rounded-xl border border-slate-200 bg-white shadow-sm dark:border-white/10 dark:bg-[#131722]`；标题区与内容区极细分隔线；支持 `data-testid` 透传 |
| `StatGrid` / 指标卡 | 2/3/4 列响应式；小标签 + 大号 `tabular-nums` 数值 + 可选语义色/说明 |
| `TabGroup` | 下划线或胶囊分段；键盘可切换；当前项高对比且 `aria-selected` |
| `Table` | 容器 `overflow-x-auto rounded-xl border`；表头 `text-xs muted`；行 hover 微亮；极细行分隔；数字列右对齐 |
| `Badge` | 圆角胶囊 `text-[11px] font-medium`；低饱和语义底色 + 高对比文字；保留数据源/质量/未读专用样式 |
| `Button` | 主按钮实心高对比、次按钮描边、危险按钮柔红；`disabled:opacity-40`；loading 文案；焦点环可见 |
| `EmptyState` | 虚线极细边框 + 居中说明 + 可选提示；保留 `data-testid="empty-state"` |
| `ErrorState` | 柔红边框/浅底 + 错误信息 + 可选重试；保留 `data-testid="error-state"` |
| 表单控件 | 高度 36px、`rounded-lg`、`border-slate-300 dark:border-white/10 dark:bg-slate-900/60`、focus ring 蓝色 2px |

> 兼容性：组件重构不得改变既有文本、`data-testid`、`aria-*`、按钮语义与点击行为；现有 Vitest 断言继续通过。

---

## 6. 原生 SVG 图表规范

### 6.1 通用
- 响应式：`viewBox` + `w-full h-auto`（或固定高度容器），保留 `role="img"` 与 `aria-label`。
- 内边距：左右 44~52px 容纳轴标签；上下 16~24px。
- 网格：极细横线（4~6 条）+ `opacity=0.12`；不画多余竖线。
- 坐标轴：11px、等宽数字、`text-slate-500 dark:text-slate-400`。
- Tooltip：`<title>` 或自定义悬浮条，内容 `tabular-nums`；Hover 准星 1px 虚线 + 小圆点，跟随最近数据点。
- 渐变：面积/净值填充 `linearGradient` 从 `0.28` 透明度到 `0`。
- 空态：数据不足时组件内显示“暂无数据/数据不足”，不抛异常。

### 6.2 各图表要点
- **K 线图**：蜡烛柔红涨/翡翠绿跌；MA5/10/20/60 细线；B/S 标记；十字准星 + OHLC Tooltip；成交量副图；周期切换保持。
- **净值曲线**：策略线 + 基准虚线 + IS/OOS 切分线；面积渐变；Hover 显示日期与双值。
- **收益分布**：柱状分布 + 均值线 + VaR 标线；柱色按正负柔红/翡翠绿。
- **热力图**：单元格圆角 4px、颜色强度映射、数值直显或悬浮；相关性保留高相关橙色高亮与高相关对列表。
- **策略横向对比图**：2~4 条归一化净值线（蓝/橙/绿/紫），Hover 显示各策略同日期数值对齐；图例清晰。
- **蒙特卡洛 FanChart**：外带 5%~95%、内带 25%~75%、中位线；末端标注分位终值；摘要展示 95% 极端最大回撤与尾部生存概率。
- **IS/OOS 分窗柱状图**：每窗并列 IS/OOS 柱（橙/绿），叠加性能衰减标注；下方明细表。

---

## 7. 交互与动效
- 过渡：`transition-colors` / `transition-shadow` 150~200ms；避免大位移动画。
- Loading：骨架或居中轻量文本；按钮执行中禁用并切换文案（如“运行中…”）。
- 确认：破坏性动作（移除自选、删除预设、冲正）保持明确按钮/二次确认语义。
- 通知：站内徽章计数；错误以卡片/通知文本清晰呈现 `code: message`。

### 7.1 U23 动效系统（8 个开源动效库的适配落地）
> 设计约束：**零新增运行时依赖**、不改变既有交互语义与 `data-testid`、不弯折/模糊数字文本、严格尊重 `prefers-reduced-motion`。

统一缓动令牌（`globals.css` + `src/lib/motion.ts`，Bézier 求解器参考 `gre/bezier-easing` 的 Newton-Raphson + 二分回退）：

| 令牌 | 曲线 | 时长 | 用途 | 借鉴库 |
|------|------|------|------|--------|
| `--ap-ease-snap` / `EASINGS.snap` | `cubic-bezier(0.2, 0, 0, 1)` | 160ms | 按压、主题图标、报价闪烁 | Bézier Easing / Animate UI |
| `--ap-ease-layout` / `EASINGS.layout` | `cubic-bezier(0.22, 1, 0.36, 1)` | 240ms | `TabGroup` 共享胶囊滑动（FLIP） | Motion `layoutId` |
| `--ap-ease-tick` / `EASINGS.tick` | `cubic-bezier(0.16, 1, 0.3, 1)` | 420ms | `RollingNumber` 逐位滚动 | NumberFlow |
| `--ap-ease-reveal` / `EASINGS.reveal` | `cubic-bezier(0.22, 1, 0.36, 1)` | 280ms（45ms 错峰） | `/today` 卡片低幅入场 | React Bits |

落地清单：
- `TabGroup`（`Ui.tsx`）：单一绝对定位胶囊 + `transform/width` 过渡，替代逐按钮背景跳变；`aria-selected` 与键盘语义不变。
- `RollingNumber`（`Ui.tsx` `StatCard` 与 `/today` 关键数字）：仅变化数字位垂直滚入，真实文本节点始终为最终值（`tabular-nums` 与测试/读屏零回归）；首屏与 reduced-motion 不动画。
- 按钮完成态（`TodayCockpit` 一键推送、`PeriodicReportCard` 一键复制）：`ap-press` 按压 + `ap-pop` 勾选回弹，900ms 后复原。
- `CommandPalette`：`.ap-glass` 克制玻璃层（blur 20px + saturate 140% + 指针高光）+ 240ms 入场，**不使用透镜折射避免弯折文字**。
- 顶栏主题图标：`ap-theme-icon` 160ms 微旋。

选型排除：`dnd-kit` 需后端持久化排序字段，否则自选重排在刷新后丢失产生误导；`liquid-glass-react` SVG 折射在 Safari/Firefox 部分支持且影响数据可读性；Animate UI / React Bits 全量原语需引入 Radix/Motion 重型栈，与 §8「不引入重型 UI 库」冲突。

### 7.2 U24 软玻璃流光微组件（零依赖延续）

- `.ap-glow-ring`（`--ap-glow-surface` 主题自适应）：1px 渐变流光描边，仅 hover / focus-within / `data-active` 显现，`::before` 以 `translate3d` GPU 友好扫光；应用于 `CommandPalette` 输入行与顶栏 `Search (⌘K)` 输入条，`.ap-glass` 面板文字零折射。
- `.ap-pill-surface` + `.ap-collapse-grid`（240ms / `--ap-ease-layout`）：`ThinkingPill` 运行态展开步骤清单、完成态平滑收起为 `已完成 · X.Xs` 单行胶囊并可点击重新展开；接入 AI 研究简报与 `TodayCockpit` 加载态（真实进度驱动）。
- `Ui.tsx`：`TabGroup` 滑块升级软玻璃立体感 + `--ap-ease-spring` 弹性过渡 + `accentGlow`；新增 `MorphPill` 档位切换（`aria-pressed` 语义），接入周期复盘周/月报切换。
- `prefers-reduced-motion`：CSS 禁用流光/呼吸/折叠过渡，JS `useReducedMotion` 同步降级，全部 `data-testid` / `aria-*` 保持兼容。

---

## 8. 可访问性与响应式检查清单
- [ ] 图标按钮带 `aria-label`/`title`；表单控件有关联 `label` 或 `aria-label`。
- [ ] 颜色语义同时有符号/文本；焦点环可见；键盘可操作侧边栏抽屉、命令面板、Tab。
- [ ] 深浅色下正文对比度 ≥ 4.5:1；图表关键线 ≥ 3:1。
- [ ] 1440 / 1280 / 768 / 390 宽度下无横向溢出（表格容器内部滚动除外）。
- [ ] 既有 Vitest / Playwright 断言（`data-testid`、文本、角色）100% 保持通过。
- [ ] 不引入除现有依赖外的重型 UI/图表库；如未安装 `lucide-react`，使用内联轻量 SVG 图标且不新增依赖。

---

## 9. 主题与组件落地约束（实现备忘）
1. `tailwind.config.ts` 设置 `darkMode: "class"`；`globals.css` 定义语义 CSS 变量、内联首屏主题脚本与 `tabular-nums` 工具类。
2. `ThemeProvider`（客户端）管理 `system|light|dark`，监听 `matchMedia` 变化；导出 `useTheme` 供顶栏切换与测试。
3. `Nav.tsx` 重构为 `Sidebar + Topbar + MobileDrawer`，保留 `<header>`/`<nav>` 语义与全部既有测试标识；`layout.tsx` 使用 `ThemeProvider` 包裹 `Nav` 与主内容区域。
4. 新增 `CommandPalette.tsx` 挂载于 `layout.tsx`，通过自定义事件打开，避免与路由耦合。


## 10. v0.20–v0.23 新增页面与联动规格（2026-12-27 同步）

1. **`/today` 今日驾驶舱**：顶部市场环境徽章 + 持续天数；左主卡「偏离预警 & 今日 BUY/SELL 笔数」（读取 `localStorage` 最近组合预设，无预设温和空态）；右主卡「风险集中度 Top 4 资金权重 vs `%RC` 双柱微条 + 分散化比率」；底部宽卡「多头共振 ≥3 Top 5 + 快照变化 Top 3 + 一键推送」。`Promise.allSettled` 并行，卡片级降级；每张卡片右上角 Deep Link 至 `/portfolio?view=studio`、`/screener`、`/diagnostics`。
2. **`/settings` 设置中心（5 Tab）**：概览头（当前用户、`SETTINGS_ENCRYPTION_KEY` 就绪绿/琥珀徽章、启用渠道数、一键刷新）；Tab 1 推送渠道（7 卡片，Telegram/飞书突出，密码框 + `****a3f9` +「留空保持不变」+ 保存/测试/删除）；Tab 2 外部 API 与模型（Provider/Base URL/Model/Key）；Tab 3 交易与组合默认（范围提示 + 重置默认）；Tab 4 哨兵规则与订阅；Tab 5 界面与数据偏好（默认首页含 `/today`、主题、小数位、密度、非敏感 JSON 导出）。`Nav` 与 ⌘K 均增「设置中心」入口。
3. **组合工作室新增子 Tab**：「BL 观点融合」（绝对/相对观点增删、置信度滑块、先验 vs 后验对比）、「蒙特卡洛模拟」（纯 SVG 置信锥 Fan Chart + 4 张尾部风险微卡）、「参数高原」（纯 CSS 二维热力矩阵 + 最稳健高原中心 `★`）、「对比擂台」（4 策略 SVG 多线图 + 悬停图例 + KPI 表）；`/screener` 增加因子 Rank IC 横条图；`/diagnostics` 增加哨兵规则与多渠道推送中心区块。
4. **后端偏好联动**：`hooks/useUserPreferences.ts` 优先读取 `/api/v1/settings/preferences`，未登录或失败时优雅回退 `localStorage`/默认值；`TodayCockpit`、`PortfolioStudioPanel`、`AlertRulesPanel` 已接入。
5. **S01 游客态（Default Deny）**：`hooks/useGuestLock.ts` 优先探测 `/api/v1/auth/me`；`AUTH_REQUIRED=true` 且未登录时，隐藏/锁定写操作、同步、推送与配置入口，跳过所有私有接口请求，展示温和「登录以解锁」提示；禁止游客态并发请求私有接口产生满屏 401。

5. 所有新增组件优先使用共享样式常量/小组件，避免重复硬编码颜色；深色以 `dark:` 前缀覆盖，确保浅色默认清晰。
