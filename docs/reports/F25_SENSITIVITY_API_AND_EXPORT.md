# F25 交付报告 — 参数高原扫描 API & CSV 导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F25): add portfolio parameter sensitivity API and CSV export`。
> 基线：`9533146`（A17）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `POST /api/v1/portfolio/sensitivity`（`require_auth`）：复用 `load_aligned_data` 与 `A17::scan_parameter_grid`，由 `services/batch_guards.py` 严格限制总网格点数 `<= 36`，标的 2~20，共同交易日不足 20 返回 422。
- `POST /api/v1/portfolio/sensitivity/export.csv`（`require_auth`）：`safe_csv_response` 导出 `x_value,y_value,total_return,sharpe,max_drawdown,robustness_score`（BOM + 防注入）。
- 接入 `no-store` 与 auth coverage；单测 `backend/tests/test_sensitivity_api.py` 覆盖矩阵维度、CSV 表头与网格上限 422。
