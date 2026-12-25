# F03 交付报告 — 多标的压力测试对比 & 数据质量修复动作清单导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F03): add batch stress test comparison and quality audit CSV export`。
> 基线：`8aed966`；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 多标的压力测试横向对比
- `backend/app/api/research_risk.py`：新增 `POST /api/v1/research/risk/stress-test/batch`（`require_auth`）：
  - 入参 `symbols[]`（1~20 只，防超时）、可选 `scenario`（默认全部 4 类）、`window`/`risk_free_rate`/`seed`；
  - 复用 `run_stress_test` 纯函数，单标的缺数据/异常记录到 `errors[]` 且 `succeeded/failed` 汇总，不中断整批；
  - 返回每只标的在各情景下的冲击后收益、年化、夏普、最大回撤、VaR95、CVaR95。
- 前端 `components/BatchStressCompare.tsx` 挂载 `/diagnostics`：标的胶囊多选（≤20）、情景选择、按收益/夏普/回撤排序、汇总表 + 部分失败提示。

### 2. 数据质量巡检报告导出 CSV
- `backend/app/api/research_quality.py`：新增 `GET /api/v1/research/data-quality/audit/latest/export.csv`（`require_auth`）：
  - 导出最近一次巡检明细（标的/代码/名称/日期/问题类型/严重级别/修复建议码/信息/详情），UTF-8 BOM + `render_csv` 公式注入防护；
  - 尚无巡检报告返回 `404 no_audit_report`。
- `components/DataQualityAuditPanel.tsx`：新增「导出巡检 CSV」按钮。
- `lib/api.ts`：新增 `runBatchStressTest` / `downloadDataQualityAuditCsv` 及类型。

### 3. 测试与验证
- `backend/tests/test_batch_stress_quality_export.py`（批量部分失败容错、>20 上限 422、CSV 404/格式）。
- `frontend/src/test/batch_stress_quality_export.test.tsx`（对比表渲染与巡检 CSV 导出）。
- 局部门禁（全新 PG17 临时 schema）：ruff/format/mypy 通过；2 项后端 + 2 项前端测试通过。

## 影响与边界
- 批量压力测试按请求串行计算，单批上限 20 只；默认基线不变；未触碰 `ledger_transactions`。
