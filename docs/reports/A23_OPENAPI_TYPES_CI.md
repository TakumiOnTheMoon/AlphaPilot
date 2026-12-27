# A23 交付报告 — OpenAPI → TypeScript 自动类型生成与 CI 契约漂移检查

> 规范：`AGENTS.md` §6.1；纯工具链升级，零后端运行时依赖、零业务 API 修改、零迁移、默认开关不变。

## 完成内容

- `backend/scripts/export_openapi.py`：离线纯 `app.main:app` 导入（不连接数据库、不触发 lifespan），调用 `app.openapi()`，以 `sort_keys=True, indent=2, ensure_ascii=False` 确定性写入 `docs/openapi.json`（164 条路径，作为单一契约源）；支持 `--output <path>`。
- `frontend/package.json`：仅 `devDependencies` 新增 `openapi-typescript@^7.13.0`，新增 `npm run generate:types` 生成 `frontend/src/lib/openapi-types.ts`（由 `../docs/openapi.json` 生成，禁止手改）。
- `.github/workflows/ci.yml`：backend 作业新增「OpenAPI contract drift check」（重导出并 `git diff --exit-code ../docs/openapi.json`）；frontend 作业新增「OpenAPI TypeScript types drift check」（重生成并 `git diff --exit-code src/lib/openapi-types.ts`）。
- 单测 `backend/tests/test_openapi_export.py`：两次离线导出字节一致、契约路径完整。

## 红线确认

- 未新增后端运行时依赖、未修改任何现有业务 API 逻辑、未新增 Alembic 迁移、未触碰账本表与默认开关；零密钥泄露。
