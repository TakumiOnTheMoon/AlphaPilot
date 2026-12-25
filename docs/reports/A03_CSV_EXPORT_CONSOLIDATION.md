# A03 交付报告 — CSV 安全导出工具收敛 & 诊断字段规范化

> 规范：`AGENTS.md` §6.1；Commit `refactor(A03): centralize safe CSV export helpers across backtest and research APIs`。
> 基线：`b43d38e`（F03）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 统一 CSV 安全导出模块
- 新增 `backend/app/services/csv_export.py`：
  - `safe_csv_bytes(headers, rows)`：UTF-8 BOM + `render_csv`（公式注入 `=`/`+`/`-`/`@` 前缀转义 + RFC-4180 引号/换行处理）→ bytes；
  - `safe_csv_response(filename, headers, rows)`：标准 `text/csv; charset=utf-8` 附件响应（`nosniff`/`no-store`）。
- 迁移复用（零行为变化）：
  - `POST /backtest/compare-strategies/export.csv`
  - `POST /backtest/portfolio-mix/export.csv`
  - `POST /backtest/runs/execution-fills.csv`
  - `GET /research/data-quality/audit/latest/export.csv`（F03）
  - `POST /research/risk/stress-test/export.csv`

### 2. 诊断健康摘要运行时元信息
- `backend/app/core/config.py`：新增 `app_version: str = "0.13.0"`（只读配置，不改默认开关）。
- `backend/app/api/system_diagnostics.py::diagnostics_summary`：补充 `app_version` 与 `alembic_head`（与 `alembic_revision` 同值），保留 `cooldown_backend` 与所有旧字段，向后兼容。

### 3. 测试与验证
- 新增 `backend/tests/test_csv_export.py`（BOM、换行/逗号转义、公式注入前缀、空行边界、响应头）。
- 扩展 `backend/tests/test_pg_diagnostics_y.py`（`app_version`/`alembic_head` 断言）。
- 局部门禁（全新 PG17 临时 schema）：ruff/format/mypy 通过；13 项相关测试通过。

## 影响与边界
- 纯重构与只读元信息补充，CSV 输出格式与响应头与旧版完全一致；未触碰 `ledger_transactions`。
