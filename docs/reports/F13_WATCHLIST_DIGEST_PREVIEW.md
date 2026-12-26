# F13 交付报告 — 自选股每日巡检摘要预览（零副作用）

> 规范：`AGENTS.md` §6.1；Commit `feat(F13): add zero-side-effect daily watchlist digest preview API`。
> 基线：`09d2536`（U09）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 纯函数摘要组装 `domain/watchlist_digest.py`
- `build_watchlist_digest_preview()`：过滤 5 策略多头共振数 `≥3` 的标的、按变化强度排序快照变化 Top 3、汇总最近一次数据质量巡检异常项，组装结构化 JSON 与 Telegram 可直接发送的简洁 `markdown_summary`（含研究用途声明）。

### 2. 只读接口 `POST /api/v1/research/digest/preview`（`require_auth`）
- 默认汇总当前自选股，支持 `symbols[]` 或 `tag` 过滤（`batch_guards` 上限 30）。
- 复用 `F07::compute_signal_matrix`（stateless）、`F05::compute_snapshot_diff`（最近两条快照）与 `SystemRuntimeEvent` 最近一次 `data_quality_audit`；无快照/无巡检优雅降级。
- **强制零数据库写入、不发通知**：仅执行 SELECT；提供 `build_watchlist_digest_preview_data()` 供 A09 同步钩子复用。

### 3. 测试与验证
- `backend/tests/test_watchlist_digest_preview.py`：共振过滤 ≥3、Top 3 排序、无快照/无巡检降级、零副作用断言（`system_runtime_events`/`daily_digests`/`alert_events` 行数前后一致）；auth coverage 新增 401 断言。
