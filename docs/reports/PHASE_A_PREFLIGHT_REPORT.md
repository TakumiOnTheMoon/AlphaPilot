# Phase A 预检报告（Stage 0 — Preflight）

- **日期**：2026-12-23
- **范围**：Phase A 实施授权（ADR-0003～0009、MVP A/B、Git 初始化、ADR 目录收敛）
- **结论**：**部分阻塞** — 文档治理与 Git 已完成；**技术栈相关实现因 ADR-0001 未正式批准而阻塞**。

## 1. 仓库现状（以实际内容为准）

| 检查 | 结果 |
|------|------|
| Git | 预检时**未初始化**（无 `.git`）→ 已按授权 `git init -b main` 并做初始基线提交 |
| 顶层 | `docs/`、`reference/`、`.env.example`、`.gitignore`、`AGENTS.md`、`README.md` |
| 业务代码 | **无**（`backend/`、`frontend/` 不存在）→ 无未提交用户代码改动 |
| `reference/` | 上游克隆（5 仓库），已被 `.gitignore` 忽略、未纳入版本控制 |
| 密钥 | 扫描无真实密钥（`.env.example` 为占位模板） |

## 2. ADR 状态（预检时，以实际文件为准）

| ADR | 预检时状态 | 说明 |
|-----|-----------|------|
| ADR-0001 技术栈选型 | **待用户确认（Proposed，未 Approved）** | ← **阻塞项** |
| ADR-0002 不接入券商交易 | 已接受（硬约束） | 原位于 `docs/decisions/` |
| ADR-0003～ADR-0009 | Proposed（Phase 0.5 草案） | 用户在本次 Phase A 授权中**批准** |

## 3. ADR-0001 门槛判定（依据指令 §3.1）

- 实际检查 `docs/decisions/ADR-0001-technical-stack.md`：状态 = **「待用户确认」**，非 Approved。
- 本次 Phase A 授权明确：**不批准 ADR-0001**；"若 ADR-0001 未正式 Approved，完成安全的文档与
  Git 治理工作后，再停在栈相关实现之前并请求缺失决策，且不得将 ADR-0001 标记为 Approved"。
- 判定：**技术栈未获批准** → **Stage 2（工程骨架）、Stage 3（领域/数据实现）、Stage 4（采集/Worker
  实现）阻塞**，按指令**不进行栈相关应用代码实现**。

## 4. 已授权且已安全完成的工作（不受 ADR-0001 阻塞）

1. **ADR 治理（Stage 1）**：ADR-0003～0009 标 **Approved**（保留原理由/历史）；ADR-0001、ADR-0002
   从 `docs/decisions/` 原样迁入 `docs/adr/`；新增 `ADR-0100` 模板；`docs/decisions/` 保留为历史/转发；
   更新 `docs/adr/README.md`、`docs/README.md`。
2. **Git 初始化与基线**：`git init`（main）、`.gitignore` 已覆盖密钥/依赖/构建/DB/`reference/`；
   初始基线提交 `1b2de9b`（57 文件，无 `reference/`、无密钥）。
3. **文档索引更新**（AGENTS.md、根 README.md、docs/README.md）。

## 5. 阻塞项与需用户决策

| 阻塞项 | 需要的决策 |
|--------|-----------|
| ADR-0001 未批准 | 请**批准/修改**技术栈：后端（Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic + APScheduler）、前端（Next.js + TS + Tailwind）、测试（pytest/Vitest） |
| 数据授权（AKShare 等） | 保持"待核实"；不得作生产默认源；是否允许进入测试期沙盒验证（不用于生产展示） |
| PostgreSQL 使用 | 批准 ADR-0003 为目标是正式库，但**本地/CI 是否可用 PG**未确认（本机未装 docker/psql） |
| 付费数据/服务 | 未批准 → 不引入 |
| Phase B、AI/MCP、策略/回测、账本 | 明确未授权 → 不实现 |

## 6. 风险

- 若在 ADR-0001 未批准前擅建后端/前端骨架，会违反授权边界 → 已停止该部分。
- 未装 PostgreSQL/Docker → 即使技术栈获批，PG 集成测试环境仍需用户提供。
