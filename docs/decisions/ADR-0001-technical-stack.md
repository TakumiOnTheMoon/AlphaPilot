> **\u8fc1\u79fb\u8bf4\u660e\uff082026-12-23\uff09**\uff1a\u672c ADR \u5df2\u8fc1\u5165\u7edf\u4e00\u76ee\u5f55 [docs/adr/ADR-0001-technical-stack.md](../adr/ADR-0001-technical-stack.md)\u3002
> \u4fdd\u7559\u672c\u6587\u4ef6\u4f5c\u4e3a\u5386\u53f2\u8bc1\u636e\uff1b**\u72b6\u6001\u4ecd\u4e3a\u5f85\u7528\u6237\u786e\u8ba4\uff0c\u672a\u88ab\u6279\u51c6\u4e3a Approved**\u3002\u8bf7\u4ee5 docs/adr/ \u7248\u672c\u4e3a\u51c6\u3002
# ADR-0001：技术栈选型

- **状态**：**待用户确认**（Phase 0 提出，确认后进入 Phase 1）
- **日期**：2026-12-23
- **决策者**：待确认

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
- `PHASE0_AUDIT_AND_PLAN.md` §4、§8
- `system-architecture.md`、`data-architecture.md`
