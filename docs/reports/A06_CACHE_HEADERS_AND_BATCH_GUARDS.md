# A06 交付报告 — 只读接口轻量缓存头 & 批量接口上限守卫统一

> 规范：`AGENTS.md` §6.1；Commit `refactor(A06): standardize Cache-Control headers and batch endpoint guards`。
> 基线：`e0b0de6`（F06）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. `Cache-Control` 响应头规范
- 新增 `backend/app/services/cache_headers.py`：纯函数 `resolve_cache_control(method, path, status_code)` + `apply_cache_headers(...)`，由 `main.py` HTTP 中间件统一注入。
- 低频只读分析接口 `GET /system/diagnostics/config`、`/research/analytics/leaderboard`、`/research/{symbol}/analytics/diff` 且 **200** 时返回 `private, max-age=15`；任何非 200 错误响应绝不携带 `max-age`。
- CSV 导出（`.csv`）、`/research/alerts/dry-run` 与 `/health*`、`/ready` 显式返回 `no-store`。

### 2. 批量/计算接口上限守卫对齐
- 新增 `backend/app/services/batch_guards.py`：`enforce_batch_limit` / `enforce_compute_limit`，超限统一返回 `422` 且结构化 `error.code=batch_limit_exceeded`、`error.detail={name,min_items,max_items,received}`。
- 接入：`stress-test/batch`（≤20）、`snapshots/batch`（≤20）、`alerts/dry-run`（≤limit）、`backtest/grid-search`（组合数 ≤25）、`backtest/param-heatmap`（≤36 单元格）。

### 3. 测试与验证
- `backend/tests/test_cache_headers_and_guards.py`：纯策略断言 + 实接口缓存头（含错误响应与 dry-run）+ 各批量超限 422 结构化错误。

## 影响与边界
- 默认基线不变；不改变任何业务计算口径或数据库结构；未触碰 `ledger_transactions`；无重依赖。
