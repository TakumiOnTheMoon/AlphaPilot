# 领域模型（领域模型 ER — Phase 0.5 冻结草案）

> 规范优先级：AGENTS.md > README.md > docs/。在 `docs/domain-model.md` 基础上补充
> 融合研究中新增的实体（指标/策略/回测/运行记录）。**Phase 0.5 更新：统一时间语义
> （ADR-0004 Proposed）、内部 `security_id`、原始/标准化层（ADR-0005 Proposed）、AI 证据链（ADR-0008）、
> 账本原则（ADR-0009）。均为 Proposed，待用户批准。**

## 0. 统一时间语义（ADR-0004，所有数据表尽可能保留）

| 字段 | 含义 |
|------|------|
| `business_time` | 业务对应时间（交易日/报告期/除权日/事件日） |
| `disclosed_at` | 实际披露/发布时间（用户可见时间；回测可用时间） |
| `captured_at` | 系统采集时间（UTC） |
| `updated_at` | 最近更新时间 |
| `source` | 数据来源标识 |
| `source_version` | 来源/接口/文件版本（若可得） |
| `revision` | 修订版本（0=原值，>0=修订），追加不覆盖 |

> 时间存 UTC（PG `timestamptz`），业务日期 `date`；展示按用户时区。回测以 `disclosed_at` 判可用。
> 详见 ADR-0004。

## 1. ER 图（Mermaid）

```mermaid
erDiagram
  users ||--o{ user_sessions : has
  users ||--o{ user_preferences : has
  users ||--o{ watchlists : owns
  watchlists ||--o{ watchlist_items : contains
  securities ||--o{ watchlist_items : referenced_by
  securities ||--o{ quotes : has
  securities ||--o{ daily_bars : has
  securities ||--o{ intraday_bars : has
  securities ||--o{ financial_reports : has
  securities ||--o{ announcements : has
  securities ||--o{ corporate_actions : has
  securities ||--o{ news_items : relates
  securities ||--o* indicators : computes
  users ||--o{ alert_rules : defines
  alert_rules ||--o{ alert_rule_runs : evaluated_by
  alert_rules ||--o{ notifications : triggers
  users ||--o{ portfolios : owns
  portfolios ||--o{ portfolio_transactions : records
  portfolios ||--o{ portfolio_positions : derives
  securities ||--o{ portfolio_transactions : references
  users ||--o{ strategy_definitions : defines
  strategy_definitions ||--o{ strategy_versions : versions
  strategy_definitions ||--o{ strategy_runs : runs
  strategy_definitions ||--o{ backtest_runs : backtests
  backtest_runs ||--o{ backtest_trades : has
  users ||--o{ research_notes : writes
  users ||--o{ ai_provider_configs : configures
  ai_provider_configs ||--o{ ai_analysis_runs : executes
  users ||--o{ data_source_configs : configures
  data_source_configs ||--o{ ingestion_runs : executes
  users ||--o{ audit_events : emits
```

> 注：行情/财务/公告表通过内部 `security_id` 关联 `securities`（而非直接用 code）；见 §2。

## 2. 主键、约束、索引、时间字段、保留

| 实体 | 主键 / 唯一约束 | 核心索引 | 时间字段 | 保留 |
|------|-----------------|----------|----------|------|
| securities | `security_id` PK；`UNIQUE(code, exchange)` | idx(name), idx(industry) | listed_on/delisted_on | 长期 |
| daily_bars | `UNIQUE(security_id, trade_date, adjust_type, source, revision)`（草案） | idx(security_id, trade_date) | business_time=trade_date, captured_at, disclosed_at?, source, source_version, revision | 长期/按配置 |
| intraday_bars | `UNIQUE(security_id, ts, adjust_type, source, revision)`（草案） | idx(security_id, ts) | ts, captured_at | 短/按需 |
| quotes | `PK(id)`；idx(security_id, captured_at) | — | captured_at, is_delayed | 短 |
| financial_reports | `UNIQUE(security_id, report_period, scope, source, revision)`（草案） | idx(security_id, report_period) | business_time=report_period, **disclosed_at**, captured_at | 长期 |
| corporate_actions | `UNIQUE(security_id, ex_date, type, source, revision)`（草案） | idx(security_id, ex_date) | ex_date, disclosed_at, captured_at | 长期 |
| announcements | `UNIQUE(source, source_id)`（草案） | idx(security_id, published_at) | published_at, captured_at | 长期 |
| alert_rules | PK(id) | idx(user_id) | valid_from/valid_to, checked_at | 长期 |
| alert_rule_runs | PK(id) | idx(rule_id, checked_at) | checked_at | 中 |
| notifications | PK(id) | idx(user_id, status), idx(dedupe_key) | created_at, sent_at | 中 |
| strategy_definitions | PK(strategy_id) | idx(user_id) | created_at | 长期 |
| strategy_versions | UNIQUE(strategy_id, version) | — | created_at | 长期 |
| backtest_runs | PK(id) | idx(strategy_id, created_at) | start/end/created_at | 长期 |
| backtest_trades | PK(id) | idx(run_id) | trade_date | 长期 |
| portfolio_transactions | PK(id) | idx(portfolio_id, trade_date) | trade_date, created_at | 长期（append-only+修订轨迹） |
| portfolio_positions | PK(portfolio_id, security_id) | — | computed_at | **派生缓存**（可重算） |
| ai_analysis_runs | PK(id) | idx(user_id, task, created_at) | generated_at | 中/长期 |
| ingestion_runs | PK(id) | idx(source, started_at) | started_at/finished_at | 中 |
| audit_events | PK(id) | idx(user_id, created_at) | created_at | 长期（只追加） |

> 唯一约束含 `source`/`revision` 为**草案**（待实现评审明确：同源修订用 `revision` 还是修订表）。
> 原始层（raw/staging）保留 Provider 原始字段/原单位，按采集追加，不覆盖；标准化层只读查询。

## 3. 行情模型要点（ADR-0005）

- 内部 `security_id`（代理键）作外键；`securities.UNIQUE(code, exchange)` 为业务标识。
- 原始层 vs 标准化层分离；标准化层带 `quality_status`（ok/missing/partial/stale/suspicious/conflict/disclosed_at_missing）。
- 多源冲突：保留各源记录 + 标 `conflict`，用**源优先级**做标准化/展示选择；**不简单覆盖**。
- 修订：`revision` 追加，不覆盖；回测按 `captured_at`/`disclosed_at` point-in-time 取当时版本。

## 4. AI 证据链（ADR-0008）

`ai_analysis_runs`：`provider, model, prompt_version, input_snapshot, data_snapshot, referenced_sources,
generated_at, output, token_usage, status`。MCP 仅只读。

## 5. 投资账本（ADR-0009）

- `portfolio_transactions` = 事实来源（append-only + 修订轨迹）；`portfolio_positions` = 派生缓存（可重算）。
- 覆盖：分批买入、部分卖出、分红、送转、配股、交易费用、手工调整、审计历史。

## 6. 数据保留策略

- 行情（quotes/intraday）：短期保留，可由历史日K重建。
- 日K/财务/公告/公司行为：长期保留（可回溯）。
- 规则运行/通知/AI 运行/采集运行：按配置周期清理。
- 审计事件：长期、只追加（不可篡改）。

## 7. 与上游模型的差异

- 借鉴 Sequoia-X 的 `stock_daily`/`stock_instrument`/`stock_no_trade` 思路（**不复用其源码**）；
  增加 `security_id`、`adjust_type`、`source`、`captured_at`、`disclosed_at`、`source_version`、
  `revision`、`is_delayed`、`quality_status`。
- 新增策略/回测/指标/运行记录/证据链实体（上游多为 ad-hoc 存储）。
- 所有用户相关实体预留 `user_id`（多用户可扩展）。

## 变更日志

| 日期 | 变更 |
|------|------|
| 2026-12-23 | 创建（Phase 0 研究） |
| 2026-12-23 | Phase 0.5：新增统一时间语义 §0；主键改 `security_id`+唯一约束草案；原始/标准化层；质量状态；多源冲突；修订；AI 证据链；账本原则（均引用 Proposed ADR） |

