# Phase W → Phase Y 增量测试用例矩阵与验收报告

> 覆盖范围：迁移 `0018 → 0022` 的全量增量改动（Phase W 尾段 + Phase X + Phase Y）。
> 用途：发布前/发布后**增量回归**的用例清单与验收执行记录。
> 适用版本：`origin/main` = `17dc87c`，迁移 head `0022_request_metrics_and_alerts`。
> 规范：`AGENTS.md`；红线 R1–R8（不接券商、不写账本、Mock 零外网、0 skipped、不伪造数据）。

---

## 1. 覆盖范围与模块编号

| 模块编号 | 所属 Phase | 增量内容 | 后端关键文件 | 前端关键文件 |
|----------|-----------|----------|--------------|--------------|
| M-W1 | Phase W | 策略库扩展（bollinger/turtle/rsi） | `domain/backtest.py` | `lib/backtest-form.ts`、`app/backtest/page.tsx` |
| M-W2 | Phase W | 单标的 Analytics 快照持久化（`0019`） | `alembic/0019`、`domain/analytics.py`、`api/research.py` | `components/SymbolAnalyticsCard.tsx` |
| M-W3 | Phase W | 告警冷却 / 实时报价广播 Protocol 抽象层 | `services/quote_abstractions.py` | — |
| M-X1 | Phase X | Analytics 基准 Beta/相关/Alpha（`0020`） | `alembic/0020`、`domain/analytics.py` | `SymbolAnalyticsCard.tsx` |
| M-X2 | Phase X | 多策略同标的对比 + CSV + 口径透出 | `domain/strategy_compare.py`、`api/backtest.py` | `components/StrategyComparePanel.tsx` |
| M-X3 | Phase X | AlertCooldownStore PG 持久化（`0021`） | `alembic/0021`、`services/quote_abstractions.py` | — |
| M-X4 | Phase X | Analytics 快照批量刷新 + 任务追踪 | `services/snapshot_batch.py`、`api/research.py` | — |
| M-X5 | Phase X | 多策略组合权重微调 + 相关性矩阵 | `domain/portfolio_mix.py`、`api/backtest.py` | `components/StrategyMixPanel.tsx` |
| M-Y1 | Phase Y | 严格状态机回测 `stateful_event` + 成交明细 | `domain/backtest_stateful.py`、`api/backtest.py` | `app/backtest/page.tsx` |
| M-Y2 | Phase Y | 可观测性诊断 + 运行事件（`0022`）+ `/diagnostics` | `alembic/0022`、`services/diagnostics.py`、`api/system_diagnostics.py` | `app/diagnostics/page.tsx`、`components/DataQualityAuditPanel.tsx` |
| M-Y3 | Phase Y | 压力测试模拟器（4 情景 + 滚动风险 + Top5 回撤） | `domain/risk_stress.py`、`api/research_risk.py` | `components/RiskStressPanel.tsx` |
| M-Y4 | Phase Y | 数据质量深度巡检（5 类 + 修复建议码） | `domain/data_quality.py`、`api/research_quality.py` | `components/DataQualityAuditPanel.tsx` |

---

## 2. 增量测试用例矩阵

> 类型：**自动** = 已由 pytest / Vitest 覆盖；**人工** = 需部署后人工抽查。
> 状态：`✅` 已通过（自动）；`⬜` 待人工（上线后勾选）。

### 2.1 数据库迁移（M-W2 / M-X1 / M-X3 / M-Y2）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-MIG-01 | M-X1/X3/Y2 | 自动 | 全新 PG 临时 schema | `alembic upgrade head` | 单一 head `0022_request_metrics_and_alerts`；成功创建 `0020/0021/0022` 变更 | ✅ |
| TC-MIG-02 | M-X1/X3/Y2 | 自动 | 同上 | `alembic downgrade -2` → `alembic upgrade head` | `0022→0020→0022` 往返成功，无残留 | ✅ |
| TC-MIG-03 | M-X1 | 自动 | 0019 已有无基准字段快照 | `tests/test_pg_phase_w.py` + `test_pg_phase_x.py::test_migration_0020_columns_present` | 新列入表且可空；旧行 `benchmark_*` 为 NULL 不报错 | ✅ |
| TC-MIG-04 | M-X3 | 自动 | 全新 schema | `tests/test_pg_alert_cooldown.py` | `alert_cooldowns` 表存在；`try_acquire`/`cleanup_expired` 可用 | ✅ |
| TC-MIG-05 | M-Y2 | 自动 | 全新 schema | `tests/test_pg_diagnostics_y.py::test_diagnostics_summary_and_cleanup` | `system_runtime_events` 表存在；`alembic_revision` 返回 `0022` | ✅ |

### 2.2 权限与默认基线（全模块）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-AUTH-01 | 全 | 自动 | `AUTH_REQUIRED=true` | `tests/test_pg_diagnostics_y.py::test_diagnostics_requires_auth_when_enabled`（`GET /system/diagnostics/summary`） | 未登录返回 `401` | ✅ |
| TC-AUTH-02 | M-X2/X4/X5/Y1/Y2/Y3 | 自动 | `AUTH_REQUIRED=true` | `tests/test_auth_coverage.py`（参数化覆盖新增 `POST/GET` 业务路由） | 均需登录，未登录 `401` | ✅ |
| TC-AUTH-03 | 全 | 自动 | 默认基线 | 全套 `pytest`（`AUTH_REQUIRED=false` 等默认） | 默认零登录基线行为不变，0 skipped | ✅ |
| TC-BASE-01 | M-Y2 | 自动 | `REQUEST_LOG_SLOW_MS=0` | 正常请求 + `GET /system/diagnostics/summary` | 无慢请求事件记录（零开销） | ✅ |
| TC-BASE-02 | M-X3 | 自动 | `ALERT_COOLDOWN_BACKEND=memory` | `tests/test_quote_abstractions.py`、`test_realtime_quotes.py` | 默认进程内冷却行为不变 | ✅ |

### 2.3 策略库扩展（M-W1）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-W1-01 | M-W1 | 自动 | — | `tests/test_backtest_strategies_w.py` | `bollinger_reversion`/`turtle_breakout`/`rsi_reversion` 参数校验、信号、边界/空仓通过 | ✅ |
| TC-W1-02 | M-W1 | 自动 | — | `frontend/src/test/backtest-strategies-w.test.ts` | 前端策略下拉与参数表单支持 3 新策略 | ✅ |

### 2.4 单标的 Analytics 快照（M-W2 / M-X1）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-W2-01 | M-W2 | 自动 | 已 seed | `tests/test_pg_phase_w.py::test_symbol_analytics_snapshot_upsert_and_history` | 保存快照幂等 upsert；历史可查；未知标的 404 | ✅ |
| TC-W2-02 | M-W2 | 自动 | — | `tests/test_analytics_domain.py` | 波动率/夏普/回撤/均线/RSI/布林/趋势评分边界（空/短序列不抛错） | ✅ |
| TC-W2-03 | M-W2 | 自动 | 无历史快照 | `frontend/src/test/symbol-analytics.test.tsx` | 空态 +「立即生成快照」按钮渲染 | ✅ |
| TC-X1-01 | M-X1 | 自动 | 日线≥40 | `tests/test_analytics_domain.py::test_benchmark_positive_and_negative_correlation` | 正相关 β>0、相关系数>0.9；负相关 <−0.9 | ✅ |
| TC-X1-02 | M-X1 | 自动 | 基准恒定/日期错位/样本<20 | `tests/test_analytics_domain.py::test_benchmark_zero_variance_and_insufficient_overlap` | 零方差/重叠不足 → Beta/相关系数/Alpha 为 `None`，不抛错 | ✅ |
| TC-X1-03 | M-X1 | 自动 | 带基准 | `tests/test_pg_phase_x.py::test_snapshot_with_benchmark_persists_and_is_idempotent` | 基准字段持久化、upsert 幂等、history `asc/desc` 生效 | ✅ |
| TC-X1-04 | M-X1 | 自动 | 有基准数据/多条历史 | `frontend/src/test/symbol-analytics.test.tsx` | Beta/Alpha/相关系数渲染；趋势图切换（趋势评分/夏普/年化波动率） | ✅ |

### 2.5 多策略对比 / 组合微调（M-X2 / M-X5）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-X2-01 | M-X2 | 自动 | — | `tests/test_backtest_compare_x.py::test_compare_strategies_all_five_consistency_and_caveats` | 5 策略均返回 `execution_model=stateless_target_weight` 与 `caveat`；turtle/rsi caveat 含「无状态」 | ✅ |
| TC-X2-02 | M-X2 | 自动 | — | `tests/test_backtest_compare_x.py::test_compare_csv_export_is_formula_safe` | CSV 公式前缀 `= + - @` 被 `'` 转义；数值保持数值 | ✅ |
| TC-X2-03 | M-X2 | 自动 | 已 seed | `tests/test_pg_phase_x.py::test_compare_strategies_api_and_csv_export` | API 5 行 + CSV 含 BOM + 6 行；未知标的 404 | ✅ |
| TC-X2-04 | M-X2 | 自动 | — | `frontend/src/test/strategy-compare.test.tsx` | 排序、最优夏普/最低回撤 ★、口径徽标展开 | ✅ |
| TC-X5-01 | M-X5 | 自动 | — | `tests/test_portfolio_mix_x.py::test_weight_normalization_and_rejects_all_zero` | 权重归一化；全零/负权重抛错 | ✅ |
| TC-X5-02 | M-X5 | 自动 | — | `tests/test_portfolio_mix_x.py::test_correlation_matrix_symmetric_and_unit_diagonal` | 相关性矩阵对称、对角为 1 | ✅ |
| TC-X5-03 | M-X5 | 自动 | 已有 run | `tests/test_pg_phase_x.py::test_portfolio_mix_api_and_validation` | API 返回归一化权重 + 相关性；全零 422；缺 returns/run_id 422 | ✅ |
| TC-X5-04 | M-X5 | 自动 | — | `frontend/src/test/strategy-mix.test.tsx` | 等权按钮 + 相关性矩阵热力表渲染 | ✅ |

### 2.6 PG 冷却 / 批量快照（M-X3 / M-X4）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-X3-01 | M-X3 | 自动 | PG | `tests/test_pg_alert_cooldown.py::test_cooldown_blocks_repeat_then_expires` | 冷却期拦截；过期后可重触发并刷新 `expires_at` | ✅ |
| TC-X3-02 | M-X3 | 自动 | 双 store 实例 | `tests/test_pg_alert_cooldown.py::test_two_store_instances_share_db_state_no_duplicate` | 共享 DB 状态，不重复告警 | ✅ |
| TC-X3-03 | M-X3 | 自动 | PG | `tests/test_pg_alert_cooldown.py::test_cleanup_expired_removes_only_expired` | 只删过期记录，保留有效记录 | ✅ |
| TC-X4-01 | M-X4 | 自动 | 全新 schema | `tests/test_pg_snapshot_batch_x.py::test_batch_dry_run_returns_targets_without_writes` | `dry_run` 不写快照表，返回待处理清单 + 锁状态 | ✅ |
| TC-X4-02 | M-X4 | 自动 | 含无效标的 | `tests/test_pg_snapshot_batch_x.py::test_batch_partial_fault_tolerance_and_job_record` | 单标的失败不中断（`status=partial`），`errors[]` 记录，`sync_job_runs` 完整 | ✅ |
| TC-X4-03 | M-X4 | 自动 | 持锁 | `tests/test_pg_snapshot_batch_x.py::test_batch_skipped_when_advisory_lock_held` | 锁被占时 `status=skipped`，记录 `advisory_lock_held` | ✅ |

### 2.7 严格状态机回测（M-Y1）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-Y1-01 | M-Y1 | 自动 | 构造突破后横盘序列 | `tests/test_backtest_stateful_y.py::test_stateful_holds_position_while_stateless_evicts` | 严格状态机持有更长（不被滑窗踢出），无状态模式提前平仓 | ✅ |
| TC-Y1-02 | M-Y1 | 自动 | — | `tests/test_backtest_stateful_y.py::test_rsi_stateful_entry_exit_reason_codes` | 原因码 `rsi_oversold_entry` / `rsi_overbought_exit` 出现 | ✅ |
| TC-Y1-03 | M-Y1 | 自动 | — | `tests/test_backtest_stateful_y.py::test_execution_stats_math` | Profit Factor / Expectancy / 最长连亏 / 胜率数值准确 | ✅ |
| TC-Y1-04 | M-Y1 | 自动 | 已 seed | `tests/test_pg_y_stateful.py::test_stateful_execution_model_end_to_end` | API `stateful_event` 返回 `execution_stats`+`simulated_fills`；默认 stateless 向后兼容；CSV 导出含 BOM/表头 | ✅ |
| TC-Y1-05 | M-Y1 | 自动 | 已 seed | `tests/test_pg_y_stateful.py`（CSV 段） | 对 `stateless` 导出成交明细 CSV 返回 **`422`** | ✅ |
| TC-Y1-06 | M-Y1 | 自动 | 不支持策略 | `tests/test_backtest_stateful_y.py::test_stateful_rejects_unsupported_strategy` | `MA_CROSS` 等抛 `ValueError` | ✅ |
| TC-Y1-07 | M-Y1 | 自动 | — | `frontend/src/test/stateful-execution.test.tsx` | 执行模式切换 + 状态机面板/成交明细表渲染 + 载荷携带 `execution_model` | ✅ |


### 2.8 可观测性诊断（M-Y2）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-Y2-01 | M-Y2 | 自动 | — | `tests/test_pg_diagnostics_y.py::test_record_runtime_event_never_raises_on_failure` | 写库异常被吞掉、返回 False，**不抛错、不阻断主请求** | ✅ |
| TC-Y2-02 | M-Y2 | 自动 | 有事件 | `tests/test_pg_diagnostics_y.py::test_diagnostics_summary_and_cleanup` | summary 返回 DB 延迟/白名单表行数/同步成功率/冷却后端/事件流（severity 过滤生效） | ✅ |
| TC-Y2-03 | M-Y2 | 自动 | 含 400 天前事件 | 同上（cleanup 段） | 清理只删超 30 天事件，保留新事件 | ✅ |
| TC-Y2-04 | M-Y2 | 自动 | — | `frontend/src/test/diagnostics-page.test.tsx` | 诊断卡片渲染 + 清理按钮二次确认 + 清理后提示数量 | ✅ |

### 2.9 压力测试（M-Y3）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-Y3-01 | M-Y3 | 自动 | — | `tests/test_risk_stress_y.py::test_scenarios_cover_all_four` | 4 情景齐全，前后指标含 var_95/cvar_95 | ✅ |
| TC-Y3-02 | M-Y3 | 自动 | 同 seed | `tests/test_risk_stress_y.py::test_vol_spike_is_deterministic_with_seed` | 固定种子结果可复现 | ✅ |
| TC-Y3-03 | M-Y3 | 自动 | — | `tests/test_risk_stress_y.py::test_high_slippage_equity_monotonic_non_increasing` | 高滑点净值不增 | ✅ |
| TC-Y3-04 | M-Y3 | 自动 | 对冲组合 | `tests/test_risk_stress_y.py::test_correlation_to_one_increases_or_preserves_volatility` | 相关性收敛后波动率 ≥ 分散状态 | ✅ |
| TC-Y3-05 | M-Y3 | 自动 | — | `tests/test_risk_stress_y.py::test_cvar_le_var` | `cvar_95 ≤ var_95` | ✅ |
| TC-Y3-06 | M-Y3 | 自动 | — | `tests/test_risk_stress_y.py::test_top_drawdowns_sorted_and_recovery_days_correct` | Top5 回撤按深度降序，修复天数正确 | ✅ |
| TC-Y3-07 | M-Y3 | 自动 | 已 seed | `tests/test_pg_y_stress.py::test_stress_test_api_and_csv` | API 4 情景 + CSV(BOM) + 未知标的 404 | ✅ |
| TC-Y3-08 | M-Y3 | 自动 | — | `frontend/src/test/risk-stress.test.tsx` | 空态降级 + 结果表/回撤条/滚动图渲染 | ✅ |

### 2.10 数据质量巡检（M-Y4）

| 用例 ID | 模块/Phase | 类型 | 前置条件 | 操作步骤 / 对应测试文件 | 预期结果 | 状态 |
|---------|-----------|------|----------|--------------------------|----------|------|
| TC-Y4-01 | M-Y4 | 自动 | 干净序列 | `tests/test_data_quality_y.py::test_clean_series_has_zero_issues` | 零误报（issue_count=0） | ✅ |
| TC-Y4-02 | M-Y4 | 自动 | 各构造异常 | `tests/test_data_quality_y.py::test_all_five_issue_classes_detected_together` | 5 类问题 100% 检出（gap/jump/ohlc/zero_vol/stale） | ✅ |
| TC-Y4-03 | M-Y4 | 自动 | 各单类 | `tests/test_data_quality_y.py`（单类用例） | 严重级别与修复建议码准确（`RESYNC_RANGE`/`RECOMPUTE_SNAPSHOT`/`MANUAL_REVIEW`） | ✅ |
| TC-Y4-04 | M-Y4 | 自动 | 已 seed | `tests/test_pg_y_quality.py::test_data_quality_audit_and_latest` | audit 返回报告并可写事件；latest 读取最近报告 | ✅ |
| TC-Y4-05 | M-Y4 | 自动 | — | `frontend/src/test/data-quality-audit.test.tsx` | 问题分布 + 严重级别筛选 + 修复建议按钮 | ✅ |

---

## 3. 边界与异常专项回归

| 用例 ID | 场景 | 覆盖测试 | 预期 | 状态 |
|---------|------|----------|------|------|
| TC-EDGE-01 | 除零（基准/基准方差 0） | `test_analytics_domain.py`、`test_portfolio_mix_x.py` | 返回 `None` 或拒绝，不崩溃 | ✅ |
| TC-EDGE-02 | 样本不足（日线 < 所需窗口） | `test_analytics_domain.py`、`test_risk_stress_y.py` | 相关指标 `None` / 空列表 | ✅ |
| TC-EDGE-03 | 无快照空态 | `symbol-analytics.test.tsx`、`risk-stress.test.tsx` | 显示空态提示与触发按钮 | ✅ |
| TC-EDGE-04 | 对 stateless 导出成交 CSV | `test_pg_y_stateful.py` | 返回 `422` | ✅ |
| TC-EDGE-05 | 单标的失败不中断批量快照 | `test_pg_snapshot_batch_x.py` | `status=partial`，`errors[]` 记录，其余继续 | ✅ |
| TC-EDGE-06 | 诊断写库异常不阻断主请求 | `test_pg_diagnostics_y.py` | 吞掉异常返回 False | ✅ |
| TC-EDGE-07 | CSV 公式注入防护 | `test_backtest_compare_x.py`、`test_pg_y_stress.py` 等 | 前缀 `= + - @` 被 `'` 转义；数值保持 | ✅ |
| TC-EDGE-08 | 权限拦截（`require_auth`） | `test_auth_coverage.py`、`test_pg_diagnostics_y.py` | 未登录 `401` | ✅ |

---

## 4. 验收执行摘要（仓库最新门禁实测数据）

> 采集环境：全新 PG17 临时 schema；采集点 `origin/main` = `17dc87c`。

| 门禁项 | 命令 | 实测结果 |
|--------|------|----------|
| 后端 lint | `ruff check app tests` | **All checks passed** |
| 后端格式 | `ruff format --check app tests` | **196 files already formatted** |
| 后端类型 | `mypy app` | **Success: no issues found in 110 source files** |
| 数据库迁移往返 | `alembic upgrade head → downgrade -2 → upgrade head` | **单一 head `0022_request_metrics_and_alerts`，往返通过** |
| 后端测试 | `pytest -p no:warnings`（全新 schema 单次运行） | **473 passed / 0 skipped / 0 failed**（57.77s） |
| 前端类型 | `npm run typecheck` | **通过** |
| 前端测试 | `npm run test` | **49 文件 / 165 项通过** |
| 前端构建 | `npm run build` | **成功（含 `/diagnostics`，14 app 路由 + `_not-found`）** |

**默认基线核对**：`AUTH_REQUIRED=false`、`AUTO_SYNC_ENABLED=false`、`NOTIFY_TELEGRAM_ENABLED=false`、`REALTIME_QUOTES_MODE=disabled`、`ALERT_COOLDOWN_BACKEND=memory`、`REQUEST_LOG_SLOW_MS=0`；Mock 零外网；未触碰 `ledger_transactions`。

---

## 5. 线上发版后人工抽查签核表（待部署 `deploy-v0.13.0` 后填写）

> 本表留待实际部署后由负责人勾选；部署/迁移前请确认已备份数据库并核对 head。

| 序号 | 检查项 | 期望 | 结果 | 备注 |
|------|--------|------|------|------|
| 1 | 部署 tag | `deploy-v0.13.0` 已打并发布 | ⬜ | |
| 2 | 迁移 head | `alembic heads` = `0022_request_metrics_and_alerts` | ⬜ | 升级后确认无 pending |
| 3 | 迁移往返（预发） | `downgrade -2 → upgrade head` 成功 | ⬜ | 预发/测试环境验证 |
| 4 | `/backtest` 抽查 | 5 策略可选；turtle/rsi 可切「严格状态机」并展示成交明细/统计 | ⬜ | |
| 5 | `/securities/[id]` 抽查 | Analytics 卡片（含基准 Beta/Alpha）+ 压力测试面板正常 | ⬜ | |
| 6 | `/diagnostics` 抽查 | DB 延迟/表容量/同步成功率/冷却后端/事件流 + 数据质量巡检可用 | ⬜ | |
| 7 | 一键清理过期记录 | 二次确认后可执行，仅删过期 cooldown + 超期事件 | ⬜ | |
| 8 | 权限收口 | `AUTH_REQUIRED=true` 下未登录访问新增接口返回 401 | ⬜ | |
| 9 | 冷却后端 | `ALERT_COOLDOWN_BACKEND` 符合预期（多实例= `db`） | ⬜ | |
| 10 | CI 状态 | GitHub Actions 全绿、0 skipped | ⬜ | |

**签核**：负责人 ____________　时间 ____________　版本 `deploy-v0.13.0`　结论 ⬜ 通过 / ⬜ 回滚

