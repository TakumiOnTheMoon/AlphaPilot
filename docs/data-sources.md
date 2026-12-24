# 数据源评估（Data Sources）

> 规范优先级：AGENTS.md > README.md > docs/。
> **红线 R6：不得默认任何第三方数据源免费、稳定或允许商业使用。**
> 接入前须核实授权、频率限制、延迟、复权口径与历史覆盖范围。本文件为**调研计划初版**，
> 具体候选、结论与授权证据在 Phase 2 前补充。

## 1. 评估维度（每候选须逐项核实）

| 维度 | 说明 | 状态 |
|------|------|------|
| 覆盖范围 | 是否覆盖 A 股全市场 | ⬜ 待核实 |
| 实时/延迟 | 实时 / 15min 延迟 / 收盘快照 | ⬜ 待核实 |
| 历史行情覆盖 | K 线起始时间与完整度 | ⬜ 待核实 |
| 财务完整度 | 营收/利润/现金流/指标完整度 | ⬜ 待核实 |
| 公告与新闻 | 覆盖度与延迟 | ⬜ 待核实 |
| 复权支持 | 前/后复权、除权除息处理 | ⬜ 待核实 |
| 限额/稳定性/成本 | QPS、日限额、可用率、是否付费 | ⬜ 待核实 |
| 授权协议 | 是否允许个人使用/存储/展示/再分发 | ⬜ 待核实 |
| 维护活跃度 | 社区/维护状态 | ⬜ 待核实 |

## 2. 候选类别

- **公开行情/数据接口**：须核实授权、频率、延迟、稳定性、是否允许存储/再分发。
- **商业数据服务**：须评估成本与授权；**引入前须用户确认，不得擅自引入付费依赖**。
- **成熟开源项目的数据获取方式**：**不得默认其合法、稳定或适合生产环境**。

## 3. 准入原则

1. 至少一个候选通过上表全部核实项，方可作为 Phase 2 的默认 Adapter。
2. 未核实前不得接入生产；不得在界面伪造缺失数据。
3. 数据源故障时显示最后更新时间与状态，而非展示伪造数据（R3）。
4. 所有采集保留来源、采集时间、数据质量状态与复权口径。

## 4. 待用户决策

- 数据源选择与授权确认。
- 是否允许引入付费数据服务（成本/合规需用户确认）。

## 5. AKShare 核实结论与风险边界（Phase F，2026-12-23）

> 结论：**AKShare 仅作为可选的个人研究/学习用适配器（非商用、非默认源）**。
> 软件许可证 ≠ 数据授权；未获得商业授权前，不得用于对外服务或再分发数据。

| 维度 | 核实结论 | 依据 / 说明 |
|------|----------|-------------|
| 库来源与许可 | `https://github.com/akfamily/akshare`，MIT（库代码） | `docs/research/PROJECTS/AKSHARE_REVIEW.md`、`docs/research/LICENSE_AND_DEPENDENCY_AUDIT.md`（GitHub API 实测） |
| 数据实际来源 | 聚合多家公开财经站点/接口，字段与可用性与目标站点强耦合 | 公开站点各自的 ToS、频率限制与版权条款**未逐一获得商用授权** |
| 使用边界 | **仅限个人研究/学习/非商用**；禁止再分发、禁止公开服务、禁止自动化高频抓取 | 红线 R6；AKShare 项目文档与公开源条款均以个人研究为主 |
| 延迟 / 复权 / 覆盖 | 日线通常为收盘后快照；不同接口复权口径（`none`/`qfq`/`hfq`）与历史覆盖随源变化，需逐标的校验 | 适配器默认仅请求 `none` 复权，并保留 `source_version` 与 `disclosed_at` |
| 限流与反爬 | 客户端默认 QPS ≤ 5（由 `PROVIDER_RATE_LIMIT_PER_SECOND` 控制），有限重试 + 超时预算；触发限流即退避/降级 | ADR-0006 `ProviderInvoker`；避免高频请求导致目标站点封禁 |
| 故障降级 | 依赖未安装 / 网络超时 / 限流 / 字段异常 → 返回结构化 `ProviderError` 并记录日志，**不崩溃、不伪造数据**；保留既有 Mock 记录，自动以 Mock 为基线展示 | 红线 R3；多源冲突保留而不覆盖（ADR-0005） |
| 准入结论 | **可选启用（opt-in）**，默认 `MARKET_DATA_PROVIDER=mock`；UI 与 API 明确标注 `AKShare (Personal Research)` | 不得作为 CI/生产默认源；付费数据/券商接口一律不接入 |

### 使用约束
- 仅 `pip install -e ".[akshare]"` 后显式设置 `MARKET_DATA_PROVIDER=akshare` 才会加载 AKShare；核心依赖不含 `akshare`。
- `pytest -q` 与 CI 永远只走 Mock + 本地固定 fixture，不发起外网请求。
- 采集结果写入 `raw_market_data` 与 `market_bars` 时保留 `source="akshare"`、`source_version`、`revision`、`business_time`/`disclosed_at`/`captured_at`，经 `DataQualityValidator` 过滤；与 Mock 同日同标的共存时以 `is_conflict` 标记，不覆盖既有记录。

## 6. 线上启用步骤（Phase K，2026-12-23）

> 目标：在不破坏 Mock 默认基线的前提下，允许单用户**显式 opt-in** 启用 AKShare 个人研究日线同步
> （手动 + 每日收盘后定时）。所有开关默认关闭；未启用时系统行为与 Phase J 完全一致。

### 6.1 双开关（缺一不生效）
1. 构建镜像时安装可选依赖：`INSTALL_AKSHARE=true`（`backend/Dockerfile` 构建参数）。
2. 运行时环境变量：
   - `MARKET_DATA_PROVIDER=akshare`
   - `AKSHARE_SYNC_ENABLED=true`（仅控制**定时**同步注册；手动同步仍要求 provider=akshare 且依赖已安装）
   - `SCHEDULER_ENABLED=true`（APScheduler 单调度器；否则只支持 `/system/sync-now` 手动同步）

推荐 `.env.production` 追加（脱敏示例见 `.env.production.example`）：
```bash
INSTALL_AKSHARE=true
MARKET_DATA_PROVIDER=akshare
AKSHARE_SYNC_ENABLED=true
SCHEDULER_ENABLED=true
AKSHARE_SYNC_CRON=30 16 * * 1-5            # 默认工作日 16:30 Asia/Shanghai（收盘后）
AKSHARE_REQUEST_INTERVAL_SEC=2.0           # 请求最小间隔（反爬/限流，默认 2 秒）
AKSHARE_ADJUST=none                        # none→AKShare ""；可选 qfq / hfq（须与前端查询口径一致）
AKSHARE_SYNC_LOOKBACK_DAYS=30              # 无历史时的首次回看窗口
AKSHARE_SYNC_COOLDOWN_SEC=60               # 手动同步冷却秒数（防重复点击）
AKSHARE_SYNC_INDICES=000001.SH,000300.SH,399006.SZ
```
然后重建后端：`docker compose -p alphapilot -f docker-compose.prod.yml up -d --build backend`。

### 6.2 同步范围与行为
- 标的：**默认自选股中的股票**（`watchlist_items` ∩ `security_master.security_type=stock`）+ `AKSHARE_SYNC_INDICES` 配置的核心指数（自动创建 `security_type=index` 主数据，不改动已有 Mock 标的）。
- 增量：按 `(security_id, source=akshare, adjust_type)` 取已有最大交易日，回看 3 天重叠补齐缺口，并受 `AKSHARE_SYNC_LOOKBACK_DAYS` 下限约束。
- 写入：`raw_market_data` + `market_bars`（`source=akshare`），沿用 ADR-0004 时间语义（`disclosed_at` 保守取交易日 17:00 Asia/Shanghai）与 ADR-0005 多源冲突规则（同日同标的与 Mock 冲突时双向标记 `is_conflict`，**绝不覆盖 Mock 种子数据**）。
- 审计：每次手动/定时执行写入 `market_sync_runs`（`trigger`、`status=success|partial|failed|skipped`、`duration_ms`、`targets_count`、`bars_written`、`errors` JSON、`job_run_id` 关联 `job_runs`）。
- 边界：**绝不写 `ledger_transactions`、绝不接券商/自动交易**；失败仅记录结构化错误并按标的隔离（部分失败 `partial`）。

### 6.3 手动同步与状态接口
- `GET /api/v1/system/data-source`：返回 provider/是否 Mock、依赖是否安装、health、定时与冷却配置、`last_sync` 摘要。
- `POST /api/v1/system/sync-now`：
  - Mock 模式 → `400 mock_mode`；
  - 依赖缺失/不可用 → `400 akshare_unavailable`；
  - 冷却期内 → `429 sync_cooldown`（message 含剩余秒数）；
  - 并发重复 → `409 sync_duplicate`；
  - 成功 → `200`，返回本次 `sync`（含 `status`/`bars_written`/`errors`）与提示。
- 前端：顶栏徽章（`Mock 离线数据` / `AKShare 实盘研究 · 最近同步时间`，异常时 `⚠`）、市场总览/回测页/系统页数据源横幅与「立即同步」按钮（含 loading 与冷却倒计时）、部分失败温和告警。

### 6.4 回滚到 Mock
将 `MARKET_DATA_PROVIDER=mock`、`AKSHARE_SYNC_ENABLED=false`（可保留 `SCHEDULER_ENABLED` 原状）并重启后端即可；已写入的 `source=akshare` 记录保留为审计事实且不覆盖 Mock，如需彻底回退可由用户手动清理（须经确认，不在自动流程中执行）。

### 6.5 验证命令（本地/离线）
```bash
cd backend
.venv/bin/ruff check app tests && .venv/bin/mypy app
# 全量测试要求 PostgreSQL；CI 使用全新库，本地可用临时 schema 隔离
.venv/bin/pytest -q
cd ../frontend && npm run typecheck && npm run test && npm run build
```

## 7. 受控历史回填与同步异常告警（Phase L，2026-12-24）

> 目标：在保持默认 Mock 基线与低频合规前提下，提供受控历史日线回填、同步审计日志与失败联动站内提醒。
> 仅 `MARKET_DATA_PROVIDER=akshare` 可用；仍仅限个人研究/非商用。

### 7.1 历史回填 API
- `POST /api/v1/system/backfill`：
  - Mock 模式 → `400 mock_mode`；AKShare 依赖不可用 → `400 akshare_unavailable`；
  - 请求体：`security_codes`（可选，最多 50 个，格式 `CODE.EXCHANGE` 如 `600519.SH`；省略/空则默认**自选股中的股票 + `AKSHARE_SYNC_INDICES` 核心指数**）、`start_date`、`end_date`；
  - 校验（`422 validation_error`）：`start_date <= end_date`、`end_date <= 今天（Asia/Shanghai）`、单次跨度 `<= 365` 天；
  - 复用 `AKShareProvider` 的 `AKSHARE_REQUEST_INTERVAL_SEC` 节流、重试退避、进程内单实例互斥锁与 `run_job` 幂等记录；任务超时由 `AKSHARE_BACKFILL_TIMEOUT_SECONDS`（默认 300 秒）约束；
  - 写入 `raw_market_data` / `market_bars(source=akshare)`，不覆盖 Mock 种子数据，冲突仅双向标记 `is_conflict`；重复相同区间幂等（已存在 akshare 日线不重复写入）；
  - 每次回填写入 `market_sync_runs`（`trigger="backfill"`）并关联 `job_runs`。
- `GET /api/v1/system/sync-runs?limit=&offset=`：分页返回同步/回填历史（触发方式、状态、耗时、目标数、写入条数、错误摘要），按 ID 倒序。

### 7.2 同步失败/部分失败站内提醒
- 当同步或回填结果为 `failed` / `partial` 时，自动写入一条 `alert_events` 站内通知（复用 Phase E 通知模型）：
  - `rule_id=NULL`、`rule_name="行情同步异常"`、`channel="in_app"`、`is_read=false`；
  - `idempotency_key="market-sync:{sync_run_id}:{status}"`，`evidence_refs` 指向对应 `market_sync_runs` 记录；
  - 后续同步恢复 `success` 不会删除历史通知，也不自动生成成功通知；历史通知由用户手动标为已读。
- 前端：`/system` 新增「历史数据回填（受控）」表单（起止日期、可选标的多选、仅 AKShare 可提交、防连点与前端跨度校验）与「同步审计日志」表格（状态徽章、耗时、错误详情展开、分页）。

### 7.3 风险调整回测（同阶段）
- `BacktestMetrics` 增加 `sharpe_ratio`、`calmar_ratio`、`risk_free_rate`；夏普按日收益率年化（默认无风险利率 `BACKTEST_RISK_FREE_RATE=0.02`，支持请求参数 `risk_free_rate` 覆盖），卡玛为年化收益 / 最大回撤绝对值；
- 参数网格 `sort_by` 白名单：`in_sample_total_return` / `in_sample_sharpe` / `in_sample_calmar`，仍严格仅按 IS 指标排序、绝不按 OOS 选参；
- 前端 `/backtest` 增加「排序依据（仅样本内）」下拉与原生 SVG `GridHeatmap`（MA_CROSS 的 IS/OOS 双视图参数敏感性热力图）。


## 8. BaoStock 免费备源（Phase N，2026-12-24；opt-in 默认关闭）

> 目标：为 AKShare 主源提供免费备源，仅在主源某标的失败且显式配置时触发；默认完全关闭，
> CI / 常规 `pytest -q` 永不安装、永不发起外网请求。

### 8.1 启用方式（三处显式开启，缺一不生效）
1. 安装可选依赖：`pip install -e ".[baostock]"`（Docker 构建参数 `INSTALL_BAOSTOCK=true`）；
2. 环境变量 `MARKET_DATA_FALLBACK_PROVIDER=baostock`（默认 `none`）；
3. 主源仍为 `MARKET_DATA_PROVIDER=akshare`（备源只在主源同步任务内被调用）。

### 8.2 行为与边界
- `backend/app/providers/baostock_provider.py` 实现统一 `MarketDataProvider` 契约：
  日线 `get_daily_bars`、核心指数 `get_index_daily_bars`、`list_instruments`、`trading_days`、
  `health_check`（仅本地能力检查，不发网络请求）；
- 复权口径映射：`none → adjustflag 3`、`qfq → 2`、`hfq → 1`；保守 `disclosed_at`（交易日 17:00 Asia/Shanghai）；
- 复用 `ProviderInvoker`（超时/重试/限流）与 `BAOSTOCK_REQUEST_INTERVAL_SEC` 节流（默认 1.0 秒）；
- 错误标准化为 `ProviderTimeoutError / ProviderRateLimitedError / ProviderAccessDeniedError / ProviderError`；
- 同步降级：`app/worker/market_sync.py` 在**主源某标的异常**时，若 `MARKET_DATA_FALLBACK_PROVIDER=baostock`
  则用 `BaoStockProvider` 重试同一窗口；写入 `raw_market_data` / `market_bars(source="baostock")`，
  按 ADR-0005 与既有来源双向标记 `is_conflict`，**绝不覆盖 Mock 或主源数据**；
- 备源也失败时，同步审计 `market_sync_runs.errors` 记录组合错误（`主源失败: ...; 备源(baostock)失败: ...`）；
- 仍仅限个人研究/学习/非商用，不得对外提供服务或再分发。

### 8.3 验证命令（离线）
```powershell
cd backend
.venv\Scripts\pytest.exe tests/test_baostock_provider.py -q          # DB-free 适配器单测
.venv\Scripts\pytest.exe tests/test_pg_phase_n.py -q                 # 双源降级 PG 集成（需 PostgreSQL）
```


