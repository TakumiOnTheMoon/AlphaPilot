# F29 交付报告 — 组合擂台 API & 因子 Rank IC 诊断 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F29): add multi-portfolio comparison arena and factor Rank IC APIs`。
> 基线：`c355c2a`（A21）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `POST /api/v1/portfolio/compare`（`require_auth` + `no-store`）：`batch_guards` 限制 `2 <= len(strategies) <= 4`、`2 <= len(symbols) <= 20`，返回同口径归一化净值曲线、绩效表与两两超额胜率。
- `POST /api/v1/research/factors/ic`（`require_auth` + `no-store`）：返回 6 大因子 Spearman Rank IC、`ic_abs`、样本覆盖率与 `effective`/`weak`/`reversed` 方向诊断；支持显式 `rows[]` 或默认基于自选池构建（默认路径以近 20 日已实现收益作为诊断目标并明确标注口径）。
- 单测 `backend/tests/test_arena_and_factor_ic_api.py` + auth coverage。
