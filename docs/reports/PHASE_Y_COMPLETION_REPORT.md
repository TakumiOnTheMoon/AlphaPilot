# Phase Y 完成报告 — 严格状态机回测 + 可观测性诊断 + 压力测试 + 数据质量巡检

> 状态：**完成并已自动 `git push origin main`**（未打 deploy tag）。
> 基线：`main` = `d6a2c4a`（Phase X 已推送，迁移 `0021_alert_cooldowns`）。
> 规范：`AGENTS.md > README.md > docs/`；红线 R1–R8 全程保持。

## 0. 交付摘要

| Stage | 内容 | 状态 |
|------|------|------|
| Stage 1 | 回测引擎「严格状态机模式 stateful_event」+ 成交明细审计（`SimulatedFill` / `ExecutionStats`） | ✅ |
| Stage 2 | 系统可观测性：`system_runtime_events`(0022) + `diagnostics.py` + `/system/diagnostics/*` + `/diagnostics` 页 | ✅ |
| Stage 3 | 组合风险归因 & 压力测试模拟器（4 情景 + 滚动风险 + Top5 回撤）+ `/research/risk/stress-test` | ✅ |
| Stage 4 | 数据质量深度巡检（5 类问题 + 修复建议码）+ `/research/data-quality/audit*` + 巡检面板 | ✅ |
| Stage 5 | 全量门禁、临时 schema 清理、文档、自动 push | ✅ |

## 1. Stage 1：严格状态机回测

- 新模块 `app/domain/backtest_stateful.py`（DB-free）：
  - `turtle_breakout` 真·N 日突破开仓 / 跌破 M 日低点平仓（持仓期不被滑窗提前踢出）；
  - `rsi_reversion` 跌破 oversold 开仓 / 升破 overbought 平仓；
  - 输出 `SimulatedFill[]`（日期/方向/价格/数量/原因码 `breakout_entry` `channel_exit` `rsi_oversold_entry` `rsi_overbought_exit`/持仓天数/已实现盈亏）；
  - `compute_execution_stats`：平均持仓天数、最长连亏、盈亏比 Profit Factor、期望值 Expectancy、胜率。
  - 复用既有 T+1/涨跌停/停牌/整手/费用撮合与 `_compute_metrics`，指标口径一致。
- `BacktestResult` 增 `execution_model` / `execution_stats` / `simulated_fills` 字段（默认 stateless 零回归）。
- API `app/api/backtest.py` + `backtest_schemas.py`：
  - `BacktestRunCreate` 新增可选 `execution_model: stateless_target_weight|stateful_event`（默认 stateless）；
  - `POST /backtest/runs` 按模式分派；响应 `BacktestRunOut` 增 `execution_model`/`execution_stats`/`simulated_fills`（截断 200 条 + `simulated_fills_truncated`）；
  - `POST /backtest/runs/execution-fills.csv`：导出完整成交明细（UTF-8 BOM + 公式注入防护，仅 stateful）。
- 前端：`/backtest` 对 turtle/rsi 增「执行模式」切换（无状态近似 / 严格状态机），stateful 结果显示执行统计卡片 + 成交明细表 + 导出完整 CSV 按钮。
- 测试：`tests/test_backtest_stateful_y.py`（状态机不被滑窗踢出 vs stateless 会、原因码、Profit Factor/Expectancy/最长连亏数学）、`tests/test_pg_y_stateful.py`（API 端到端 + CSV）、`frontend/src/test/stateful-execution.test.tsx`。

## 2. Stage 2：系统可观测性 / 诊断

- 迁移 `0022_request_metrics_and_alerts.py`（`0022↔0021` 可逆）：表 `system_runtime_events(event_type, severity, source, message, payload JSONB, created_at)` + 索引 `(event_type,created_at)`、`(severity,created_at)`；不动既有表。
- 模型 `SystemRuntimeEvent` + `app/db/__init__` 导出。
- 服务 `app/services/diagnostics.py`：`record_runtime_event`（写库失败吞掉、绝不阻断业务）、`cleanup_old_runtime_events(retention_days)`、`cleanup_expired_alert_cooldowns`、`count_active_cooldowns`、`record_slow_request`。
- 配置 `REQUEST_LOG_SLOW_MS`（默认 0 = 关闭零开销）；`main.py` 慢请求中间件仅在超阈值时记录。
- API `app/api/system_diagnostics.py`（全部 `require_auth`）：
  - `GET /system/diagnostics/summary`：alembic revision、DB 延迟、白名单表行数、近 24h/7d 同步成功率+平均耗时+最近失败、冷却后端 + 有效冷却键数、近期 warning/error 事件（按 severity/source 过滤）；
  - `POST /system/diagnostics/cleanup`：一键清理过期 cooldowns + 超期 runtime 事件。
- 前端 `app/diagnostics/page.tsx` + Nav 入口：DB 延迟/版本/冷却状态卡片、表容量、同步成功率、事件流（severity/source 过滤）、清理按钮（确认态）。
- 测试：`tests/test_pg_diagnostics_y.py`（事件写入容错不抛、白名单表行数、清理只删超期、权限 401）、`frontend/src/test/diagnostics-page.test.tsx`。

## 3. Stage 3：组合风险归因 & 压力测试模拟器

- 新模块 `app/domain/risk_stress.py`（DB-free）：
  - 4 类情景：`equity_crash_20`（一次性 -20% + 波动率×1.5）、`vol_spike_2x`（固定种子块重采样 + 波动率×2）、`correlation_to_one`（相关性收敛至 1.0，波动率升至独立波动率）、`liquidity_slippage`（额外 15bps 换手成本）；
  - 冲击前后对比（总/年化收益、夏普、最大回撤、VaR95、CVaR95）；
  - 滚动风险（Rolling Volatility / Sharpe / MaxDrawdown，窗口 60）与 Top5 回撤区间（起止/深度/持续/修复交易日）。
- API `app/api/research_risk.py`（`require_auth`）：`POST /research/risk/stress-test` + `POST /research/risk/stress-test/export.csv`（BOM + 防注入）。
- 前端 `components/RiskStressPanel.tsx` 挂载标的详情页：情景对比表、Top5 回撤时间条、滚动夏普 SVG 折线图。
- 测试：`tests/test_risk_stress_y.py`（固定种子可复现、高滑点净值不增、相关性收敛波动率≥、CVaR≤VaR、Top5 排序与修复天）、`tests/test_pg_y_stress.py`、`frontend/src/test/risk-stress.test.tsx`。

## 4. Stage 4：数据质量深度巡检

- 新模块 `app/domain/data_quality.py`（DB-free）：5 类检查 `missing_trading_days` / `abnormal_jump` / `ohlc_violation` / `zero_volume_volatile` / `snapshot_stale`，各带 severity（info/warning/critical）与修复建议码（`RESYNC_RANGE`/`RECOMPUTE_SNAPSHOT`/`MANUAL_REVIEW`）。
- API `app/api/research_quality.py`（`require_auth`）：`POST /research/data-quality/audit`（按标的列表或抽样；摘要可选写 `system_runtime_events`）+ `GET /research/data-quality/audit/latest`。
- 前端 `components/DataQualityAuditPanel.tsx` 挂载诊断页：问题分布、严重级别筛选、修复建议复制按钮。
- 测试：`tests/test_data_quality_y.py`（5 类检出 100% + 干净数据零误报）、`tests/test_pg_y_quality.py`、`frontend/src/test/data-quality-audit.test.tsx`。

## 5. Stage 5：本地门禁实际结果（全新 PG17 临时 schema）

| 检查 | 实际结果 |
|------|----------|
| `ruff check app tests` | All checks passed |
| `ruff format --check app tests` | **196 files already formatted** |
| `mypy app` | Success: no issues found in **110 source files** |
| Alembic（全新 PG 临时 schema） | `upgrade head` → `0022_request_metrics_and_alerts`；`downgrade -2`（到 0020）；`upgrade head` 再次通过；`heads` 单一 head `0022` |
| `pytest -p no:warnings`（全新 schema 单次运行） | **473 passed / 0 skipped / 0 failed**（57.77s） |
| `npm run typecheck` | 通过 |
| `npm run test` | **49 文件 / 165 项通过** |
| `npm run build` | 成功（含新 `/diagnostics` 路由；14 app routes + `_not-found`） |

- 默认基线不变：`AUTH_REQUIRED=false`、`AUTO_SYNC_ENABLED=false`、`NOTIFY_TELEGRAM_ENABLED=false`、`REALTIME_QUOTES_MODE=disabled`、`ALERT_COOLDOWN_BACKEND=memory`、`REQUEST_LOG_SLOW_MS=0`；Mock 零外网、0 skipped。
- 未触碰 `ledger_transactions`；未引入 Redis/Celery/Prometheus 等重依赖；未改历史 ADR；无真实 `.env`/密钥入库；临时 schema 已清理。

## 6. Git 提交记录（已自动 push `d6a2c4a..`，未打 deploy tag）

- `d22b6a3` `feat(phase-y): strict stateful_event backtest engine + execution fills log (Stage 1)`
- `b41004d` `feat(phase-y): diagnostics service, runtime events (0022), summary/cleanup API and /diagnostics page (Stage 2)`
- `509cf36` `feat(phase-y): risk stress-test simulator (4 scenarios, rolling risk, top-5 drawdowns) + panel (Stage 3)`
- `e03c1d6` `feat(phase-y): data-quality audit engine (5 checks) + audit/latest API + diagnostics panel (Stage 4)`
- 文档提交：见 `git log` 最后一次 `docs(phase-y)` 提交

## 7. 已知边界 / 风险

- `stateful_event` 仅支持 `turtle_breakout` / `rsi_reversion`（其余策略回退 stateless，422 拒绝 CSV 导出）；状态机成交明细完整版需用 CSV 导出（API 响应默认截断 200 条）。
- 压力测试基于日收益率参数冲击（非真实历史危机情景库）；`correlation_to_one` 用波动率放大近似分散化失效；`liquidity_slippage` 以符号翻转代理交易换手。
- 诊断事件写库为 best-effort（失败吞掉）；白名单表行数用固定白名单 SQL（不接受外部表名）；`dry_run`/清理为幂等只读或删除过期行。
- 数据质量巡检基于可信日线的确定性规则，阈值可配（默认缺口 5 天、跳变 11%）。

## 8. 下一步建议

1. 等 CI 全绿（重点：PG 下 0022 迁移往返、473 后端测试 0 skipped、165 前端测试与 14+ 路由 build）。
2. 验收后按需打 `deploy-v0.13.0`；线上可选开启 `REQUEST_LOG_SLOW_MS`（如 800）收集慢请求事件。
3. 可选后续：为 `stateful_event` 扩展更多策略；把数据质量巡检接入定时任务；诊断页接入更多运行事件源。

