# A16 交付报告 — 纯函数哨兵规则引擎

> 规范：`AGENTS.md` §6.1；Commit `refactor(A16): add pure-Python alert rules and drift monitor engine`。
> 基线：`f6e85bb`（`deploy-v0.19.0`）；零 DB/IO，纯标准库，不接券商、不写账本。

## 完成内容

- `backend/app/domain/alert_rules_engine.py`：
  - `AlertRuleConfig`（默认 `drift_threshold=0.05`、`confluence_min=4`、`drawdown_threshold=0.15`）、`AlertTrigger`（`rule_id`/`severity`/`title`/`summary`/`metric_value`/`threshold`/`cooldown_key`）。
  - 4 类纯函数触发器：`check_portfolio_drift`、`check_regime_shift`（进入 `bear_high_vol` 为 `critical`）、`check_confluence_surge`（5 策略共振跃升）、`check_drawdown_breach`（回撤/波动率）；`evaluate_alert_rules` 汇总并按 `cooldown_key` 稳定排序。
  - `format_alert_digest(triggers)` 生成可直接供 `A15::dispatch_notification` 推送的 Markdown 摘要与免责声明。
- 单测 `backend/tests/test_alert_rules_engine.py`：4 类触发/未触发边界、严重度分级、冷却 key 稳定性、非法阈值异常、摘要生成。
