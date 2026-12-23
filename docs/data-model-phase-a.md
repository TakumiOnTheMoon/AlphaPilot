# Phase A 数据模型与迁移（Data Model & Migrations）

> 规范优先级：AGENTS.md > README.md > docs/。依据 ADR-0004（时间语义）、ADR-0005（行情模型）、ADR-0007（任务）。

## 1. 表（首版迁移 `0001_initial_schema`）

| 表 | 主键/唯一约束 | 关键字段 |
|----|---------------|----------|
| `security_master` | PK `security_id`；UNIQUE(`code`,`exchange`) | exchange, market, code, name, security_type, listing_status, listing_date, delisting_date, currency, source, source_identifiers, effective_from/to |
| `trading_calendar` | PK id；UNIQUE(`exchange`,`calendar_date`) | is_trading_day, session_type, source, source_version, captured_at |
| `raw_market_data` | PK id；FK security_id, ingestion_run_id | provider, raw_security_code, payload(JSON), source, source_version, captured_at |
| `market_bars` | PK id；UNIQUE(`security_id`,`trade_date`,`adjust_type`,`source`,`revision`) | o/h/l/c, volume, amount, business_time, disclosed_at, captured_at, source, source_version, revision, quality_status, is_conflict, ingestion_run_id |
| `job_runs` | PK id；UNIQUE(`idempotency_key`) | job_name, status, attempt, started_at, finished_at, error, rows_processed |

## 2. 时序语义（ADR-0004）

`business_time`（业务时间）/ `disclosed_at`（披露时间，可为空表示未知）/ `captured_at`（采集时间，UTC）/ `updated_at`。
`app/domain/quality.py::is_point_in_time_available` 强制 `disclosed_at` 存在且不晚于 `as_of` 才可用于历史点（防未来函数）。

## 3. 多源冲突与修订（ADR-0005）

- 唯一键含 `source` 与 `revision`：多源/多复权/多修订并存，不覆盖。
- 原始层 `raw_market_data` 保留原始 payload；标准化层 `market_bars`。
- `quality_status` 枚举见 `app/db/enums.py::QualityStatus`；`is_conflict` 标记冲突。

## 4. 迁移

- Alembic 配置：`backend/alembic.ini`、`backend/alembic/env.py`（从 `Settings.database_url` 取 URL）。
- 升级：`alembic -c alembic.ini upgrade head`（CI 针对 PostgreSQL 执行）；降级：`downgrade base`。
- 本地若无 PG：可用 `alembic upgrade head --sql` 生成 PG DDL 做静态校验（本阶段已验证生成）。
