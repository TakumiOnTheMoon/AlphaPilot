# AlphaPilot 开发交接上下文（Handoff Context）

> **给下一个开发 Agent 的快速接手文档。** 规范优先级仍是：`AGENTS.md > README.md > docs/`；本文件只是导航与现况快照，**不替代**上述规范。
> 最后更新：2026-12-23；对应 Git 提交：`8909409`（分支 `main`）；阶段：**Phase A + Phase B（MVP 研究工作台）已完成**。

---

## 0. 一句话现状

AlphaPilot（面向个人 A 股投资者的研究/行情分析/风险提示/交易记录平台，**不接券商交易接口**）已完成
**Phase A（数据基础：Provider 契约/Mock/迁移/调度/质量）** 与 **Phase B（MVP 研究工作台：后端只读 API + 前端页面）**，
本地用 **Mock 数据** 跑通，**尚未接入任何真实数据源（AKShare 等仍待授权核实）**，**尚未实现 AI/MCP、策略/回测、投资账本、提醒、认证**。

- Phase A 报告：`docs/reports/PHASE_A_COMPLETION_REPORT.md`
- Phase B 报告：`docs/reports/PHASE_B_COMPLETION_REPORT.md`
- 架构决策：`docs/adr/README.md`（ADR-0001～0009 均 **Approved**，但"批准 ADR ≠ 批准实现全部能力"）
- 路线图/下一步范围：`docs/research/IMPLEMENTATION_ROADMAP.md`、`docs/roadmap.md`
- 待用户决策问题：`docs/research/OPEN_QUESTIONS.md`

---

## 1. 接手环境准备（新电脑上）

压缩包（`AlphaPilot.zip`）**已排除** `node_modules`、`.venv`、`.next`、`__pycache__`、缓存、`reference/`；**但已包含 `.git`（完整 Git 历史，分支 `main`）**。

```powershell
# 后端
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"   # 依赖见 backend/pyproject.toml（Python 3.12）

# 前端
cd ..\frontend
npm ci                                                   # 用 package-lock.json 精确还原（Node 20）
```

环境变量：项目根 `.env.example` 是**脱敏模板**；本地复制为 **`.env.local`**（已被 `.gitignore` 忽略，**永不入库、不得含真实密钥，红线 R5**）。
本机如用 PostgreSQL：`docker compose up -d`（只起 postgres）；`DATABASE_URL=postgresql+psycopg://alphapilot:alphapilot@localhost:5432/alphapilot`。
**不要用 SQLite 冒充 PostgreSQL**（ADR-0003）。

---

## 2. 已完成的代码（可直接运行/已过本地门禁）

### 后端 `backend/`（FastAPI + SQLAlchemy 2 + Alembic + APScheduler + Pydantic v2 + psycopg）

分层：`app/core`（配置/日志/错误）、`app/db`（Base/session/models/enums）、`app/domain`（`quality.py` 数据质量与时序校验）、
`app/providers`（`contracts.py` MarketDataProvider 协议 / `governance.py` 治理 / `mock.py` Mock 数据）、
`app/worker`（`scheduler.py` 单调度器 / `runner.py` 幂等任务运行器 / `ingestion.py` 采集 / `seed_mock.py` 幂等种子）、
`app/api`（`routes.py` /health /ready、`research.py` 只读业务 API、`schemas.py` 响应模型）。

- **模型**：`security_master`、`trading_calendar`、`raw_market_data`、`market_bars`、`job_runs`、`watchlists`、`watchlist_items`。
- **迁移**：`alembic/versions/0001_initial_schema.py`、`0002_watchlist.py`（含 `security_master.industry`）。
- **Mock 数据**：15 只跨行业股票 + 3 个指数 × 130 交易日确定性日线；含 `ohlc_invalid`/`zero_volume` 异常样本 + 1 条 `mock-alt` 多源冲突样本。

---

## 3. 本地运行（Mock 数据联调）

```powershell
# 0) 需要 PostgreSQL（Docker 或自备），并设置好 .env.local 的 DATABASE_URL
cd backend
.\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
.\.venv\Scripts\python.exe -m app.worker.seed_mock              # 幂等写入 Mock 数据
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 另一个终端
cd frontend
npm run dev                                                     # http://localhost:3000
```

更多细节见 `docs/setup-and-development.md`。

---

## 4. 质量门禁（每个阶段结束前必须过，红线 R8）

```powershell
# backend
ruff check app tests
ruff format --check app tests
mypy app
pytest -q                       # 有 PG 时会跑集成用例；无 PG 则 skipped

# frontend
npm run typecheck
npm run test                    # vitest
npm run build
```

**最近一次本地验证结果（Phase B）**：pytest **22 passed / 6 skipped**（skipped = PG 集成）、ruff/mypy 通过、
tsc/vitest **12 passed**/next build 通过、`alembic upgrade head --sql` 生成 0001→0002 PG DDL 成功。
> ⚠️ **PG（PostgreSQL）集成测试尚未在本地实跑**（本机无 Docker/PG）→ **首个优先事项是在有 PG/CI 的环境跑通**；
> CI 配置已在 `.github/workflows/ci.yml`（含 postgres:16-alpine service，会自动 `alembic upgrade head` + `pytest -q`）。

---

## 5. 关键约束（红线，务必遵守 — 详见 AGENTS.md §1）

- **R1/R2**：不接券商交易接口，不实现自动下单/撤单/调仓/自动交易/代客交易，不读存券商凭据。
- **R3/R4**：不伪造行情/财务/新闻/研报/回测/AI 结果；数据缺失显示"暂无数据"；AI 只能基于系统实际提供的数据。
- **R5**：密钥/API Key 仅存本地 `.env.local`（gitignore）；仓库只允许 `.env.example`。
- **R6**：不得默认任何第三方数据源免费/稳定/可商用；**AKShare 仍"授权待核实"，接入前须核实**（`docs/data-sources.md`）。
- **R7**：未经用户确认不得做破坏性操作/迁移生产数据/发布。
- **R8**：不得删测试或跳类型检查来"制造通过"。

**架构已决策（ADR Approved）但尚未授权实现（不要碰，除非用户明确批准）**：
AI Provider / MCP（ADR-0008）、投资账本（ADR-0009）、策略中心（Phase C）、回测中心（Phase D）、提醒与通知（Phase F）。
单用户本地模式，**当前无登录/认证**（`docs/authentication-requirements.md` 为设计要求，未实现）。

---

## 6. 下一个开发 Agent 的建议顺序

1. **验证 PG 链路**：在有 Docker/PG 或 GitHub CI 的环境执行 `alembic upgrade head` + `pytest -q`，确认 Phase B 的 6 个 PG 集成用例通过（含 0002 迁移、seed 幂等、API 全链路、`as_of` 防未来函数）。本地若装 Docker：`docker compose up -d` 即可。
2. **确认是否接入真实数据源**（AKShare 等）：必须先在 `docs/data-sources.md` 核实授权/频率/复权口径/历史覆盖，再新增 `MarketDataProvider` 实现（不要改 Mock 行为，界面保留 Mock Data 徽章标注）。未经核实不得设为默认源。
3. **等用户决定是否推进 Phase C（策略/规则）/ Phase D（回测）/ Phase E（AI+MCP）/ Phase F（提醒+账本）**——见 `docs/research/OPEN_QUESTIONS.md`。这些均**未获实现授权**，先问用户，不要擅自开工。
4. **Git 历史已随压缩包携带（`.git` 已包含）**：解压后即为可用的本地 Git 仓库（分支 `main`，保留全部提交历史）。仓库当前**未配置 remote**；要先推 GitHub，只需 `git remote add origin <你的仓库地址>` 然后 `git push -u origin main`。首次 push 若失败多为网络/代理问题（见用户此前反馈“本地无法提交 GitHub”），不影响本地继续开发与提交。切勿把 `.env.local`、密钥、依赖目录提交入库（`.gitignore` 已覆盖）。

---

## 7. 已知遗留 / 风险

| 项 | 说明 |
|----|------|
| PG 集成未本机验证 | 仅靠 CI；接手后应尽快在 PG 环境实跑（见 §4/§6） |
| 无认证 | 单用户本地模式；多用户/登录/RBAC 未实现 |
| 数据为 Mock | 界面显示 Mock Data 徽章；非真实行情，**不可当投资依据** |
| `as_of` 查询 | 目前仅用于只读过滤演示；真实回测未实现（未授权） |
| 图表 | 原生 SVG（无依赖）；是否换专业图表库待用户决定 |
| 前端测试覆盖 | 仅 3 个测试文件（api/format/home-page）；其余页面测试可补 |

---

## 8. 关键文件速查

| 路径 | 用途 |
|------|------|
| `AGENTS.md` | 最高执行规范（红线、命名、门禁、执行流程） |
| `README.md` / `docs/README.md` | 项目总览 / 文档地图 |
| `.env.example` | 环境变量脱敏模板（复制为 `.env.local`） |
| `docker-compose.yml` | 本地 PostgreSQL（可选） |
| `.github/workflows/ci.yml` | CI（backend: PG service + lint/mypy/alembic/pytest；frontend: tsc/vitest/build） |
| `docs/reports/PHASE_A_COMPLETION_REPORT.md` | Phase A 数据基础交付说明 |
| `docs/reports/PHASE_B_COMPLETION_REPORT.md` | Phase B MVP 研究工作台交付说明 |
| `docs/adr/` | ADR-0001～0009（均已 Approved）+ 0100 模板 |
| `docs/research/IMPLEMENTATION_ROADMAP.md` | Phase A–G 路线图与验收（Phase A/B 为冻结 MVP） |
| `docs/research/OPEN_QUESTIONS.md` | 待用户决策清单 |
| `docs/setup-and-development.md` | 本地搭建/运行/联调命令 |
| `backend/app/api/research.py` | 只读业务 API 实现 |
| `backend/app/providers/` | Provider 契约/治理/Mock |
| `backend/app/worker/seed_mock.py` | 幂等 Mock 种子 |
| `frontend/src/app/` | 前端页面 |

- **API（前缀 `/api/v1`）**：
  - `GET /market/overview`
  - `GET /securities`（q/industry/market/status + 分页）
  - `GET /securities/{security_id}`
  - `GET /securities/{security_id}/bars`（start/end/adjust_type/**as_of**，复用 `is_point_in_time_available` 防未来函数）
  - `GET /watchlists`、`POST /watchlists/items`、`DELETE /watchlists/items/{item_id}`
  - `GET /data-health`
- **健康检查**：`/health`、`/ready`（见 `app/api/routes.py`）。
- **测试**：`tests/` 共 8 个文件（单元 DB-free + `test_pg_*.py` PostgreSQL 集成，需 PG）。

### 前端 `frontend/`（Next.js 14.2.35 App Router + React 18 + TS 5 + Tailwind 3 + Vitest）

- 页面：`src/app/page.tsx`（市场总览）、`securities/page.tsx`（搜索+筛选）、`watchlist/page.tsx`（自选）、
  `securities/[securityId]/page.tsx`（详情 + **原生 SVG K 线** + 数据溯源面板）、`system/page.tsx`（数据健康）。
- 组件：`components/Nav.tsx`（含 **Mock Data** 徽章）、`components/PriceChart.tsx`（SVG 自绘，无图表库依赖）、`components/StateViews.tsx`。
- 工具：`lib/api.ts`（后端 `NEXT_PUBLIC_API_BASE`，默认 `http://localhost:8000`）、`lib/format.ts`。
- 测试：`src/test/api.test.ts`、`format.test.ts`、`home-page.test.tsx`（Vitest + Testing Library）。
- **无新增图表依赖**（若后续要换 ECharts 等，属待用户决策）。
