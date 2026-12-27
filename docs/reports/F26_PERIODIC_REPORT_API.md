# F26 交付报告 — 周期复盘预览 / 导出 / 一键推送 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F26): add periodic review report preview, export and dispatch API`。
> 基线：`6db0b6a`（A18）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- 新增 `backend/app/api/reports.py` 并注册路由（均 `require_auth` + `no-store`）：
  - `POST /api/v1/reports/periodic/preview`：汇总当前组合回测指标/Top 3 回撤、Regime、ERC 风险贡献、每日巡检摘要与调仓计划，经 `A18::build_periodic_report` 返回结构化 JSON + `markdown_report`；任一子模块不可用自动降级。
  - `POST /api/v1/reports/periodic/export.md`：UTF-8 Markdown 附件下载。
  - 两者支持可选 `dispatch_channels[]`（默认空、不发通知），显式指定时经 `A15::dispatch_notification` 一键推送（正文 3500 字符上限）。
- 单测 `backend/tests/test_periodic_report_api.py` + auth coverage。
