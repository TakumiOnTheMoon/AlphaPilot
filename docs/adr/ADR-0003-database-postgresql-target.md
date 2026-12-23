# ADR-0003：数据库选型——PostgreSQL 为正式目标库（SQLite 仅作可选轻量测试）

- **决策编号**：ADR-0003
- **状态**：**Approved**（用户于 2026-12-23 在 Phase A 授权中批准；原草案状态与理由见下）
- **日期**：2026-12-23
- **决策者**：待用户批准
- **关联**：ADR-0001（技术栈，Proposition）；`data-architecture.md`；`docs/research/DOMAIN_MODEL.md`

## 问题背景

Phase 0 的 ADR-0001 写的是"SQLite（MVP 本地）→ 预留 PostgreSQL 迁移路径"。Phase 0.5 需重新评估
该迁移路线。核心问题：SQLite 是否应作为 MVP 上线数据库（后续再迁 PG），还是**直接以 PostgreSQL
为正式目标库**（SQLite 仅作可选测试工具）。

## 候选方案

| 方案 | 说明 |
|------|------|
| A. SQLite 为正式 MVP 库，后续再迁 PG | 零依赖起步；但需二次迁移与兼容测试 |
| B. **PostgreSQL 为正式目标库；SQLite 仅可选测试**（推荐） | 一次到位，避免迁移，功能/并发/类型更强 |
| C. 仅 SQLite（不引入 PG） | 简单，但并发与历史数据规模受限 |

## 推荐方案：B

**PostgreSQL 是正式目标数据库**；SQLite 仅作为**可选的本地/单元测试工具**（不强制），
**不作为生产迁移的必经阶段**。

## 推荐理由（技术分析）

1. **并发**：APScheduler 定时任务 + API 请求并发写；SQLite 单写锁（写串行）在高并发写（采集/规则/通知）
   下易阻塞。PostgreSQL 支持行级锁/多连接并发写。
2. **行情数据规模**：日 K（全市场约 5000+ 证券 × 250 交易日/年 × 多年）累积百万级行；PostgreSQL
   支持分区表、BRIN/部分索引、`COPY` 批量导入、更佳查询规划；SQLite 在百万级分析查询上较弱。
3. **历史回测**：回测需范围扫描 + 聚合（大量只读查询），PG 的索引/并行/窗口函数/物化视图更适配。
4. **类型与约束**：PG 原生 `timestamptz`、`numeric`、`jsonb`、`uuid`、`enum`/`check`、`date`；
   SQLite 类型亲和较弱（动态类型），时间/数值精度需应用层保证。
5. **迁移与 ORM 兼容**：SQLAlchemy 2.x + Alembic 对两者均支持，但 SQLite 与 PG 的 DDL 差异
   （分区、`ALTER`、序列、部分索引、并发索引）会在"迁移时"产生额外成本；直接选 PG 可避免二次迁移。
6. **数据治理**：多源冲突/修订/审计要求更强的约束和事务能力（PG 更稳）。

## 技术影响

- DB URL 配置驱动（`ALPHAPILOT_DB_URL`），本地/CI 可用 PG（如容器）或 SQLite（仅测试）。
- Alembic 迁移针对 PG 编写；若测试用 SQLite，需避免 PG 专有 DDL 或做迁移条件分支（明确标注）。
- **不引入复杂数据仓库**：MVP 仍为关系库（PG），行情历史数据用表 + 索引/（可选）分区，
  **不在第一阶段引入 DWH/时序库**（避免过度设计）。
- 需要保证长时间存储的时区统一（UTC `timestamptz`，展示按用户时区）。

## 成本与维护影响

- 运维：需提供 PostgreSQL 实例（本地开发可用 Docker/本机 PG；**当前环境未装 docker/psql，需用户确认**）。
- 依赖：`psycopg`（或 asyncpg）驱动；对 CI 需要 PG 服务或 SQLite 测试双轨。
- 维护：避免 SQLite→PG 二次迁移的长期成本。

## 替代方案

- 若用户坚持"零外部依赖起步"：退回方案 A（SQLite 正式 + 后续迁移）——但需接受二次迁移成本与并发限制。
- 若用户环境无法提供 PG：可延后正式库切换，但须标注风险。

## 需要用户批准的事项

- 是否批准 **PostgreSQL 为正式目标库**（方案 B）。
- 本地/CI 是否可用 PostgreSQL（Docker 或本机实例）。
- 是否保留 SQLite 仅作测试夹具（是/否）。
