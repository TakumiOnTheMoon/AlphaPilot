# U05 交付报告 — `/diagnostics` 页内锚点导航 & 书签对比区视觉收口

> 规范：`AGENTS.md` §6.1；Commit `style(U05): add diagnostics section anchor nav and polish bookmark diff table`。
> 基线：`c6fbff3`（A05）；遵循极简、克制、Apple-inspired 暗/亮自适应设计。

## 完成内容

### 1. `/diagnostics` 轻量页内锚点导航
- `app/diagnostics/page.tsx` 顶部新增 sticky 可横向滚动胶囊导航（总览 / 运行配置 / 评分榜 / 批量压测 / 告警预览 / 数据巡检 / 任务与事件），点击平滑滚动至对应区块 `id`（`scroll-mt-28` 避免被顶栏遮挡）；`aria-label` 与 `focus-visible` 支持。
- 为 7 个区块包裹语义 `id` 锚点容器。

### 2. `BacktestBookmarks.tsx` 并排对比表收口
- 将双书签对比卡片改为结构化并排表格（策略/执行模式/参数个数/参数明细），`tabular-nums` 右对齐、窄屏 `overflow-x-auto` + `whitespace-nowrap`；严格状态机模式以低饱和度翡翠绿突出，不过度花哨。

### 3. 测试与验证
- 扩展 `frontend/src/test/diagnostics-page.test.tsx`（锚点导航渲染、7 个 `href` 目标与区块存在性、配置/Dry-Run/压测 mock）。
- `analytics_diff_heatmap.test.tsx`（F05 较上期变化胶囊条渲染）与 `backtest_bookmarks_dryrun.test.tsx` 通过；`npm run typecheck` 通过。

## 影响与边界
- 仅样式与交互，无业务计算口径/默认配置/迁移变更。
