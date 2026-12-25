# U07 交付报告 — 信号矩阵面板 & 回测五策略 PK 视图

> 规范：`AGENTS.md` §6.1；Commit `style(U07): add signal matrix panel and 5-strategy backtest comparison UI`。
> 基线：`65a20ce`（A07）；遵循极简、克制、Apple-inspired 暗/亮自适应设计。

## 完成内容

### 1. 信号矩阵面板（`components/SignalMatrixPanel.tsx`）
- 挂载于 `/diagnostics`，并加入页内锚点导航「信号矩阵」；自动拉取标的列表并默认勾选前 8 只股票，支持多选胶囊（≤30）、`tag` 筛选、`stateless` / `stateful_event` 口径切换。
- `tabular-nums` 矩阵表：`long` 翡翠绿、「多头共振 x/5」突出（≥3 高亮）、`flat` 柔和灰、`insufficient_data` 琥珀占位；提供「导出矩阵 CSV」按钮（复用 `safe_csv_response`）。

### 2. 五策略同台 PK 视图（`components/StrategyComparePanel.tsx`）
- 新增执行口径切换（无状态目标仓位 / 严格状态机）、`best_sharpe_strategy` 微标、`status`（已回测 / 数据不足）列与不足时 `--` 占位。
- 每行新增「预填回测」按钮，通过 `onPickStrategy` 回调将策略与标的预填至 `/backtest` 主回测表单并切换到单标的 Tab。

### 3. 测试与验证
- 新增 `frontend/src/test/signal_matrix_panel.test.tsx`（共振矩阵渲染、口径切换、CSV 导出触发）。
- 扩展 `frontend/src/test/strategy-compare.test.tsx`（stateful_event 切换、最优夏普微标、点击回填策略回调）。

## 影响与边界
- 仅 UI/交互扩展，无业务计算口径/默认配置/迁移变更；未触碰账本。
