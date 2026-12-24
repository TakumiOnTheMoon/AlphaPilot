# Phase L 完成报告（真实行情运营化：受控历史回填、同步失败告警与风险调整回测）

- **日期**：2026-12-24
- **授权**：Phase L（仅 AKShare 个人研究/非商用；CI 与默认 `pytest -q` 继续锁死 Mock、零外网请求、零 skipped；无券商接口、不写 `ledger_transactions`、不改 `docs/decisions/` 历史 ADR）。
- **状态**：**已实现并通过本地完整质量门禁**（ruff / mypy / Alembic 0008 升降级 / pytest 全量含 PG 集成 / 前端 typecheck + Vitest + build）；按用户要求**未 push、未打 `deploy-v0.4.0` tag**，等待确认后发布。
- **迁移**：无新迁移（复用 `0008_market_sync_runs` 与 Phase E `alert_events` 模型）。

## 1. 交付范围

### Stage 1 受控历史回填与同步明细页

#### 1.1 后端同步任务（`backend/app/worker/market_sync.py`）
- `validate_backfill_range(start_date, end_date)`：`start_date <= end_date`、`end_date <= 今天（Asia/Shanghai）`、单次跨度 `<= MAX_BACKFILL_SPAN_DAYS=365` 天。
- `resolve_backfill_targets(session, security_codes)`：支持 `CODE.EXCHANGE`（`600519.SH`）或 6 位代码；空/省略时回退 `_sync_targets`（自选股中的股票 + `AKSHARE_SYNC_INDICES` 核心指数）；未知/非法标的记录为目标级错误；配置内指数缺失时自动建立 `security_type=index` 主数据。
- `run_akshare_market_sync(...)` 扩展 `security_codes` / `start_date` / `end_date`：
  - `trigger="backfill"` 必须提供合法日期范围，其他触发方式保持增量回看；
  - 复用 `AKShareProvider` 节流（`AKSHARE_REQUEST_INTERVAL_SEC`）、退避重试、`run_job`（超时/状态/job_runs）；
  - 新增进程内单实例互斥锁 `_SYNC_EXECUTION_LOCK`（scheduler + API 同进程防并发爆抓），并发请求返回 `skipped` 并映射为 API `409 sync_duplicate`；
  - 回填任务超时由新增 `AKSHARE_BACKFILL_TIMEOUT_SECONDS`（默认 300 秒）控制；日常同步沿用 `AKSHARE_SYNC_TIMEOUT_SECONDS`；
  - 写入 `raw_market_data` + `market_bars(source=akshare)`，不覆盖 Mock 种子数据；同日同标的冲突双向标记 `is_conflict`；重复历史区间幂等（已有 akshare 日线不重复写入）；
  - 每次执行写入 `market_sync_runs`（`trigger="backfill"`，`targets_count`/`bars_written`/`errors`/`duration_ms`/`job_run_id`）。
- **同步失败/部分失败站内告警**（复用 Phase E `alert_events`）：
  - `_notify_sync_failure_if_needed` 在 `status in {failed, partial}` 时写入 `AlertEvent`：`rule_id=None`、`rule_name="行情同步异常"`、`channel="in_app"`、`is_read=False`、`idempotency_key="market-sync:{run_id}:{status}"`、`evidence_refs` 指向 `market_sync_runs`；
  - 恢复 `success` 不删除历史通知，也不自动生成成功通知；通知由用户手动标为已读。

#### 1.2 后端 API 与配置
- `backend/app/api/system_sync.py`：
  - `POST /api/v1/system/backfill`：Mock → `400 mock_mode`；依赖不可用 → `400 akshare_unavailable`；日期不合法/超跨度 → `422 validation_error`；返回 `SyncNowResponse`（message + sync 审计记录）；
  - `GET /api/v1/system/sync-runs?limit=&offset=`：按 ID 倒序分页返回 `market_sync_runs`（`items/total/limit/offset`）。
- `backend/app/api/system_sync_schemas.py`：新增 `BackfillRequest`（`security_codes` 最多 50 个、必填 `start_date/end_date`）、`SyncRunListResponse`。
- `backend/app/core/config.py`：新增 `akshare_backfill_timeout_seconds=300.0`、`backtest_risk_free_rate=0.02`（0–0.2 校验）。
- 环境模板与 compose：`.env.example`、`backend/.env.example`、`.env.production.example`、`docker-compose.prod.yml` 增补 `AKSHARE_BACKFILL_TIMEOUT_SECONDS` 与 `BACKTEST_RISK_FREE_RATE` 透传（默认值不改变现有线上配置）。

#### 1.3 前端 `/system` 增强
- `frontend/src/lib/api.ts`：新增 `triggerBackfill`、`fetchSyncRuns`、`BackfillPayload`、`SyncRunListResponse` 等类型。
- `frontend/src/lib/backfill-form.ts`：纯函数表单初始值（默认近 90 天）、必填/顺序/不晚于今天/365 天跨度/最多 50 标的校验、payload 构造、耗时格式化。
- 新增 `frontend/src/components/SystemSyncPanel.tsx`：受控回填表单（起止日期、可选标的多选、仅 AKShare 可提交、防连点、错误展示）；同步审计日志表格（状态徽章、耗时、目标/写入条数、错误 `<details>` 展开、上一页/下一页分页）。
- `frontend/src/components/DataSourceBanner.tsx` 支持 `refreshKey` 外部刷新；`frontend/src/app/system/page.tsx` 接入面板，回填后刷新数据健康与数据源横幅。
- 测试：新增 `backfill-form.test.ts`（3 例）与 `system-sync-panel.test.tsx`（2 例：Mock 禁用 + 审计、AKShare 回填提交）。

### Stage 2 风险调整排序与参数敏感性热力图

#### 2.1 后端 `app/domain/backtest.py`
- 新增 `DEFAULT_RISK_FREE_RATE=0.02`、`GridSortBy` 白名单（`in_sample_total_return` / `in_sample_sharpe` / `in_sample_calmar`）。
- `BacktestMetrics` 增加 `sharpe_ratio`、`calmar_ratio`、`risk_free_rate`；`BacktestResult` / `GridSearchResult` 暴露 `risk_free_rate`。
- 纯函数 `compute_sharpe_ratio`（日简单收益率、样本标准差、252 交易日年化，超额收益扣除 `risk_free_rate/252`；样本不足或波动为 0 时返回 0）与 `compute_calmar_ratio`（年化收益 / 最大回撤绝对值；无回撤返回 0）。
- `run_backtest(..., risk_free_rate=...)` 与 `run_parameter_grid(..., risk_free_rate=..., sort_by=...)`；IS/OOS 指标均按同一无风险利率计算。
- `run_parameter_grid` 排序严格仅依据 `in_sample_metrics`（白名单校验，非法 `sort_by` 抛 `ValueError`；默认 `in_sample_total_return`，tie-break 使用其他 IS 指标与参数元组），**绝不按 OOS 选参**。
- `backend/app/api/backtest_schemas.py` / `backtest.py`：`BacktestRunCreate`、`GridSearchRequest` 增加可选 `risk_free_rate`（默认取 `BACKTEST_RISK_FREE_RATE=0.02`）；`GridSearchRequest` 增加 `sort_by: GridSortBy`；`GridSearchResponse` 返回 `sort_by`/`risk_free_rate`；`metrics` 字典自动包含新字段。

#### 2.2 前端 `/backtest` 增强
- `frontend/src/lib/backtest-form.ts`：网格表单新增 `sort_by`（默认 `in_sample_total_return`），校验白名单并写入 `buildGridSearchPayload`。
- `frontend/src/app/backtest/page.tsx`：主结果与 IS/OOS 展示夏普/卡玛；网格表新增 IS 夏普/卡玛列；新增「排序依据（仅样本内）」下拉（总收益/夏普/卡玛）；网格结果下渲染热力图。
- 新增原生 SVG 组件 `frontend/src/components/GridHeatmap.tsx`（零新增依赖）：`buildHeatmapMatrix` 汇总 `fast_window × slow_window`；IS/OOS 双视图面板渲染总收益热力图（颜色按正负与绝对值强度渐变，缺失组合显示 `--`，附 `title` 提示）；非 `MA_CROSS` 策略展示提示文案。
- 测试：新增 `grid-heatmap.test.tsx`（2 例：双视图/矩阵/缺失组合、非 MA_CROSS 提示）；更新 `backtest-form.test.ts`（sort_by 校验与 payload）与 `backtest-page.test.tsx`（排序切换、IS/OOS 热力图、夏普/卡玛展示）；共 **55 passed / 17 文件**。

## 2. 验证结果（实际执行）

| 检查 | 命令 / 范围 | 结果 |
|------|-------------|------|
| Ruff lint/format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 79 files already formatted |
| Mypy | `mypy app` | Success: no issues found in 52 source files |
| Alembic | 临时 PG16 schema：`upgrade head → downgrade -1 → upgrade head` | 0008 升级/降级/升级通过 |
| 后端测试 | `pytest -q`（PostgreSQL 临时 schema，无外网） | **115 passed / 0 skipped** |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test -- --run` | **55 passed（17 文件）** |
| 前端 build | `npm run build` | 成功（10 路由） |

## 3. 已知局限 / 风险
- 历史回填单次最多 365 天且 `end_date` 不晚于今天；更早历史需分段多次回填（受 `AKSHARE_REQUEST_INTERVAL_SEC` 节流与单实例锁约束，不会并发爆抓）。
- 单实例互斥锁为进程内锁 + `run_job` 幂等键 + scheduler leader 锁组合；若未来横向扩展多后端实例，需增加数据库级分布式锁（当前单机 Compose 部署无此问题）。
- 同步失败通知仅落站内 `alert_events` 与日志，不发送 SMTP/Telegram/Webhook 外部推送；`partial` 也会通知一次，由用户按审计日志核验。
- 夏普比率按日简单收益率与样本标准差计算，样本不足 2 个日收益或波动为 0 时返回 0；卡玛在最大回撤为 0 时返回 0；结果仅供参考，不构成收益承诺。
- 热力图轴仅包含已评估通过（未过滤）的参数组合；被非法组合过滤的格点若不在任一评估行轴中则不会显示；`MOMENTUM` 暂不渲染热力图。
- 回填与同步按现有设计把网络调用放在同一 DB 事务内；极长任务仍可能占用连接，已通过 365 天跨度上限与 300 秒任务超时配置约束。
- 本阶段未 push、未打部署 tag；线上仍运行 `deploy-v0.3.0/v0.3.1` 已验证配置，等待用户确认后发布 `deploy-v0.4.0`。

## 4. 下一步建议
1. 用户确认后 push 分支并发布 `deploy-v0.4.0`（无新迁移，部署后验证 `/system` 回填与审计表、`sync-runs` 接口、`/backtest` 热力图与夏普/卡玛展示）。
2. 可选：接入 BaoStock 作为免费双源兜底（需先按 `docs/data-sources.md` 核实授权/频率/覆盖并保持多源冲突不覆盖规则）。
3. 可选：券商 CSV 流水导入（人工导出导入账本，仍不接券商接口、不自动交易）。
