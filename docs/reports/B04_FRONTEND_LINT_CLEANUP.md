# B04 交付报告 — 前端 `lint` 脚本排查与收敛

> 规范：`AGENTS.md` §6.1；Commit `chore(B04): inspect and align frontend lint script configuration`。
> 基线：`69d7628`（U18）。

## 排查结论

- `frontend/package.json` 原有 `"lint": "next lint"`，但仓库无 `.eslintrc*` / `eslint.config.*`，`devDependencies` 亦无 `eslint` / `eslint-config-next`。
- `.github/workflows/ci.yml` 前端门禁仅执行 `npm run typecheck`、`npm run test`、`npm run build`，不调用 `lint`。
- 因此 `npm run lint` 会触发 Next.js 交互式 ESLint 初始化提示，成为悬空且误导的入口。

## 取舍与收敛方案

- **不引入** `eslint` / `eslint-config-next` 等重型或破坏性依赖（避免新增数十个传递依赖、配置迁移与潜在规则冲突，符合全局红线）。
- 将 `lint` 收敛为明确、非交互、退出码 0 的说明脚本，清晰指向实际质量门禁 `typecheck / test / build`；验证 `npm run lint` 无悬空报错。
- 若未来需要 ESLint，应在独立架构编号中显式引入配置与 CI 门禁，而非在本轮顺手变更。
