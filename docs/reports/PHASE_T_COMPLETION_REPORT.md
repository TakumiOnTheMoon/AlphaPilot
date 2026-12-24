# Phase T 完成报告（盘后自动同步流水线 + 双模式实时报价系统）

> 日期：2026-12-24
> 基线：`4413216`（Phase S / `deploy-v0.10.0`，迁移 `0016_watchlist_tags`）
> 状态：**本地完成并全量门禁通过；未 push、未打 deploy tag，等待验收**

---

## 1. 交付范围

| Stage | 内容 | 关键提交 |
|-------|------|----------|
| Stage 1 | `AUTO_SYNC_*` 配置、迁移 `0017_sync_job_runs`、`services/auto_sync.py`（Advisory Lock + 链式编排 + 指数退避重试）、`sync-status`/`auto-sync/run` 与 `/system/sync-now` 兼容分发 | `2c3bede` |
| Stage 2 | `REALTIME_QUOTES_*` 配置、`services/quote_sources.py`（腾讯主/新浪备解析 + 交易时段 + 3 次失败降级）、`services/realtime_quotes.py`（内存缓存 + SSE 广播 + direct 轮询）、quotes API、Mock 模拟报价、`scripts/quote_pusher.py` | `34f397c` |
| Stage 3 | `useRealtimeQuotes` Hook、`/watchlist` 与个股详情实时价/涨跌闪烁、顶栏状态圆点、`/system` 自动同步与实时报价卡片 | `d6bd4d2` |
| Stage 4 | `.env.example` / `README.md` / `HANDOFF_CONTEXT.md` / 本报告；DB-free + PG 集成 + Vitest 测试与全量门禁 | 本次文档提交 |

**红线遵守**：`AUTO_SYNC_ENABLED` 默认 `false`、`REALTIME_QUOTES_MODE` 默认 `disabled`；CI/`pytest -q` 保持 Mock Provider 零外网；无 Redis/Celery/Kafka 等重依赖；`X-Ingest-Token` 使用 `hmac.compare_digest`；未提交真实 `.env`/密钥；未新增券商交易或账本写入；`scripts/quote_pusher.py` 仅编写并语法自检，未部署任何外部设备；未收口/修改登录认证。

---

## 2. Stage 1：盘后自动同步流水线

- **配置**：`AUTO_SYNC_ENABLED=false`、`AUTO_SYNC_TIMEZONE=Asia/Shanghai`、`AUTO_SYNC_CRON_HOUR=15`、`AUTO_SYNC_CRON_MINUTE=35`、`AUTO_SYNC_RETRY_MAX=2`。
- **迁移 `0017_sync_job_runs.py`**：`sync_job_runs` 表（`job_name`、`trigger_type`、`status`、`started_at`、`finished_at`、`duration_ms`、`records_added`、`records_updated`、`error_message`、`details_json` + `created_at/updated_at`）与索引；`0017↔0016` 可逆升降级。
- **编排服务 `services/auto_sync.py`**：
  - `run_daily_sync_pipeline(trigger_type, ...)`：专用连接持有 `pg_try_advisory_lock(728391045127)` 防并发/多实例重入；链式执行 **增量日 K 同步（Mock 下 `skipped_mock`，真实 AKShare 启用时调用增量同步）→ 告警规则评估 → 每日复盘简报生成**；
  - 失败按 `AUTO_SYNC_RETRY_MAX` 做指数退避重试；最终异常落库 `status=failed` + `error_message`，不拖垮主进程；锁未获取记 `status=skipped`；
  - 仅当 `AUTO_SYNC_ENABLED=true` 时注册 APScheduler `CronTrigger(day_of_week=mon-fri, hour/minute, timezone)`；`scheduler_enabled or auto_sync_enabled` 时启动单实例边界并优雅 shutdown。
- **API**：
  - `GET /api/v1/system/sync-status`：`enabled`、`timezone`、`cron`、`retry_max`、`next_run_at`、`last_status`、`realtime_quotes_mode`、最近 20 条历史；
  - `POST /api/v1/system/auto-sync/run`：始终可手动一键补跑，共用同一 advisory lock 与 `sync_job_runs`；
  - `POST /api/v1/system/sync-now`：`AUTO_SYNC_ENABLED=true` 时分发至同一流水线；默认关闭时保持既有 AKShare 手动同步语义（既有 Phase K 测试兼容）。

---

## 3. Stage 2：双模式实时报价引擎

- **配置**：`REALTIME_QUOTES_MODE=disabled|direct|ingest`（默认 `disabled`）、`REALTIME_POLL_INTERVAL_SECONDS=5`、`QUOTES_INGEST_TOKEN=""`。
- **`services/quote_sources.py`**（仅标准库）：
  - 腾讯批量文本 `v_sh600000="..."` 解析 + 新浪批量文本 `var hq_str_..."` 解析（支持股票与指数布局）；
  - 标的规范化（`600000`/`600000.SH`/`sh600000` → `CODE.EXCHANGE`）；
  - 交易时段 `Asia/Shanghai` 工作日 `09:15–11:30`、`13:00–15:05`；
  - `QuoteSourceManager`：腾讯主、新浪备；腾讯连续失败 3 次自动降级新浪，并保留备源失败回切主源逻辑。
- **`services/realtime_quotes.py`**：
  - `LatestQuoteStore` 内存缓存（`symbol/price/change_pct/volume/timestamp/source/name`），线程安全 RLock + asyncio 订阅广播，**不写 PostgreSQL**；
  - `direct` 模式 lifespan 启动后台异步轮询任务（`asyncio.to_thread` 执行请求、支持取消/优雅关闭）；Mock Provider 新增确定性 `get_simulated_quotes`（零外网）；
  - `quote_event_stream`：SSE `snapshot` 初始快照 + `quote` 实时增量 + 15s keep-alive；客户端断开 `finally` 取消订阅；
  - `verify_ingest_token`：`hmac.compare_digest` 恒定时间校验。
- **API**：
  - `POST /api/v1/market/quotes/ingest`：仅 `ingest` 模式启用；Token 未配置 503、缺失/错误 403；批量写缓存并广播；
  - `GET /api/v1/market/quotes/latest?symbols=...`：首屏快照/降级兜底；
  - `GET /api/v1/market/quotes/stream?symbols=...`：`text/event-stream`（`disabled` 返回 404 `realtime_disabled`）。
- **独立脚本 `scripts/quote_pusher.py`**：零第三方依赖，支持 `TARGET_URL` / `INGEST_TOKEN` / `SYMBOLS` / `INTERVAL_SECONDS`；自带交易时段休眠与腾讯→新浪主备切换；仅完成文件与 `py_compile` 语法自检，未部署。

---

## 4. Stage 3：前端接入与 `/system` 调度卡片

- `frontend/src/hooks/useRealtimeQuotes.ts`：先取 `/market/quotes/latest` 判定 mode，再以 `EventSource` 订阅 `/market/quotes/stream`；解析 `snapshot/quote`，价格变化输出 `up/down` 闪烁并 700ms 后清除；模式关闭/连接失败/无 `EventSource` 时平滑回退（不报错刷屏）；卸载关闭 EventSource 并清理定时器。
- `/watchlist`：接入实时价与涨跌幅，变化时以 `.quote-flash-up`（柔红）/`.quote-flash-down`（翡翠绿）短暂闪烁；保留最新日 K 收盘兜底。
- `/securities/[securityId]`：最新价与涨跌幅接入实时报价与闪烁；`data-testid="realtime-detail-price|change"`。
- `Nav` 顶栏：新增实时状态圆点 `realtime-status-dot`，显示 `实时 / 已休市 / 未启用`。
- `/system`：新增 `AutoSyncStatusCard`（自动同步启用态、cron、下次运行、实时报价模式中文标签 `直连（Direct）/推送（Ingest）/关闭`、「立即同步」按钮、最近 20 条 `sync_job_runs` 历史表）。

---

## 5. Stage 4：本地门禁实际结果

| 检查 | 实际结果 |
|------|----------|
| `ruff check app tests` | All checks passed |
| `ruff format --check app tests` | **148 files already formatted** |
| `mypy app` | Success: no issues found in **89 source files** |
| Alembic（全新 PG16 临时 schema） | `upgrade head` → `0017_sync_job_runs` → `downgrade -1`（回到 `0016_watchlist_tags`）→ `upgrade head` 通过 |
| `pytest -q -p no:warnings`（全新 PG16 临时 schema） | **307 passed / 0 skipped / 0 failed**（进度点 72×4+19=307，无 `s/F/E`） |
| `npm run typecheck` | 通过 |
| `npm run test` | **34 文件 / 133 项测试通过** |
| `npm run build` | 成功（13 路由 / 14 页面；`/system` 8.81 kB、`/watchlist` 4.99 kB） |
| `python3 -m py_compile scripts/quote_pusher.py` | 通过（未部署） |

- 新增后端测试：`test_auto_sync.py`（4）、`test_quote_sources.py`（6）、`test_realtime_quotes.py`（6）、`test_quotes_api.py`（2）、`test_pg_phase_t.py`（4）。
- 新增前端测试：`realtime-quotes.test.tsx`（3）、`auto-sync-card.test.tsx`（1）。

---

## 6. Git 提交记录（仅本地，未 push）

- `2c3bede` feat(phase-t): auto post-close sync pipeline (0017) with advisory lock and status APIs
- `34f397c` feat(phase-t): dual-mode realtime quotes (Tencent/Sina + ingest/SSE) and quote pusher
- `d6bd4d2` feat(phase-t): realtime quote hook, tick flashes, nav status dot and system auto-sync card
- `34a1782` docs(phase-t): auto-sync and dual-mode realtime quotes docs, report and indexes
- `559293a` fix(phase-t): hold advisory lock on dedicated connection and add PG integration tests

---

## 7. 待验收与后续

- 待用户验收后再执行 `git push origin main`、CI 全绿、再按需打发布 tag；本阶段未 push、未打 tag。
- 默认保持 Mock 离线安全配置：`AUTO_SYNC_ENABLED=false`、`REALTIME_QUOTES_MODE=disabled`（CI 零外网、无 skipped）。
- 线上启用参考 `README.md`「Phase T」章节；国内直连 `REALTIME_QUOTES_MODE=direct`，海外推送 `REALTIME_QUOTES_MODE=ingest` + `QUOTES_INGEST_TOKEN`，独立脚本按文档运行。
- 已知边界：direct 模式依赖外部腾讯/新浪接口可用性（仅个人研究/非商用）；SSE 订阅表为进程内内存态，多实例部署需外部广播（当前单后端实例语义）；`sync-now` 在 `AUTO_SYNC_ENABLED=true` 时切换为流水线语义，关闭时保持原 AKShare 行为。

