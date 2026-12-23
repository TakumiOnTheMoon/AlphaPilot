# Phase H 完成报告（回测拟真度增强）

- **日期**：2026-12-23
- **授权**：Phase H（对齐 `docs/research/STRATEGY_AND_BACKTEST_REVIEW.md` 与 `ADR-0004`）；继续基于 `MockMarketDataProvider` 确定性行情跑测试与 CI，严禁外网依赖；单用户本地模式（无认证）。
- **状态**：**已实现并通过本地完整质量门禁（83 passed / 0 skipped，无外网请求）**。
- **硬性边界**：纯研究历史模拟，**严禁券商下单、严禁写 `ledger_transactions`**；无 `eval`/`exec` 动态策略代码；所有信号、约束与切分严格遵循 `is_point_in_time_available`（按 `disclosed_at` 判可用）；未改 `docs/decisions/` 历史 ADR，未复制 `reference/` 代码。

## 1. 交付范围

### Stage 1 模型与迁移
- `backend/alembic/versions/0007_backtest_realism.py`（`0006_backtest_runs` → `0007_backtest_realism`，PG 升降级通过，保留 0006 历史记录兼容）。
- `backtest_runs` 新增列：`market_rules`、`fee_model`、`benchmark_security_id`（FK）、`benchmark_metrics`、`benchmark_curve`、`split_config`、`in_sample_metrics`、`oos_metrics`、`blocked_signals`（均为 JSONB，带默认值/可空）。

### Stage 2 纯函数引擎升级（`app/domain/backtest.py`）
1. **A 股制度约束（可配置，默认主板口径）**：
   - T+1 卖出限制（当日买入次日方可卖出）；
   - 涨跌停（默认 ±10%，可按标的配置或关闭）：涨停无法买入 `LIMIT_UP_BLOCKED`、跌停无法卖出 `LIMIT_DOWN_BLOCKED`；
   - 停牌/无成交量（`volume==0`）或质量非 `ok` 的 bar 跳过 `SUSPENDED_SKIPPED`；
   - 所有拒单记录于 `blocked_signals` 与 `metrics.blocked_by_reason`。
2. **完整费用模型**：
   - 买入 `max(成交额×佣金率, 最低佣金 5 元)` + 过户费（双向万 0.1）；
   - 卖出佣金 + 过户费 + **卖出单边印花税（默认 0.05%）**；
   - 每笔成交返回 `commission` / `stamp_tax` / `transfer_fee` / `slippage_cost` 明细拆解，`fee` 为三者之和（向后兼容）。
3. **基准对比**：传入 `benchmark_bars`/`benchmark_security_id`，按同期可信 bar 计算买入并持有净值曲线、基准收益/最大回撤及**超额收益**。
4. **样本内外切分**：`split_date` 或 `in_sample_ratio`（互斥），分别输出 `in_sample_metrics` 与 `oos_metrics`（收益/年化/回撤/胜率/交易次数），OOS 起始资金为 IS 期末权益；切分仅划分报告，不跨边界泄露未来数据。

### Stage 3 API 与前端
- `POST /api/v1/backtest/runs` 与 `GET /api/v1/backtest/runs/{run_id}` 向后兼容升级（新参数均可选并带合理默认），新增全部 Phase H 字段落库与读取；MCP 只读 `get_backtest_runs` 不变。
- `/backtest` 工作台：可折叠「A 股规则与费用模型」面板（T+1/涨跌停开关与阈值、佣金/最低佣金/印花税/过户费）、基准指数下拉、样本外切分日期；`EquityCurveChart.tsx` 原生 SVG 双曲线叠加（策略 vs 基准，含图例与 IS/OOS 垂直虚线）；超额收益卡片、IS/OOS 对比区、被拦截信号原因提示、成交明细费用拆解列。
- 测试：`test_backtest_realism.py`（5 DB-free 单测：T+1/涨跌停/停牌拦截、最低佣金兜底、单边印花税、基准超额收益、IS/OOS 隔离）、`test_pg_phase_h.py`（2 PG 集成：0007 升降级、完整落库读取、账本零污染）；前端 `backtest-form.test.ts` 扩展与 `backtest-page.test.tsx` 双曲线/IS-OOS 断言。

## 2. 测试与验证结果（实际执行）

| 检查 | 命令 | 结果 |
|------|------|------|
| Ruff lint / format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 68 files formatted |
| Mypy | `mypy app` | Success: 48 source files |
| Alembic 升降级 | `alembic upgrade head → downgrade -1 → upgrade head` | 0001→…→0007 与 0007→0006→0007 成功 |
| 后端测试 | `pytest -q`（PG16，**无外网请求**） | **83 passed, 0 skipped**（显式调整 0006/0007 迁移测试目标版本以适配新 head） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test` | **35 passed**（12 文件） |
| 前端 build | `npm run build` | 成功（10 路由） |
| 实机联调 | uvicorn + next dev + curl | `MA_CROSS(5,20)` + 上证指数基准 + 2026-03-01 切分：4 笔成交、总收益 +16.26%、超额 +16.27%、IS 43 根 / OOS 87 根、`ledger_transactions=0`、`/backtest` HTTP 200；进程已关闭 |

- `.github/workflows/ci.yml` 无需修改（`downgrade -1` 现覆盖 `0007↔0006`，pytest 0 skipped 门禁保留）。

## 3. 边界遵守与已知局限
- 未接入券商交易，未写 `ledger_transactions`，无 `eval`/`exec`，无外网请求；回测结果标注"历史模拟，不构成投资建议"。
- 涨跌停判定以**开盘价触及 prev_close ± limit%** 为保守近似，未建模盘中封板/撬板、集合竞价排队、停牌复牌跳空与科创/创业板 20%、北交所 30% 的自动板块识别（可通过 `limit_up_pct`/`limit_down_pct` 手动配置）。
- 基准采用同期可信日线买入并持有（含同一费用模型），未含分红再投资；IS/OOS 切分仅作报告隔离，参数未做样本外自动寻优。
- 未引入 Playwright E2E；响应式布局沿用 Tailwind 栅格与表格横向滚动。

## 4. 下一步建议（待用户批准）
1. 确认后推送 Phase H 4 个提交（以及此前已本地提交、尚未推送的 CI checkout@v7 SHA-256 修复提交），核对 Actions 全绿。
2. 若继续增强，建议加入板块涨跌停自动识别、盘中封板撮合、分红复权口径与参数寻优的样本外防过拟合校验。
3. 在此之前暂停。
