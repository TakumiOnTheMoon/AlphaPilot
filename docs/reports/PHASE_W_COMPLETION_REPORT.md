# Phase W 完成报告 — 策略库扩展 + 单标的 Analytics 持久化 + 告警/SSE 抽象层

> 状态：**本地完成，待验收**；仅本地 commit（未 push、未打 deploy tag）。
> 基线：`main` = `593cff3`（`deploy-v0.12.0`，迁移 `0018_auth_sessions_audit`）。
> 规范：`AGENTS.md > README.md > docs/`；红线 R1–R8 全程保持。

## 0. 交付摘要

| Stage | 内容 | 状态 |
|------|------|------|
| Stage 0 | 本地拉起 PostgreSQL（PostgreSQL 17，alphapilot/alphapilot），全新临时 schema 下 `alembic upgrade head` → `0018` 并跑通基线 `pytest` **407 passed / 0 skipped** | ✅ |
| Stage 1 | 策略库扩展：`bollinger_reversion` / `turtle_breakout` / `rsi_reversion` 接入既有撮合/风控引擎，Walk-Forward/蒙特卡洛/组合合成/双参数热力图全部支持；前端 `/backtest` 策略下拉+参数表单+热力图 | ✅ |
| Stage 2 | 单标的 Analytics 快照持久化：迁移 `0019_symbol_analytics_snapshots`、纯函数 `domain/analytics.py`、`POST/GET /research/{symbol}/analytics/*`（`require_auth`）、个股详情「分析快照」卡片 | ✅ |
| Stage 3 | 告警冷却 + 实时报价广播抽象层：`AlertCooldownStore` / `QuoteBroadcaster` Protocol + 进程内默认实现，`realtime_quotes` 行为与性能不变 | ✅ |
| Stage 4 | 全量本地门禁、文档收口、结构化总汇报 | ✅ |

## 1. Stage 1：策略库扩展

- 纯函数 `backend/app/domain/backtest.py`：
  - `StrategyName` 新增 `BOLLINGER_REVERSION`、`TURTLE_BREAKOUT`、`RSI_REVERSION`；
  - `STRATEGY_SCHEMAS` 为全部 5 个策略补充 `label`（中文名）与参数白名单：
    - `bollinger_reversion`：`window`（5~120，默认 20）、`num_std`（0.5~5，默认 2.0）；
    - `turtle_breakout`：`entry_window`（5~120，默认 20）、`exit_window`（2~120，默认 10）；
    - `rsi_reversion`：`rsi_window`（2~60，默认 14）、`oversold`（1~50，默认 30）、`overbought`（50~99，默认 70）；
  - 参数跨字段校验：`exit_window < entry_window`、`oversold < overbought`；
  - `generate_signal` 扩展可选 `visible_highs` / `visible_lows`（默认回退收盘价，向后兼容）；新增 `_rsi_series` / `_bollinger_bands` 纯函数；三策略均为**无状态目标仓位**（1=多头，0=空仓），严格只用可见历史（T 日收盘信号、T+1 开盘成交）；
  - `run_backtest` 与再平衡组合路径收集可见 `highs`/`lows` 并传入 `generate_signal`；
  - `DEFAULT_PARAM_GRIDS` 补充 3 个策略默认网格。
- `backend/app/domain/backtest_robustness.py`：`run_walk_forward` 策略白名单由硬编码改为 `STRATEGY_SCHEMAS` 成员判断（自动覆盖新策略）。
- API `backend/app/api/backtest.py` + `backtest_schemas.py`：`StrategyOut` 新增可选 `label`。
- 前端：
  - `lib/api.ts`：`BacktestStrategy` 联合类型扩展 3 个策略；`StrategyDefinition.label`；
  - `lib/backtest-form.ts`：`BacktestFormValues` 新增 7 个参数字段、`BACKTEST_STRATEGIES`/`isBacktestStrategy`/`buildStrategyParams`、5 策略表单校验、网格校验/载荷按策略映射（`gridAxes`）；
  - `app/backtest/page.tsx`：策略下拉显示中文名+代码、5 策略参数表单分支、预设保存/加载与网格回填支持新参数；
  - `components/ParameterHeatmapPanel.tsx`：策略下拉 5 项 + 各策略默认 X/Y 参数与候选值。
- 测试：`tests/test_backtest_strategies_w.py`（7 项 DB-free：信号/空仓/边界/撮合）、`tests/test_backtest_domain.py`（白名单/参数/跨字段校验更新）、`tests/test_pg_phase_g.py`（策略列表断言更新）、`frontend/src/test/backtest-strategies-w.test.ts`（4 项）。

## 2. Stage 2：单标的 Analytics 快照持久化

- 迁移 `backend/alembic/versions/0019_symbol_analytics_snapshots.py`（`0019↔0018` 可逆）：
  - 新表 `symbol_analytics_snapshots`：`id/symbol/as_of_date/metrics_json(JSONB)/data_source/created_at/updated_at`；
  - 唯一约束 `uq_symbol_analytics_snapshots_symbol_date(symbol, as_of_date)` + 复合索引。
- 模型 `app/db/models.py::SymbolAnalyticsSnapshot`（并在 `app/db/__init__.py` 导出）。
- 纯函数 `app/domain/analytics.py`（DB-free、确定性）：
  - 指标：`annualized_volatility_pct`、`beta`（可选基准）、`sharpe_ratio`、`max_drawdown_pct`、`ma_alignment`（bullish/bearish/mixed）、`ma5/10/20/60`、`rsi_14`、`bollinger_position`（0~1）、`trend_score`（-100~100）；
  - 缺失/短数据返回 `None`，绝不抛错；附 `ANALYTICS_NOTE` 免责声明。
- API `app/api/research.py`（全部 `require_auth`，只读/仅写快照表，不写账本）：
  - `POST /api/v1/research/{symbol}/analytics/snapshot`：基于本地可信日线计算并幂等 upsert（同 symbol+as_of_date 原地更新）；未知 symbol 404；无可信日线 422 `no_market_data`；
  - `GET /api/v1/research/{symbol}/analytics/history?limit=30`：按 as_of_date 倒序返回历史快照。
- 前端：
  - `lib/api.ts`：`SymbolAnalyticsMetrics/Snapshot/HistoryResponse` 类型与 `saveSymbolAnalyticsSnapshot`/`fetchSymbolAnalyticsHistory`；
  - `components/SymbolAnalyticsCard.tsx`：最新指标网格、保存按钮、近期历史对比表（`tabular-nums`、深浅色终端 UI、免责声明）；
  - `app/securities/[securityId]/page.tsx`：个股详情页挂载「分析快照」卡片。
- 测试：`tests/test_analytics_domain.py`（4 项 DB-free）、`tests/test_pg_phase_w.py`（2 项 PG：迁移存在 + 快照 upsert/历史/404）、`frontend/src/test/symbol-analytics.test.tsx`（2 项）；`test_auth_coverage.py` 自动覆盖新端点。

## 3. Stage 3：告警冷却 + 实时报价广播抽象层

- 新增 `backend/app/services/quote_abstractions.py`：
  - `AlertCooldownStore` Protocol（`last_fired`/`is_cooling_down`/`mark`/`clear`）+ 默认 `InMemoryCooldownStore`（线程安全，语义与旧模块级字典一致）；
  - `QuoteBroadcaster` Protocol（`subscribe`/`unsubscribe`/`broadcast`/`subscriber_count`/`clear`）+ 默认 `InMemoryQuoteBroadcaster`（线程安全 asyncio 扇出，按 symbol 过滤，保持旧 `_subscribers` 语义）；
  - 模块级默认真实例 + `get_/set_alert_cooldown_store`、`get_/set_quote_broadcaster` 替换钩子（为 DB/Redis/跨实例总线预留扩展点）。
- 重构 `backend/app/services/realtime_quotes.py`：
  - `LatestQuoteStore` 改为委托注入的 `QuoteBroadcaster`（默认进程内实现），移除原 `_subscribers`/`_Subscription`/`_offer_queue` 硬编码；
  - `evaluate_realtime_quote_alerts` 冷却判定/标记改用 `AlertCooldownStore`；`reset_realtime_alert_cooldown()` 改为清空当前 store；
  - `get_quote_store`/`reset_quote_store` 使用当前活跃 broadcaster；
  - **行为与性能不变**：默认基线 `REALTIME_QUOTES_MODE=disabled`，无新外部依赖。
- 测试：`tests/test_quote_abstractions.py`（6 项 DB-free：协议一致性、冷却语义/重置、并发 mark/check、广播扇出与过滤、注入 broadcaster、单例替换）。

## 4. Stage 4：本地门禁实际结果

| 检查 | 实际结果 |
|------|----------|
| `ruff check app tests` | All checks passed |
| `ruff format --check app tests` | **174 files already formatted** |
| `mypy app` | Success: no issues found in **100 source files** |
| Alembic（全新 PG17 临时 schema） | `upgrade head` → `0019_symbol_analytics_snapshots`；`downgrade -1` → `0018_auth_sessions_audit`；`upgrade head` 再次通过；`heads` 单一 head `0019` |
| `pytest -p no:warnings`（全新 PG 临时 schema，单次运行） | **426 passed / 0 skipped / 0 failed**（53.63s） |
| `npm run typecheck` | 通过 |
| `npm run test` | **43 文件 / 158 项通过** |
| `npm run build` | 成功（13 路由 / 14 页面） |

- 默认基线不变：`AUTH_REQUIRED=false`、`AUTO_SYNC_ENABLED=false`、`NOTIFY_TELEGRAM_ENABLED=false`、`REALTIME_QUOTES_MODE=disabled`；CI/本地 `MockMarketDataProvider` 零外网、无 skipped。
- 未引入 Redis/Celery/重型 UI 库；未推进 OIDC；未修改 `docs/decisions/` 历史 ADR 原件；未提交真实 `.env`/密钥；未触碰 `ledger_transactions` 删除/静默修改；未接券商交易。

## 5. Git 提交记录（仅本地，未 push、未打 tag）

- `66b9296` `feat(phase-w): add bollinger/turtle/rsi strategies to backtest engine and UI`
- `94313db` `feat(phase-w): symbol analytics snapshots (migration 0019), API and detail card`
- `c4363eb` `feat(phase-w): alert cooldown and quote broadcaster protocol abstractions`
- 文档/报告最终提交：见 `git log` 最后一次 `docs(phase-w)` 提交

## 6. 已知边界 / 风险

- 新策略为**无状态目标仓位**函数（与既有 `MA_CROSS`/`MOMENTUM` 同口径）：turtle 用「近 `exit_window` 内出现突破前 N 日最高价且未跌破前 M 日最低价」近似持仓态，RSI 用「近期下探超卖且未达超买」近似拐头买入，避免引入跨 bar 状态（保持引擎确定性与防未来函数）。
- 分析快照基于已入库**未复权**可信日线（quality ok/非冲突/已披露）；`beta` 需可选基准序列（当前 API 不传基准则 `None`）；指标仅为研究辅助，不构成投资建议。
- `{symbol}` 路径段按 `security_id` 整数解析（与既有 `/securities/{security_id}` 一致），非数字返回 404。
- Stage 3 默认为进程内实现；多实例部署需后续以 DB/Redis 替换 `AlertCooldownStore`/`QuoteBroadcaster`（Protocol 扩展点已就绪）。
- 本地门禁使用临时 schema（`DATABASE_URL` 连接参数 `options=-csearch_path=...`），幂等 seed 测试按全新 schema 单次执行；CI 使用 PostgreSQL service container。

## 7. 下一步建议

1. 用户验收 Phase W；确认后 `git push origin main` → 等 CI 全绿（重点确认 PG 下 `0018↔0019` 往返、426 后端测试 0 skipped、158 前端测试与 build）→ 再按需打 `deploy-v0.13.0`。
2. 可选后续：分析快照加入基准 Beta（`POST /research/{symbol}/analytics/snapshot?benchmark=`）、历史快照趋势图；将 `AlertCooldownStore`/`QuoteBroadcaster` 接 DB/Redis 以支持多实例。


