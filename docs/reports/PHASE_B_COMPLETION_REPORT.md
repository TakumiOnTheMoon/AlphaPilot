# Phase B 完成报告（MVP 研究工作台）

- **日期**：2026-12-23
- **授权**：Phase B（MVP 研究工作台）Stage 1–3；单用户本地模式（无认证）；Mock 数据；AKShare 仍不接入。
- **状态**：**已实现并通过本地可执行验证；PostgreSQL 集成测试需 CI service 验证（本地未跑 PG）。**
- **未授权项（未触碰）**：AI/MCP、策略/回测引擎、投资账本、券商交易。

## 1. 已完成范围

### Stage 1 后端领域扩展与只读 API
- **自选股**：`watchlists` / `watchlist_items` 模型；Alembic `0002_watchlist.py`（含 `security_master.industry` 列、PG 升级/降级）。
- **扩展 Mock Provider**：15 只跨行业模拟股票 + 3 个指数 + 130 个交易日确定性日线（含 `ohlc_invalid`/`zero_volume` 异常样本）。
- **幂等种子**：`python -m app.worker.seed_mock`（`app/worker/seed_mock.py`）写入 `security_master`、`trading_calendar`、
  `raw_market_data`、`market_bars` + 1 条 `mock-alt` 多源冲突样本；重复运行不重复写入。
- **REST API（`/api/v1`，Pydantic v2 响应模型）**：
  - `GET /api/v1/market/overview`
  - `GET /api/v1/securities`（q/industry/market/status 筛选 + 分页）
  - `GET /api/v1/securities/{security_id}`
  - `GET /api/v1/securities/{security_id}/bars`（start/end/adjust_type/**as_of 时间点**，复用 `is_point_in_time_available`）
  - `GET /api/v1/watchlists` \| `POST /api/v1/watchlists/items` \| `DELETE /api/v1/watchlists/items/{item_id}`
  - `GET /api/v1/data-health`
- **单元/集成测试**：`test_mock_phase_b.py`（DB-free 单元）、`test_pg_phase_b.py`（PG 集成：seed 幂等、
  API 全链路、`as_of` 防未来函数）、`test_pg_integration.py` 更新（watchlist 表在 schema 中）。

### Stage 2 前端研究工作台（Next.js App Router + TS + Tailwind）
- 统一顶栏导航（`components/Nav.tsx`，含 **Mock Data** 徽章）；共享状态组件（加载/错误/空/质量徽章）。
- 页面：`/`（市场总览 + `/health` 指示器 + 覆盖卡片 + 指数/异动）、`/securities`（防抖搜索+筛选）、
  `/watchlist`（查看/添加/移除 + 空/错误引导）、`/securities/[securityId]`（元信息 + 加入/移除自选 +
  **SVG K 线图** + **数据溯源面板**）、`/system`（数据健康：Provider/job_runs/质量汇总）。
- **未新增图表依赖**：图表用原生 SVG 自绘（`components/PriceChart.tsx`），避免额外依赖与安装成本。
- **前端测试**（Vitest）：`format.test.ts`、`api.test.ts`、`home-page.test.tsx`（页面+图表+徽章）。

### Stage 3 验证与文档
- CI 无需改动（`alembic upgrade head` 自动应用 0001+0002；`pytest -q` 含 PG 集成）。

## 2. 本地验证结果（实际执行）

| 检查 | 命令 | 结果 |
|------|------|------|
| 后端单测 | `.venv\python -m pytest -q` | **22 passed, 6 skipped**（skipped = PG 集成，需数据库） |
| Ruff lint | `ruff check app tests` | **All checks passed** |
| Ruff format | `ruff format --check app tests` | **通过** |
| Mypy | `mypy app` | **Success: 27 source files** |
| Alembic DDL | `alembic -c alembic.ini upgrade head --sql` | **生成 0001→0002 PG DDL 成功**（industry 列/watchlists/watchlist_items） |
| 前端 typecheck | `tsc --noEmit` | **通过** |
| 前端 Vitest | `vitest run` | **12 passed**（3 files） |
| 前端 build | `next build` | **成功**（/、/securities、/securities/[securityId]、/watchlist、/system） |

> **本地未跑 PostgreSQL 集成测试**（本机无 Docker/psql）→ **待 CI（PG service container）验证**。
> 未用 SQLite 冒充 PostgreSQL 兼容。

## 3. 新增依赖

- **无新增**后端依赖（沿用 Phase A）。
- **无新增**前端依赖（未引入图表库；图表为原生 SVG 自绘）。
- 仍为：后端 fastapi/uvicorn/sqlalchemy/alembic/psycopg/pydantic/pydantic-settings/apscheduler/httpx；
  前端 next 14.2.35/react/tailwindcss/vitest/@testing-library 等。

## 4. 边界遵守

- 未接入真实 AKShare/外部数据源；界面标注 **Mock Data**；未复制 `reference/` 代码；未改 `docs/decisions/` 历史。
- 未实现 AI/MCP、策略回测、投资账本、券商交易。
- 单用户本地模式（无登录/注册/RBAC）。

## 5. 已知问题 / 剩余风险

- PostgreSQL 集成测试需 CI 验证；本地未执行。
- `as_of` 查询仅用于只读过滤演示；真实回测尚未授权/未实现。
- 前端页面在无后端/无数据时显示错误/空状态（已处理）。

## 6. 下一步建议（待用户批准）

1. 在 GitHub 推送后确认 CI 的 PG 集成测试通过（含 0002 迁移）。
2. 是否核实并启用 AKShare（真实数据源）；是否引入图表库（可替换 SVG）。
3. 是否授权 Phase C（策略/规则引擎）或后续阶段。

- 新增本报告；更新 `AGENTS.md`、`docs/README.md` 阶段状态。
