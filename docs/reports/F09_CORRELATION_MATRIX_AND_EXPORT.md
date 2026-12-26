# F09 交付报告 — 多标的收益相关性矩阵 & CSV 导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F09): add multi-symbol return correlation matrix API and CSV export`。
> 基线：`1ff606f`；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 纯 Python 相关性矩阵（扩展既有 `domain/correlation.py`）
- 新增 `compute_correlation_analysis()`：按共同交易日对齐日收益率，逐对计算 Pearson 相关系数（复用既有 `pearson_correlation`，`[-1, 1]` 裁剪，对角线恒为 `1.0`）；重叠交易日 `< 20` 或方差为 0 时单元格安全返回 `None`，绝不抛 `ZeroDivisionError`。
- 输出摘要 `avg_pairwise_corr`（非对角线平均）、`max_pair`、`min_pair`、`overlap_days`；无重依赖。

### 2. 后端接口
- `POST /api/v1/research/correlation/matrix`（`require_auth`）：入参 `symbols[]`（`batch_guards` 限制 `2 ≤ len ≤ 20`）、`lookback_days`（默认 120，`20~750`）；返回 `symbols`、`security_ids`、`matrix`、`summary`、`overlap_days`、`notice`。
- `POST /api/v1/research/correlation/matrix/export.csv`（`require_auth`）：复用同一计算，调用 `safe_csv_response` 导出方阵 CSV（BOM + 公式注入防护）；显式纳入 `cache_headers.py` 的 `no-store` 名单。

### 3. 测试与验证
- `backend/tests/test_correlation_matrix.py`：完美正/负相关、零方差与重叠不足降级、摘要指标、API 形状/CSV/防注入/界限与 `batch_limit_exceeded` 422。
- `backend/tests/test_auth_coverage.py`：新增 2 条受保护路由 401 断言。

## 影响与边界
- 默认基线不变；只读研究辅助，不写账本、不接券商、不构成投资建议；无新迁移与重依赖。
