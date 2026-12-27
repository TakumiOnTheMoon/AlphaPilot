# B03 交付报告 — 修复 `CI / frontend` 失败

> 规范：`AGENTS.md` §6.1；Commit `fix(B03): fix frontend CI failure from U11 portfolio studio`。
> 基线：`1214ff8`（v0.18.0）；后端 CI 已通过，仅 `CI / frontend` 在 Unit tests (Vitest) 阶段失败。

## 根因

`gh run view 52070001792 --log-failed` 显示 `src/test/nav_health_dot.test.tsx` 第二条用例失败：
`expect(element).toHaveAttribute("data-health", "error")` 实际收到 `data-health="checking"`。

`Nav.tsx::HealthIndicator` 初始状态为 `checking`，异步 `fetchHealthLive()` 完成后才置为 `ok` / `error`。测试使用 `await waitFor(() => screen.getByTestId("nav-health-indicator"))`，该元素在首帧挂载时即存在，因此 `waitFor` 立即返回；在 CI 负载下 promise 尚未 settle，断言便读到 `checking`，属于测试竞态而非业务逻辑缺陷。

`.github/workflows/ci.yml` 的 `frontend` job 仅执行 `npm ci`、`npm run typecheck`、`npm run test`、`npm run build`（未运行 `npm run lint`；`package.json` 中虽定义 `lint` 但未配置 ESLint，未改动）。`app/portfolio/page.tsx` 未使用 `useSearchParams()`（通过 `window.location.search` 读取 `?view=studio`），因此无需 `<Suspense>`。

## 最小修复

仅修改 `frontend/src/test/nav_health_dot.test.tsx`：两条用例均改为等待 `data-health` 达到目标状态（`ok` / `error`）后再断言 `href` 与样式，不改动任何生产代码、不降低 lint/test 规则。

## 验证

- `npm run typecheck` 通过
- `npm run test`：62 文件 / 192 项通过（含重复执行以验证稳定性）
- `npm run build`：14 app 路由 + `_not-found` 构建通过
