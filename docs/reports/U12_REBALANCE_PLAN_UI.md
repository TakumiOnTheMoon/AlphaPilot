# U12 交付报告 — `/portfolio` 调仓计划 Tab

> 规范：`AGENTS.md` §6.1；Commit `style(U12): add rebalance plan tab to portfolio studio`。
> 基线：`aa697f1`（F20）；既有 3 个 Tab 零回归。

## 完成内容

- `PortfolioStudioPanel.tsx` 新增 Tab「调仓计划」：持仓输入/编辑（代码、当前股数、可用现金）+「从资产池填充持仓」、偏离阈值/最小交易额/整手数输入、买卖金额平衡条形图（低饱和绿/红语义色）、`tabular-nums` 可执行调仓表与「导出调仓 CSV」按钮。
- `lib/api.ts` 新增 `postRebalancePlan` / `exportRebalancePlanCsv` 及对应类型。
- 前端单测补充至 `frontend/src/test/portfolio_studio.test.tsx`：持仓填充、计划表/平衡条渲染、CSV 导出触发。
