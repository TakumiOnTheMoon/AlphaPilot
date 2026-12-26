# F10 交付报告 — 多策略权重叠加回测 & 资金曲线对比

> 规范：`AGENTS.md` §6.1；Commit `feat(F10): add multi-strategy weighted blend backtest and equity curve API`。
> 基线：`41f183f`（F09）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 纯函数计算层（`domain/strategy_blend.py`）
- `normalize_blend_weights()`：白名单 5 策略、校验非负有限值与总和 `> 0`，后端执行归一化（总和 ≤ 0 或非法键抛 `ValueError` → API 422）。
- `blend_equity_curves()`：按共同交易日对齐各策略日净值序列，按归一化权重加权合成 `blended_curve`，计算总收益/年化收益/夏普/最大回撤（复用 `compute_sharpe_ratio`，纯标准库）。
- `run_strategy_blend()`：复用既有 `run_backtest` / `run_stateful_backtest` 及默认参数，支持 `stateless_target_weight` 与 `stateful_event`；单策略日线不足时降级记录到 `degraded_strategies` 并重新归一化剩余权重，全部不足时返回清晰 422，不抛 500。

### 2. 后端接口
- `POST /api/v1/backtest/blend-strategies`（`require_auth`）：入参 `symbol`、`start_date`/`end_date`、`weights`（`len ≥ 2`）、`execution_mode`、可选 `initial_capital`/`fee_bps`；返回 `normalized_weights`、`blended_metrics`、`dates`、`blended_curve`、`strategy_curves`、`degraded_strategies`、`notice`。

### 3. 测试与验证
- `backend/tests/test_strategy_blend.py`：权重归一化与非法权重、手工加权净值正确性、两种执行口径、数据不足降级、API 别名与 422 校验。
- `backend/tests/test_auth_coverage.py`：新增受保护路由 401 断言。

## 影响与边界
- 默认基线不变；只读历史模拟，不写账本、不接券商、不构成投资建议；无新迁移与重依赖。
