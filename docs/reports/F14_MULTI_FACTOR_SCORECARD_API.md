# F14 交付报告 — 多因子选股评分卡 API & 本地预设契约

> 规范：`AGENTS.md` §6.1；Commit `feat(F14): add cross-sectional multi-factor scorecard API`。
> 基线：`fca64ec`（A10）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- 新增 `backend/app/api/factors.py` 并在 `main.py` 注册；共享 `build_factor_rows()` 从最新 `SymbolAnalyticsSnapshot.metrics_json`（无快照时按可信日线确定性计算）与 `F07::compute_latest_signals` 汇总 6 因子 + `rsi_14` + 近 20 日收益。
- `POST /api/v1/research/factors/score`（`require_auth`）：入参 `symbols[]`（默认全自选池，可选 `tag`，`batch_guards` 上限 100）、`weights`（非负校验，全零 422）、`normalization`（`zscore`/`minmax`）、`filters`；复用 `A10::score_universe` 返回按 `total_score` 降序的 `scored_rows`（含 `rank`、`factor_breakdown`、`passed_filters`）、`filtered_out_count`、`factor_coverage`。
- **零副作用**：不写数据库、不改 `screener_presets` 表结构。
- 测试：`backend/tests/test_factor_scorecard.py`（默认自选池、自定义权重、覆盖率、零副作用行数断言、全零 422）+ auth coverage。
