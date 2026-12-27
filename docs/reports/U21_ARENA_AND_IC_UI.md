# U21 交付报告 — 组合对比擂台 & 因子 Rank IC 诊断条

> 规范：`AGENTS.md` §6.1；Commit `style(U21): add portfolio comparison arena and factor Rank IC UI`。
> 基线：`236e4f7`（F29）；纯 SVG + 纯 CSS 横条图，零图表库依赖。

## 完成内容

- 新增 `components/PortfolioArenaChart.tsx` 与 `/portfolio`「对比擂台」Tab：一键同屏对比「等权 / 逆波动 / 最小方差 / 风险平价」4 条归一化净值曲线（纯 SVG 多线图 + 悬停图例高亮）与并列 KPI 对比表。
- `FactorLabPanel.tsx` 增加「因子有效性（Rank IC）」极简横条图：低饱和绿/灰/红区分正向有效 / 失效 / 反向因子，展示 Rank IC 数值与样本覆盖率。
- `lib/api.ts` 新增 `postPortfolioCompare` / `postFactorIC`；扩展 `frontend/src/test/portfolio_studio.test.tsx` 与 `frontend/src/test/factor_lab_panel.test.tsx`。
