# 策略与回测评估（Strategy & Backtest Review）

> 规范优先级：AGENTS.md > README.md > docs/。调研日期 2026-12-23。

## 1. 策略与指标实现（实查）

| 项目 | 策略/指标 | 证据 |
|------|-----------|------|
| Sequoia-X | `BaseStrategy(ABC)` + 7 个内置策略（TurtleTrade/MaVolume/HighTightFlag/LimitUpShakeout/UptrendLimitDown/RpsBreakout/PrivatePlacement） | `sequoia_x/strategy/base.py`、`strategy/*.py` |
| QuantitativeTrading | 参数化策略（`DEFAULT_STRATEGY_PARAMS`，权重/阈值/风控含止损止盈、滑点、交易成本） | `backend/app/services/strategy.py`、`backtest.py` |
| alphasift | 声明式 **YAML 策略**（`hard_filters`、`factor_weights`、`scoring_profile`、`risk_profile`） | `strategies/*.yaml`（如 `balanced_alpha.yaml`） |
| stock-strategy-studio | `core/indicators.py` + `core/indicator_catalog.py`（指标体系）+ 自定义策略/插件 | `core/indicator_catalog.py`、`strategies/plugins` |

## 2. 声明式策略定义（本仓库建议，参考 alphasift YAML 思路）

```yaml
strategy_id: balanced_alpha
name: 均衡多因子
version: "1.0"
description: ...
universe: { market: cn, exclude_st: true }
timeframe: daily
parameters: { ... }
entry_conditions:
  logic: AND
  conditions: [{type: pe_ttm, op: between, value: [12, 50]}]
exit_conditions: [...]
risk_constraints: { stop_loss_pct: -5, take_profit_pct: 8, max_positions: 5 }
data_requirements: [daily_bars, financial_reports]
created_at: 2026-12-23
```

> 条件用**白名单类型**解释，**禁止执行用户代码**（AGENTS.md / 规则引擎原则一致）。

## 3. 回测引擎评估（A 股交易制度专项）

| A 股细节 | 上游处理情况 | 证据/结论 |
|----------|-------------|-----------|
| T+1 | QT/SSS 回测为日频/持仓约束，需**确认** T+1 是否显式建模 | ⚠️ 待运行验证 |
| 涨跌停 | QT 有 `limit` 相关风控字段；SSS 无显式一字板约束（需核） | ⚠️ 待核实 |
| 停牌 | Sequoia-X `stock_no_trade` 表记录停牌；回测需处理 | 【源码判断】 |
| 交易日历 | Sequoia-X `trading_days()`；QT `list_trade_dates_for_range` | 有 |
| 交易费用 | **SSS `core/backtest.py`**：`commission_rate=0.00025`、`min_commission=5`、`stamp_tax_rate=0.0005`、`transfer_fee_rate=0.00001`、`slippage_bps=5`、`lot_size=100` | ✅ 较完整 |
| 滑点 | SSS `slippage_bps`；QT `slippage_pct` | ✅ |
| 复权 | 需按 Provider 复权口径；上游多为日K原值/需核对 | ⚠️ 待核实 |
| 幸存者偏差 | 若只用当前在市股票 → 有偏差；Sequoia-X 有 `listed_on/delisted_on` | 【源码判断】 |
| 财务可用时间 | 需以披露时间而非报告期对齐（防未来函数） | ⚠️ 实现时必须处理 |
| 未来函数/数据泄漏 | QT `BACKTEST_SIGNAL_WARMUP` 处理预热；需评审 | ⚠️ 待评审 |
| 样本内/外切分 | 上游未强制 | 需自研 + 验收 |

> 结论：**stock-strategy-studio 的费用/滑点模型**较贴合 A 股，可**借鉴设计**；但所有上游回测
> 均需按上表逐项验证。**未修正 A 股关键约束的回测，不得用于生产结论**（任务书 §5.3）。

## 4. 回测报告指标（本仓库要求）

累计收益、年化收益、最大回撤、波动率、Sharpe/Sortino（注明口径）、胜率、盈亏比、换手率、
交易次数、基准对比、样本区间、参数、数据源与版本、交易成本假设。

## 5. 结论

- 借鉴 **SSS 的 A 股费用/滑点/整手模型** 与 **alphasift 的声明式 YAML 策略**；
- 回测引擎**自行实现**（A 股约束严格校验 + 防未来函数 + 样本外切分），不直接依赖上游；
- 回测结果必须标注“历史模拟，不构成未来收益保证”（红线）。
