# Phase A Provider 与数据质量（Provider & Data Quality）

> 规范优先级：AGENTS.md > README.md > docs/。依据 ADR-0006（Provider 契约）、ADR-0004（时间语义）。

## 1. MarketDataProvider 契约（`app/providers/contracts.py`）

- `ProviderCapabilities`：name、markets、instruments/quotes/daily_bars/intraday_bars/financials/announcements/
  trading_calendar、adjust_modes、realtime。
- `MarketDataProvider(Protocol)`：`capabilities`、`health_check()`、`list_instruments()`、
  `get_daily_bars(...)`、`trading_days(...)`。
- DTO：`InstrumentDTO`、`BarDTO`（含 `business_time/disclosed_at/source/source_version/revision/quality_flags`）、`HealthStatus`。

## 2. 调用治理（`app/providers/governance.py`）

- `ProviderInvoker`：超时（单次 + 时间预算）、重试（有限 + 退避）、`RateLimiter`（令牌间隔）。
- 错误分类：`ProviderError` / `ProviderTimeoutError` / `ProviderRateLimitedError` / `ProviderAccessDeniedError`
  （权限拒绝/限流不重试）。

## 3. MockMarketDataProvider（`app/providers/mock.py`）

- 确定性合成数据（无网络、无真实数据）；满足 `MarketDataProvider` 协议。
- 刻意包含异常样本：`ohlc_invalid`（high<low）、`zero_volume`，供质量校验测试。
- **Phase A 不接入真实 AKShare/Tushare**（授权待核实，R6）。

## 4. 数据质量校验器（`app/domain/quality.py`）

`DataQualityValidator.validate_bar` 规则：
1. 价格非负（`negative_price`）、量额非负（`negative_volume`）；
2. OHLC 自洽：`low <= high`（`ohlc_invalid`）且 open/close 在 [low, high]（`ohlc_range_invalid`）；
3. 时间语义：`disclosed_at >= business_time`（`disclosed_before_business`）；
4. Provider 标记 flag 转为 warning。
返回 `QualityResult.status`（ok / partial / suspicious）。

## 5. 调度与任务（`app/worker/`，ADR-0007）

- `runner.run_job`：幂等键=唯一约束的 `JobRun`（重复→SKIPPED）、状态机、有限重试、超时、状态落库。
- `scheduler.SchedulerBoundary`：APScheduler 单调度器（DB 领导者锁 `scheduler:leader` 防多实例）、
  任务注册（`mock_ingestion`）、优雅关闭；**未引入 Celery/Redis**。
- `ingestion.run_mock_ingestion`：Mock Provider → 质量校验 → 写 `raw_market_data` + `market_bars` + `job_runs`。
