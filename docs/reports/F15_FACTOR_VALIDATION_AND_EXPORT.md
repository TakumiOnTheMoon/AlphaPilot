# F15 交付报告 — 因子 Top-N 分组统计验证 & 评分卡 CSV 导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F15): add factor quantile validation and scorecard CSV export API`。
> 基线：`c153bbb`（F14）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 分组统计验证 `POST /api/v1/research/factors/validate`（`require_auth`）
- 在 `domain/factor_engine.py` 新增 `compute_factor_quantile_validation()`：复用 F14 打分结果与近 20 日收益/历史快照指标，按 `total_score` 降序等分 Top / Mid / Bottom 三组，输出各组平均收益、平均夏普、平均回撤与 `top_vs_bottom_spread_pct`（Top 减 Bottom 平均收益）。
- 样本 `< 6` 只时优雅返回 `has_validation: false` 与原因说明，不抛 500。

### 2. 评分卡 CSV 导出 `POST /api/v1/research/factors/export.csv`（`require_auth`）
- 复用 F14 `score_factor_request`，经 `services/csv_export.py::safe_csv_response` 导出 UTF-8 BOM + 公式注入防护的 `rank,symbol,total_score,passed_filters,<各因子原始值与得分>`；显式加入 `cache_headers.py` 的 `no-store` 名单。

### 3. 测试与验证
- `backend/tests/test_factor_validation_export.py`：Top/Mid/Bottom 分组与价差、样本不足降级、API 200/CSV 表头/防注入；auth coverage 新增 2 条 401 断言。
