# Phase V 完成报告 — 交易复盘盈亏归因 + 选股自定义权重 + 系统数据健康体检

> 状态：**本地完成，待验收**；仅本地 commit（未 push、未打 deploy tag）。
> 基线：`main` / `origin/main` = `d76eabe`（Phase U 已推送，未打 `deploy-v0.12.0`；线上最新 `deploy-v0.11.0` / 迁移 `0017_sync_job_runs`）。
> 规范：`AGENTS.md > README.md > docs/`；红线 R1–R8 全程保持。

## 0. 交付摘要

| Stage | 内容 | 状态 |
|------|------|------|
| Stage 1 | FIFO 已平仓交易复盘纯函数 + `GET /portfolio/trade-review` + `/portfolio`「交易复盘」Tab（KPI/月度 SVG 盈亏柱状图/持仓天数分桶表） | ✅ |
| Stage 2 | `GET /market/screener` 可选自定义因子权重 JSON（归一化 0~100 重算）+ `/screener` 滑块/数字权重、归一化百分比、防抖自动重算、得分变化与预设联动 | ✅ |
| Stage 3 | `GET /system/data-health`（受保护）+ 纯函数健康评估 + `/system`「数据健康体检」卡片（状态徽章/覆盖日期/缺失交易日/近 7 天同步成功率/告警命中/刷新） | ✅ |
| Stage 4 | 全量本地门禁、文档收口、结构化总汇报、暂停等待验收 | ✅ |

## 1. Stage 1：交易复盘盈亏归因仪表盘

- 纯函数 `backend/app/domain/trade_review.py`：
  - 输入来自 `compute_journal_stats` 的 FIFO `ClosedTrade`（跳过冲正与被冲正流水，不改账本）；
  - 按月净盈亏/胜率/笔数汇总；按持仓天数分桶（`0天`/`1~3天`/`4~10天`/`11~30天`/`30天+`）统计笔数、胜率、净盈亏、平均盈亏、平均持仓天数；
  - 连胜/连亏最大笔数、平均盈利/亏损额、盈亏比、单笔最大盈利与最大亏损；以平仓时间排序，零盈亏重置连续计数。
- API：`GET /api/v1/portfolio/trade-review?account_id=`（`require_auth`，只读；账户不存在 404；账本异常 422）。
- 前端 `/portfolio`：新增「总览与账本 / 交易复盘」Tab；`TradeReviewPanel.tsx` 提供连胜/连亏/盈亏比/平均持仓/单笔极值 KPI、原生 SVG 月度盈亏柱状图（柔红盈利/翡翠绿亏损）与持仓天数分桶表，支持刷新与错误态。
- 测试：`tests/test_trade_review.py`（DB-free 2 项）、`tests/test_pg_phase_v.py`（PG FIFO 两月两笔一盈一亏）、`trade-review.test.tsx`（2 项）、`portfolio.test.tsx` 新增 Tab 集成用例。

## 2. Stage 2：选股器自定义因子权重与预设联动

- 后端 `app/api/screener.py`：
  - `GET /market/screener` 新增可选 `weights` 查询参数（JSON 对象，如 `{"momentum":60,"trend":20,"volume":10,"low_volatility":10}`），复用 `normalize_factor_weights` 校验并归一化，调用 `score_factor_universe` 重算横截面 0~100 综合分并覆盖 `score`；响应新增 `weights` 字段；
  - 非法 JSON/负权重/未知字段/全零返回 422 `validation_error`；
  - 既有 `ScreenerPreset.weights_json` 继续保存/读取归一化权重，无需破坏性迁移。
- 前端 `/screener`：
  - 因子权重面板升级为滑块 + 数字输入 + 实时归一化百分比 +「恢复默认权重」；
  - 权重变化 350ms 防抖自动重算榜单（提交/加载预设会取消自动定时器避免重复请求），展示各标的得分变化徽章 `score-delta-*`；
  - 预设加载/保存沿用 `weights_json`，与自定义权重联动。
- 测试：`tests/test_screener_weights.py`（DB-free 7 项）、`tests/test_pg_phase_v.py`（GET 权重归一化/非法 422/预设往返）、`screener.test.tsx`（11 项含防抖重算与得分变化）。

## 3. Stage 3：数据健康体检与可观测面板

- 纯函数 `app/domain/data_health.py`：`assess_data_health` 根据本地聚合派生 `healthy`/`attention`、近 10 个交易日缺失交易日清单、近 7 天 `sync_job_runs` 成功率（成功/(成功+失败)，锁跳过单独统计不计失败）、近 7 天 `alert_events` 命中与关注原因；质量通过率 <95% 或成功率 <80% 判为 `attention`。
- API：`GET /api/v1/system/data-health`（`require_auth`，只读；日期覆盖取 `market_bars` 最早/最新交易日；预期交易日优先 `trading_calendar`，缺失时使用已有可信交易日）。
- 前端 `/system`：新增 `DataHealthCheckCard.tsx`（健康/待关注徽章、股票/日 K 规模、日期覆盖、近期缺失交易日及日期、近 7 天同步成功率与告警命中、关注原因、一键刷新）；与自适应深浅色终端 UI 一致、`tabular-nums`。
- 测试：`tests/test_data_health.py`（DB-free 3 项）、`tests/test_pg_phase_v.py`（PG 全链路）、`data-health-check.test.tsx`（2 项）、`test_auth_coverage.py` 纳入新端点。

## 4. Stage 4：本地门禁与边界

| 检查 | 实际结果 |
|------|----------|
| `ruff check app tests` | All checks passed |
| `ruff format --check app tests` | **168 files already formatted** |
| `mypy app` | Success: no issues found in **98 source files** |
| Alembic（全新 PG16 临时 schema） | `upgrade head` → `0018_auth_sessions_audit`；`downgrade -1` → `0017_sync_job_runs`；`upgrade head` 再次通过（无新迁移） |
| `pytest -p no:warnings`（全新 PG16 临时 schema，单次运行） | **407 passed / 0 skipped / 0 failed**（20.08s） |
| `npm run typecheck` | 通过 |
| `npm run test` | **41 文件 / 152 项测试通过** |
| `npm run build` | 成功（13 路由 / 14 页面） |

- 默认基线不变：`AUTH_REQUIRED=false`、`AUTO_SYNC_ENABLED=false`、`NOTIFY_TELEGRAM_ENABLED=false`、`REALTIME_QUOTES_MODE=disabled`；CI/本地 `MockMarketDataProvider` 零外网。
- 全部新增 API 挂载 `require_auth`；未引入重型 UI/图表库或 Redis/Celery；未修改 `docs/decisions/` 历史 ADR；未触碰 `ledger_transactions` 删除/静默修改；未提交真实 `.env`/密钥。
- 已知限制：交易复盘按月按平仓时间归属，FIFO 配对粒度沿用既有 `compute_journal_stats`；健康体检近 7 天同步成功率排除锁跳过（skipped）与运行中（running）记录；缺失交易日基于本地 `trading_calendar` 最近 10 个交易日与可信日 K 覆盖比对，不请求外部交易日历。

## 5. Git 提交记录（仅本地）

- `ca27958` `feat(phase-v): FIFO trade review analytics and portfolio dashboard tab`
- `62e97a0` `feat(phase-v): custom screener weights and debounced auto-rescoring`
- `4a2c057` `feat(phase-v): local data health check API and system card`
- `f3b8594` `fix(phase-v): defensive data health card rendering and pg test isolation`
- 文档/报告最终提交：见 `git log` 最后一次 `docs(phase-v)` 提交

未 push、未打 deploy tag，等待验收。
