# 领域模型（Domain Model）

> 规范优先级：AGENTS.md > README.md > docs/。核心实体草案（Phase 0）。

## 核心实体（草案）

| 实体 | 关键字段（草案） | 说明 |
|------|-----------------|------|
| users | id, username, password_hash, totp_secret?, created_at | 预留多用户 |
| user_sessions | id, user_id, token_hash, expires_at, revoked_at | 会话管理 |
| user_preferences | user_id, timezone, theme, up_down_color, ... | 时区/主题/涨跌颜色 |
| securities | code, name, exchange, industry, list_status | 证券主数据 |
| market_calendar | date, is_trading_day, session_type | 交易日历 |
| market_quotes | security_code, price, change, pct, volume, amount, captured_at, source, is_delayed | 行情快照 |
| daily_bars | security_code, trade_date, o/h/l/c, volume, amount, adjust_type, source | 日 K（含复权口径） |
| intraday_bars | security_code, ts, o/h/l/c, volume | 分钟 K（可选） |
| financial_reports | security_code, report_period, revenue, net_profit, gross_margin, roe, debt_ratio, cash_flow, scope(cons/parent), yoy, qoq, unit | 财务摘要 |
| corporate_actions | security_code, ex_date, type, ratio, dividend | 分红送转/除权除息 |
| announcements | security_code, title, type, published_at, source, url | 公告 |
| news_items | security_code?, title, summary, published_at, source, url | 新闻 |
| watchlists | id, user_id, name | 自选分组 |
| watchlist_items | watchlist_id, security_code, sort_order, note | 自选条目 |
| alert_rules | id, user_id, name, target(security/group), conditions(JSON), period, frequency, active_window, valid_from/to, cooldown_sec, repeat, channels, enabled | 观察规则（条件为可验证数据结构） |
| alert_rule_runs | id, rule_id, checked_at, input_digest, result, triggered, reason | 规则运行记录 |
| notifications | id, rule_id, user_id, channel, payload, status, error, retry_count, dedupe_key, created_at | 通知状态机 |
| portfolios | id, user_id, name | 组合 |
| portfolio_transactions | id, portfolio_id, security_code, side(buy/sell), trade_date, qty, price, fee, tax, other_fee, note, reason, created_at, revised_from? | 手工交易，保留修订轨迹 |
| portfolio_positions | portfolio_id, security_code, qty, cost_price, ... | 可由交易计算或缓存 |
| research_notes | id, user_id, security_code?, content, tags | 研究笔记 |
| ai_provider_configs | id, user_id, base_url, api_key_ref, model, headers?, params?, enabled, timeout_sec, max_output_tokens | AI 配置（密钥引用不落明文） |
| ai_analysis_runs | id, user_id, task, input_digest, output, model, tokens, created_at | AI 调用审计 |
| data_source_configs | id, provider, config, enabled | 数据源配置 |
| data_ingestion_runs | id, source, job, started_at, finished_at, status, error, rows | 采集运行记录 |
| audit_events | id, user_id, event_type, detail, created_at | 审计 |

## 关键计算口径（需在实现中注明）

- 成本价：加权平均成本（分批买入），部分卖出后按比例结转。
- 浮动盈亏 / 已实现盈亏：注明计算公式与是否含费用。
- 复权口径：按数据源字段与配置，K 线与区间表现注明所用口径。
- 送转股/分红：通过 `corporate_actions` 调整持仓与成本。
- 所有计算结果注明统计口径，用户可查看。

## 实体关系（简图）

```text
users 1─* watchlists 1─* watchlist_items *─1 securities
users 1─* alert_rules 1─* alert_rule_runs
alert_rules 1─* notifications
users 1─* portfolios 1─* portfolio_transactions *─1 securities
portfolios 1─* portfolio_positions *─1 securities
users 1─* ai_provider_configs 1─* ai_analysis_runs
securities 1─* daily_bars / financial_reports / announcements / corporate_actions
```
