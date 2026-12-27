# F20 交付报告 — 调仓清单 CSV 导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F20): add rebalance trade plan CSV export API`。
> 基线：`3602fc8`（F19）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `POST /api/v1/portfolio/rebalance/plan/export.csv`（`require_auth`）：复用 F19 `_build_plan` 与 `services/csv_export.py::safe_csv_response`，导出 UTF-8 BOM + 公式注入转义的 `symbol,side,shares,price,current_value,current_weight,target_value,target_weight,drift_pct,estimated_amount,fee,slippage_cost,total_cost,reason`。
- 显式加入 `cache_headers.py` 的 `no-store` 名单；auth coverage 增加 401 校验。
- 单测 `backend/tests/test_rebalance_plan_export.py`：BOM、表头、`no-store`、公式注入防护。
