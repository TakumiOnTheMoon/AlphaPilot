# U17 交付报告 — `/portfolio` 参数高原热力矩阵微面板

> 规范：`AGENTS.md` §6.1；Commit `style(U17): add parameter sensitivity plateau heatmap UI`。
> 基线：`6310fd8`（F25）；纯 CSS 低饱和热力矩阵 + `tabular-nums`。

## 完成内容

- `PortfolioStudioPanel.tsx` 新增「参数高原」Tab：扫描维度切换（`回看窗口 × 调仓频率` / `回看窗口 × 单资产上限`）、指标切换（稳健分/夏普/总收益/最大回撤）、纯 CSS 二维热力矩阵高亮 `★ 最稳健高原中心` 与 `▲ 最高值`、以及「导出网格 CSV」按钮。
- `lib/api.ts` 新增 `postSensitivity` / `exportSensitivityCsv` 与类型。
- 扩展 `frontend/src/test/portfolio_studio.test.tsx`：维度/指标切换、高原中心高亮与 CSV 导出触发。
