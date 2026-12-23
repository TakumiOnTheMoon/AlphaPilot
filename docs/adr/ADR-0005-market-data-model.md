# ADR-0005：行情数据模型（键/约束/来源/复权/质量/冲突）

- **决策编号**：ADR-0005
- **状态**：**Approved**（用户于 2026-12-23 在 Phase A 授权中批准；原草案状态与理由见下）
- **日期**：2026-12-23
- **决策者**：待用户批准
- **关联**：ADR-0004（时间语义）、`docs/research/DOMAIN_MODEL.md`

## 问题背景

现有模型对 `daily_bars`/`intraday_bars`/`quotes` 的主键与唯一约束、内部 `security_id` vs 业务代码、
原始/标准化数据、多源冲突、修订策略未明确。需冻结以支撑 Phase A（数据基础）。

## 决策要点

### 1. 内部标识 `security_id`

- 新增内部代理键 `security_id`（整型/`uuid` 或 `bigserial`），**所有行情表外键引用它**，
  不再直接用 `(code, exchange)` 作为业务主键。
- `securities` 表保留唯一业务约束 `UNIQUE(code, exchange)`；`security_id` 稳定不随代码变更而变。
- 理由：代码/交易所可能变动或需映射多源代码；内部 ID 隔离业务标识与外部映射。

### 2. 原始数据 vs 标准化数据

- **原始层（raw/staging）**：保留 Provider 返回的原始字段/原单位/原口径（可入 `*_raw` 表或在记录里标注
  `raw_payload`/`raw_unit`）；用于可追溯与重算。
- **标准化层（standardized）**：统一单位/字段/口径写入 `daily_bars` 等业务表。
- 业务查询**只读标准化层**；原始层用于审计/重算/冲突排查。原始层**不覆盖**，按采集追加。

### 3. 主键与唯一约束（建议）

| 表 | 主键/唯一约束 | 说明 |
|----|---------------|------|
| daily_bars | `UNIQUE(security_id, trade_date, adjust_type, source, revision)` | 多源/多复权/多修订可并存 |
| intraday_bars | `UNIQUE(security_id, ts, adjust_type, source, revision)` | 同上 |
| quotes | `PK(id)`；索引 `(security_id, captured_at)` | 快照按时间追加，不覆盖；可加 `is_delayed` |

> 说明：若把 `source` 纳入唯一键，多源数据可并存供冲突分析；**同一源**的修订通过 `revision` 区分
> 或 `UNIQUE(...)` + 修订表。具体方案在实现评审时定稿（**当前标注为草案**）。

### 4. Provider 来源与采集时间

每行必须带 `source`（Provider 标识）、`captured_at`、`updated_at`、`source_version`（若可得）、
`is_delayed`、`quality_status`（见下）。

### 5. 复权口径

- `adjust_type` 枚举：`none` / `qfq`（前复权）/ `hfq`（后复权）。
- 存储多复权口径时以 `adjust_type` 区分；展示/计算注明所用口径。
- 复权基准/算法版本记录（如有）写入 `source_version`。

### 6. 数据质量状态

`quality_status` 枚举（草案）：`ok` / `missing` / `partial` / `stale` / `suspicious` / `conflict` / `disclosed_at_missing`。
配合质量检查规则（缺失、重复、OHLC 异常、越界、时序、跨源差异）。

### 7. 多源冲突处理

- **不简单覆盖**来源冲突（红线/数据治理原则）：保留各源记录（`source` 在键中）+ 标注 `conflict`；
- 定义**源优先级**（配置驱动，如某源优先）用于**标准化/展示**选择，但**保留原始冲突证据**；
- 界面提示数据质量/冲突状态，不伪造。

### 8. 历史修订策略

- 修订**不覆盖**原值：以 `revision` 追加（0=原值，>0=修订），保留 `captured_at`/`source`；
- 展示/回测默认使用最新修订，但**回测需 point-in-time**（按 `captured_at`/`disclosed_at` 选择当时可得版本）。

## 技术影响

- 所有行情表增加 `security_id` 外键 + `adjust_type`/`source`/`captured_at`/`updated_at`/`revision`/`quality_status` 等字段；
- 新增原始层表（可选，按需）；新增索引（`(security_id, trade_date)` 等）；
- 标准化层与原始层通过 `ingestion_run_id` 关联。

## 成本与维护影响

- 数据量增加（多源/多复权/修订并存）；需评估存储与分区（**MVP 不做 DWH**，用表+索引，必要时 PG 分区）。
- 复杂度：标准化/优先级/冲突规则需在 Phase A 实现并测试。

## 替代方案

- 单一主键 `(security_id, trade_date, adjust_type)` 覆盖式写入：简单但**丢失多源/修订信息**，
  违反"不覆盖、可追溯"原则 → 不推荐。

## 需要用户批准的事项

- 批准"多源/多复权/修订并存 + 原始层/标准化层分离"的模型。
- 批准以 `security_id` 作为内部主键。
- 批准多源冲突"保留证据 + 源优先级选择"的规则。
