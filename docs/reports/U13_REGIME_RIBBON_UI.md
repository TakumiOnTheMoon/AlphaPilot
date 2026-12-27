# U13 交付报告 — 市场状态条（Regime Ribbon）与环境徽章

> 规范：`AGENTS.md` §6.1；Commit `style(U13): add market regime ribbon and environment badge UI`。
> 基线：`928662f`（F21）；低饱和度 CSS/SVG，无重图表依赖。

## 完成内容

- 新增 `components/RegimeRibbon.tsx`：低饱和 4 状态色带（连续区间压缩 `segments[]`）、当前市场环境徽章、高波降仓回撤改善提示与分状态表现简表。
- `PortfolioStudioPanel.tsx` 新增「市场状态」Tab（高波现金比例滑块）与顶部当前环境徽章；`/backtest` 顶部挂载 `components/RegimeRibbonCard.tsx`（展开时按需加载自选池状态，零默认外网请求）。
- 单测 `frontend/src/test/regime_ribbon.test.tsx`：色带/徽章/归因表渲染与 `/backtest` 按需加载。
