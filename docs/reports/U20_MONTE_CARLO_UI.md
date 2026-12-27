# U20 交付报告 — 纯 SVG 蒙特卡洛置信锥与尾部风险卡

> 规范：`AGENTS.md` §6.1；Commit `style(U20): add Monte Carlo fan chart and CVaR diagnostics UI`。
> 基线：`edb66b1`（F28）；纯 SVG，零图表库依赖。

## 完成内容

- 新增 `components/MonteCarloFanChart.tsx`：低饱和半透明 `P10–P90` 外带、`P25–P75` 内带与 `P50` 中位线，附刻度与期末中位收益。
- `PortfolioStudioPanel.tsx` 新增「蒙特卡洛模拟」Tab：预测天数（60/120/252）、路径数（200/500/1000）、采样模式（Bootstrap / 正态）控制项与 4 张尾部风险微卡（期末亏损概率、回撤超 10%/20%、95% VaR / CVaR）。
- `lib/api.ts` 新增 `postPortfolioMonteCarlo` 与 `MonteCarloResponse`；扩展 `frontend/src/test/portfolio_studio.test.tsx` 验证 SVG 置信锥与尾部风险卡渲染。
