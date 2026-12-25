# F01 交付报告 — `stateful_event` 全策略扩展 & 数据质量巡检定时任务联动

> 规范：`AGENTS.md` §6.1；Commit `feat(F01): extend stateful_event to all 5 strategies and add quality audit sync hook`。
> 基线：`40d467a`；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 严格状态机全策略覆盖
- `backend/app/domain/backtest_stateful.py`：
  - `STATEFUL_SUPPORTED` 扩展为全部 5 个策略（`tuple(name.value for name in StrategyName)`）；
  - 新增 `STATEFUL_REASONS` 原因码映射：
    - `MA_CROSS`：`ma_golden_cross_entry` / `ma_death_cross_exit`（快线上穿慢线开仓、下穿平仓）；
    - `MOMENTUM`：`momentum_entry` / `momentum_exit`（突破正动量阈值开仓、动量跌破零轴平仓）；
    - `bollinger_reversion`：`bb_lower_entry` / `bb_mean_exit`（跌破下轨开仓、回升中轨平仓）；
    - 保留 `turtle_breakout`（`breakout_entry`/`channel_exit`）与 `rsi_reversion`（`rsi_oversold_entry`/`rsi_overbought_exit`）零回归；
  - `_stateful_signal` 逐 bar 携带真实持仓状态；`_build_simulated_fills` 统一用 `STATEFUL_REASONS` 输出 `SimulatedFill[]`；`ExecutionStats`（平均持仓天数/盈亏比/期望值/最长连亏）与完整 CSV 导出对所有 5 策略可用。
- 既有 `POST /api/v1/backtest/runs`（`execution_model=stateful_event`）与 `POST /api/v1/backtest/runs/execution-fills.csv` 无需改动即可支持全部 5 策略。

### 2. 巡检与快照任务联动
- `backend/app/services/quality_audit_hook.py`（新增）：`run_post_sync_quality_audit(session, limit=20)` 对样本标的执行轻量质量巡检，结果摘要写入 `system_runtime_events`（`source=auto_sync_quality_hook`），异常一律吞掉仅记日志。
- `backend/app/services/auto_sync.py::_default_steps`：新增可选后置钩子，仅当 `AUTO_SYNC_ENABLED=true` 且 `AUTO_SYNC_QUALITY_AUDIT_ENABLED=true`（默认 false）时触发；不阻断同步主流程。
- `backend/app/core/config.py`：新增 `auto_sync_quality_audit_enabled: bool = False`；`.env.example` 增补说明。
- `backend/app/api/research_quality.py`：`DataQualityAuditResponse` 新增 `summary_counts`（按 `info/warning/critical` 统计），`POST /audit` 与 `GET /audit/latest` 均返回。

### 3. 测试与验证
- 新增业务域测试 `backend/tests/test_backtest_stateful.py`（5 策略原因码 + 统计一致性 + 与 stateless 对照）、`backend/tests/test_data_quality.py`（`summary_counts` + hook 写事件与异常容错）。
- 更新历史 `test_backtest_stateful_y.py::test_stateful_rejects_unsupported_strategy` → `test_stateful_supports_all_strategies`（反映全策略支持）。
- 局部门禁（全新 PG17 临时 schema `f01_s1`）：ruff/format/mypy 通过；14 项相关测试通过。

## 影响与边界
- 默认基线不变（`AUTO_SYNC_ENABLED=false`、`AUTO_SYNC_QUALITY_AUDIT_ENABLED=false`）；Mock 零外网。
- 未触碰 `ledger_transactions`；无新迁移；无重依赖。
