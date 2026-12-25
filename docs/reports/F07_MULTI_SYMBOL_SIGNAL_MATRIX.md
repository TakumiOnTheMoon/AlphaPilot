# F07 交付报告 — 多标的 5 策略信号矩阵 & CSV 导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F07): add multi-symbol 5-strategy signal matrix API and CSV export`。
> 基线：`d999b3c`；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 信号矩阵领域与接口
- `domain/latest_signals.py` 扩展 `_stateful_final_position()`：复用 `backtest_stateful._stateful_signal` 逐 bar 回放真实持仓状态，支持 `stateless`（默认）与 `stateful_event` 两种口径；新增 `compute_signal_matrix()` 聚合每标的 5 策略状态、共振计数（`long_count`/`flat_count`/`insufficient_count`）并按 `long_count` 降序排列。
- `POST /api/v1/research/signals/matrix`（`require_auth`）：入参 `symbols[]` / 可选 `tag` / `execution_mode`（`stateless` | `stateful_event`），经 `batch_guards.enforce_batch_limit` 保护（≤30），无 symbols 时按 tag 或自选/全部标的解析；返回排序后的矩阵与汇总统计。
- `POST /api/v1/research/signals/matrix/export.csv`（`require_auth`）：复用同一矩阵查询，统一走 `safe_csv_response`（UTF-8 BOM + 公式注入防护），列 `symbol,long_count,MA_CROSS,MOMENTUM,bollinger_reversion,turtle_breakout,rsi_reversion`。

### 2. 测试与验证
- `backend/tests/test_signal_matrix.py`：纯函数聚合与共振排序、两种口径、API 200/排序/CSV 表头与状态枚举、超限 422 `batch_limit_exceeded`、非法口径 422、公式注入转义。
- `backend/tests/test_auth_coverage.py`：新增 2 条受保护路由 401 断言。

## 影响与边界
- 默认基线不变；只读研究辅助，不写账本、不接券商、不构成买卖指令；无新迁移与重依赖。
