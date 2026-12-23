# 系统架构（System Architecture）

> 规范优先级：AGENTS.md > README.md > docs/。

## 1. 逻辑分层

| 层 | 职责 | Phase 0 选型 |
|----|------|-------------|
| Presentation | Web UI、图表、表格、交互状态 | Next.js (React) + TypeScript + Tailwind |
| Application | 用例编排、服务、权限边界 | FastAPI 路由/服务 |
| Domain | 证券/行情/规则/组合/交易日志模型 | 纯 Python 领域模块 |
| Data Access | DB、仓储、迁移 | SQLAlchemy 2.x + Alembic |
| Integration | 行情源/财务源/公告源/AI/通知 | Adapter/Provider 接口 |
| Job | 定时采集、数据更新、规则评估、通知 | APScheduler |
| Observability | 日志、指标、任务状态、错误追踪 | 结构化日志 + 任务状态表 |

## 2. 模块依赖关系

- Presentation → Application → Domain → (Repository / Provider 接口)。
- 业务模块**不直接**依赖某一家数据供应商；通过 Provider 接口注入实现。
- Job 层调用 Application 服务；与规则引擎、通知渠道解耦。
- 所有外部调用有超时、错误处理、重试边界与可观测日志。

## 3. 关键抽象接口（Phase 0 设计，Phase 1+ 实现）

```text
MarketDataProvider:  get_quote(code) / get_bars(code, period, range) / search(q) / list_indices()
FinancialProvider:   get_financial_summary(code) / get_announcements(code)
AIProvider:          test_connection() / list_models() / analyze(task, input_data) -> structured
NotificationProvider: send(channel, payload) -> status
```

## 4. 数据存储

- MVP：SQLite（文件型，零外部依赖）→ 预留 PostgreSQL 迁移路径。
- 行情历史数据量大时再评估分区/时序扩展，**不在 MVP 过度设计**。
- 迁移：Alembic 版本记录 + 回滚策略。

## 5. 调度与幂等

- APScheduler 任务：行情采集、规则评估、通知发送。
- 幂等键 + 并发锁，避免重复执行/并发冲突。
- 失败可重试，带最大重试次数，避免无限重试。
- 每次执行写入 `data_ingestion_runs` / `alert_rule_runs` 等记录。

## 6. 时间与交易日历

- 时间统一存 UTC，展示按用户时区。
- A 股交易日历按 `Asia/Shanghai` 处理；交易状态机：集合竞价 / 连续竞价 / 午间休市 / 收盘 / 节假日。

## 7. 安全边界

- 认证凭据、API Key 不明文展示；日志脱敏。
- 密钥仅 `.env.local`（gitignore）。
- 无任何券商/交易接口。
