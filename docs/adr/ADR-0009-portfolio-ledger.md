# ADR-0009：投资账本模型——交易流水为事实，持仓为派生

- **决策编号**：ADR-0009
- **状态**：**Approved**（用户于 2026-12-23 在 Phase A 授权中批准；原草案状态与理由见下）
- **日期**：2026-12-23
- **决策者**：待用户批准
- **关联**：`docs/domain-model.md`、`docs/research/DOMAIN_MODEL.md`

## 问题背景

需明确 `portfolio_transactions` 与 `portfolio_positions` 的关系、边界情形与审计历史。
**本阶段只完善模型，不实现业务。**

## 推荐方案：交易流水 = 唯一事实来源（append-only，含修订轨迹）；持仓 = 计算结果

- **`portfolio_transactions`** 为**主要事实来源**（用户手工录入的买卖/分红/送转/配股等流水）。
- **`portfolio_positions`** 为**计算结果**（由交易流水推导的当前持仓），**可缓存/重算**，不作为事实源。
- 修改历史记录：**不物理覆盖**；保留**变更轨迹**（`supersedes_id`/`revised_from`+审计或版本表）。

## 需覆盖的情形（模型层）

| 情形 | 处理（模型层） |
|------|----------------|
| 分批买入 | 多条 buy 流水；成本价加权平均（注明口径） |
| 部分卖出 | sell 流水按比例结转成本；已实现盈亏计入 |
| 分红 | 现金流/收益流水（`type=dividend`），注明含税/不含税 |
| 送转股 | 股份变动调整（`type=stock_dividend/bonus`），调整数量与成本 |
| 配股 | 申购流水（`type=rights_issue`） |
| 交易费用 | `fee`/`tax`/`other_fee` 显式字段；注明是否含费用口径 |
| 手工调整 | 调整流水（`type=manual_adjust`），保留原因与审计 |
| 审计历史 | 审计事件 / 变更轨迹，可追溯谁在何时改了什么 |

## 交易流水字段（草案扩展）

`id`, `portfolio_id`, `security_id`, `side/type`（buy/sell/dividend/stock_dividend/rights_issue/manual_adjust）,
`trade_date`, `qty`, `price`, `fee`, `tax`, `other_fee`, `note`, `reason`, `created_at`,
`revised_from`（修订指向）, `revision`。

## 持仓计算口径（须注明）

- 成本价：加权平均（分批买入），部分卖出按比例结转；
- 浮动/已实现盈亏：注明计算公式与是否含费用；
- 送转/分红通过 `corporate_actions` 与流水调整；
- 所有结果注明计算口径，用户可查看。

## 技术影响

- `portfolio_positions` 标记为**可重算缓存**（可从流水重放）；
- 交易流水 append-only + 修订轨迹表/字段；
- 计算口径需在 API/UI 明示。

## 成本与维护影响

- 更严谨的审计与可重算性；计算逻辑需充分测试（单元：分批/部分卖出/送转/复权）。

## 替代方案

- 直接维护"持仓表"为事实源（可被手工改）→ 易丢失审计与回溯 → 不采纳。

## 需要用户批准的事项

- 批准"交易流水为事实源、持仓为派生"的原则。
- 批准覆盖情形的模型（含手工调整与审计历史）。
