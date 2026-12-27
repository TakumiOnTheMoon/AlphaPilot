# TODAY_COCKPIT_UI 交付报告 — 今日驾驶舱聚合首页

> 规范：`AGENTS.md` §6.1；Commit `style(U16): add zero-migration Today Cockpit overview page`（按指令沿用 `U16` 编号标签；v0.20.0 已有同名编号的哨兵规则视图，本提交仅做零后端改动的前端聚合页）。
> 基线：`c85eb3a`（当前 `origin/main`，含 v0.20.0–v0.21.0；未回退到旧 tag）。

## 完成内容

- 新增 `frontend/src/app/today/page.tsx` 与 `frontend/src/components/TodayCockpit.tsx`：
  - 通过 `Promise.allSettled` 并行聚合 4 个既有接口，任一接口失败仅对应卡片显示「局部降级」提示，不阻塞其他卡片。
  - `F21 POST /api/v1/research/regime/analyze` → 顶部「市场环境徽章 + 当前状态持续天数」。
  - `F19 POST /api/v1/portfolio/rebalance/plan` → 左主卡「偏离预警 & 今日 BUY/SELL 笔数」；读取 `localStorage['alphapilot.portfolio_studio.presets']` 最近组合预设，无预设时展示温和空态与引导链接。
  - `F22 POST /api/v1/portfolio/correlation-risk` → 右主卡「风险集中度 Top 4 资金权重 vs `%RC` 双柱微条 + 分散化比率」。
  - `F13 POST /api/v1/research/digest/preview` + `F23 POST /api/v1/notifications/dispatch` → 底部宽卡「多头共振 ≥3 的 Top 5 标的 + 快照变化 Top 3 + 一键推送」。
  - 每张卡片右上角提供 Deep Link（`/portfolio?view=studio`、`/screener`、`/diagnostics`）；数字统一 `tabular-nums`，低饱和暗/亮自适应样式。
- `frontend/src/components/Nav.tsx` 新增「今日」导航入口与时钟图标；`CommandPalette.tsx` 新增「今日驾驶舱」⌘K 跳转。
- `frontend/src/lib/api.ts` 新增只读 `postDigestPreview` 客户端类型与函数；单测 `frontend/src/test/today_cockpit.test.tsx` 覆盖 4 卡并行渲染、单接口失败局部降级、无预设空态引导与跳转链接断言。

## 红线确认

- **零后端改动、零 Alembic 迁移、零默认开关变更、零账本逻辑改动**；未引入任何新依赖；不新增模拟或伪造数据。
