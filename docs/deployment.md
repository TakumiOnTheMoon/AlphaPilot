# 部署说明（Deployment）

> 规范优先级：AGENTS.md > README.md > docs/。随 Phase 1 实现补充具体步骤。

## 1. 部署形态（MVP）

- 本地/个人自托管：后端 FastAPI（Uvicorn）+ 前端 Next.js；SQLite 本地文件。
- 环境变量：`.env.local`（本地，gitignore）由 `.env.example` 复制。

## 2. 环境要求（当前开发机）

| 组件 | 版本 |
|------|------|
| Python | 3.12+ |
| Node.js | 18+（当前 24.22.3） |
| 数据库 | SQLite（MVP）；PostgreSQL（可选迁移） |

## 3. 部署步骤（Phase 1 细化）

1. 复制 `.env.example` → `.env.local` 并填写本地配置。
2. 安装后端依赖（`pip install -r requirements.txt` 或 `pyproject.toml`）。
3. 执行数据库迁移（Alembic）。
4. 启动后端与前端服务。
5. 访问并登录。

## 4. 已知限制

- MVP 为单用户本地工作台，**未做多用户/高并发**。
- 未接入实时行情（取决于数据源授权与延迟）。
- 未接入券商交易（**永久禁止**，R1）。

## 5. 发布与版本

- 发布前通过质量门禁；重大变更在 `CHANGELOG` 与 ADR 记录。
- 不在未确认时改动生产/线上（R7）。
