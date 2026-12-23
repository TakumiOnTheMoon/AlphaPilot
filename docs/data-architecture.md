# 数据架构（Data Architecture）

> 规范优先级：AGENTS.md > README.md > docs/。与任务书 §5 数据源与数据治理对齐。

## 1. 统一数据模型原则

为行情、证券主数据、财务、公告、新闻、技术指标定义**统一内部模型**，避免业务模块直接依赖
某一家数据供应商。每条数据尽可能保留：

- 证券代码与交易所
- 数据类型
- 业务日期 / 报告期
- 采集时间
- 数据源
- 原始单位与标准单位
- 复权 / 未复权口径
- 数据质量状态
- 是否延迟
- 原始记录引用 / 可追溯标识

## 2. 数据质量检查

实现基本质量检查：
- 必填字段缺失
- 证券代码无法映射
- 重复记录
- 时间戳异常
- 数值越界
- OHLC 价格关系异常（如 high < low）
- 交易日与非交易日不匹配
- 财务报告期错乱
- 数据源之间差异过大

**不简单覆盖来源冲突**：保留来源信息，制定优先级与冲突处理规则，并在界面提示数据质量问题。

## 3. 存储策略

| 数据 | MVP 存储 | 说明 |
|------|----------|------|
| 用户/会话/配置 | SQLite 表 | 预留 `user_id` |
| 证券主数据 | `securities` | 代码/名称/交易所/行业/上市状态 |
| 行情快照 | `market_quotes` | 附采集时间、数据源、延迟标记 |
| 日/周/月 K | `daily_bars` | 含复权口径字段 |
| 分钟 K | `intraday_bars` | 可选，按需 |
| 财务 | `financial_reports` | 附报告期、合并/母公司口径 |
| 公司行为 | `corporate_actions` | 分红送转、除权除息 |
| 公告/新闻 | `announcements` / `news_items` | 附来源与时间 |
| 规则/运行/通知 | `alert_rules` / `alert_rule_runs` / `notifications` | 状态机与去重键 |
| 组合/交易 | `portfolios` / `portfolio_transactions` | 手工录入，保留变更轨迹 |
| AI/数据源配置与运行 | `ai_provider_configs` / `ai_analysis_runs` / `data_source_configs` / `data_ingestion_runs` | 审计与可追溯 |
| 审计 | `audit_events` | 登录/配置/变更可审计 |

> 实体清单见 `domain-model.md`。

## 4. 数据保留与备份

- 数据保留策略可配置（见系统设置）。
- 备份/恢复流程见 `operations-runbook.md`。
- 导入/导出与备份入口在系统设置中提供。
