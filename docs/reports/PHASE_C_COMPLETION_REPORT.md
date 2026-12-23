# Phase C 完成报告（投资账本与持仓派生层）

- **日期**：2026-12-23
- **授权**：Phase C（投资账本与持仓派生层，严格对齐 `docs/adr/ADR-0009-portfolio-ledger.md`）；单用户本地模式（无认证）；继续使用 `MockMarketDataProvider` 行情；AKShare 仍“待核实”。
- **状态**：**已实现并通过本地完整质量门禁（含 PostgreSQL 集成测试，0 skipped）**。
- **未触碰**：AI/MCP（ADR-0008）、策略回测引擎、券商交易接口/自动下单、`docs/decisions/` 历史 ADR、`reference/` 代码。

## 1. 交付范围

### Stage 1 后端模型、迁移与持仓派生引擎
- **枚举**：`backend/app/db/enums.py` 新增 `TransactionType`（`BUY`/`SELL`/`DIVIDEND`/`SPLIT`/`RIGHTS`/`FEE`/`ADJUSTMENT`/`REVERSAL`）。
- **模型**（`backend/app/db/models.py`）：
  - `accounts`：账本归属（名称/币种/基准说明/默认标记），**不含任何券商账号密码、API Key、Token 字段**（R2/R5）。
  - `ledger_transactions`：**唯一事实来源（append-only）**，含账户/标的外键、类型、数量、价格、`fee`/`tax`/`other_fee`、`business_time`/`captured_at`、唯一 `idempotency_key`、审计冲正 `reverses_tx_id`（自外键）、备注/原因与审计字段。
- **迁移**：`backend/alembic/versions/0003_portfolio_ledger.py`（`0002_watchlist` → `0003_portfolio_ledger`），PG 升降级均实测通过。
- **纯函数引擎**：`backend/app/domain/ledger.py` — `replay_transactions(events)` 按 `(business_time, id)` 时间序重放，输出 `PortfolioState`/`PositionState`。**持仓不落库为可变真相源**，每次实时派生。

### Stage 1 REST API（`/api/v1`，Pydantic v2）
| 方法 | 路径 | 说明 |
|------|------|------|
| GET / POST | `/api/v1/accounts` | 账户列表 / 新建（重名 409） |
| GET | `/api/v1/ledger/transactions` | 按账户/标的/类型筛选 + 分页，含 `is_reversed` 标记 |
| POST | `/api/v1/ledger/transactions` | 幂等写入（同 `idempotency_key` 首次 201、重放 200 返回原记录）；不提供直接创建 `REVERSAL` |
| POST | `/api/v1/ledger/transactions/{tx_id}/reverse` | **审计冲正**：追加 `REVERSAL` 反向流水，原记录保留；重复冲正/冲正冲正流水 409；**无 DELETE 接口** |
| GET | `/api/v1/portfolio/positions` | 由流水重放派生持仓，结合 `market_bars` 最新未复权收盘价计算市值与浮盈；返回 `data_source: "mock"` |

### Stage 2 前端
- `Nav.tsx` 新增「持仓与账本（`/portfolio`）」，保留 `Mock Data` 徽章。
- `frontend/src/app/portfolio/page.tsx`：持仓总览卡片（总市值/总成本/已实现/未实现盈亏/现金流汇总 + Mock 估值说明）、当前持仓明细表（可点击跳转 `/securities/[securityId]`）、流水录入表单（8 类有效流水）、流水列表与类型筛选、有效流水「冲正」按钮（二次确认，无删除按钮）。
- `frontend/src/lib/ledger-form.ts`：纯函数表单校验与 payload 映射；`frontend/src/lib/format.ts` 新增金额/股数/盈亏格式化。

## 2. 持仓计算口径（API 与 UI 明示）

- `cost_basis_method = "weighted_average"`，`fee_inclusive_cost = true`。
- **BUY / RIGHTS**：成本 = 成交额 + 手续费 + 税费 + 其他费用，计入加权平均成本；现金流相应减少。
- **SELL**：按当期加权平均成本结转，已实现盈亏 = (成交额 − 卖出费用) − 结转成本；超卖返回 422 `ledger_invalid`。
- **DIVIDEND**：净现金流 = 股数 × 每股分红 − 费用/税费，不改变成本（现金分红口径）。
- **SPLIT**：`quantity` 为送转比例（如 0.3 = 10送3），总不变成本按新股数稀释平均成本。
- **FEE**：现金费用，不资本化到持仓成本；ADJUSTMENT：非现金手工修正股数/成本，不改变现金流。
- **REVERSAL**：整体冲销被指向流水（含费用），原记录与冲正记录均保留用于审计；重放时跳过被冲正事实与冲正行本身。

## 3. 测试与验证结果（实际执行）

| 检查 | 命令 | 结果 |
|------|------|------|
| Ruff lint / format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 41 files formatted |
| Mypy | `mypy app` | Success: 30 source files |
| Alembic 升降级 | `alembic upgrade head → downgrade -1 → upgrade head` | 0001→0002→0003 与 0003→0002→0003 均成功 |
| 后端测试 | `pytest -q`（`DATABASE_URL` 指向 PG16） | **41 passed, 0 skipped**（新增 8 个 DB-free 单测 + 5 个 PG 集成用例） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test` | **20 passed**（5 文件） |
| 前端 build | `npm run build` | 成功（8 路由，含 `/portfolio`） |
| 实机联调 | uvicorn + next dev + curl | 账户/买入/派生持仓（Mock 估值）与 `/portfolio` HTTP 200 正常；联调进程已关闭 |

- `.github/workflows/ci.yml` 原有门禁 `alembic upgrade head → downgrade -1 → upgrade head` 现覆盖 `0003_portfolio_ledger`（0003↔0002），且 pytest 步骤在出现 `skipped` 时自动失败，**无需修改 CI**。
- 本地验证环境：Python 3.12.16、PostgreSQL 16.16、Node 26.15.1。

## 4. 边界与已知风险

- 行情估值仍为 Mock（`data_source: "mock"`），非真实行情；金额/盈亏仅用于账本记录与辅助分析。
- 冲正为整体冲销：若被冲正的买入之后已有卖出，冲正后重放可能因超卖返回 422 `ledger_invalid`；这是时间序一致性保护，需先冲正后续卖出，或采用手工调整流水。
- `DIVIDEND` 按现金分红口径（不自动再投资/复权）；送转股按纯比例，不含零碎股取整规则。
- 单用户本地模式，无认证、无券商接口、无自动交易。
- 前端 E2E 未引入 Playwright；移动端/桌面端通过 Tailwind 响应式栅格与表格横向滚动支持，未做真机截图对比。

## 5. 下一步建议（待用户批准）

1. 推送后核对 CI（backend 41 passed / 0 skipped，frontend 20 passed / build 通过）。
2. 若需要真实行情估值，先按 `docs/data-sources.md` 核实数据源授权，再新增 Provider 实现（勿改 Mock 行为，保留 Mock Data 标注）。
3. 是否授权后续阶段（策略/规则引擎、AI+MCP、提醒通知）需用户明确决定；本阶段不擅自开工。
