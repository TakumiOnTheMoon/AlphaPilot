# Phase D 完成报告（AI 证据链与只读 MCP 服务）

- **日期**：2026-12-23
- **授权**：Phase D（严格对齐 `docs/adr/ADR-0008-ai-evidence-chain.md`）；单用户本地模式（无认证）；继续复用 `MockMarketDataProvider`；AKShare 仍“待核实”。
- **状态**：**已实现并通过本地完整质量门禁（含 PostgreSQL 集成测试，0 skipped）**。
- **硬性边界**：MCP 与 AI 接口严格**只读白名单**；**无真实 LLM API Key**（默认确定性本地分析器）；**无写库/Shell/文件/券商交易工具**；未触碰 `docs/decisions/` 历史 ADR 与 `reference/` 代码；未引入任何外部 MCP SDK 或付费 LLM 依赖。

## 1. 交付范围

### Stage 1 证据链模型、迁移与领域层
- **迁移**：`backend/alembic/versions/0004_ai_evidence.py`（`0003_portfolio_ledger` → `0004_ai_evidence`，PG 升降级实测通过）。
- **模型**：`AiResearchNote`（`ai_research_notes`）：`security_id`、`query_params`（JSONB）、`as_of`、`provider`、`model`、`prompt_version`、`input_snapshot`、`data_snapshot`、`summary`、`evidence_refs`（JSONB）、`output`（JSONB 结构化简报）、`status`、`captured_at`。
- **领域层**：`backend/app/domain/evidence.py` 定义 `EvidenceRef`、`BriefStatement`、`ResearchBrief`（Pydantic v2）与纯函数 `build_research_brief`。
  - 每条结论（`fact`/`calculation`/`warning`/`position`）**强制绑定至少 1 个 `EvidenceRef`**（含 `table`/`record_id`/`source`/`source_version`/`revision`/`business_time`/`disclosed_at`/`quality_status`）。
  - `as_of` 在纯函数内部再次经 `is_point_in_time_available` 过滤（ADR-0004 防未来函数）；无可用数据时明确返回"暂无可用数据"，不编造内容（R3/R4）。
  - 可选持仓敞口绑定 `ledger_transactions` 证据 ID；结论注明 Mock 估值、成本口径、无投资建议。
- **Provider 接口**：`app/providers/ai.py` 定义 `AIAnalysisProvider` Protocol 与 `DeterministicEvidenceProvider`（默认 `deterministic_mock` / `deterministic-rules-v1`，无 Key、无网络）。

### Stage 2 只读 MCP 工具层与 REST API
- **零外部依赖 MCP**：`app/mcp/registry.py`（白名单 + schema 校验 + 分页 clamp + 审计日志）、`app/mcp/tools.py`（只读执行器 + JSON-RPC 2.0 适配器，仅 `tools/list` 与 `tools/call`）。
- **仅 5 个只读工具**：`get_market_overview`、`search_securities`、`get_security_bars`（强制 `as_of` 防未来函数）、`get_portfolio_positions`（由流水派生，`data_source:"mock"`）、`build_evidence_brief`（只读不落库）。
- **安全拦截**：非白名单工具名（写库/交易/Shell/文件/凭据）返回 JSON-RPC `-32601` 并记录拒绝日志；每个工具 `read_only=True`、`side_effects="none"`。
- **REST API（`/api/v1`）**：
  | 方法 | 路径 | 说明 |
  |------|------|------|
  | POST | `/api/v1/ai/brief` | 只读分析（可选 `persist` 落库审计快照），返回 `ResearchBrief` |
  | GET | `/api/v1/ai/notes` | 查询历史研究简报与完整证据链 |
  | GET | `/api/v1/mcp/tools` | 工具清单、入参 Schema、只读/无交易/无 Shell 安全声明 |
  | POST | `/api/v1/mcp/rpc` | JSON-RPC 2.0 只读适配器（仅白名单 `tools/list`/`tools/call`） |

### Stage 3 前端
- `frontend/src/components/EvidenceBriefCard.tsx`：个股详情页（`/securities/[securityId]`）新增「AI 研究简报与证据链」，支持设置 `as_of`、一键生成、标注 `Deterministic / Mock Data`、逐条展示结论与 `EvidenceRef`（source/revision/business_time/disclosed_at/quality_status）。
- `/system` 新增「MCP 工具白名单（只读）」区块，展示工具列表与「只读 / 无交易 / 无 Shell」徽章。
- 顺带修复历史遗留问题：个股详情页在 Next.js 14 下 `use(params)` 导致 500，改为 Next 14 兼容的 `params` 写法（实机复验 HTTP 200）。

## 2. 测试与验证结果（实际执行）

| 检查 | 命令 | 结果 |
|------|------|------|
| Ruff lint / format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 50 files formatted |
| Mypy | `mypy app` | Success: 37 source files |
| Alembic 升降级 | `alembic upgrade head → downgrade -1 → upgrade head` | 0001→…→0004 与 0004→0003→0004 成功 |
| 后端测试 | `pytest -q`（PG16） | **51 passed, 0 skipped**（新增 6 DB-free 单测 + 4 PG 集成用例；适配 0003 迁移测试以应对 0004 成为 head） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test` | **23 passed**（7 文件） |
| 前端 build | `npm run build` | 成功（8 路由） |
| 实机联调 | uvicorn + next dev + curl | `/ai/brief` 落库 130 个已披露 bar 证据、`/ai/notes`、`/mcp/tools`、JSON-RPC 拒绝 `run_shell`（-32601）、`/securities/1` 与 `/system` 均 HTTP 200；联调进程已关闭 |

- `.github/workflows/ci.yml` 无需修改：`upgrade head → downgrade -1 → upgrade head` 现覆盖 `0004↔0003`，pytest 0 skipped 门禁保留。

## 3. 边界遵守与已知风险
- MCP 工具注册表硬编码 5 个只读工具，无动态工具加载、无插件执行、无 Shell/文件/券商能力；`build_evidence_brief` 在 MCP 侧强制不落库（避免任何写操作）。
- 简报仅基于 Mock 日线与本地手工账本，不含财报/公告/新闻；**不构成投资建议或确定性买卖指令**（R4）。
- 未接入外部 LLM（无 Key、无网络依赖）；若后续接入需另立授权并保留 `provider`/`prompt_version`/证据链与去重审计。
- 无 Playwright E2E；响应式布局沿用 Tailwind 栅格与表格横向滚动。

## 4. 下一步建议（待用户批准）
1. 推送后核对 CI：backend 51 passed/0 skipped、frontend 23 passed/build 通过。
2. 是否扩展证据链数据源（需先在 `docs/data-sources.md` 核实授权，且 AI 仅基于系统实际提供的数据）。
3. 是否授权下一阶段（策略/规则引擎、提醒与通知）；在此之前暂停。
