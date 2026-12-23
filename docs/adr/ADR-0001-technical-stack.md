# ADR-0001：技术栈选型

- **状态**：**待用户确认**（Phase 0 提出；**Phase A 授权中未被批准，仍为 Proposed/待确认**）
- **日期**：2026-12-23
- **决策者**：待确认
- **备注**：本文件自 `docs/decisions/ADR-0001-technical-stack.md` 原样迁入 `docs/adr/`（标识、理由、历史保留）。状态未改为 Approved。

## 背景
AlphaPilot 为全新空仓库（greenfield）。任务书要求模块化分层、可测试、可审计、响应式 Web
（含浅/深色模式）、AI Provider 配置 UI、配置驱动；同时同级工程（`antifraud-toolkit` 等）以
**Python 3.12** 生态为主。需在满足需求前提下减少首次搭建成本。

## 决策（建议）
- **后端**：Python 3.12 + FastAPI + Uvicorn；SQLAlchemy 2.x + Alembic；APScheduler。
- **前端**：Next.js (React) + TypeScript + Tailwind CSS。
- **数据库**：SQLite（MVP 本地）→ 预留 PostgreSQL 迁移路径。
- **测试**：pytest（后端）；Vitest/Playwright 视前端需要。
- **配置**：`.env.example` 模板 + `.env.local` 本地（gitignore），对齐同级工程约定。
- **任务书原始建议**（任务书正文本节未显式指定具体框架；此处为 Phase 0 合理建议）。

## 备选方案
| 方案 | 说明 | 未选原因/备注 |
|------|------|--------------|
| 纯 Python + Flask/Django + 模板 | 单体更简单 | 动态交互/图表/响应式较弱，前端体验受限 |
| Node 全栈（Next.js + NestJS） | 统一 TS | 与同级 Python 工程不一致；但也可接受，待用户定夺 |
| FastAPI + 独立 SPA（Vite/React） | 前后端彻底分离 | 部署更复杂；Next.js 可兼顾 SSR/简单部署 |

## 影响
- 正面：与同级 Python 生态一致；分层清晰；Test 友好；SQLite 零依赖起步。
- 负面 / 风险：前后端双语言；SQLite 在大数据量下需评估 PostgreSQL 迁移。
- 后续：确认后 Phase 1 搭建脚手架；数据量大时按 ADR 评估 PostgreSQL。

## 关联
- `docs/research/PHASE0_AUDIT_AND_PLAN.md` §4、§8
- `system-architecture.md`、`data-architecture.md`
- ADR-0003（PostgreSQL 目标库，已 Approved）细化数据库表述
