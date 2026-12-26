# A08 交付报告 — 净值指标与回撤区间 helper 收敛

> 规范：`AGENTS.md` §6.1；Commit `refactor(A08): extract shared equity metrics and drawdown period helpers`。
> 基线：`3e6ae94`（`deploy-v0.15.0`）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 统一纯函数模块 `domain/equity_metrics.py`
- `compute_equity_metrics(curve, *, initial_cash=None, risk_free_rate=0.02)`：统一计算总收益、年化收益、夏普、最大回撤、年化波动率、期末净值与样本数；兼容净值浮点序列与 `{"date", "equity"}` 曲线字典，平盘/空序列安全返回零值。
- `extract_drawdown_periods(dates, curve, top_n=3)`：提取前 N 大回撤区间（`start_date`/`trough_date`/`recovery_date`/`depth_pct`/`duration_days`/`recovery_days`/`status`），未修复标记 `recovering`。

### 2. 复用与零破坏
- `domain/strategy_blend.py::_metrics_from_curve` 改为委托 `compute_equity_metrics`，保持既有 `blended_metrics` 字段与口径不变（新增 `annualized_volatility_pct` 为附加键）。
- `domain/backtest_analytics.py::compute_top_drawdowns` 改为委托 `extract_drawdown_periods` 并映射回既有 `DrawdownPeriod` 数据类，API 响应零变化。

### 3. 测试与验证
- `backend/tests/test_equity_metrics.py`：平盘、单调上涨、空序列、多段回撤排序、未修复回撤与持续/修复天数边界。

## 影响与边界
- 默认基线不变；纯标准库实现，未触碰账本与迁移。
