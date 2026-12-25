# F06 交付报告 — Analytics 排行榜 CSV 导出 & 单标的多策略最新信号速览

> 规范：`AGENTS.md` §6.1；Commit `feat(F06): add leaderboard CSV export and latest 5-strategy signal summary`。
> 基线：`bd98246`（Step 0）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. Analytics 排行榜 CSV 导出
- `backend/app/api/research.py`：抽取 `_leaderboard_response()` 复用既有查询/排序/标签过滤与 `limit≤200` 校验；新增 `GET /api/v1/research/analytics/leaderboard/export.csv`（`require_auth`），统一调用 `services/csv_export.py::safe_csv_response`（UTF-8 BOM + `= + - @` 公式注入防护 + `Cache-Control: no-store`）。
- `AnalyticsLeaderboard.tsx` + `lib/api.ts::exportAnalyticsLeaderboardCsv`：新增「导出榜单 CSV」按钮，沿用当前排序/升降序/标签筛选条件。

### 2. 单标的多策略最新信号速览
- 新增纯函数 `backend/app/domain/latest_signals.py::compute_latest_signals`：仅基于 `_trusted_analytics_bars` 的最新可信日线，复用 `domain/backtest.py::generate_signal` 与 `STRATEGY_SCHEMAS` 默认参数，覆盖全部 5 个策略（`MA_CROSS`/`MOMENTUM`/`bollinger_reversion`/`turtle_breakout`/`rsi_reversion`），输出 `long`/`flat`/`insufficient_data` 与简短中文说明、所需/可用日线根数；日线不足时优雅降级，绝不 500。
- `GET /api/v1/research/{symbol}/signals/latest`（`require_auth`）：无新表、只读、不写账本，附 `as_of_date`/`data_source` 与研究辅助声明。
- 新增 `components/LatestSignalsStrip.tsx` 挂载于个股详情页：5 枚低饱和度状态胶囊，点击直达 `/backtest?symbol={id}&strategy={strategy}`；`/backtest` 同步支持 `strategy` 白名单预填。

### 3. 测试与验证
- `backend/tests/test_leaderboard_signals.py`：纯函数全覆盖 5 策略与数据不足降级；API 层 BOM/CSV 表头/公式注入转义/非法排序 422/5 策略信号/无行情标的降级/404。
- `backend/tests/test_auth_coverage.py`：新增 2 个受保护路由 401 断言。
- `frontend/src/test/leaderboard_signals.test.tsx`：榜单 CSV 按钮与 5 策略信号胶囊深链。

## 影响与边界
- 默认基线不变；全部为只读研究辅助，不构成买卖指令；未触碰 `ledger_transactions`；无新迁移与重依赖。
