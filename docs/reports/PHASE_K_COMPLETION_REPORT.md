# Phase K 完成报告（AKShare 合规启用与每日行情同步）

- **日期**：2026-12-23
- **授权**：Phase K（仅 AKShare 个人研究/非商用 opt-in；默认 Mock 不回归；无外网/真实 AKShare 调用进入测试与 CI；无券商接口）。
- **状态**：**已实现并通过本地完整质量门禁**（ruff / mypy / Alembic 0008 升降级 / pytest 全量含 PG 集成 / 前端 typecheck + Vitest + build）。
- **硬性边界**：不写 `ledger_transactions`；不接券商交易；不伪造行情；不覆盖 Mock 种子数据（冲突仅标记 `is_conflict`）；所有新开关默认关闭；密钥仍只存本地 `.env.local`（仓库仅脱敏模板）。

## 1. 交付范围

### Stage 1 AKShare 适配器与配置加固
- `backend/app/providers/akshare.py`：
  - **复权口径映射**：内部 `none` → AKShare `""`（未复权），`qfq`/`hfq` 原样传递；DTO 保留内部口径并记录 `source=akshare`。
  - **请求节流**：新增 `min_interval_seconds`（默认读取 `AKSHARE_REQUEST_INTERVAL_SEC=2.0`），同一 Provider 实例两次外部调用之间保证最小间隔；`sleep_func`/`monotonic_func` 可注入，便于离线单测。
  - **核心指数日线**：新增 `get_index_daily_bars(code, exchange, start, end)`（优先当前 AKShare 接口 `index_zh_daily_sina`，自动回退旧版别名 `stock_zh_index_daily`；`index_zh_daily_sina` 不可用时抛结构化 `ProviderError`），沿用保守 `disclosed_at=交易日 17:00 Asia/Shanghai`、`is_delayed=True` 与 `source_version`。
  - **重试退避**：默认 `RetryPolicy` 使用 `AKSHARE_RETRY_BACKOFF_SEC`；限流/超时仍返回结构化 `ProviderError` 子类。
  - 交易日默认 `end_date` 改用 `Asia/Shanghai` 当日，避免 UTC 跨日偏差。
- 配置（`backend/app/core/config.py`）：新增 `AKSHARE_SYNC_ENABLED`（默认 false）、`AKSHARE_SYNC_CRON`（默认 `30 16 * * 1-5`）、`AKSHARE_REQUEST_INTERVAL_SEC`、`AKSHARE_RETRY_BACKOFF_SEC`、`AKSHARE_ADJUST`（默认 `none`，可选 `qfq/hfq`）、`AKSHARE_SYNC_LOOKBACK_DAYS`、`AKSHARE_SYNC_COOLDOWN_SEC`、`AKSHARE_SYNC_INDICES`、`AKSHARE_SYNC_TIMEOUT_SECONDS`；派生属性 `akshare_sync_active = provider==akshare 且 sync_enabled`。
- `backend/tests/test_akshare_provider.py` 扩展至 **12 例**：新增复权映射（含非法口径拒绝）、最小间隔节流（假时钟断言等待 1.5s）、指数日线映射（主接口 `index_zh_daily_sina`、旧别名回退与缺失接口报错）；原有 7 例全部离线 fixture、无网络。

### Stage 2 同步任务、幂等落库、调度与接口
- 迁移 `backend/alembic/versions/0008_market_sync_runs.py`：新增 `market_sync_runs`（`provider/trigger/status/started_at/finished_at/duration_ms/targets_count/bars_written/errors JSONB/job_run_id → job_runs`），支持升降级；ORM `MarketSyncRun` 加入 `app/db/models.py` 与 `app/db/__init__.py`。
- 新增 `backend/app/worker/market_sync.py`：
  - 标的集合 = 自选股中的股票（`watchlist_items ∩ security_master.security_type=stock`）+ `AKSHARE_SYNC_INDICES`（缺失指数自动建立 `security_type=index` 主数据）。
  - 增量窗口：基于 `market_bars(source=akshare, adjust_type)` 的最大交易日回看 3 天重叠，并受 `AKSHARE_SYNC_LOOKBACK_DAYS` 下限约束；再次执行幂等，不重复写入。
  - 复用 `filter_quality_bars` + `persist_akshare_bars`：写入 `raw_market_data`/`market_bars(source=akshare)`，与 Mock 同日同标的冲突时双向标记 `is_conflict`，不覆盖 Mock。
  - **按标的错误隔离**：单标的异常记录 `{target, error}` 并继续，状态 `success/partial/failed`；每次执行写 `market_sync_runs` 并关联 `job_runs`（`run_job` 幂等/超时/状态）。
  - `register_akshare_sync_job(scheduler)`：**双开关**（provider=akshare 且 `AKSHARE_SYNC_ENABLED=true`）才注册 `CronTrigger.from_crontab(AKSHARE_SYNC_CRON, timezone=Asia/Shanghai)`，默认工作日 16:30。
- `backend/app/worker/scheduler.py`：注册 AKShare 同步任务；修复 leader 锁重启后无法重新获取的问题（已完成/超过 5 分钟视为可回收，运行中 5 分钟内拒绝第二实例）。
- `backend/app/main.py`：FastAPI `lifespan` 在 `SCHEDULER_ENABLED=true` 时启动单实例调度器并在关闭时释放；默认 false 不影响测试。
- API（`backend/app/api/system_sync.py` + `system_sync_schemas.py`）：
  - `GET /api/v1/system/data-source`：provider/是否 Mock、AKShare 依赖是否安装、健康状态、定时与冷却配置、`last_sync`。
  - `POST /api/v1/system/sync-now`：Mock → `400 mock_mode`；不可用 → `400 akshare_unavailable`；冷却 → `429 sync_cooldown`（含剩余秒）；重复 → `409 sync_duplicate`；成功返回本次同步摘要（partial 返回温和提示）。
- 容器与模板：`backend/Dockerfile` 新增 `ARG INSTALL_AKSHARE=false`（仅 true 时安装 `.[akshare]`）；`docker-compose.prod.yml` 传递构建参数与全部 AKShare 环境变量；`.env.example` / `backend/.env.example` / `.env.production.example` 增补默认关闭的模板项。
- 测试：`backend/tests/test_market_sync_schedule.py`（目标解析、双开关注册与 16:30/1-5/Asia/Shanghai 断言）；`backend/tests/test_pg_phase_k.py`（0008 升降级、Mock 模式 400、离线 fixture 同步落库/幂等/不写账本/不覆盖 Mock、冷却 429、API 手动同步、部分失败审计）。

### Stage 3 前端数据源标识与同步交互
- `frontend/src/lib/api.ts`：新增 `fetchDataSource`、`triggerSyncNow` 与 `DataSourceResponse/SyncRunOut/SyncNowResponse` 类型。
- `frontend/src/lib/data-source.ts`：纯函数 `dataSourceBadgeMeta`（Mock 离线数据 / AKShare 实盘研究，异常转琥珀色）、`syncStatusLabel`、`syncRemainingSeconds`（冷却倒计时）。
- 新增 `frontend/src/components/DataSourceBanner.tsx`：展示徽章、最近同步时间/状态/写入条数、部分失败温和告警；AKShare 模式提供「立即同步」按钮（loading、冷却倒计时禁用、错误提示、成功后回调刷新页面数据）；Mock 模式隐藏按钮。
- `Nav` 顶栏徽章改为动态读取 `/system/data-source`：`Mock 离线数据` 或 `AKShare 实盘研究 · MM-DD HH:mm`，失败/部分失败追加 `⚠` 与 title 提示。
- 市场总览 `/`、策略回测 `/backtest`（compact）、系统页 `/system` 接入数据源横幅；回测页标识同步更新为 `Simulation / Mock 离线数据 | AKShare 实盘研究`。
- 测试：新增 `data-source.test.ts`（4 例）与 `data-source-banner.test.tsx`（4 例：Mock 无按钮、AKShare 同步触发、冷却禁用+部分失败告警、后端错误展示）；更新 `provider-badge.test.tsx` 与 `backtest-page.test.tsx` 文案断言；共 **48 passed / 14 文件**。

## 2. 测试与验证结果（实际执行）
| 检查 | 命令 | 结果 |
|------|------|------|
| Ruff | `ruff check app tests` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 52 source files |
| Alembic | `0008_market_sync_runs` 升降级（PG16） | 升级建表/索引，降级删除，往返通过 |
| 后端测试 | `pytest -q`（全新临时 schema，PG16，无外网） | **全部通过（103 passed / 0 skipped）** |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npx vitest run` | **48 passed（14 文件）** |
| 前端 build | `npm run build` | 成功（10 路由） |

## 3. 已知局限 / 风险
- AKShare 数据授权仍按 §5 边界：仅个人研究/非商用；上线启用前需用户再次确认目标站点条款与频率限制。
- 默认同步标的仅为**自选股 + 配置指数**，不做全市场抓取（避免高频抓取与封禁风险）；自选股为空时只同步指数。
- 默认 `AKSHARE_ADJUST=none`（映射 AKShare `""`）以便现有前端/回测读取 `adjust_type=none`；若改为 `qfq/hfq`，写入口径为对应 `adjust_type`，前端查询需同步指定该口径。
- `raw_market_data` 当前按标的保留首条原始快照（幂等、不重复），未逐日留存原始 payload；标准化 `market_bars` 已按日幂等写入。
- 增量窗口仅回看 3 天重叠，不自动修复更早历史缺口；如需更早数据可清空该标的 akshare 行后以更大 `AKSHARE_SYNC_LOOKBACK_DAYS` 重跑（需用户确认）。
- 定时同步依赖 `SCHEDULER_ENABLED=true` 且单实例运行（`uvicorn` 单 worker）；多实例部署时由 leader 锁拒绝第二调度器。
- 未做 Playwright E2E；未 push/未部署/未打 tag（遵守 R7）。

## 4. 下一步建议（待用户批准）
1. 审批线上启用：服务器 `.env.production` 设置 `INSTALL_AKSHARE=true` / `MARKET_DATA_PROVIDER=akshare` / `AKSHARE_SYNC_ENABLED=true` / `SCHEDULER_ENABLED=true`，重建 backend 并观察 `market_sync_runs` 与日志。
2. 若需更完整历史：评估按标的批量回填策略（控制频率、失败重试与幂等审计）。
3. 后续可评估：同步失败告警联动站内提醒、数据源切换后的回测口径提示、前端同步明细页。
