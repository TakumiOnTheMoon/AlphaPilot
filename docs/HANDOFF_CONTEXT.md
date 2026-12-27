# AlphaPilot 开发交接上下文（Handoff Context）

> **给下一个开发 Agent 的快速接手文档。** 规范优先级仍是：`AGENTS.md > README.md > docs/`；本文件只是导航与现况快照，**不替代**上述规范。
> 最后更新：2026-12-27；**当前发布基线：`deploy-v0.23.0`（代码 `4fd150d`，CI run `52101526769` 与 `Deploy (AlphaPilot)` run `52101862804` 双绿；迁移 head `0023_user_settings_center`）**。实测门禁：`ruff check/format` 285 文件、`mypy app` 145 文件、Alembic 单一 head `0023` 升降级往返通过、`pytest -p no:warnings` **680 passed / 0 skipped / 0 failed**、`tsc` 通过、Vitest **69 文件 / 210 项**、`next build` **16 app 路由（含 `/today` 与 `/settings`）+ `_not-found`**。`deploy-v0.22.0..deploy-v0.23.0` 交付 `v0.23.0`（`A22 / F30 / U22`）、`A23`（OpenAPI→TS 类型与 CI 漂移检查）、`S01`（Default Deny 游客权限收紧）与 `B05 / B05.1`（prod compose 补 `SETTINGS_ENCRYPTION_KEY` 与 6 个全局运维开关透传）。

## 当前代码基线（93e578d / S01）与新增能力总览

- **v0.16.0（`A08 / F11 / F12 / U09 / F13 / A09`）**：统一净值指标与回撤区间 helper（`domain/equity_metrics.py`）、Markdown 回测研究报告导出（`/backtest/report/export.md`）、组合风险归因（Top 3 回撤期 / 月度收益矩阵 / 加权贡献）、报告打印/归因 UI、零副作用每日巡检摘要预览（`/research/digest/preview`）与可选 Telegram 同步钩子（`AUTO_SYNC_ENABLED` + `WATCHLIST_DIGEST_TELEGRAM_ENABLED`，同日去重）。报告：`docs/reports/A08*`、`F11*`、`F12*`、`U09*`、`F13*`、`A09*`。
- **v0.17.0（`A10 / F14 / F15 / U10`）**：纯 Python 多因子截面评分引擎（6 因子、Z-Score ±3 截断 / Min-Max、缺失权重重归一化、硬过滤）、多因子评分卡 API（`/research/factors/score`，默认全自选池）、Top/Mid/Bottom 分组验证与防注入 CSV 导出、交互式「因子实验室」工作台（`/screener` Tab）。报告：`docs/reports/A10*`、`F14*`、`F15*`、`U10*`。
- **v0.18.0（`A11 / F16 / F17 / F18 / U11 / B03`）**：纯 Python 协方差线性收缩与 5 种权重求解器（含 capped simplex PGD）、多资产漂移再平衡回测（`/portfolio/backtest`）、滚动 Walk-Forward 样本外验证（`/portfolio/walk-forward`）、4 情景压力测试与 MD/CSV 导出、`/portfolio` 组合工作室（净值/回撤/权重/调仓台账/Walk-Forward/压力/导出）、前端 CI 测试竞态修复（`B03`）。报告：`docs/reports/A11*`、`F16*`、`F17*`、`F18*`、`U11*`、`B03*`。
- **v0.19.0（`A12 / F19 / F20 / U12` / `A13 / F21 / U13` / `A14 / F22 / U14` / `A15 / F23 / U15`）**：
  - 实盘持仓体检与再平衡交易单：纯函数调仓计划核心（偏离阈值/最小交易额/整手/现金安全）、`/portfolio/rebalance/plan`、防注入 CSV 导出、`/portfolio` 调仓计划 Tab。
  - `Trend × Volatility` 市场状态检测：4 状态分类与区间压缩、分状态归因、高波降仓对比 API（`/research/regime/analyze`）、Regime Ribbon 与市场环境徽章（`/portfolio`、`/backtest`）。
  - 跨资产相关性与真实风险平价：ERC 乘法/梯度求解、相关性矩阵与 MRC/RC 风险贡献拆解（`/portfolio/correlation-risk`）、热力矩阵与「资金权重 vs 风险贡献」双柱条。
  - 7 渠道统一推送中枢：Telegram / 飞书 / 钉钉 / 企业微信 / Discord / Slack / 通用 Webhook（纯标准库 `urllib`+HMAC，飞书/钉钉加签）、状态/测试/分发 API（`/notifications/channels|test|dispatch`）、同步钩子多渠道分发（保留同日去重）、`/diagnostics` 推送中心面板。
  - 报告：`docs/reports/A12*`–`A15*`、`F19*`–`F23*`、`U12*`–`U15*`；索引见 `docs/README.md`。
- **v0.20.0（`A16–A18 / F24–F26 / U16–U18 / B04`）**：4 类纯函数哨兵规则引擎（`domain/alert_rules_engine.py`）与零副作用 Dry-Run API（`POST /alerts/sentinel/evaluate`）+ 可选同步收尾钩子（`ALERT_RULES_AUTO_DISPATCH_ENABLED=false`）、二维参数高原扫描与 8 邻域稳健分（`domain/sensitivity_scanner.py`、`/portfolio/sensitivity` + CSV）、周/月报 Markdown 拼装器（`domain/report_builder.py`、`/reports/periodic/preview|export.md`）、前端 lint 脚本收敛（`B04`）。报告：`docs/reports/A16*`、`F24*`、`U16*`、`A17*`、`F25*`、`U17*`、`A18*`、`F26*`、`U18*`、`B04*`。
- **v0.21.0（`A19–A21 / F27–F29 / U19–U21`）**：纯 Python 线性代数（Gauss-Jordan 主元求逆 + 微正则化）与 Black-Litterman 绝对/相对观点后验（`domain/black_litterman.py`、`/portfolio/black-litterman`）、固定 seed 蒙特卡洛与 VaR/CVaR 尾部风险（`domain/monte_carlo.py`、`/portfolio/monte-carlo`）、平均秩 Spearman Rank IC 与 2~4 组合擂台（`domain/factor_engine.py`、`domain/portfolio_backtest.py`、`/portfolio/compare`、`/research/factors/ic`）。报告：`docs/reports/A19*`、`F27*`、`U19*`、`A20*`、`F28*`、`U20*`、`A21*`、`F29*`、`U21*`。
- **今日驾驶舱（`af74b60` / `/today`）**：零后端改动、零新迁移的前端聚合首页，`Promise.allSettled` 并行调用 F21（市场环境徽章 + 持续天数）、F19（偏离预警 & 今日 BUY/SELL 笔数，读取 `localStorage` 最近组合预设）、F22（风险集中度 Top 4 资金权重 vs `%RC` + 分散化比率）、F13（多头共振 ≥3 Top 5 + 快照变化 Top 3，复用 F23 一键推送）；卡片级降级、Deep Link、`tabular-nums`。**编号备注**：`af74b60` 沿用了 `U16` 标签（与 v0.20.0 哨兵规则视图重名，已在 `docs/reports/TODAY_COCKPIT_UI.md` 记录）。
- **v0.23.0（`A22 / F30 / U22`）**：唯一授权迁移 `0023_user_settings_center`（3 张用户级表），`SETTINGS_ENCRYPTION_KEY=""` 默认空 + HMAC-SHA256 认证流加密 + `****a3f9` 掩码；13 条配置中心 API（7 渠道、外部 API、5 类偏好、overview、非敏感导出）按 `user_id` 严格隔离；`/settings` 5 Tab 工作台与 `TodayCockpit`/`PortfolioStudioPanel`/`AlertRulesPanel` 后端偏好优先联动。报告：`docs/reports/A22*`、`F30*`、`U22*`、`V023*`。
- **A23（OpenAPI→TypeScript 契约链路）**：`backend/scripts/export_openapi.py` 离线确定性导出 `docs/openapi.json` → `npm run generate:types` 生成 `frontend/src/lib/openapi-types.ts`，CI 双向漂移检查。报告：`docs/reports/A23_OPENAPI_TYPES_CI.md`。
- **S01（游客权限 Default Deny）**：`AUTH_REQUIRED=true` 时 175 条路由仅 10 条公开白名单（极简存活探针 + 认证入口），其余 165 条强制 `require_auth`/`require_authenticated_user`，匿名统一 401；`test_auth_coverage.py` 白名单校验（新增未挂鉴权路由即 CI 失败）；前端 `useGuestLock` 游客态隐藏写/同步/配置入口并跳过私有请求。报告：`docs/reports/S01_GUEST_PERMISSION_HARDENING.md`。
- **默认基线与红线确认**：全部默认开关保持关闭——既有 9 项（`AUTH_REQUIRED=false`、`AUTO_SYNC_ENABLED=false`、`NOTIFY_TELEGRAM_ENABLED=false`、`REALTIME_QUOTES_MODE=disabled`、`ALERT_COOLDOWN_BACKEND=memory`、`REQUEST_LOG_SLOW_MS=0`、`AUTO_SYNC_QUALITY_AUDIT_ENABLED=false`、`RATE_LIMIT_ENABLED=false`、`WATCHLIST_DIGEST_TELEGRAM_ENABLED=false`）、7 大推送渠道（`NOTIFY_TELEGRAM_ENABLED`、`NOTIFY_FEISHU_ENABLED`、`NOTIFY_DINGTALK_ENABLED`、`NOTIFY_WECOM_ENABLED`、`NOTIFY_DISCORD_ENABLED`、`NOTIFY_SLACK_ENABLED`、`NOTIFY_WEBHOOK_ENABLED` 均为 `false`）、`ALERT_RULES_AUTO_DISPATCH_ENABLED=false` 与 `SETTINGS_ENCRYPTION_KEY=""`。**Alembic 单一 head 为 `0023_user_settings_center`**；全程零重依赖；未触碰 `ledger_transactions` 与 `screener_presets` 表结构；Webhook/Token/Secret 仅存本地环境且加密落库、状态接口仅返回 `configured: bool` + 掩码、测试 100% mock HTTP、密钥零泄露。

## 0. 一句话现状

> **唯一规格源**：`docs/specs/PRODUCT_REQUIREMENTS_DOCUMENT.md`（PRD）与 `docs/specs/UI_UX_DESIGN_SPEC.md`（设计系统）。架构总览：浏览器（Next.js App Router + Tailwind + 原生 SVG + 自适应深浅色 + 侧边栏/顶栏/⌘K）→ FastAPI `/api/v1`（领域纯函数：factor_score / backtest / backtest_analytics / backtest_robustness / portfolio_strategy_backtest / correlation / portfolio_risk / reconciliation / journal / daily_digest / export / analytics / auth/totp；服务：notifications / auto_sync / realtime_quotes / quote_sources / quote_abstractions / snapshot_batch；领域：strategy_compare / portfolio_mix / backtest_stateful / risk_stress / data_quality）→ PostgreSQL（`market_bars`、`ledger_transactions` append-only、`watchlists/watchlist_items` 含 tags_json/note、`screener_presets`、`strategy_presets`、`backtest_runs`、`auth_sessions`/`auth_audit_logs`、`symbol_analytics_snapshots`、`alert_cooldowns`、`system_runtime_events` 等，迁移 head `0022_request_metrics_and_alerts`）→ Provider（默认 Mock 离线；AKShare/BaoStock 可选个人研究）。

AlphaPilot（面向个人 A 股投资者的研究/行情分析/风险提示/交易记录平台，**不接券商交易接口**）已完成 **Phase A–O** 全部阶段：
数据基础（Provider 契约 / Mock / 迁移 / 调度 / 质量）→ MVP 研究工作台 → 策略 / 回测 / AI 证据链与 MCP / 提醒 / 账本 → 容器化部署（GitHub Actions 标签触发上线）→ AKShare 合规启用与每日行情同步 → 受控历史回填与风险调整回测（Phase L）→ 券商 CSV 导入与收益归因（Phase M）→ Phase N（CSV 分红/送转 + 行业/基准归因、BaoStock opt-in 双源兜底、ST ±5% 与多标的等权组合回测、可选登录认证 `AUTH_REQUIRED`）→ **Phase O（可选 TOTP 两步验证、可选 Passkey / WebAuthn 登录与安全设置页、账本 FIFO 交易日志统计 + 区间切换 + CSV 导出、`MA_CROSS`/`VOLUME_SPIKE` 告警规则、只读选股器 `/screener`）** → **Phase P（选股器多选一键带入组合回测与单行一键回测/新建告警/相关笔记深链、策略预设 `strategy_presets` 保存/加载/删除、组合风险体检 CR1/CR3/CR5/HHI/回撤 + 月度收益热力图、账本会计恒等式对账 + CSV/JSON 导出、研究笔记按 symbol 筛选与回测结果沉淀为笔记草稿）** → **Phase Q（多账户账本注册表 `portfolio_accounts` 与账户切换/ALL 汇总、个股 `chart-data`（OHLCV + MA5/10/20/60 + 个人 B/S 标记）与原生 SVG `KlineChart.tsx`、确定性每日简报 `daily_digests`（`/digest` 页面 + `/api/v1/digest/*`））** → **Phase R（多因子横截面评分 `factor_score.py` + 筛选方案 `screener_presets`（0015）与 `/screener` 权重/评分/方案 UI、组合定期再平衡 `rebalance_freq` + 回测诊断（收益分布/VaR、滚动 60 日指标、Top 3 回撤）与 SVG 组件、组合/自选相关性矩阵（共同有效交易日对齐）与数据健康度分析就绪度升级）**。

- 最新阶段报告：`docs/reports/PHASE_W_COMPLETION_REPORT.md` / `PHASE_X_COMPLETION_REPORT.md` / `PHASE_Y_COMPLETION_REPORT.md`（Phase A–Y 报告见 `docs/reports/`）；验收三件套：`docs/PRODUCT_MANUAL.md`、`docs/PROTOTYPES_AND_IA.md`、`docs/reports/INCREMENTAL_TEST_CASES_W_TO_Y.md`
- 增量交付报告（`AGENTS.md` §6.1）：
  - F01 `reports/F01_STATEFUL_ALL_AND_QUALITY_HOOK.md`、F02 `reports/F02_ANALYTICS_LEADERBOARD_AND_MIX_EXPORT.md`、F03 `reports/F03_BATCH_STRESS_AND_QUALITY_EXPORT.md`、F04 `reports/F04_BACKTEST_BOOKMARKS_AND_ALERT_DRYRUN.md`、F05 `reports/F05_ANALYTICS_DIFF_AND_HEATMAP_EXPORT.md`
  - A01 `reports/A01_DIAGNOSTICS_CACHE_AND_MAINTENANCE.md`、A02 `reports/A02_DIAGNOSTICS_PAGINATION_AND_BOUNDS.md`、A03 `reports/A03_CSV_EXPORT_CONSOLIDATION.md`、A04 `reports/A04_RATE_LIMIT_AND_SAFE_CONFIG_CHECK.md`、A05 `reports/A05_HEALTH_PROBES_AND_ERROR_CODES.md`
  - U01 `reports/U01_PANELS_UX_AND_EMPTY_STATES.md`、U02 `reports/U02_COMMAND_PALETTE_AND_DIAGNOSTICS_FILTERS.md`、U03 `reports/U03_LEADERBOARD_AND_A11Y_POLISH.md`、U04 `reports/U04_SHORTCUT_HELP_AND_CONFIG_CARD.md`、U05 `reports/U05_DIAGNOSTICS_ANCHORS_AND_DIFF_UI.md`
  - B01 `fix(B01): make seed_mock_idempotent resilient to prior seeding`、B02 `fix(B02): make leaderboard empty-state test resilient to prior snapshots`
- **v0.15.0 周期增量报告（`deploy-v0.15.0`）**：
  - F06 `reports/F06_LEADERBOARD_EXPORT_AND_LATEST_SIGNALS.md`、F07 `reports/F07_MULTI_SYMBOL_SIGNAL_MATRIX.md`、F08 `reports/F08_MULTI_STRATEGY_COMPARE.md`、F09 `reports/F09_CORRELATION_MATRIX_AND_EXPORT.md`、F10 `reports/F10_STRATEGY_BLEND_AND_EQUITY_CURVES.md`
  - A06 `reports/A06_CACHE_HEADERS_AND_BATCH_GUARDS.md`、A07 `reports/A07_SIGNAL_CACHE_AND_MODE_ALIGNMENT.md`
  - U06 `reports/U06_HEALTH_DOT_AND_EMPTY_CTAS.md`、U07 `reports/U07_SIGNAL_MATRIX_AND_STRATEGY_PK_UI.md`、U08 `reports/U08_CORRELATION_HEATMAP_AND_BLEND_CURVES_UI.md`

- 架构决策：`docs/adr/README.md`（ADR-0001～0009 均 **Approved**，但"批准 ADR ≠ 批准实现全部能力"）
- 路线图：`docs/roadmap.md`；待用户决策：`docs/research/OPEN_QUESTIONS.md`

**数据源现状**：默认仍为 **Mock 离线模式**；AKShare 为**可选 opt-in 个人研究/非商用数据源**（需显式安装与双开关启用，详见 `docs/data-sources.md` §5–§6）。**不得默认任何第三方数据源免费/稳定/可商用（R6）**。

---

## 1. 接手环境准备（新电脑上）

```powershell
# 后端（Python 3.12）
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"   # 依赖见 backend/pyproject.toml

# 前端（Node 20）
cd ..\frontend
npm ci                                                     # 用 package-lock.json 精确还原
```

环境变量：项目根 `.env.example` 是**脱敏模板**；本地复制为 **`.env.local`**（已被 `.gitignore` 忽略，**永不入库、不得含真实密钥，红线 R5**）。
本机如用 PostgreSQL：`docker compose up -d`（只起 postgres）；`DATABASE_URL=postgresql+psycopg://alphapilot:alphapilot@localhost:5432/alphapilot`。
**不要用 SQLite 冒充 PostgreSQL**（ADR-0003）。

> **对象格式提示**：本仓库使用 **SHA-256 对象格式**（`extensions.objectFormat=sha256`），git 版本需 ≥ 2.29（本机 2.45.1）。克隆/初始化时须保持一致，否则报 `mismatched algorithms: client sha1; server sha256`。

---

## 2. 已完成的代码（可直接运行/已过本地门禁）

### 后端 `backend/`（FastAPI + SQLAlchemy 2 + Alembic + APScheduler + Pydantic v2 + psycopg）

分层：`app/core`（配置/日志/错误）、`app/db`（Base/session/models/enums）、
`app/domain`（`quality.py` 数据质量与时序校验、`alerts.py` 规则引擎、`backtest.py` 回测与网格引擎、`evidence.py` 证据链、`ledger.py` 账本、`market_rules.py` 板块规则、`csv_import.py` CSV 解析/指纹、`portfolio.py` 收益归因、`auth.py` 登录、`totp.py` TOTP、`journal.py` FIFO 交易日志统计、`screener.py` 选股器纯函数、`portfolio_risk.py` 风险体检、`reconciliation.py` 账本对账恒等式、`portfolio_accounts.py` 多账户摘要/ALL 聚合、`chart.py` K 线均线/区间/买卖点对齐、`daily_digest.py` 每日简报确定性组装、**`factor_score.py` 多因子横截面评分、`backtest_analytics.py` 收益分布/滚动指标/Top 回撤、`correlation.py` Pearson 相关性矩阵、`analytics.py` 单标的分析快照**）、
`app/providers`（`contracts.py` MarketDataProvider 协议 / `governance.py` 治理 / `mock.py` Mock / `akshare.py` AKShare 适配器 / `baostock_provider.py` 免费备源 / `ai.py` / `notification.py` / `factory.py`）、
`app/worker`（`scheduler.py` 单调度器 / `runner.py` 幂等任务运行器 / `ingestion.py` 采集 / `akshare_ingestion.py` / `market_sync.py` 行情同步与回填 / `alert_job.py` / `seed_mock.py` 幂等种子 / `create_admin.py` 管理员 CLI）、
`app/api`（`routes.py` /health /ready、`research.py` 只读业务 API、`alerts.py`、`ledger.py`、`portfolio.py` CSV 导入/归因、`portfolio_accounts.py` 多账户/汇总、`journal.py` 交易日志统计、`screener.py` 选股器/多因子评分/筛选方案、`portfolio_risk.py` 风险体检、`reconciliation.py` 账本对账、`chart.py` 个股图表数据、`digest.py` 每日简报、`correlation.py` 相关性矩阵、`ai.py`、`backtest.py`（含 Phase P 预设与 Phase R 再平衡/诊断）、`system_sync.py` 数据源/同步/回填/审计、`auth.py` 登录、`auth_mfa.py` TOTP 2FA、`auth_passkey.py` Passkey/WebAuthn、`schemas.py` / `*_schemas.py`）。

- **模型**：`security_master`、`trading_calendar`、`raw_market_data`、`market_bars`、`job_runs`、`watchlists`、`watchlist_items`、`alert_rules`/`alert_events`、`ledger_transactions`（含 `source`/`external_ref`）、`ai_*` 证据表、`backtest_runs`、`market_sync_runs`（0008）、`users`（0010，含 TOTP 列）、`user_passkeys`（0011）、`strategy_presets`（0012）、`portfolio_accounts`（0013）、`daily_digests`（0014）、**`screener_presets`（0015，Phase R 筛选方案）**。
- **迁移**：`alembic/versions/0001_initial_schema.py` … `0022_request_metrics_and_alerts.py`（**最新 0022**；Phase Y 新增 `0022_request_metrics_and_alerts`）。
- **Mock 数据**：15 只跨行业股票 + 3 个指数 × 130 交易日确定性日线；含 `ohlc_invalid`/`zero_volume` 异常样本 + 1 条 `mock-alt` 多源冲突样本。

### 前端 `frontend/`（Next.js 14.2.35 App Router + React 18 + TS 5 + Tailwind 3 + Vitest）

- 页面：`src/app/page.tsx`（市场总览）、`securities/page.tsx`（搜索+筛选）、`watchlist/page.tsx`（自选）、
  `securities/[securityId]/page.tsx`（详情 + **原生 SVG K 线** + 数据溯源面板）、`system/page.tsx`（数据健康 + **受控回填/同步审计**）、
  `alerts/page.tsx`（提醒；含 **MA_CROSS / VOLUME_SPIKE**）、`portfolio/page.tsx`（账本 + **CSV 导入面板 + 板块/行业权重图 + 收益归因 + FIFO 交易日志统计 + CSV 导出**）、
  `backtest/page.tsx`（回测 + 网格 + 夏普/卡玛 + 热力图 + 组合回测）、`login/page.tsx`（登录 + **2FA 第二步 + Passkey 登录**）、
  `settings/security/page.tsx`（**TOTP 2FA 与 Passkey 管理**）、`screener/page.tsx`（只读选股器 + **Phase R 多因子权重/综合评分徽章/筛选方案**）、`digest/page.tsx`（每日简报生成/列表/详情，受登录保护）。
- 组件：`components/Nav.tsx`（含 **Mock Data** 徽章 + 「选股器」「每日简报」「安全设置」入口）、`components/PriceChart.tsx`（旧版 SVG 折线/蜡烛，无图表库依赖）、`components/KlineChart.tsx`（原生 SVG 蜡烛/折线 + MA5/10/20/60 + B/S 标记 + 十字准星 + 成交量 + 1M/3M/6M/1Y）、`components/AccountSwitcher.tsx`（多账户切换 + 新建账户弹窗）、
  `components/EquityCurveChart.tsx`、`components/EvidenceBriefCard.tsx`、`components/DataSourceBanner.tsx`、
  `components/SystemSyncPanel.tsx`（回填表单 + 审计表）、`components/GridHeatmap.tsx`（原生 SVG 热力图，零新增依赖）、
  `components/CsvImportPanel.tsx`（CSV 预览→确认导入）、`components/BoardWeightChart.tsx`、`components/IndustryWeightChart.tsx`、
  `components/AttributionCard.tsx`、`components/BenchmarkCompareCard.tsx`、`components/PortfolioBacktestPanel.tsx`（**Phase R 再平衡频率 + 回测诊断**）、
  `components/JournalStatsCard.tsx`（**交易日志统计 + 区间切换 + CSV 导出**）、`components/AuthRequiredNotice.tsx`、`components/StateViews.tsx`、
  **`components/ReturnDistributionChart.tsx`（SVG 收益分布 + VaR 标线）、`components/TopDrawdownsTable.tsx`（Top 3 回撤区间）、`components/CorrelationMatrixChart.tsx`（SVG 红/蓝/灰相关性热力图 + 高相关高亮）、`components/CorrelationCard.tsx`（60/120/250 日窗口切换）、`components/SymbolAnalyticsCard.tsx`（Phase W 个股分析快照：指标网格/保存/历史对比）**。
- 工具：`lib/api.ts`（后端 `NEXT_PUBLIC_API_BASE`，默认 `http://localhost:8000`）、`lib/format.ts`、`lib/backfill-form.ts`、`lib/backtest-form.ts`、`lib/alert-form.ts`、`lib/ledger-form.ts`、`lib/data-source.ts`、`lib/webauthn-browser.ts`（Passkey 浏览器封装）。
- 测试：`src/test/` 共 **49 个文件 / 165 用例**（Vitest + Testing Library；Phase Y 新增 `stateful-execution.test.tsx`、`diagnostics-page.test.tsx`、`risk-stress.test.tsx`、`data-quality-audit.test.tsx`）。

---

## 3. 本地运行（Mock 数据联调）

```powershell
# 0) 需要 PostgreSQL（Docker 或自备），并设置好 .env.local 的 DATABASE_URL
cd backend
.\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
.\.venv\Scripts\python.exe -m app.worker.seed_mock              # 幂等写入 Mock 数据
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 另一个终端
cd frontend
npm run dev                                                     # http://localhost:3000
```

更多细节见 `docs/setup-and-development.md`。

---

## 4. 质量门禁（每个阶段结束前必须过，红线 R8）

```powershell
# backend
ruff check app tests
ruff format --check app tests
mypy app
pytest -q                       # 有 PG 时会跑集成用例；CI 中不允许 skipped

# frontend
npm run typecheck
npm run test                    # vitest
npm run build
```

**最近一次本地验证结果（`deploy-v0.15.0` / `a81bf7a`，全新 PG16 临时 schema）**：
- Ruff lint/format 通过（**223 files already formatted**）、Mypy 通过（**119 source files**）
- Alembic：单一 head `0022_request_metrics_and_alerts`（本周期零新增迁移）；`upgrade head → downgrade -1 → upgrade head` 往返通过
- 后端 `pytest -p no:warnings`：**526 passed / 0 skipped / 0 failed**
- 前端 typecheck 通过、Vitest **60 文件 / 189 项通过**、build 成功（14 app 路由 + `_not-found`，13 静态页 + 1 动态页）
- 已知口径说明：`services/signal_cache.py` 为进程内 30s TTL（多实例不共享）；`domain/strategy_compare.py` 默认保持 `stateless_target_weight` 零回归，可选 `stateful_event`；`signal_cache` / `BatchGuard` 仅缓存或守卫 200 成功响应
- CI 配置在 `.github/workflows/ci.yml`（postgres:16-alpine service，自动 `alembic upgrade head` + `pytest -q`，任何 skipped 即失败）

---

## 5. 关键约束（红线，务必遵守 — 详见 AGENTS.md §1）

- **R1/R2**：不接券商交易接口，不实现自动下单/撤单/调仓/自动交易/代客交易，不读存券商凭据。
- **R3/R4**：不伪造行情/财务/新闻/研报/回测/AI 结果；数据缺失显示"暂无数据"；AI 只能基于系统实际提供的数据。
- **R5**：密钥/API Key 仅存本地 `.env.local`（gitignore）；仓库只允许 `.env.example`。
- **R6**：不得默认任何第三方数据源免费/稳定/可商用；AKShare 为 opt-in 个人研究/非商用数据源，接入前须核实（`docs/data-sources.md`）。
- **R7**：未经用户确认不得做破坏性操作/迁移生产数据/发布。
- **R8**：不得删测试或跳类型检查来"制造通过"。

单用户本地模式，**登录认证为可选（Phase N `AUTH_REQUIRED` 默认 false）**；Phase O 增加可选 TOTP 2FA 与 Passkey/WebAuthn（均为可选增强）；多用户/RBAC 仍未实现。

---

## 6. 部署与上线（Phase I 起）

- **域名**：`https://alpha.takumionthemoon.top`（后端 API 走同域 `/api/v1`，由运维在服务器 Nginx 反代；`NEXT_PUBLIC_API_BASE_URL` 默认即此域名）。
- **部署方式**：`.github/workflows/deploy.yml`（**`Deploy (AlphaPilot)`**）—— **tag 触发**（`deploy-v*`，推荐）或手动 `workflow_dispatch`；在服务器上用原生 Docker Compose 构建（无 GHCR），SSH 使用 pinned host key + 专用 deploy key；隔离在 `/opt/alphapilot/AlphaPilot` 与 Compose 项目 `alphapilot`，不改动服务器现有 Nginx/Caddy/其他容器/防火墙。
- **所需 Secrets**：`SERVER_HOST`、`SERVER_KNOWN_HOSTS`、`SSH_PRIVATE_KEY`；可选 vars：`SERVER_USER`、`SERVER_SSH_PORT`、`ALPHAPILOT_REMOTE_DIR`、`BACKEND_BIND_PORT`、`FRONTEND_BIND_PORT`、`NEXT_PUBLIC_API_BASE_URL`。
- **部署步骤**：checkout → 预检（compose YAML / smoke_test 语法）→ 打包 tarball → SSH 上传解包 → 确保 `.env.production`（不覆盖）→ `docker compose up -d --build` → `alembic upgrade head` → `seed_mock`（幂等）→ smoke test 与容器健康 → 部署隔离校验（PG 不发布端口）。
- **已发布 tag**：`deploy-v0.1.0` … `deploy-v0.15.0`；`origin/main` 现为 `deploy-v0.15.0` 收官提交（含 F06–F10 / A06–A07 / U06–U08），迁移 head `0022_request_metrics_and_alerts`；后续新任务继续按 `Fxx/Axx/Uxx/Bxx` 编号，验收后按需打新发版 tag。
- 首次部署/升级/备份/回滚/Nginx 反代片段见 `docs/deployment-guide.md`。

---

## 7. 已知遗留 / 风险

| 项 | 说明 |
|----|------|
| 无认证 | ~~单用户本地模式~~ → Phase N 已实现可选登录（`AUTH_REQUIRED` 默认 false）+ Phase O 可选 TOTP 2FA / Passkey；多用户数据隔离与 RBAC 仍未实现 |
| 数据为 Mock 默认 | 界面显示 Mock Data 徽章；非真实行情，**不可当投资依据**；AKShare 为 opt-in |
| 回填跨度 | 单次 ≤365 天且 `end_date` 不晚于今天，更早历史需分段 |
| 并发锁 | 回填/同步用**进程内锁** + `run_job` 幂等键 + scheduler leader 锁；未来多后端实例需数据库级分布式锁 |
| 同步失败通知 | 仅落站内 `alert_events` + 日志，**不发 SMTP/Telegram/Webhook** 外部推送 |
| 夏普/卡玛 | 简化口径（日简单收益率 / 样本标准差，默认无风险利率 0.02）；仅供参考，不构成收益承诺 |
| 热力图 | 仅覆盖已评估参数组合；`MOMENTUM` 暂不渲染热力图 |
| 图表 | 原生 SVG（无依赖）；是否换专业图表库待用户决定 |

---

## 8. 关键文件速查

| 路径 | 用途 |
|------|------|
| `AGENTS.md` | 最高执行规范（红线、命名、门禁、执行流程） |
| `README.md` / `docs/README.md` | 项目总览 / 文档地图 |
| `.env.example` | 环境变量脱敏模板（复制为 `.env.local`） |
| `docker-compose.yml` / `docker-compose.prod.yml` | 本地 PostgreSQL（可选）/ 生产编排 |
| `.github/workflows/ci.yml` | CI（backend: PG service + lint/mypy/alembic/pytest；frontend: tsc/vitest/build） |
| `.github/workflows/deploy.yml` | 标签触发部署（`Deploy (AlphaPilot)`） |
| `docs/reports/PHASE_Y_COMPLETION_REPORT.md` + `reports/F01_…`～`U08_…` | **最新阶段与增量交付说明（当前基线 `deploy-v0.15.0`）** |
| `docs/reports/PHASE_A_COMPLETION_REPORT.md` … `PHASE_Q_COMPLETION_REPORT.md` | 各阶段交付说明 |
| `docs/adr/` | ADR-0001～0009（均已 Approved）+ 0100 模板 |
| `docs/deployment-guide.md` | 部署/升级/备份/回滚/反代 |
| `docs/setup-and-development.md` | 本地搭建/运行/联调命令 |
| `backend/app/api/system_sync.py` | 数据源 / 同步 / 回填 / 同步审计 API |
| `backend/app/worker/market_sync.py` | 行情同步与受控历史回填任务 |
| `backend/app/domain/backtest.py` | 回测与参数网格引擎（含夏普/卡玛） |
| `backend/app/domain/csv_import.py` | CSV 解析/表头别名/幂等指纹（Phase M） |
| `backend/app/domain/portfolio.py` | 收益归因与板块权重（Phase M） |
| `backend/app/api/portfolio.py` | CSV 导入 preview/commit + attribution API |
| `backend/app/domain/journal.py` / `backend/app/api/journal.py` | Phase O FIFO 交易日志统计纯函数 / `GET /portfolio/journal-stats` |
| `backend/app/domain/screener.py` / `backend/app/api/screener.py` | Phase O 选股器纯函数 / `GET /market/screener` |
| `backend/app/domain/totp.py` / `backend/app/api/auth_mfa.py` | Phase O TOTP 2FA |
| `backend/app/api/auth_passkey.py` | Phase O Passkey / WebAuthn |
| `backend/alembic/versions/0009_ledger_csv_import.py` | 迁移 0009（`source`/`external_ref`） |
| `backend/alembic/versions/0010_users_auth.py` | 迁移 0010（`users`） |
| `backend/alembic/versions/0011_auth_mfa_passkeys.py` | 迁移 0011（TOTP 列 + `user_passkeys`） |
| `backend/app/domain/portfolio_risk.py` / `backend/app/api/portfolio_risk.py` | Phase P 风险体检纯函数 / `GET /portfolio/risk-report` |
| `backend/app/domain/reconciliation.py` / `backend/app/api/reconciliation.py` | Phase P 账本对账恒等式 / `GET /portfolio/reconciliation-report` |
| `backend/alembic/versions/0012_strategy_presets.py` | 迁移 0012（`strategy_presets`） |
| `backend/alembic/versions/0013_portfolio_accounts.py` | 迁移 0013（`portfolio_accounts`，Phase Q 多账户） |
| `backend/alembic/versions/0014_daily_digests.py` | 迁移 0014（`daily_digests`，Phase Q 每日简报） |
| `backend/app/domain/portfolio_accounts.py` / `backend/app/api/portfolio_accounts.py` | 多账户摘要/ALL 聚合 / 账户与汇总 API |
| `backend/app/domain/chart.py` / `backend/app/api/chart.py` | K 线均线/区间/买卖点 / `GET /securities/{id}/chart-data` |
| `backend/app/domain/daily_digest.py` / `backend/app/api/digest.py` | 每日简报纯函数 / `/digest/list|{trade_date}|generate` |
| `backend/alembic/versions/0015_screener_presets.py` | 迁移 0015（`screener_presets`，Phase R 筛选方案） |
| `backend/app/domain/factor_score.py` / `backend/app/api/screener.py` | 多因子横截面评分 / `POST /market/screener/score` + 方案 CRUD |
| `backend/app/domain/backtest_analytics.py` | 收益分布/VaR、滚动 60 日指标、Top 3 回撤 |
| `backend/app/domain/correlation.py` / `backend/app/api/correlation.py` | 相关性矩阵纯函数 / `GET /portfolio/correlation`、`POST /market/correlation` |
| `frontend/src/components/ReturnDistributionChart.tsx` / `TopDrawdownsTable.tsx` | 回测诊断 SVG/表格组件 |
| `frontend/src/components/CorrelationMatrixChart.tsx` / `CorrelationCard.tsx` | 相关性热力图 / 窗口切换卡片 |
| `frontend/src/components/KlineChart.tsx` | 原生 SVG K 线组件（蜡烛/折线、均线、B/S、十字准星、成交量、周期） |
| `frontend/src/components/AccountSwitcher.tsx` | 多账户切换与新建账户弹窗 |
| `frontend/src/app/digest/page.tsx` | 每日简报页面 |
| `backend/app/providers/` | Provider 契约/治理/Mock/AKShare |
| `backend/app/worker/seed_mock.py` | 幂等 Mock 种子 |
| `frontend/src/app/` | 前端页面 |

- **API（前缀 `/api/v1`）**：
  - `GET /health`、`GET /ready`（健康检查，见 `app/api/routes.py`）
  - `GET /market/overview`
  - `GET /securities`（q/industry/market/status + 分页）、`GET /securities/{security_id}`
  - `GET /securities/{security_id}/bars`（start/end/adjust_type/**as_of**，防未来函数）
  - `GET /watchlists`、`POST /watchlists/items`、`DELETE /watchlists/items/{item_id}`
  - `GET /data-health`
  - 提醒 / 账本 / AI / 回测 系列端点（`alerts.py` / `ledger.py` / `ai.py` / `backtest.py`）
  - 系统同步：`GET /system/data-source`、`POST /system/sync-now`、**`POST /system/backfill`**、**`GET /system/sync-runs?limit=&offset=`**
- 组合导入与归因（Phase M/N）：**`POST /portfolio/import/preview`**、**`POST /portfolio/import/commit`**、**`GET /portfolio/attribution`**（支持 `benchmark_security_id`，含 `industry_weights`/`benchmark_comparison`）
- 组合回测（Phase N）：**`POST /backtest/portfolio-run`**（2~10 标的等权，只读）
- 登录认证（Phase N，`AUTH_REQUIRED` 默认 false）：`POST /auth/login`、`POST /auth/logout`、`GET /auth/me`；CLI `python -m app.worker.create_admin`
- Phase O：`GET /auth/2fa/status`、`POST /auth/2fa/setup`、`POST /auth/2fa/enable`、`POST /auth/2fa/disable`、`POST /auth/2fa/verify-login`；`POST /auth/passkey/register/options`、`POST /auth/passkey/register/verify`、`POST /auth/passkey/login/options`、`POST /auth/passkey/login/verify`、`GET /auth/passkey/list`、`DELETE /auth/passkey/{id}`；`GET /portfolio/journal-stats`；`GET /market/screener`；告警规则新增 `MA_CROSS` / `VOLUME_SPIKE`
- Phase P：`GET /portfolio/risk-report`（月度收益热力图矩阵 + CR1/CR3/CR5/HHI + 回撤/修复天数 + 规则化风险提示）；`GET /backtest/presets`、`POST /backtest/presets`、`DELETE /backtest/presets/{id}`（受 `require_auth`）；`GET /portfolio/reconciliation-report`（恒等式对账 + `as_of`）；`GET /ai/notes?symbol=` 新增按代码/名称筛选
- Phase Q：
  - `GET /portfolio/accounts`、`POST /portfolio/accounts`、`GET /portfolio/summary?account_id=ALL|<id>`（多账户注册表 + 汇总，`require_auth`；列表对不一致流水返回 `ledger_valid=false` 容错）；
  - `GET /securities/{security_id}/chart-data?range=1m|3m|6m|1y&adjust_type=none&account_id=<ledger_id>`（OHLCV + MA5/10/20/60 + 个人 B/S 标记；未登录且 `AUTH_REQUIRED=true` 时隐藏个人标记）；
  - `GET /digest/list?limit=&offset=`、`GET /digest/{trade_date}`、`POST /digest/generate`（每日简报，`require_auth`，确定性汇总、无新闻/财务数据，同交易日原地重生成，无行情 422 `no_market_data`）
- Phase R：
  - `POST /market/screener/score`（公开只读；筛选条件 + 因子权重 → 分项/总分/排名）；`GET/POST /market/screener/presets`、`DELETE /market/screener/presets/{id}`（`require_auth`，筛选方案持久化）；
  - `POST /backtest/portfolio-run` 支持 `rebalance_freq=none|monthly|quarterly` 并返回 `analytics`；单标的 `POST /backtest/runs` 与 `GET /backtest/runs*` 响应新增 `analytics`；
  - `GET /portfolio/correlation?account_id=<ledger_id>&window=60`（`require_auth`，基于当前账户持仓）；`POST /market/correlation`（公开只读，`{symbols, window}` 2~15 只）；
  - `GET /data-health` 新增 `stock_count`、`trusted_bar_count`、`quality_ok_pct`、`analysis_ready_symbols`（≥61 条可信日线）、`latest_trade_date`
- Phase S：
  - `POST /backtest/walk-forward`（滚动训练/测试无未来函数 + 纯 OOS 拼接与衰减，只读）；`POST /backtest/monte-carlo`（`run_id`/`returns`/`equity_curve` 三选一，固定 seed Bootstrap，只读）；
  - `GET /backtest/runs/compare?ids=1,2,3`（`require_auth`，2~4 条已保存回测：对齐归一化净值 + 指标矩阵 + 最优标记 + 资金效率/费用拖累）；
  - `PATCH /watchlists/items/{id}`、`POST /watchlists/items/{id}/tags`、`DELETE /watchlists/items/{id}/tags/{tag}`（`require_auth`，标签/备注配置）；`GET /market/search?q=`（本地模糊搜索 ≤10 条，零外网）；
  - 迁移 `0016_watchlist_tags`（`watchlist_items.tags_json` JSONB + GIN 索引，可逆）；前端自适应深浅色主题、分组侧边栏/顶栏/移动抽屉、全局 `⌘K` 命令面板、`/backtest` 稳健性 Tab 与历史横向对比、`/watchlist` 标签筛选/编辑。
- **测试**：`backend/tests/` 共 57 个文件 / 307 个用例（单元 DB-free + `test_pg_*.py` PostgreSQL 集成；本地全量 307 passed / 0 skipped）；前端 34 文件 / 133 项 Vitest。
- Phase T：
  - 迁移 `0017_sync_job_runs`（`sync_job_runs` 审计表，可逆）；`services/auto_sync.py`（`pg_try_advisory_lock` 专用连接保锁、增量日线→告警评估→每日简报、指数退避重试）；`GET /system/sync-status`、`POST /system/auto-sync/run`、`POST /system/sync-now`（`AUTO_SYNC_ENABLED=true` 时走流水线）；
  - 双模式实时报价：`REALTIME_QUOTES_MODE=disabled|direct|ingest`（默认 disabled）；`services/quote_sources.py`（腾讯主/新浪备解析 + 交易时段 + 3 次失败降级）；`services/realtime_quotes.py`（内存 `LatestQuoteStore` + SSE + direct 轮询）；`POST /market/quotes/ingest`（`hmac.compare_digest` 校验 `X-Ingest-Token`）、`GET /market/quotes/latest`、`GET /market/quotes/stream`；`scripts/quote_pusher.py` 零依赖独立推送脚本（未部署）；
  - 前端 `useRealtimeQuotes`（EventSource 自动重连/卸载清理/关闭降级）、`/watchlist` 与个股详情闪烁、顶栏 `实时/已休市/未启用` 圆点、`/system` 调度与历史卡片。

---

## 9. 下一个开发 Agent 的建议顺序

1. **当前发布基线**：`origin/main` = `4fd150d`（附注标签 `deploy-v0.23.0`，CI run `52101526769` 与 Deploy run `52101862804` 双绿；迁移 head `0023_user_settings_center`）。门禁：后端 680 passed / 0 skipped、ruff 285 文件、mypy 145 文件、前端 69 文件 / 210 项、build 16 路由（含 `/today`、`/settings`）；线上发版由 `Deploy (AlphaPilot)` 工作流按标签触发。
2. **线上开启登录 / 2FA / Passkey**（均可选，沿用 Phase N/O 步骤；Phase R 明确不改动认证/OIDC）：
   - 登录：`.env.production` 配 `AUTH_SECRET_KEY`（≥32 位随机）+ `AUTH_REQUIRED=true` → 重启 backend → `docker compose -p alphapilot --env-file .env.production -f docker-compose.prod.yml exec backend python -m app.worker.create_admin`。开启后 `/digest` 需登录；`chart-data` 对未登录用户隐藏个人 B/S 标记（K 线仍公开）。
   - Passkey（HTTPS 域名）：`.env.production` 增 `WEBAUTHN_RP_ID=alpha.takumionthemoon.top`、`WEBAUTHN_RP_NAME=AlphaPilot`、`WEBAUTHN_ORIGIN=https://alpha.takumionthemoon.top` → 重启 backend。
   - 2FA：无需环境变量，登录后在 `/settings/security` 绑定验证器。
3. **可选**：启用 BaoStock 兜底（`INSTALL_BAOSTOCK=true` 重建 backend + `MARKET_DATA_FALLBACK_PROVIDER=baostock`）。
4. 待用户决策：专业图表库、多用户数据隔离、更多策略（再平衡/对冲）与回测能力 —— 见 `docs/research/OPEN_QUESTIONS.md`。**未经用户确认不要擅自开工，不要破坏性操作/发布（R7）。**

---

## 10. Git 与网络

- 仓库 remote：`git@github.com:TakumiOnTheMoon/AlphaPilot.git`（SSH）。
- 本机网络直连 GitHub 不通时，需走本地 SOCKS5 代理（`127.0.0.1:1080`，Clash）；HTTPS 路径已配置 `http.proxy`，SSH 路径在 `~/.ssh/config` 为 `github.com` 配了 `ProxyCommand`（`connect.exe -S 127.0.0.1:1080 %h %p`）。
- 切勿把 `.env.local`、密钥、依赖目录提交入库（`.gitignore` 已覆盖）。

