# F08 交付报告 — 单标的五策略同台回测对决（Multi-Strategy Compare）

> 规范：`AGENTS.md` §6.1；Commit `feat(F08): add single-symbol 5-strategy backtest comparison API`。
> 基线：`254bb6e`（F07）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 同口径五策略对比（复用既有路由，零回归扩展）
- 在既有 `POST /api/v1/backtest/compare-strategies`（及 `/export.csv`）上扩展，避免重复路由：
  - 新增入参别名 `symbol`（等价 `security_id`）、`execution_mode`（`stateless_target_weight` 默认保持 Phase X 零回归，兼容 `stateless` / `stateful_event` / `stateful`）、`initial_capital`、`fee_bps`（`1bp = 0.01%`）。
  - 每行新增 `status`（`ok` | `insufficient_data`），响应新增 `best_sharpe_strategy`、`lowest_drawdown_strategy`（与既有 `best_sharpe`/`lowest_drawdown` 同步）。
- `domain/strategy_compare.py` 新增 `compare_strategies_pure`：按 `execution_model` 分派 `run_backtest` / `run_stateful_backtest`，复用相同标的/区间/费用/A 股规则与默认参数，按 `sharpe_ratio` 降序排列（`None` 与 `insufficient_data` 置尾）；日线不足时优雅降级为 `insufficient_data` 而不影响其余策略；`compare_strategies_on_symbol` 作为向后兼容包装器保留。

### 2. 测试与验证
- `backend/tests/test_strategy_compare_f08.py`：纯函数两种口径、5 策略同口径输出、夏普排序与最优项判定、10 根日线的数据不足降级、API 别名/CSV `status` 列/参数校验 422。
- 旧用例 `tests/test_pg_phase_x.py` 字段与默认口径保持兼容。

## 影响与边界
- 默认基线不变；只读历史模拟，不写账本、不接券商、不构成投资建议；无新迁移与重依赖。
