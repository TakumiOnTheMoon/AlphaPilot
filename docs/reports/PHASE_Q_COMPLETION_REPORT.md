# Phase Q 完成报告（多账户账本 + 个股图表数据/K 线组件 + 每日简报）

- **日期**：2026-12-24
- **授权**：Phase Q（多账户账本、个股 `chart-data` 与 `KlineChart`、每日简报）。沿用红线：不接券商接口、不写自动交易、不伪造行情/新闻/财务数据、`ledger_transactions` 只增/冲正；`AUTH_REQUIRED=false` 默认不变；CI 默认 Mock、零外网、零 skipped。
- **状态**：Stage Q-1（多账户账本）已由上一提交 `dc21bd0` 完成并推送；**本次继续完成 Stage Q-2/Q-3/Q-4**，本地质量门禁全部通过；**未 push、未打 `deploy-v0.8.0` tag**（等待用户确认）。
- **迁移**：`0013_portfolio_accounts`（既有，Stage1）+ 新增 `0014_daily_digests`；head = `0014_daily_digests`，支持 `0014↔0013` 升降级。

## 1. Stage Q-1 多账户账本（已有提交 `dc21bd0`）

- 迁移 `0013_portfolio_accounts` 与 `PortfolioAccount` 模型：账户注册表（`name/broker_label/currency/is_default/note`），从既有 `accounts` 回填；账本事实 `ledger_transactions.account_id` 不改写。
- 纯函数 `app/domain/portfolio_accounts.py`：单账户摘要与 `ALL` 聚合（净资产、收益率、仓位、未估值按成本回退）。
- API：`GET/POST /api/v1/portfolio/accounts`、`GET /api/v1/portfolio/summary?account_id=ALL|<id>`（`require_auth`）。
- 前端：`AccountSwitcher.tsx`、`/portfolio` 账户切换与汇总卡。
- **本次门禁中补充修复**：
  - `GET /portfolio/accounts` 与 `summary?account_id=ALL` 对单个流水不一致账户容错，返回 `ledger_valid=false` 而不是让整个切换器失败；单账户详情仍严格 422；
  - 列表 `total_net_value` 与 `ALL` 聚合回退口径保持一致；
  - CSV 导入幂等指纹 `compute_import_hash` 纳入 `account_id` 与 `note`（并保留旧哈希兼容检查），修复多账户下相同流水被误判重复的问题。

## 2. Stage Q-2 个股图表数据与 K 线组件

- 领域纯函数 `backend/app/domain/chart.py`：`MA_WINDOWS=(5,10,20,60)`、周期白名单 `1m/3m/6m/1y`、`compute_moving_averages`、`build_chart_series`（全历史计算均线后按最新交易日切片）、`align_trade_markers`（周末/非交易日对齐到下一可用交易日）。
- API `backend/app/api/chart.py` + `app/main.py` 注册：
  - `GET /api/v1/securities/{security_id}/chart-data?range=1m|3m|6m|1y&adjust_type=none&account_id=<ledger_id>`
  - 返回 `bars`（OHLCV + `ma5/ma10/ma20/ma60` + 数据源/质量）、`markers`（个人 BUY/SELL：`trade_date/side/price/quantity/tx_id/account_id/note`）、`markers_visible/markers_note`、`notice`；
  - 个人标记来自账本 `BUY/SELL`（排除已冲正）；`AUTH_REQUIRED=true` 且未登录时隐藏个人标记（K 线仍公开），并返回提示文案。
- 前端原生 SVG `frontend/src/components/KlineChart.tsx`（零新增依赖）：蜡烛/折线切换、MA5/10/20/60 叠加与图例、B/S 标记、成交量副图、鼠标十字准星与 OHLC/MA/成交量提示、1M/3M/6M/1Y 周期切换；`/securities/[securityId]` 接入 `fetchChartData` 与新组件。
- 测试：`backend/tests/test_chart_domain.py`（4 项 DB-free）；`backend/tests/test_pg_phase_q.py::test_chart_data_api_with_ma_and_markers`；`frontend/src/test/kline-chart.test.tsx`（3 项）。

## 3. Stage Q-3 每日简报

- 迁移 `backend/alembic/versions/0014_daily_digests.py` + `DailyDigest` 模型（`daily_digests`，`trade_date` 唯一；存储 `title/summary/sections/warnings/market_snapshot/portfolio_snapshot/alert_snapshot/evidence_refs/data_source/generated_at`）。
- 领域纯函数 `backend/app/domain/daily_digest.py`：确定性汇总市场（指数/涨跌广度/异动股/数据质量）、自选股、组合快照、提醒与数据质量四个 section；无数据时输出明确空态，不伪造新闻/财务数据；生成风险/数据来源警告与结构化快照。
- API `backend/app/api/digest.py`（`require_auth`）：
  - `GET /api/v1/digest/list?limit=&offset=`（按交易日倒序分页）；
  - `GET /api/v1/digest/{trade_date}`（未生成 404）；
  - `POST /api/v1/digest/generate`（可选 `trade_date`，默认最近交易日；历史日期只使用当日及之前已披露行情/账本事实/提醒；同一交易日重新生成原地更新；无行情返回 422 `no_market_data`；不写账本）。
- 前端 `/digest` 页面 + `Nav`「每日简报」入口：历史简报列表、生成表单（日期可选）、详情（summary、警告、四段 section、证据条数）；受登录保护时显示 `AuthRequiredNotice`；`api.ts` 新增摘要类型与 `fetchDailyDigests/fetchDailyDigest/generateDailyDigest`。
- 测试：`backend/tests/test_daily_digest.py`（4 项 DB-free）；`backend/tests/test_pg_phase_q.py::test_migration_0014_roundtrip`、`test_digest_generate_detail_list_flow`；`frontend/src/test/digest-page.test.tsx`（3 项）。

## 4. Stage Q-4 质量门禁（本地实际执行）

| 检查 | 命令 / 范围 | 结果 |
|------|-------------|------|
| Ruff lint/format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 123 files already formatted |
| Mypy | `mypy app` | Success: no issues found in 77 source files |
| Alembic | 全新 PG16 schema：`upgrade head → downgrade -1 → upgrade head`；`0013:0014 --sql` 离线 DDL | head `0014_daily_digests` 往返通过 |
| 后端测试 | `pytest -q`（全新 PG16 schema） | **246 passed / 0 skipped / 44 files** |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test -- --run` | **103 passed / 25 files** |
| 前端 build | `npm run build` | 成功（13 路由，含 `/digest`） |

> 同阶段修复：`.github/workflows/ci.yml` 的 pytest 步骤增加 `set -o pipefail`，避免 `pytest | tee` 掩盖后端测试失败；`portfolio.test.tsx` 对账户数据加载改为等待目标元素出现，消除 CI 慢环境竞态。

## 5. Git 提交（本地；Stage Q-2/Q-3/Q-4 未 push）

- `dc21bd0`（已在 origin/main）Stage Q-1：multi-account ledger registry (migration 0013), accounts API and portfolio account switcher/summary
- `9a7cc29` Stage Q-2：chart-data API with MA5/10/20/60 and KlineChart SVG component
- `60f866d` Stage Q-3：daily digest domain/API (migration 0014) and /digest page
- 本报告、门禁修复（CSV 哈希/账户容错/CI pipefail/前端测试稳定）见后续 Stage Q-4 提交。

## 6. 已知边界 / 风险

- K 线均线与指标基于已入库未复权日线计算，仅作研究辅助；无实时行情/Level-2；个人买卖点来自本地手工账本，不等同券商真实成交；`AUTH_REQUIRED=true` 未登录时隐藏个人标记。
- 每日简报只汇总系统已有数据（不含新闻、公告、财务数据），不含任何买卖建议；历史日期使用当日及之前的已披露数据；缺数据时明确空态。
- 多账户账户列表对流水不一致账户返回 `ledger_valid=false`（不阻断整个切换器），单账户严格查看仍返回 422；CSV 幂等指纹已按账户+备注区分并保留旧哈希去重兼容。
- 未 push、未打 `deploy-v0.8.0` tag、未部署；线上仍运行既有 `deploy-v0.7.0`（Phase P）。发布后需应用迁移 `0013` 与 `0014`。
- CI 后端 `pipefail` 修复需随后续提交上传后生效；首次重新运行 CI 时应确认所有 PG 集成用例为 0 skipped。

## 7. 下一步建议

1. 用户确认后 `git push origin main` → 等待 CI 全绿（含 `0013↔0012`、`0014↔0013` 升降级与 246 后端测试）→ `git tag deploy-v0.8.0 && git push origin deploy-v0.8.0`；线上核对 `/portfolio` 多账户切换/新建/ALL 汇总、个股详情 K 线与 B/S 标记、`/digest` 生成/列表/详情。
2. 可选：启用登录/2FA/Passkey（沿用既有 `.env.production` 步骤），并确认图表个人标记在未登录时不暴露。
3. 可选：后续再评估专业图表库、多用户数据隔离与更多策略/回测能力（需用户确认）。