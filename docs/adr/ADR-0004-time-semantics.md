# ADR-0004：金融数据统一时间语义（防未来函数）

- **决策编号**：ADR-0004
- **状态**：**Approved**（用户于 2026-12-23 在 Phase A 授权中批准；原草案状态与理由见下）
- **日期**：2026-12-23
- **决策者**：待用户批准
- **关联**：`docs/research/DOMAIN_MODEL.md`、`docs/domain-model.md`、`docs/data-architecture.md`

## 问题背景

现有领域模型只零散提到 `trade_date`/`report_period`/`captured_at`/`disclosed_at`，未形成
**统一时间语义**。若不统一，会导致：回测使用"未来可得"的财务/公告数据（未来函数）、
修订数据被覆盖、来源不可追溯、实时/延迟混淆。

## 统一时间字段（对每条数据尽可能保留）

| 字段 | 含义 | 适用范围 |
|------|------|----------|
| `business_time`（业务对应时间） | 数据所描述的业务时点/区间（交易日、报告期、除权日、事件日） | 全部 |
| `disclosed_at`（实际披露/发布时间） | 数据**对用户可见**的时间（公告发布、财报披露、行情发布） | 财务/公告/公司行为/行情 |
| `captured_at`（系统采集时间） | 本系统从数据源抓取的时间（UTC） | 全部 |
| `updated_at`（数据更新时间） | 记录最近一次被本系统更新的时间 | 全部 |
| `source`（数据来源） | Provider/数据源标识 | 全部 |
| `source_version`（来源版本） | 数据源版本/接口版本/文件版本（若可得） | 尽量 |
| `revision`（修订版本） | 同一业务主键下的修订号（0=原值，>0=修订/更正） | 行情/财务/公司行为 |

> 约定：业务时间 `business_time` 与 `disclosed_at` **分离**；`disclosed_at` 是判断"当时是否已知"
> 的关键。时间统一存 UTC（PG `timestamptz`），业务日期用 `date`；展示按用户时区。

## 各类数据的时间可用性规则

| 数据 | business_time | disclosed_at | 回测可用时间（point-in-time） |
|------|---------------|--------------|-------------------------------|
| 行情日 K | `trade_date` | 当日收盘后可得（按交易时段；须标注） | 以 `trade_date` 收盘（或数据可得时间）为准 |
| 行情快照 quotes | 采集时点 | `captured_at`，含 `is_delayed` | 实时/延迟按 `captured_at` 与延迟标记判断 |
| 财务报告 | `report_period`（报告期） | **`disclosed_at` 披露时间** | **必须用 `disclosed_at` ≤ 回测时点**，不得按 `report_period` 提前使用 |
| 公告 | 事件日 | `published_at` | 以 `published_at` 为可用时间 |
| 公司行为（分红送转/除权） | `ex_date`/事件日 | 公告 `published_at` | 以 `ex_date` 与公告时间对齐 |
| 新闻 | 事件日 | `published_at` | 以 `published_at` 可用 |

## 防止未来函数（硬规则）

- 任何回测/策略评估只能读取 `disclosed_at <= 回测时点` 的数据（行情按可得时点）。
- 财务数据**禁止**按报告期提前使用（需披露时间）；若数据源只给报告期无披露时间，
  标记 `quality_status = 'disclosed_at_missing'`，回测时保守处理（不计入）。
- 数据修订：不覆盖原记录；以 `revision` 追加新版本，保留 `captured_at`/`source`/`source_version`。

## 技术影响

- 所有数据表增加统一时间字段组（`business_time`/`disclosed_at`/`captured_at`/`updated_at`/`source`/`source_version`/`revision`）。
- 回测/策略引擎以 `disclosed_at` + `business_time` 过滤（统一查询层封装 point-in-time）。
- 数据质量检查新增：时间戳异常、`disclosed_at < business_time` 合理性问题、`disclosed_at` 缺失等。

## 成本与维护影响

- 增加字段与索引（`(security_id, disclosed_at)` 等），查询复杂度略增；
- 需在 Provider 层统一映射各数据源的披露时间语义（可能需数据源映射表）。

## 替代方案

- 仅保留 `trade_date`/`report_period` 不区分披露时间：**不可接受**（未来函数风险，违反研究与回测原则）。

## 需要用户批准的事项

- 批准统一时间字段组与"按 `disclosed_at` 判可用性"的规则。
- 确认是否接受对缺披露时间的数据在南向/回测时保守排除。
