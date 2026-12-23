# Phase G 完成报告（确定性策略与最小回测引擎）

- **日期**：2026-12-23
- **授权**：Phase G（对齐 `docs/research/STRATEGY_AND_BACKTEST_REVIEW.md` 与 `ADR-0004`）；继续基于 `MockMarketDataProvider` 确定性行情跑测试与 CI，严禁外网依赖；单用户本地模式（无认证）。
- **状态**：**已实现并通过本地完整质量门禁（76 passed / 0 skipped，无外网请求）**。
- **硬性边界**：纯研究历史模拟，**严禁券商下单、严禁写 `ledger_transactions`**；无 `eval`/`exec` 动态策略代码；MCP 仅新增只读 `get_backtest_runs`；未改 `docs/decisions/` 历史 ADR，未复制 `reference/` 代码。

## 1. 交付范围

### Stage 1 模型、迁移与纯函数引擎
- **迁移**：`backend/alembic/versions/0006_backtest_runs.py`（`0005_alerts_and_notifications` → `0006_backtest_runs`，PG 升降级通过）。
- **模型**：`BacktestRun`（`backtest_runs`）：策略名、白名单参数 JSONB、`security_id`、起止日期、初始资金、手续费率、滑点、绩效指标 JSONB、净值曲线 JSONB、模拟成交 JSONB、`data_source`、`captured_at`。**与 `ledger_transactions` 完全隔离**。
- **纯函数引擎**：`backend/app/domain/backtest.py`：
  - 2 个白名单策略（`STRATEGY_SCHEMAS` + `validate_backtest_params` + `generate_signal`，无 `eval`/`exec`）：`MA_CROSS`（`fast_window`/`slow_window`）、`MOMENTUM`（`lookback_window`/`threshold_pct`）。
  - **防未来函数**：仅使用经 `is_point_in_time_available(..., as_of=T 09:00 UTC)` 判可用的已披露 bar 生成 T 日信号，**T+1 日开盘价成交**（含手续费 `fee_rate`、滑点 `slippage_bps`、整手 100 股），质量非 `ok`/冲突/未披露 bar 自动跳过并计数。
  - 指标：总收益率、年化收益率（252 交易日）、最大回撤、交易次数、胜率、期末资金、完整净值曲线与模拟成交明细（含 `signal_date`/`fill_date`/费用/滑点/已实现盈亏）。

### Stage 2 REST API 与 MCP 扩展
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/backtest/strategies` | 内置策略与参数 Schema |
| POST | `/api/v1/backtest/runs` | 执行回测并持久化到 `backtest_runs`（不写账本、不下单） |
| GET | `/api/v1/backtest/runs` | 历史回测列表（按标的/策略筛选、分页） |
| GET | `/api/v1/backtest/runs/{run_id}` | 单次回测完整详情（净值曲线、成交明细） |

- MCP 只读白名单新增 `get_backtest_runs`（共 7 个只读工具）；**无触发回测写入或交易工具**。

### Stage 3 前端回测工作台
- `Nav.tsx` 新增「策略回测（`/backtest`）」。
- `/backtest` 页面：参数表单（标的/策略/窗口/起止日期/初始资金/手续费/滑点）、`Simulation / Mock Data` 标签与“不构成投资建议”声明、核心指标卡片、**原生 SVG 净值曲线**（`EquityCurveChart.tsx`，零新增依赖）、模拟成交表、历史回测列表。
- `lib/backtest-form.ts` 纯参数校验与指标格式化；Vitest 覆盖表单校验与指标格式化。

## 2. 测试与验证结果（实际执行）

| 检查 | 命令 | 结果 |
|------|------|------|
| Ruff lint / format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 66 files formatted |
| Mypy | `mypy app` | Success: 48 source files |
| Alembic 升降级 | `alembic upgrade head → downgrade -1 → upgrade head` | 0001→…→0006 与 0006→0005→0006 成功 |
| 后端测试 | `pytest -q`（PG16，**无外网请求**） | **76 passed, 0 skipped**（新增 5 DB-free 单测 + 2 PG 集成用例；显式适配 0005 迁移测试以应对 0006 成为 head） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test` | **35 passed**（12 文件） |
| 前端 build | `npm run build` | 成功（10 路由，含 `/backtest`） |
| 实机联调 | uvicorn + next dev + curl | `MA_CROSS(5,20)` 在 130 个 Mock bar 上 4 笔模拟成交、总收益 +16.37%、最大回撤 6.85%，`/backtest` HTTP 200，`ledger_transactions` 未新增；进程已关闭 |

- `.github/workflows/ci.yml` 无需修改（`downgrade -1` 现覆盖 `0006↔0005`，pytest 0 skipped 门禁保留）。

## 3. 边界遵守与已知局限
- 无券商接口、无自动下单、无账本写入；策略参数严格白名单数值校验，不执行用户输入代码（R1/R3/R4）。
- **未建模** A 股涨跌停、停牌、T+1 卖出限制、整手以外的最小报价单位与样本外切分；成本模型仅含比例手续费与 bps 滑点（未含最低佣金/印花税/过户费）。**回测结果仅作历史模拟，不构成收益保证或投资建议**。
- 默认采用 `disclosed_at=09:00 UTC`（17:00 Asia/Shanghai）作为日线收盘披露代理；若数据源披露更晚，相关 bar 会被保守跳过。
- 未引入 Playwright E2E；响应式布局沿用 Tailwind 栅格与表格横向滚动。

## 4. 下一步建议（待用户批准）
1. 确认后推送 Phase G 4 个提交，并核对 CI（76 passed/0 skipped、frontend 35 passed）。
2. 若继续完善回测，建议先补齐 A 股涨跌停/停牌/T+1 约束、最低佣金与印花税、样本内外切分与基准对比，再考虑组合策略。
3. 是否授权后续阶段，在此之前暂停。
