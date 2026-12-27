# U16 交付报告 — 哨兵规则视图

> 规范：`AGENTS.md` §6.1；Commit `style(U16): add alert rules monitor and dry-run UI`。
> 基线：`fa6ac8a`（F24）；挂载至 `/diagnostics`，紧邻多渠道推送中心。

## 完成内容

- 新增 `components/AlertRulesPanel.tsx`：4 类规则阈值卡片（`portfolio_drift` / `confluence_surge` / `drawdown_breach` 回撤与波动率）、「试运行评估（Dry Run）」按钮、命中列表与严重度微标（低饱和红/琥珀/灰）、「推送当前命中摘要」（复用 F23 分发接口）、`localStorage` 阈值保存。
- `lib/api.ts` 新增 `postSentinelEvaluate` 与 `SentinelEvalResponse` / `SentinelThresholds` 类型。
- 单测 `frontend/src/test/alert_rules_panel.test.tsx`：阈值保存、Dry-Run 请求与严重度渲染、摘要推送。
