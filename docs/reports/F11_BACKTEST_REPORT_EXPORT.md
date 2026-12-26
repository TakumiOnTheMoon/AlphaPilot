# F11 交付报告 — 一键式回测研究报告导出（Markdown）

> 规范：`AGENTS.md` §6.1；Commit `feat(F11): add Markdown backtest research report export API`。
> 基线：`bfae101`（A08）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- 新增 `POST /api/v1/backtest/report/export.md`（`require_auth`）：复用既有 `_load_bars`、`compare_strategies_pure`（5 策略同口径）、`run_strategy_blend`（可选权重叠加）与 `A08::extract_drawdown_periods`（Top 3 回撤），生成结构化 Markdown 报告。
- 章节：`# AlphaPilot 回测研究报告` / `## 参数摘要` / `## 绩效指标表` / `## 最大回撤区间（Top 3）` / `## 风险提示`，明确标注研究用途、不构成投资建议及状态机口径说明。
- 响应头：`Content-Type: text/markdown; charset=utf-8`、`Content-Disposition: attachment`、`Cache-Control: no-store`（显式纳入 `cache_headers.py`）。
- 测试：`backend/tests/test_report_export.py`（结构章节、UTF-8 中文、响应头、非法入参 422）+ auth coverage。
