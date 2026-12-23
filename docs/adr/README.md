# 架构决策记录（ADR）— 统一目录

> 规范优先级：AGENTS.md > README.md > docs/。
> 状态语义：**Proposed（草案，待用户批准）/ Approved / Rejected / Deferred**。
> **2026-12-23 Phase A 治理**：ADR 已统一收敛至本目录 `docs/adr/`；原 `docs/decisions/` 保留为历史/转发（见其 README）。

| 编号 | 标题 | 状态 |
|------|------|------|
| [ADR-0001](ADR-0001-technical-stack.md) | 技术栈选型 | **Approved**（2026-12-23） |
| [ADR-0002](ADR-0002-no-broker-trading.md) | 不接入券商交易能力（产品边界） | **Approved**（硬约束） |
| [ADR-0003](ADR-0003-database-postgresql-target.md) | 数据库：PostgreSQL 为正式目标库（SQLite 仅可测试） | **Approved**（2026-12-23） |
| [ADR-0004](ADR-0004-time-semantics.md) | 金融数据统一时间语义（防未来函数） | **Approved**（2026-12-23） |
| [ADR-0005](ADR-0005-market-data-model.md) | 行情数据模型（security_id/原始-标准化/冲突/修订/质量） | **Approved**（2026-12-23） |
| [ADR-0006](ADR-0006-provider-architecture.md) | MarketDataProvider 架构（能力/健康/限流/溯源） | **Approved**（2026-12-23） |
| [ADR-0007](ADR-0007-job-scheduling.md) | 任务调度（APScheduler 单调度器 + Worker，暂不 Celery） | **Approved**（2026-12-23） |
| [ADR-0008](ADR-0008-ai-evidence-chain.md) | AI 证据链与只读 MCP 边界（架构约束；**未授权 Phase A 实现 AI/MCP**） | **Approved**（2026-12-23） |
| [ADR-0009](ADR-0009-portfolio-ledger.md) | 投资账本：交易流水为事实、持仓为派生（架构约束；**未授权 Phase A 实现账本**） | **Approved**（2026-12-23） |
| [ADR-0100](ADR-0100-template.md) | ADR 模板 | 模板 |

> 重要：**批准某 ADR 不等于批准实现该 ADR 描述的全部未来能力**。ADR-0008/0009 为架构约束，
> 其 AI/MCP 与投资账本**未获 Phase A 实现授权**。ADR-0001 已于 2026-12-23 获批（栈：Python 3.12 +
> FastAPI + SQLAlchemy 2 + Alembic + APScheduler + Pydantic v2；Next.js(App Router)+TS+Tailwind；
> pytest/Vitest；PostgreSQL）。

## 变更日志

| 日期 | 变更 |
|------|------|
| 2026-12-23 | 创建 `docs/adr/`，新增 ADR-0003～ADR-0009（Proposed 草案） |
| 2026-12-23 | Phase A 治理：ADR-0003～0009 标记 **Approved**；ADR-0001/0002 自 `docs/decisions/` 迁入；新增 `ADR-0100` 模板；`docs/decisions/` 保留为历史/转发 |
| 2026-12-23 | Phase A 解封：**ADR-0001 标记 Approved**（用户批准技术栈）；同步 adr README / AGENTS（不改 `docs/decisions/` 历史副本） |

