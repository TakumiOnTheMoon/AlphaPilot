# A10 交付报告 — 纯函数多因子截面评分引擎

> 规范：`AGENTS.md` §6.1；Commit `refactor(A10): add pure-Python cross-sectional multi-factor scoring engine`。
> 基线：`efda735`；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 标准因子清单 `domain/factor_engine.py`
- 6 个标准因子：`trend_score`、`sharpe`、`annualized_volatility`（越低越好）、`max_drawdown`（越小越好）、`alpha`、`signal_confluence`（复用 F07 5 策略多头共振数）。
- `normalize_factor_values(values, method, higher_is_better)`：缺失 `None` 不参与均值/标准差与极值计算并返回 `None`；零方差/全相同值安全返回 `0.0`；Z-Score 截断至 `[-3, 3]`（winsorize）避免极端值污染；负向因子自动翻转方向。
- `normalize_engine_weights()`：白名单校验、非负有限值校验、总和 `> 0` 后归一化。

### 2. 截面打分与硬过滤 `score_universe()`
- 自动对缺失因子做权重重归一化，输出 `total_score`、`rank`（仅通过过滤者参与排名）、`factor_breakdown`（原始值/标准化得分/有效权重）、`passed_filters`、`filtered_out_count`、`factor_coverage`。
- 硬过滤白名单：`min_sharpe`、`max_drawdown`、`max_rsi`、`min_confluence`；缺失必要值严格判不通过。

### 3. 测试与验证
- `backend/tests/test_factor_engine.py`：正/负向因子、Z-Score 与 Min-Max、极端值截断、全缺失/零方差、缺失权重重归一化、覆盖率与硬过滤边界、非法权重 422 前置校验。

## 影响与边界
- 纯标准库实现，零 I/O、零副作用；未改既有 `domain/factor_score.py` 与 `screener_presets` 表；不触碰账本与迁移。
