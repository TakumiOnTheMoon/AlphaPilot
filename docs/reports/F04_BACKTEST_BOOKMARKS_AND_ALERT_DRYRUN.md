# F04 交付报告 — 回测历史对比书签 & 告警规则 Dry-Run 预览

> 规范：`AGENTS.md` §6.1；Commit `feat(F04): add alert rule dry-run preview and local backtest bookmarks`。
> 基线：`dd17171`（`deploy-v0.13.0`）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 告警规则 Dry-Run 预览
- 新增 `backend/app/api/alerts_dry_run.py`：`POST /api/v1/research/alerts/dry-run`（`require_auth`）：
  - 入参可选 `symbols[]` 或 `tag`、`limit`；
  - 复用 `evaluate_rules` 判定与冷却窗口（`recent_triggers` 来自 `alert_events`），但 `on_notification=None` 且**零数据库写入**（不写 `alert_events`、不改 `last_triggered_at`、不发 Telegram）；
  - 返回 `scanned_symbols`、`rules_scanned`、`would_trigger`、`cooling_down` 及命中明细（当前价、规则名、模拟消息摘要、是否冷却中）。
- 前端 `components/AlertDryRunPanel.tsx` 挂载 `/diagnostics`：标签筛选 + 预览命中表格。

### 2. 本地回测书签
- 新增 `components/BacktestBookmarks.tsx`（`localStorage` 存储 `alphapilot:backtest-bookmarks`，最多 20 条）：
  - 保存当前策略 + 参数 + 执行模式为一键回填书签；
  - 支持一键回填、删除与**两条书签配置并排对比**（无新数据库迁移）。
- `/backtest` 页「单标的」Tab 新增可折叠「回测书签」条并接入 `onApplyBookmark`。
- `lib/api.ts` 新增 `runAlertDryRun` 与类型。

### 3. 测试与验证
- `backend/tests/test_alerts_dry_run.py`（零副作用断言：告警事件数与 `last_triggered_at` 不变、命中判定准确、空标签、`require_auth`）。
- `frontend/src/test/backtest_bookmarks_dryrun.test.tsx`（书签保存/回填/并排对比/删除、Dry-Run 预览渲染）。
- 相关 3 文件 10 项前端测试通过；ruff/format/mypy 通过。

## 影响与边界
- 默认基线不变；Dry-Run 纯只读且零外网；书签仅存浏览器本地，不跨设备；未触碰 `ledger_transactions`。
