# U14 交付报告 — 相关性热力矩阵与「权重 vs 风险」双柱条

> 规范：`AGENTS.md` §6.1；Commit `style(U14): add correlation heatmap and weight vs risk parity bars`。
> 基线：`e508f2d`（F22）；纯 CSS 低饱和语义着色 + `tabular-nums`，无重图表依赖。

## 完成内容

- `PortfolioStudioPanel.tsx` 优化方法下拉新增「风险平价 (ERC)」（后端回测引擎同步支持 `erc`）；新增「相关性与风险平价」Tab：30/60/120/250 日窗口切换、相关性热力矩阵（红/灰/蓝低饱和）、年化波动率与分散化比率、资金权重 vs 风险贡献占比双柱条。
- 前端单测补充至 `frontend/src/test/portfolio_studio.test.tsx`：ERC 选项、矩阵与双柱条渲染、窗口切换请求。
