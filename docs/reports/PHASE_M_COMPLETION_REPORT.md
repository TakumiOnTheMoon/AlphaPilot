# Phase M 完成报告（券商 CSV 成交流水导入与组合收益归因）

- **日期**：2026-12-24
- **授权**：Phase M（仅人工批量录入交易流水 + 组合收益归因；不接任何券商自动下单/查询接口）。
- **状态**：**已实现并通过本地质量门禁**；按用户要求**先不 push、不打 deploy tag**。
- **迁移**：新增 `0009_ledger_csv_import`（`ledger_transactions` 增加 `source` + `external_ref` 列与索引，严格支持 `0009↔0008` 升降级）。
- **红线延续**：`ledger_transactions` 仍为唯一真相源（只增/冲正、禁静默删改）；无 `eval`/`exec`；不修改 `docs/decisions/` 历史 ADR 原件；CI 与 `pytest -q` 仍锁死 Mock、零外网请求。

## 1. 交付范围

### Stage 1：券商 CSV 流水解析、预览与幂等导入（`backend/`）

#### 1.1 纯函数解析与映射器（`backend/app/domain/csv_import.py`）
- 标准列：`trade_date` / `code` / `side` / `quantity` / `price` / `commission` / `stamp_tax` / `transfer_fee` / `note`。
- 中文表头别名自动映射：`成交日期`/`证券代码`/`买卖方向`/`成交数量`/`成交均价`/`佣金`/`印花税`/`过户费` 等。
- 严格校验：日期（支持 `2026-01-10`、`2026/01/10`、`20260110` 等）、代码规范化（复用 `market_rules.normalize_code`，要求 6 位）、正数数量/价格、合法买卖方向（`BUY`/`SELL` 及 `买入`/`卖出` 等别名）、费用非负。
- 确定性**幂等指纹** `compute_import_hash(row)`：基于 `(trade_date, code, side, quantity, price, commission, stamp_tax, transfer_fee)` 生成 `csv:<sha256>`，重复上传同一 CSV 自动去重、不双重记账。
- `parse_csv_text(text)` 返回 `CsvParseResult`（`rows` 合法行 / `errors` 行号+原因 / `header_map` / `missing_columns`）。

#### 1.2 两阶段 API（`backend/app/api/portfolio.py` + `portfolio_schemas.py`）
- `POST /api/v1/portfolio/import/preview`：**只读**解析，返回合法行 / 重复行（指纹命中）/ 错误行（含行号与原因）/ 预计影响标的数；**不写库**。
- `POST /api/v1/portfolio/import/commit`：仅对预览通过且未重复的行批量写入 `ledger_transactions`（单事务原子提交，`source="csv_import"`、`external_ref=指纹`、`idempotency_key=指纹`）；失败整体回滚；返回写入条数与跳过条数。
- 迁移 `0009_ledger_csv_import`：`ledger_transactions` 增加 `source`（默认 `manual`）与 `external_ref`（可空、带索引）。

#### 1.3 测试
- DB-free 单测 `tests/test_csv_import.py`（8 例）：英文/中文表头解析、非法行拦截、缺失必需列、空输入、指纹确定性与敏感性、日期多格式、收益归因（板块权重/Top 排名）。
- PG 集成测试 `tests/test_pg_phase_m.py`（5 例）：`0009` 升降级往返、预览只读分类、提交幂等去重、失败事务回滚、归因 API。

### Stage 2：组合收益归因与持仓权重（`backend/` + `frontend/`）

#### 2.1 后端纯函数与 API
- `app/domain/portfolio.py`：`compute_attribution(inputs, top_n)` 计算：
  - 标的/板块权重分布（复用 `market_rules.detect_board_type` 按主板/科创/创业/北交所聚合）；
  - 收益贡献拆解（已实现盈亏、未实现盈亏、累计费用拖累；`contribution = 已实现 + 未实现 - 费用`）；
  - 最大盈利/亏损标的 Top 排名（`top_gainers` / `top_losers`）。
- `GET /api/v1/portfolio/attribution`：基于账本重放派生持仓 + 最新可用 Mock 行情返回上述归因。

#### 2.2 前端 `/portfolio` 增强
- `components/CsvImportPanel.tsx`：「导入券商 CSV 流水」折叠面板——选择文件或粘贴 CSV → **预览校验** → 展示合法/重复/错误行明细 → **确认导入账本**（成功后自动刷新持仓与流水）。
- `components/BoardWeightChart.tsx`：原生 SVG 横向条形图展示持仓板块权重分布（零新增依赖）。
- `components/AttributionCard.tsx`：收益归因卡片（已实现 vs 未实现 vs 累计交易费用）。
- `lib/api.ts`：新增 `previewCsvImport` / `commitCsvImport` / `fetchPortfolioAttribution` 及类型。
- 测试：新增 `csv-import.test.tsx`（2 例：预览→提交交互、未预览禁用提交）与 `portfolio.test.tsx` 增加归因展示用例。

## 2. 验证结果（实际执行）

| 检查 | 命令 / 范围 | 结果 |
|------|-------------|------|
| Ruff lint | `ruff check app tests` | All checks passed |
| Ruff format | `ruff format --check app tests` | 85 files already formatted |
| Mypy | `mypy app` | Success: no issues |
| Alembic | `alembic heads` / `upgrade head --sql` | 单一 head `0009_ledger_csv_import`；0008→0009 DDL 正确（`source`/`external_ref`/索引） |
| 后端单测 | `pytest -m 'not integration'`（本机无 PG） | **89 passed**（含 8 个新 CSV/归因单测；39 项 PG 集成/DB 依赖用例需 CI 的 PostgreSQL service） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test -- --run` | **58 passed（18 文件）**（原 55 + 新 3） |
| 前端 build | `npm run build` | 成功（9 路由） |

> 说明：本机无 Docker/PostgreSQL，PG 集成测试（`test_pg_*.py` 及 `test_data_health_reflects_active_provider`）需在 CI（`ci.yml` 的 `postgres:16-alpine` service）中运行；CI 会 `alembic upgrade head → downgrade -1 → upgrade head` 并 `pytest -q`（任何 skipped 即失败）。

## 3. 已知局限 / 风险
- CSV 仅支持 `BUY`/`SELL` 成交流水（不含分红/送转/配股等）；未知证券代码（不在 `security_master`）的行在提交时被跳过计入 `skipped_error_count`。
- 幂等指纹仅覆盖 `(日期, 代码, 方向, 数量, 价格, 三项费用)`；同一笔真实成交若字段完全一致会被视为重复（符合去重预期）。
- 归因为简化口径（`contribution = 已实现 + 未实现 - 费用`），基于 Mock 最新未复权收盘价，仅供参考，不构成投资建议。
- 导入为人工批量录入辅助，不接券商接口、不自动交易（R1/R2）。
- 本阶段未 push、未打 deploy tag。

## 4. 下一步建议
1. 用户确认后 push 分支并发布 `deploy-v0.5.0`（有迁移 `0009`，部署会自动 `alembic upgrade head`；部署后验证 `/portfolio` CSV 导入与归因）。
2. 可选：扩展 CSV 支持分红/送转/配股等非成交流水行类型。
3. 可选：归因按行业维度聚合（`security_master.industry`）与基准对比。
