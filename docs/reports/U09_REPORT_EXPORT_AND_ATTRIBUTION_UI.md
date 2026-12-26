# U09 交付报告 — 研究报告导出/打印 & 风险归因视图

> 规范：`AGENTS.md` §6.1；Commit `style(U09): add report export, print styles and risk attribution UI`。
> 基线：`f71d8b1`（F12）；遵循极简、克制、Apple-inspired 暗/亮自适应设计。

## 完成内容

### 1. 研究报告导出与打印
- `/backtest` 顶栏新增「导出研究报告 (.md)」（调用 `F11` `POST /backtest/report/export.md` 下载 Markdown）与「打印报告」（`window.print()`）。
- `app/globals.css` 新增极简 `@media print`：隐藏导航/顶栏/侧边栏/按钮，白底黑字、避免表格与卡片跨页断裂。

### 2. 风险归因视图（`StrategyBlendPanel.tsx` 底部）
- 叠加回测成功后自动拉取 `F12` `/backtest/blend-strategies/attribution`，展示：
  - Top 3 回撤区间表（起止/谷底/修复日期、深度、持续与修复天数、状态）；
  - `tabular-nums` 月度收益热力矩阵（低饱和柔和绿正收益 / 柔和玫红负收益 / 中性灰缺失）；
  - 策略收益贡献度条形对比（权重 × 子策略收益）。

### 3. 测试与验证
- 扩展 `backtest-page.test.tsx`（导出触发与 `window.print()`）、`strategy_blend_panel.test.tsx`（回撤表、月度矩阵与贡献度渲染）。
