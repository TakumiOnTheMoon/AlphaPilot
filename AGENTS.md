# AGENTS.md — AlphaPilot AI 代理与协作者操作规范

> **本文件是本仓库的最高执行规范。** 适用于所有 AI 编码代理（Cline、Claude Code、Cursor、
> GitHub Copilot、Codex、Windsurf 等）及人类协作者。
>
> 规范优先级：**AGENTS.md > README.md > docs/**。与本文冲突的其他文档一律以本文为准。
>
> 本仓库已完成 Phase A（数据基础）、Phase B（MVP 研究工作台）、Phase C（投资账本与持仓派生层）、
> **Phase D（AI 证据链与只读 MCP 服务）**、**Phase E（观察规则与站内提醒引擎）**、
> **Phase F（真实数据源 AKShare 合规核实与可插拔适配器）**、**Phase G（确定性策略与最小回测引擎）**、
> **Phase H（回测拟真度增强）**、**Phase J（板块规则自动识别与参数网格防过拟合）**、
> **Phase K（AKShare 合规启用与每日行情同步）**、**Phase L（真实行情运营化：受控历史回填、
> 同步失败告警与风险调整回测）**、**Phase M（券商 CSV 成交流水导入与组合收益归因）**、
> **Phase N（组合深水区 + BaoStock 双源兜底 + 多标的等权组合回测 + 可选登录认证）**、
> **Phase O（可选 TOTP 2FA + Passkey 登录 + 交易日志统计 + 扩展告警规则 + 选股器）**、
> **Phase P（选股→回测→自选串联 + 策略预设 + 组合风险体检/月度热力图 + 账本对账 + 研究笔记联动）**、
> **Phase Q（多账户账本 + 个股 chart-data/KlineChart + 每日简报）**、
> **Phase R（多因子横截面评分 + 筛选方案持久化 + 组合定期再平衡/回测诊断 + 相关性矩阵 + 数据健康度升级）**、
> **Phase S（PRD/UI 规格补齐 + 自适应深浅色金融终端 UI + Walk-Forward/蒙特卡洛稳健性检验 + 回测横向对比 + ⌘K 命令面板 + 自选标签/备注）**、
> **Phase T（盘后自动同步流水线 + 双模式实时报价 Direct/Ingest + SSE）**、
> **Phase U（权限收口 + Telegram 实时告警 + 会话安全中心 + 组合策略权重回测/参数热力图 + 安全 CSV 导出）**、
> **Phase V（FIFO 交易复盘盈亏归因 + 选股自定义因子权重 + 系统数据健康体检）**、
> **Phase W（策略库扩展 bollinger/turtle/rsi + 单标的 Analytics 快照持久化 0019 + 告警冷却/实时报价广播 Protocol 抽象层）**、
> **Phase X（Analytics 基准 Beta/相关/Alpha 增强 0020 + 多策略对比/组合微调 + PG 冷却后端 0021 + 快照批量刷新）** 与
> **Phase Y（严格状态机回测 + 可观测性诊断 0022 + 压力测试 + 数据质量巡检）**；
> 当前代码默认单用户 Mock 基线，线上实例已由用户授权启用 AKShare（仅限个人研究/非商用）。规范与红线持续有效。

---

## 1. 项目使命

**AlphaPilot** 是面向个人 A 股投资者的**研究、行情分析、策略观察、风险提示与交易记录**平台。
系统只做信息整理、分析辅助和提醒；用户自行判断并在**券商官方渠道手动下单**。

**明确禁止（红线）：**

| 编号 | 规则 |
|------|------|
| R1 | 不得接入任何券商交易接口，不得实现自动下单、自动撤单、自动调仓、自动交易或代客交易 |
| R2 | 不得读取/保存券商账户密码、验证码或交易凭据 |
| R3 | 不得伪造行情、财务数据、新闻、研报、回测结果或 AI 分析结果；数据缺失即显示"暂无数据" |
| R4 | AI 只能基于系统实际提供的数据作答，不得编造价格/财报/公告/来源，不得承诺收益或给出确定性买卖指令 |
| R5 | 密钥、API Key、凭据仅存本地 `.env.local`（gitignore，永不入库）；仓库只允许 `.env.example` 脱敏模板 |
| R6 | 不得默认任何第三方数据源免费/稳定/可商用；接入前须核实授权、频率、延迟、复权口径与历史覆盖 |
| R7 | 不得在未获用户确认时执行破坏性操作、迁移生产数据、修改线上服务或发布版本 |
| R8 | 每个阶段结束前必须通过质量门禁：lint、typecheck、unit tests、build；不得删测试/跳类型检查制造"通过" |

---

## 2. 产品边界（不做的事）

- ❌ 券商账户登录 / 券商交易授权
- ❌ 自动下单、撤单、自动调仓、自动交易
- ❌ 面向公众的投顾服务、收益承诺、个性化保证性买卖指令
- ❌ 未经授权抓取、分发或再发布受版权保护的数据
- ❌ 未经验证的实时行情承诺

所有分析、提醒均为**辅助信息，不构成收益保证**。用户须自行核验行情、公告和交易规则并自行承担决策。

---

## 3. 技术栈（Phase 0 选型，待用户确认）

> 选定依据：与同级工程（`antifraud-toolkit` 等）Python 3.12 生态一致；同时满足任务书对
> 响应式 Web、深色模式、AI Provider 配置、模块化分层的需求。**详见 `docs/decisions/` 的 ADR。**

| 层 | 选型 | 说明 |
|----|------|------|
| 后端 | Python 3.12 + FastAPI + Uvicorn | 任务书模块化分层（Application/Domain/Integration/Job） |
| ORM / 迁移 | SQLAlchemy 2.x + Alembic | 迁移有版本记录与回滚策略 |
| 调度 | APScheduler | 定时采集、规则评估、通知（幂等、防并发） |
| 前端 | Next.js (React) + TypeScript + Tailwind CSS | 响应式、浅/深色模式、图表（轻量库） |
| 数据库 | SQLite（MVP 本地）→ 预留 PostgreSQL 迁移 | 行情大数据量时再评估分区/时序扩展 |
| 测试 | pytest（后端）+ Playwright（E2E，可选） | 分层测试：单元/集成/E2E |
| 配置 | `.env.example` 模板 + `.env.local` 本地（gitignore） | 对齐同级工程约定 |

---

## 4. 架构原则

1. 外部数据源通过 **Adapter/Provider 接口**接入，业务不直接依赖供应商。
2. AI 服务通过统一 **AI Provider 接口**接入（OpenAI-compatible），业务不绑定单一厂商。
3. 通知通过统一 **Notification Provider 接口**接入（站内/邮件/Telegram/…）。
4. 规则条件用**可验证的数据结构**表达，**不允许执行用户输入代码**。
5. 定时任务具备**幂等性与可恢复性**；失败可重试，避免无限重试。
6. 时间统一存储（UTC），展示按用户时区；A 股交易日历按**中国标准时间（Asia/Shanghai）**处理。
7. 数据采集、规则计算、通知发送各有独立状态与执行记录。
8. 数据保留来源信息，不简单覆盖来源冲突；制定优先级与冲突规则并在 UI 提示数据质量。

---

## 5. 目录职责矩阵（Phase 0 规划）

| 路径 | 职责 |
|------|------|
| `docs/` | 工程文档体系（需求/架构/数据/API/测试/运维/ADR）；与实现同步 |
| `docs/specs/` | **唯一产品规格源**：`PRODUCT_REQUIREMENTS_DOCUMENT.md`（PRD/算法推导）、`UI_UX_DESIGN_SPEC.md`（设计系统/终端布局/图表规范） |
| `docs/decisions/` | 架构决策记录（ADR） |
| `backend/` | FastAPI 应用（后续 Phase 1 创建）：分层 `api/ application/ domain/ infra/ providers/ jobs/` |
| `frontend/` | Next.js + TS 应用（后续 Phase 1 创建） |
| `tests/` | 分层测试（后端 pytest） |
| `.env.example` | 环境变量模板（占位值，不含真实密钥） |
| `AGENTS.md` / `README.md` | 最高规范 / 项目总览与文档索引 |

> Phase 0 **不创建** `backend/`、`frontend/` 业务代码，仅产出方案文档。

---

## 6. 命名规范

| 对象 | 规则 | 示例 |
|------|------|------|
| 目录/文件 | ASCII 小写；顶层 kebab/single-word；文档用小写连字符；禁止中文 | `docs/alert-rule-engine.md` |
| 环境变量 | 大写下划线 | `ALPHAPILOT_DB_URL`、`AI_BASE_URL` |
| API 路径 | RESTful，资源复数 | `/api/v1/watchlists/{id}` |
| 数据表 | 小写下划线复数 | `alert_rules`、`daily_bars` |

### 6.1 迭代与 Patch 命名规范（自 Phase Z 收官后生效）

历史阶段（Phase A–Y）保留原样不回改；后续**新任务**统一采用「类型字母 + 递增数字」编号：

| 前缀 | 含义 | 适用范围 |
|------|------|----------|
| `Fxx`（Feature） | 功能性 | 新业务功能、策略、接口、报表、分析指标 |
| `Axx`（Architecture） | 架构性 | 重构、Protocol 抽象、性能、持久化后端、CI/CD 与可观测性 |
| `Uxx`（UI/UX） | 美工性 | 视觉样式、交互体验、图表、空态与布局优化 |
| `Bxx`（Bugfix） | 缺陷修复 | Bug 修复、边界兼容、数据质量修复与安全补丁 |

规则：
1. 各前缀独立从 `01` 递增；子任务可用 `F01.1` 形式。
2. Git Commit 格式：`<conventional-type>(<编号>): <summary>`（如 `feat(F01): ...`、`fix(B01): ...`）。
3. 交付报告命名：`docs/reports/<编号>_<SHORT_SLUG>.md`（如 `docs/reports/F01_portfolio_attribution.md`）。
4. 业务代码与测试文件按业务域命名，**不再追加阶段后缀**（如 `_y` / `_f01`）。
5. 线上发版继续使用 `deploy-v0.x.y`，在 Release Notes 中映射本次包含的 `F/A/U/B` 编号。

---

## 7. 每次任务的执行规范

1. 明确本次目标与不在范围内的内容。
2. 阅读相关产品/架构/数据文档。
3. 检查现有实现，定位真正需要修改的模块。
4. 提出最小可行改动方案。
5. 实施代码与必要迁移。
6. 补充/更新测试。
7. 执行 lint、typecheck、测试、构建。
8. 检查移动端/桌面端 UI。
9. 更新相关文档。
10. 输出变更摘要、测试结果、风险与未完成事项。

**最终汇报格式**：本次完成 / 关键文件变更 / 架构或数据模型变化 / 测试执行结果 / 未解决问题 / 已知风险 / 下一步建议。

---

## 8. 禁止行为

- ❌ 接入任何券商交易接口或自动交易能力（R1）
- ❌ 将 `.env.local`、API Key、密钥写入受版本控制的文件、文档或对话日志（R5）
- ❌ 伪造行情/财务/新闻/研报/回测/AI 结果（R3）
- ❌ 跳过质量门禁直接交付（R8）
- ❌ 默认第三方数据源可免费商用（R6）
- ❌ 未经确认执行破坏性/生产/发布操作（R7）

---

## 9. 决策与问题记录（ADR 摘要）

| 日期 | 记录 |
|------|------|
| 2026-12-25 | **Phase Y 完成（严格状态机回测 + 可观测性诊断 + 压力测试 + 数据质量巡检，已 push 未打 deploy tag）**：Stage 1 `domain/backtest_stateful.py`（turtle/rsi 逐 bar 状态机不被滑窗踢出 + `SimulatedFill` 原因码 + `ExecutionStats` 平均持仓/最长连亏/盈亏比/期望值）、`execution_model` 可选参数（默认 stateless 零回归）、`POST /backtest/runs/execution-fills.csv`、`/backtest` 执行模式切换+成交明细；Stage 2 迁移 `0022_request_metrics_and_alerts`（`system_runtime_events`）、`services/diagnostics.py`（写库失败不阻断）、`/system/diagnostics/summary|cleanup`（`require_auth`）、`REQUEST_LOG_SLOW_MS` 慢请求中间件、`/diagnostics` 页；Stage 3 `domain/risk_stress.py`（4 情景 + 滚动风险 + Top5 回撤）、`/research/risk/stress-test` + CSV、`RiskStressPanel`；Stage 4 `domain/data_quality.py`（5 类问题 + 修复码）、`/research/data-quality/audit|latest`、`DataQualityAuditPanel`。本地门禁（全新 PG17 临时 schema）：ruff/format 196 文件、mypy 110 源文件、Alembic `0022↔0020` 往返通过（单一 head `0022_request_metrics_and_alerts`）、`pytest -p no:warnings` **473 passed / 0 skipped / 0 failed**、`tsc` + Vitest **49 文件 / 165 项** + build（含 `/diagnostics`）通过；本地 commit 后自动 push `origin/main`，**未打 deploy tag**。详见 `docs/reports/PHASE_Y_COMPLETION_REPORT.md`。 |

| 2026-12-25 | **Phase X 完成（Analytics 基准增强 + 多策略对比/组合微调 + PG 冷却后端 + 快照批量刷新，本地待验收）**：Stage 1 迁移 `0020_analytics_benchmark_fields`（`benchmark_symbol`/`alpha_annualized`/`correlation_to_benchmark`/`benchmark_window_days` 可空列）、`domain/analytics.py` date-aligned Beta/相关系数/年化 Alpha（重叠≥20、零方差→None）、`POST/GET /research/{symbol}/analytics/snapshot|history` 支持 `benchmark_symbol`/`order`/`limit≤180`、`SymbolAnalyticsCard` 增指标+SVG 趋势图（切换 趋势评分/夏普/年化波动率）+空态生成按钮；Stage 2 `domain/strategy_compare.py`（5 策略对比 + `execution_model`/`caveat`）、`POST /backtest/compare-strategies` 与 `/export.csv`（BOM+防注入）、`StrategyComparePanel` + 单策略口径徽标；Stage 3 迁移 `0021_alert_cooldowns`、`PostgresCooldownStore`（原子 `try_acquire` + `cleanup_expired`）、`ALERT_COOLDOWN_BACKEND=memory|db`（默认 memory）、lifespan 注入；Stage 4 `services/snapshot_batch.py` + `POST /research/snapshots/batch`（advisory lock + `sync_job_runs` + 单标的容错 + dry_run）+ `GET .../batch/status`；Stage 5 `domain/portfolio_mix.py` + `POST /backtest/portfolio-mix`（纯模拟）+ `StrategyMixPanel` 相关性矩阵。本地门禁（全新 PG17 临时 schema）：ruff/format 182 文件、mypy 103 源文件、Alembic `0020`/`0021` 往返通过（单一 head `0021_alert_cooldowns`）、`pytest -p no:warnings` **448 passed / 0 skipped / 0 failed**、`tsc` + Vitest **45 文件 / 161 项** + build 14 页通过；**本地 commit（`b044209`/`4a0cea8`/`9c04817`/`33ba2bb`/`4dd0b94` + 文档提交）后自动 push、未打 deploy tag**。详见 `docs/reports/PHASE_X_COMPLETION_REPORT.md`。 |

| 2026-12-25 | **Phase W 完成（策略库扩展 + 单标的 Analytics 快照持久化 + 告警冷却/实时报价广播抽象层，本地待验收）**：Stage 1 `domain/backtest.py` 新增 `bollinger_reversion`/`turtle_breakout`/`rsi_reversion`（`generate_signal` 支持可选 `visible_highs/lows`、参数跨字段校验、`DEFAULT_PARAM_GRIDS`、`StrategyOut.label`），`backtest_robustness.run_walk_forward` 白名单改 `STRATEGY_SCHEMAS` 成员；前端 `BacktestStrategy` 扩展、`backtest-form.ts` 5 策略校验/载荷/网格映射、`/backtest` 参数表单与 `ParameterHeatmapPanel` 支持新策略；Stage 2 可逆迁移 `0019_symbol_analytics_snapshots`（`symbol_analytics_snapshots` 唯一约束 `(symbol,as_of_date)`）、纯函数 `domain/analytics.py`（波动率/Beta/夏普/回撤/均线排列/RSI/布林位置/趋势评分）、`POST/GET /research/{symbol}/analytics/snapshot|history`（`require_auth`）、`SymbolAnalyticsCard` 接入个股详情；Stage 3 `services/quote_abstractions.py`（`AlertCooldownStore`/`QuoteBroadcaster` Protocol + `InMemory*` 默认实现 + 替换钩子），`realtime_quotes` 改为委托 Protocol、行为性能不变。本地门禁（全新 PG17 临时 schema）：ruff/format 174 文件、mypy 100 源文件、Alembic `0018↔0019` 往返通过、`pytest -p no:warnings` **426 passed / 0 skipped / 0 failed**、`tsc` + Vitest **43 文件 / 158 项** + build 13 路由通过；**仅本地 commit（`66b9296`/`94313db`/`c4363eb` + 文档提交），未 push、未打 deploy tag**。详见 `docs/reports/PHASE_W_COMPLETION_REPORT.md`。 |
| 2026-12-25 | **Phase V 完成（FIFO 交易复盘盈亏归因 + 选股自定义因子权重 + 系统数据健康体检，本地待验收）**：Stage 1 纯函数 `domain/trade_review.py`（按月盈亏/胜率/笔数、持仓天数分桶、连胜/连亏、盈亏比与极值）+ `GET /portfolio/trade-review`（`require_auth`）+ `/portfolio`「交易复盘」Tab（KPI、原生 SVG 月度盈亏柱状图、持仓分桶表）；Stage 2 `GET /market/screener` 可选自定义因子权重 JSON（归一化 0~100 重算）+ `/screener` 滑块/数字权重、归一化百分比、350ms 防抖自动重算、得分变化与预设联动；Stage 3 纯函数 `domain/data_health.py` + `GET /system/data-health`（`require_auth`，本地库规模/日期覆盖/近期缺失交易日/近 7 天同步成功率与告警命中）+ `/system`「数据健康体检」卡片与一键刷新。无新迁移（head `0018_auth_sessions_audit`）；本地门禁（全新 PG16 临时 schema）：ruff/format 168 文件、mypy 98 源文件、Alembic `0017↔0018` 往返通过、`pytest -p no:warnings` **407 passed / 0 skipped / 0 failed**、`tsc` + Vitest **41 文件 / 152 项** + build 13 路由通过；**仅本地 commit（`ca27958`/`62e97a0`/`4a2c057` + 门禁修复/文档提交），未 push、未打 deploy tag**。详见 `docs/reports/PHASE_V_COMPLETION_REPORT.md`。 |

| 2026-12-24 | **Phase U 完成（权限收口 + Telegram 实时告警 + 会话安全中心 + 组合策略回测/参数热力图 + 安全 CSV 导出，本地待验收）**：Stage 1 全量 97 路由权限审计，白名单外业务统一 `require_auth`（`AUTH_REQUIRED=false` 放行语义不变），`test_auth_coverage.py` 参数化校验 401，前端 `AuthGate` 未登录重定向 `/login?next=`（防开放重定向）并禁用未登录 ⌘K/搜索；Stage 2 `services/notifications.py` 标准库 Telegram（可注入 transport、默认关闭零外网、脱敏状态）、自动同步摘要、实时报价价格类告警内存冷却 + 站内 `alert_events` + 可选推送、`/system/notification-status|test` 与 `NotificationStatusCard`；Stage 3 可逆迁移 `0018_auth_sessions_audit`（`auth_sessions` + `auth_audit_logs`）、服务端会话 `sid`/吊销/一键退出/审计（不记密码令牌）、`/auth/sessions*` 与 `/auth/audit-logs`、`/settings/security` 会话管理与审计时间线；Stage 4 `portfolio_strategy_backtest.py` 2~5 条组合权重合成（共同交易日/相关性矩阵）+ 双参数 ≤6×6 热力图（高原/尖峰）与 `POST /backtest/portfolio-combine|param-heatmap`、`/backtest` 组合合成/参数热力图 Tab 与 SVG `ParameterHeatmap`；Stage 5 `api/export.py` 安全 CSV 导出（`/export/ledger.csv|watchlist.csv|backtest/{id}.csv`，字符串公式前缀 `= + - @` 前缀 `'` 转义）与三页导出按钮。本地门禁（全新 PG16 临时 schema）：ruff/format 161 文件、mypy 95 源文件、Alembic `0017↔0018` 往返通过、`pytest -p no:warnings` **390 passed / 0 skipped / 0 failed**、`tsc` + Vitest **39 文件 / 146 项** + build 13 路由通过；**仅本地 commit（`b4bb8b2`/`7478be0`/`466e1f9`/`7965476`/`0a848b5` + 文档提交），未 push、未打 deploy tag**。详见 `docs/reports/PHASE_U_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase T 完成（盘后自动同步流水线 + 双模式实时报价 Direct/Ingest + SSE，本地待验收）**：Stage 1 新增 `AUTO_SYNC_*` 配置（默认 `AUTO_SYNC_ENABLED=false`、`Asia/Shanghai` 15:35、重试 2）、迁移 `0017_sync_job_runs`（`sync_job_runs` 表与索引，可逆）、`services/auto_sync.py`（独立连接 `pg_try_advisory_lock` 防重入 + 增量日线→告警评估→每日简报链式编排 + 指数退避重试 + 审计）、`GET /system/sync-status`、`POST /system/auto-sync/run` 与 `POST /system/sync-now` 兼容分发；Stage 2 新增 `REALTIME_QUOTES_*`（默认 disabled）、`services/quote_sources.py`（腾讯主/新浪备文本解析、交易时段、连续失败 3 次降级）、`services/realtime_quotes.py`（内存 `LatestQuoteStore`、SSE 快照/实时/keep-alive、direct 轮询、`hmac.compare_digest` Token 校验）、`POST /market/quotes/ingest`、`GET /market/quotes/latest`、`GET /market/quotes/stream`、Mock 确定性模拟报价与 `scripts/quote_pusher.py`（零依赖，未部署）；Stage 3 新增 `useRealtimeQuotes`、`/watchlist`/个股详情柔红翡翠绿闪烁、顶栏实时状态圆点、`/system` `AutoSyncStatusCard`；本地门禁（全新 PG16 临时 schema）：ruff/format 148 文件、mypy 89 源文件、Alembic `0016↔0017` 往返通过、`pytest -q` **307 passed / 0 skipped / 0 failed**、`tsc` + Vitest **34 文件 / 133 项** + build 13 路由通过；**仅本地 commit（`2c3bede`/`34f397c`/`d6bd4d2` + 文档提交），未 push、未打 deploy tag**。详见 `docs/reports/PHASE_T_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase S 完成（PRD/设计规格 + 自适应金融终端 UI + Walk-Forward/蒙特卡洛 + 回测横向对比/资金效率 + 自选标签/⌘K，本地待验收）**：Stage 0 新增 `docs/specs/PRODUCT_REQUIREMENTS_DOCUMENT.md` 与 `UI_UX_DESIGN_SPEC.md` 并同步 docs 索引/HANDOFF/AGENTS；Stage 1 新增 `ThemeProvider`（system/light/dark + 首屏防闪烁）、分组侧边栏+sticky 顶栏+移动抽屉、`Ui.tsx` 共享组件、全站极细边框/语义色与 `tabular-nums`、SVG 图表渐变/准星升级；Stage 2 新增 `app/domain/backtest_robustness.py`（`run_walk_forward` 无未来函数滚动训练/测试+纯 OOS 拼接与衰减、`run_monte_carlo` seed=42 Bootstrap 分位/极端回撤/生存概率）、`POST /backtest/walk-forward` 与 `POST /backtest/monte-carlo`（只读）、`/backtest` 稳健性 Tab + `FanChart`/`WindowComparisonChart`；Stage 3 扩展 `backtest_analytics.py`（仓位利用率/闲置现金/费用拖累比/年化波动率）并新增 `backtest_compare.py` 与 `GET /backtest/runs/compare?ids=`（`require_auth`，2~4 条对齐归一化/指标矩阵/最优标记）、前端历史多选对比图与矩阵；Stage 4 迁移 `0016_watchlist_tags`（`watchlist_items.tags_json` JSONB + GIN 索引，可逆）、`domain/watchlist_tags.py`、自选标签/备注 PATCH/追加/删除 API、`GET /market/search`（本地 ≤10 条零外网）、全局 `CommandPalette`（⌘K/Ctrl+K/ESC/键盘导航）与 `/watchlist` 标签筛选/编辑。本地门禁（全新 PG16 临时 schema）：ruff/format 138 文件、mypy 84 源文件、Alembic `upgrade head`（`0016_watchlist_tags`）→`downgrade -1`→`upgrade head` 通过、`pytest -q` **285 passed / 0 skipped / 0 failed**、`tsc` + Vitest **32 文件 / 129 项** + build 13 路由通过；**仅本地 commit（`1eb412f`/`04d8d3b`/`8ed20cd`/`be3a831`/`62bd32a`），未 push、未打 `deploy-v0.10.0`**。详见 `docs/reports/PHASE_S_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase R 完成（多因子横截面评分 + 滚动回测与再平衡 + 相关性矩阵 + 数据健康度升级）**：Stage R-1 新增纯函数 `app/domain/factor_score.py`（动量 20/60 日、趋势 MA20/60 偏离、量能 5/20 日比、低波反向 20 日年化波动，缺失中性 50 分位、权重校验自动归一化）、迁移 `0015_screener_presets`（`screener_presets`）、`POST /market/screener/score` 与 `GET/POST/DELETE /market/screener/presets*`（`require_auth`），前端 `/screener` 多因子权重滑块、综合评分徽章 + 分项悬浮提示、方案保存/加载/删除；Stage R-2 扩展 `run_portfolio_backtest(rebalance_freq=none|monthly|quarterly)`（周期末 T 收盘信号、T+1 开盘 active 标的等权调仓，T+1/涨跌停/停牌/费用/现金约束），新增 `app/domain/backtest_analytics.py`（日收益直方图/均值/中位数/偏度/95% VaR、滚动 60 日夏普与波动、Top 3 回撤区间），`POST /backtest/portfolio-run` 支持再平衡并返回 `analytics`、单标的回测响应同步 `analytics`，前端新增 SVG `ReturnDistributionChart.tsx`/`TopDrawdownsTable.tsx` 与再平衡选择；Stage R-3 新增 `app/domain/correlation.py`（2~15 标的、共同有效交易日对齐、窗口 60/120/250、零除返回 null、高相关 >0.7）与 `GET /portfolio/correlation`（require_auth）、`POST /market/correlation`（公开只读），新增 SVG `CorrelationMatrixChart.tsx`/`CorrelationCard.tsx` 接入 `/portfolio` 与 `/watchlist`，`/data-health` 与 `/system` 增加可信行情/质量通过率/≥61 日可分析标的等分析就绪度指标。本地验证（全新 PG16 临时 schema）：ruff 131 文件、mypy 81 源文件、Alembic head `0015_screener_presets` 且 `0015↔0014` 往返与离线 DDL 通过、`pytest -q` **271 passed / 0 skipped（48 文件）**、`tsc/vitest(119/27 文件)/build`（13 路由/14 页面）通过；**仅本地 commit，未 push、未打 `deploy-v0.9.0`**，不改动登录/认证/OIDC、不接券商、不写账本。详见 `docs/reports/PHASE_R_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase Q 完成（多账户账本 + 个股图表数据/K 线组件 + 每日简报）**：Stage Q-1 迁移 `0013_portfolio_accounts` 与多账户注册表/汇总 API/前端账户切换（提交 `dc21bd0`）；Stage Q-2 新增 `app/domain/chart.py` 与 `GET /api/v1/securities/{id}/chart-data`（OHLCV + MA5/10/20/60 + 个人 B/S 标记，未登录隐藏个人标记）及原生 SVG `KlineChart.tsx`（蜡烛/折线、均线、B/S、十字准星、成交量、1M/3M/6M/1Y，零新增依赖）；Stage Q-3 新增 `app/domain/daily_digest.py`、迁移 `0014_daily_digests`、`/api/v1/digest/{list,{trade_date},generate}` 与 `/digest` 页面/Nav（确定性汇总，无新闻/财务数据、不伪造）；Stage Q-4 修复 CSV 导入幂等指纹按账户+备注区分（保留旧哈希去重）、账户列表对不一致流水返回 `ledger_valid=false` 容错、CI pytest `pipefail` 与前端测试竞态。本地验证：`pytest` 246 passed / 0 skipped（PG16 临时 schema）、ruff（123 文件）/mypy（77 源文件）通过、Alembic 0014 升降级与离线 DDL 通过、`tsc/vitest(103)/build`（13 路由）通过；未 push、未打 `deploy-v0.8.0`。详见 `docs/reports/PHASE_Q_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase P 策略工作台串联 + 风险体检/月度热力图 + 账本对账 + 研究笔记联动完成**：选股器多选（2~10）「一键带入多标的组合回测」`/backtest?mode=portfolio&symbols=`、单行「一键回测」`?symbol=`、「新建告警」`/alerts?symbol=`、「相关笔记」`/securities/<id>#research-notes`；`/backtest` 读 URL 预填 + 策略预设（迁移 `0012_strategy_presets`，`GET/POST /api/v1/backtest/presets`、`DELETE /api/v1/backtest/presets/{id}`，`require_auth`，`validate_backtest_params` 白名单校验）；组合风险体检 `app/domain/portfolio_risk.py` + `GET /api/v1/portfolio/risk-report`（月度收益矩阵、CR1/CR3/CR5/HHI、当前/最大回撤+修复天数、规则化风险提示）与前端原生 SVG `MonthlyReturnHeatmap` + `PortfolioRiskCard`；账本对账 `app/domain/reconciliation.py` + `GET /api/v1/portfolio/reconciliation-report`（恒等式 `已实现+分红+未实现 == 现金+市值`、`is_balanced`/`difference`、`as_of`）与 `ReconciliationCard`（CSV/JSON 导出）；`GET /api/v1/ai/notes?symbol=` 筛选、`ResearchNotesPanel`（个股详情）、回测结果「沉淀为研究笔记」结构化草稿。本地验证：ruff/format 113 文件、mypy 71 源文件、Alembic 单一 head `0012_strategy_presets`（0011→0012 DDL 正确）、`pytest -m 'not integration'` **175 passed**（52 PG 集成待 CI）、`tsc/vitest(95/23 文件)/build(12 路由)` 通过；**仅本地 commit，未 push、未打 `deploy-v0.7.0`**。详见 `docs/reports/PHASE_P_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase O 可选安全增强 + 交易日志统计 + 扩展告警 + 选股器完成**：可选 TOTP 2FA（`app/domain/totp.py` RFC 6238 + 恢复码；`users` 新增 `totp_enabled`/`totp_secret_encrypted`/`totp_verified_at`/`recovery_codes_hashes`；`/api/v1/auth/2fa/status|setup|enable|disable|verify-login`；登录两步挑战 `mfa_required` + `mfa_challenge_token`）；可选 Passkey/WebAuthn（`webauthn` 依赖；`user_passkeys` 表 + 迁移 `0011_auth_mfa_passkeys`；`/api/v1/auth/passkey/register|login|list|delete` 6 端点，单次挑战 + `sign_count` 防重放；`WEBAUTHN_RP_ID/RP_NAME/ORIGIN/CHALLENGE_TTL_SECONDS`）；前端 `/login` 2FA 第二步 + Passkey 登录、`/settings/security` 安全设置页、`lib/webauthn-browser.ts`；FIFO 交易日志统计（`app/domain/journal.py` + `GET /api/v1/portfolio/journal-stats` 胜率/盈亏比/平均持仓/换手/费用率，区间 `ALL|1M|3M|6M|YTD|1Y`）+ `/portfolio` `JournalStatsCard` + 客户端 CSV 导出；告警新增 `MA_CROSS`/`VOLUME_SPIKE`（`AlertBarInput.volume`、参数校验、`EvidenceRef`）；只读选股器 `GET /api/v1/market/screener`（板块含 ST、涨跌幅、N 日动量、MA20、排序）+ `/screener` 页面 + Nav 入口。本地验证：ruff/format 105 文件、mypy 67 源文件通过、Alembic 单一 head `0011_auth_mfa_passkeys` 且 0010→0011 DDL 正确、`pytest -m 'not integration'` **156 passed**（PG 集成待 CI）、`tsc/vitest(76/21 文件)/build(13 路由)` 通过；**未 push、未打 `deploy-v0.7.0`**（Phase N 亦未 push）。详见 `docs/reports/PHASE_O_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase N 组合深水区 + 双源兜底 + 回测进阶 + 登录认证完成**：CSV 扩展非成交行 `DIVIDEND`/`SPLIT`（送转比例、单价须 0；分红须金额；别名 现金分红/红利入账/送股/转增/BONUS_SHARE）；归因纳入分红贡献、行业权重 `industry_weights` 与基准买入持有对比（`build_portfolio_equity_series` + `compute_benchmark_comparison`，`PortfolioState.invested_cost`）；新增 opt-in `BaoStockProvider`（`[baostock]` 可选依赖、`INSTALL_BAOSTOCK`、`MARKET_DATA_FALLBACK_PROVIDER=baostock` 时主源失败兜底，`source=baostock` 双向冲突标记，不覆盖 Mock/主源）；ST/*ST 涨跌停 ±5%（`detect_st`/`infer_board_limits(name=...)`，显式阈值优先）；多标的等权组合回测 `run_portfolio_backtest` + `POST /api/v1/backtest/portfolio-run`（2~10 标的、只读）+ 前端 `/backtest`「多标的等权组合」Tab；登录认证 `AUTH_REQUIRED`（默认 false）+ PBKDF2 密码哈希 + HMAC 签名 HttpOnly Cookie + `POST /api/v1/auth/login|logout`、`GET /api/v1/auth/me` + `python -m app.worker.create_admin` + 迁移 `0010_users_auth`（`users`）+ 前端 `/login`、`Nav` 登录态、受保护页 `AuthRequiredNotice`。本地验证：ruff/format 93 文件、mypy 60 源文件通过、Alembic 单一 head `0010_users_auth` 且 0009→0010 DDL 正确、`pytest -m 'not integration'` **123 passed**（43 项 PG 集成待 CI）、`tsc/vitest(64)/build(10 路由)` 通过；未 push、未打 `deploy-v0.6.0`。详见 `docs/reports/PHASE_N_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase M 券商 CSV 成交流水导入与组合收益归因完成**：新增纯函数 `app/domain/csv_import.py`（中英文表头别名映射、日期/代码/方向/数量价格校验、复用 `market_rules.normalize_code`、`compute_import_hash` 生成 `csv:<sha256>` 幂等指纹）；新增迁移 `0009_ledger_csv_import`（`ledger_transactions` 增加 `source` 默认 `manual` + `external_ref` 索引，`0009↔0008` 可升降级）；两阶段 API `POST /api/v1/portfolio/import/preview`（只读分类合法/重复/错误行，不写库）与 `POST /api/v1/portfolio/import/commit`（单事务原子写入 `source=csv_import`、`external_ref/idempotency_key=指纹`，重复自动跳过、失败回滚）；新增 `app/domain/portfolio.py` 归因纯函数与 `GET /api/v1/portfolio/attribution`（板块权重 `detect_board_type` 聚合、收益贡献 `已实现+未实现-费用`、Top 盈/亏）；前端 `/portfolio` 新增 `CsvImportPanel`（预览→确认导入）、原生 SVG `BoardWeightChart` 与 `AttributionCard`。本地验证：ruff/mypy 通过、Alembic `0009_ledger_csv_import (head)` 且 0008→0009 DDL 正确、`pytest -m 'not integration'` **89 passed**（本机无 PG，39 项 PG 集成用例需 CI 的 PostgreSQL）、`tsc/vitest(58)/build` 通过；不接券商、不写账本自动交易、不修改历史 ADR。详见 `docs/reports/PHASE_M_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase L 真实行情运营化完成**：新增受控历史回填 `POST /api/v1/system/backfill`（仅 AKShare；`security_codes` 可选默认自选股+核心指数；`start_date/end_date` 强制 `<= 365` 天且不晚于今天；复用节流/重试/进程内单实例锁/`run_job`/`market_sync_runs(trigger=backfill)`，不覆盖 Mock、冲突标记、重复区间幂等；`AKSHARE_BACKFILL_TIMEOUT_SECONDS` 默认 300s）与审计分页 `GET /api/v1/system/sync-runs`；新增失败/部分失败自动写入 Phase E `alert_events` 站内通知（`rule_name=行情同步异常`、幂等键 `market-sync:{run_id}:{status}`、证据指向 `market_sync_runs`，恢复成功不删历史通知）；前端 `/system` 新增受控回填表单与同步审计表（状态徽章/错误展开/分页）；`BacktestMetrics` 新增 `sharpe_ratio`/`calmar_ratio`/`risk_free_rate`（默认 2.0%，请求可覆盖/`BACKTEST_RISK_FREE_RATE` 可配），`run_parameter_grid` 支持 `sort_by` 白名单 `in_sample_total_return|in_sample_sharpe|in_sample_calmar` 仍严格仅按 IS 排序；前端 `/backtest` 增加排序下拉与原生 SVG `GridHeatmap`（MA_CROSS IS/OOS 双视图）。本地验证：`pytest` 115 passed / 0 skipped（PG16 临时 schema）、ruff/mypy 通过、Alembic 0008 升降级通过、`tsc/vitest(55)/build` 通过；无新迁移、不写账本、不接券商。详见 `docs/reports/PHASE_L_COMPLETION_REPORT.md`。 |
| 2026-12-24 | **Phase K 线上启用与 AKShare 指数接口修复**：用户授权后线上 `.env.production` 启用 `INSTALL_AKSHARE=true`、`MARKET_DATA_PROVIDER=akshare`、`AKSHARE_SYNC_ENABLED=true`、`SCHEDULER_ENABLED=true` 并重建 backend（容器 healthy、`0008_market_sync_runs (head)`、调度器注册 `akshare_market_sync` 16:30 Asia/Shanghai）；手动同步首次发现 AKShare 1.20.94 缺少 `stock_zh_index_daily`，适配器改为优先 `index_zh_daily_sina` 并保留旧版别名回退（新增离线单测）；`deploy.yml` 保留显式 `MARKET_DATA_PROVIDER=mock|akshare`，缺省/非法值回落 `mock`，避免发布覆盖授权配置。线上仅个人研究/非商用，未写账本、未接券商。 |
| 2026-12-23 | **Phase K AKShare 合规启用与每日行情同步完成**：适配器加固（`none→""` 复权映射、默认 2s 请求节流、`index_zh_daily_sina` 指数日线（回退旧版 `stock_zh_index_daily`）、退避配置）；新增迁移 `0008_market_sync_runs` 与 `app/worker/market_sync.py`（默认仅自选股+配置指数、增量 3 天重叠、按标的错误隔离、`market_sync_runs` 审计 + `job_runs` 幂等，冲突标记不覆盖 Mock）；`register_akshare_sync_job` 双开关（provider=akshare 且 `AKSHARE_SYNC_ENABLED`）+ `SCHEDULER_ENABLED` lifespan 启动单调度器 + leader 锁回收修复；API `GET /api/v1/system/data-source`、`POST /api/v1/system/sync-now`（mock/unavailable/cooldown/duplicate 结构化错误）；Docker `INSTALL_AKSHARE` 构建参数与 compose/env 模板；前端顶栏与总览/回测/系统页数据源徽章 + 「立即同步」（loading/冷却倒计时/部分失败告警）。本地验证：ruff/mypy 通过、Alembic 0008 升降级通过、`pytest` 全量（PG16 临时 schema）通过、`tsc/vitest(48)/build` 通过；不写 `ledger_transactions`、不接券商。详见 `docs/reports/PHASE_K_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase J 板块规则自动识别与参数网格防过拟合完成**：新增纯函数 `app/domain/market_rules.py`（主板10%/科创创业20%/北交所30%/未知回退）并接入引擎（请求显式阈值优先，返回 `board_type` 快照）；新增 `run_parameter_grid`（白名单策略、最多 25 组、过滤非法组合、必须 IS/OOS 切分、**严格按样本内总收益排序**、标注 `oos_degradation`）、`POST /api/v1/backtest/grid-search`（默认只读，`persist` 可选落库，不写账本）；前端 `/backtest` 新增参数网格扫描面板（IS/OOS 对比表 + 一键回填参数）与「自动识别板块涨跌停」开关。本地验证：`pytest 94 passed/0 skipped`、ruff/mypy 通过、`tsc/vitest(40)/build` 通过；无新迁移。详见 `docs/reports/PHASE_J_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase H 回测拟真度增强完成**：新增迁移 `0007_backtest_realism`（`market_rules`/`fee_model`/`benchmark_*`/`split_config`/`in_sample_metrics`/`oos_metrics`/`blocked_signals`）；引擎升级加入 A 股 T+1、涨跌停（`LIMIT_UP_BLOCKED`/`LIMIT_DOWN_BLOCKED`）、停牌跳过（`SUSPENDED_SKIPPED`）、完整费用（最低佣金 5 元、卖出单边印花税、双向过户费、费用拆解）、基准超额收益与 IS/OOS 切分；API 向后兼容扩展；前端 `/backtest` 双曲线 SVG（策略 vs 基准 + 切分线）、费用拆解与被拦截信号展示。本地验证：`pytest 83 passed/0 skipped`、ruff/mypy 通过、`tsc/vitest(35)/build` 通过、0007 升降级通过；不写 `ledger_transactions`、不接券商。详见 `docs/reports/PHASE_H_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase G 确定性策略与最小回测引擎完成**：新增 `backtest_runs`（迁移 `0006_backtest_runs`）、纯函数 `app/domain/backtest.py`（白名单 `MA_CROSS`/`MOMENTUM`，无 eval/exec；严格 `is_point_in_time_available` 防未来函数、T 日收盘信号 T+1 开盘成交、手续费/滑点/整手、质量异常跳过，输出总收益/年化/最大回撤/胜率/净值曲线/模拟成交）、API（`/api/v1/backtest/strategies`、`/backtest/runs*`）、MCP 只读新增 `get_backtest_runs`；前端 `/backtest` 工作台 + 原生 SVG 净值曲线。本地验证：`pytest 76 passed/0 skipped`、ruff/mypy 通过、`tsc/vitest(35)/build` 通过、0006 升降级通过；不写 `ledger_transactions`、不接券商。详见 `docs/reports/PHASE_G_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase F 真实数据源（AKShare）合规核实与可插拔适配器完成**：`docs/data-sources.md` §5 与 ADR-0006 明确 AKShare 库 MIT ≠ 数据授权，**仅限个人研究/学习/非商用**；新增 `MARKET_DATA_PROVIDER=mock`（可选 `akshare`）与启动日志；可选依赖 `[akshare]` 隔离（核心/CI 不安装）；`app/providers/akshare.py` 实现 MarketDataProvider（capabilities/health/timeout/retry/rate-limit/provenance，保守 `disclosed_at`，结构化错误），`app/providers/factory.py` 与 `app/worker/akshare_ingestion.py`（质量过滤、多源冲突标记不覆盖）；`/api/v1/data-health` 与顶栏/系统页动态展示数据源与能力/风险；7 个离线 fixture 单测确保 CI 无外网请求。本地验证：`pytest 69 passed/0 skipped`、ruff/mypy 通过、`tsc/vitest(31)/build` 通过、0005 升降级通过。详见 `docs/reports/PHASE_F_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase E 观察规则与站内提醒引擎完成**：新增 `alert_rules`/`alert_events`（迁移 `0005_alerts_and_notifications`，结构化参数 JSONB、幂等键、证据快照、已读状态）、纯函数 `app/domain/alerts.py`（4 类白名单规则、`as_of`/`disclosed_at` 防未来函数、冷却期与幂等去重、每条触发绑定 `EvidenceRef`）、站内+日志通知适配器（无 SMTP/Telegram/Webhook）、`app/worker/alert_job.py`（复用 `run_job` 落 `job_runs` + APScheduler 注册）；API（`/api/v1/alerts/rules*`、`/alerts/evaluate`、`/alerts/events*`，无交易/账本写入）、MCP 只读新增 `get_alert_events`；前端 `/alerts` 提醒中心与未读徽章。本地验证：`pytest 62 passed/0 skipped`、ruff/mypy 通过、`tsc/vitest(28)/build` 通过、0005 升降级通过。AKShare 仍待核实，未触碰策略回测、券商交易。详见 `docs/reports/PHASE_E_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase D AI 证据链与只读 MCP 服务完成**：新增 `ai_research_notes`（迁移 `0004_ai_evidence`，JSONB 证据链/结构化输出）、纯函数 `app/domain/evidence.py`（`EvidenceRef`/`ResearchBrief`，`as_of` 防未来函数，每条结论绑定证据）、确定性 Provider（无真实 LLM Key）、零依赖只读 MCP 注册表与 JSON-RPC 适配器（5 个白名单工具，拒绝写库/Shell/文件/交易）、API（`/api/v1/ai/brief`、`/ai/notes`、`/mcp/tools`、`/mcp/rpc`）；前端个股详情页证据链卡片与 `/system` MCP 白名单区块，并修复 Next 14 `params` 500。本地验证：`pytest 51 passed/0 skipped`、ruff/mypy 通过、`tsc/vitest(23)/build` 通过、0004 升降级通过。AKShare 仍待核实，未触碰策略回测、券商交易。详见 `docs/reports/PHASE_D_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase C 投资账本与持仓派生层完成**：新增 `accounts`/`ledger_transactions`（迁移 `0003_portfolio_ledger`，append-only + `idempotency_key` 唯一约束 + `reverses_tx_id` 审计冲正）、纯函数持仓派生引擎 `app/domain/ledger.py`（加权平均成本、已实现/未实现盈亏、现金流，覆盖买卖/分红/送转/配股/费用/手工调整/冲正）、API（`/api/v1/accounts`、`/api/v1/ledger/transactions*`、`/api/v1/portfolio/positions`，无 DELETE 接口，`data_source: "mock"`）；前端 `/portfolio` 持仓与账本页（总览卡片/明细/录入表单/冲正二次确认）。本地验证：`pytest 41 passed/0 skipped`（含 PG 集成）、ruff/mypy 通过、`tsc/vitest(20)/build` 通过、0003 升降级通过。AKShare 仍待核实，未触碰 AI/MCP、策略回测、券商交易。详见 `docs/reports/PHASE_C_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase B MVP 研究工作台完成**：后端新增 `watchlists`/`watchlist_items`（迁移 `0002_watchlist`，含 `security_master.industry`）、扩展 Mock Provider（15 股+3 指数×130 交易日、异常样本）、幂等 seed(`python -m app.worker.seed_mock`)、只读 API（`/api/v1/market/overview`、`/securities`、`/securities/{id}`、`/securities/{id}/bars`(as_of 防未来函数)、`/watchlists*`、`/data-health`）+ 单元/PG 测试；前端研究工作台（`/`、`/securities`、`/watchlist`、`/securities/[id]` 含 SVG K 线+溯源、`/system`，Mock Data 徽章）与 Vitest 测试。本地验证：pytest 22 passed/6 skipped、ruff/mypy 通过、tsc/vitest(12)/build 通过、alembic 0002 PG DDL 通过；**PG 集成待 CI**。单用户本地模式（无认证）。未触碰 AI/MCP、策略回测、账本、券商交易。详见 `docs/reports/PHASE_B_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase A Stage 2–4 完成**：backend（FastAPI+SQLAlchemy2+Alembic+APScheduler+Pydantic v2）骨架、`/health` `/ready`、Alembic `0001_initial_schema`（security_master/trading_calendar/raw_market_data/market_bars/job_runs）、`MarketDataProvider` Protocol+governance+Mock、数据质量校验、单调度器 Worker+`run_job`（幂等/锁/超时/重试/状态）、Mock 采集工作流；frontend（Next.js 14.2.35+TS+Tailwind+Vitest 系统状态页）；`docker-compose.yml`(postgres)、`.env.example`、`.github/workflows/ci.yml`(PG service)。本地验证：pytest 19 passed/2 skipped、ruff/mypy 通过、tsc/vitest/build 通过、alembic --sql 通过；**PG 集成测试待 CI**。Phase B 未开始。详见 `docs/reports/PHASE_A_COMPLETION_REPORT.md`。 |
| 2026-12-23 | **Phase A 解封**：用户批准 **ADR-0001 技术栈**（Python 3.12+FastAPI+SQLAlchemy2+Alembic+APScheduler+Pydantic v2；Next.js(App Router)+TS+Tailwind；pytest/Vitest；PostgreSQL）；ADR-0001 标 Approved；**启动 Stage 2–4 实现**（仍不触碰 Phase B / AI-MCP / 策略回测 / 账本；不接入真实 AKShare）。 |
| 2026-12-23 | **Phase A 授权预检与治理**：ADR-0003～0009 标记 **Approved**（用户批准，原理由保留）；ADR-0001 仍**待用户确认**（未 Approved，构成技术栈门槛）；ADR-0001/0002 迁入 `docs/adr/`，`docs/decisions/` 保留历史/转发；Git 初始化(main)基线提交 `1b2de9b`。**因 ADR-0001 未批准，Stage 2–4（后端/前端/DB/领域/Provider/Worker/CI）未执行**；Phase B 未开始。报告见 `docs/reports/PHASE_A_PREFLIGHT_REPORT.md`、`PHASE_A_COMPLETION_REPORT.md`。 |
| 2026-12-23 | Phase 0.5 **架构决策冻结（草案）**：新增 `docs/adr/` ADR-0003～ADR-0009（均为 **Proposed 待用户批准**）：PostgreSQL 为正式目标库(SQLite 仅可选测试)、统一时间语义(防未来函数)、行情模型(security_id/原始-标准化/多源冲突/修订)、Provider 架构(capabilities/health/限流/溯源)、任务调度(APScheduler 单调度器+worker，暂不 Celery)、AI 证据链+只读 MCP、投资账本(流水为事实/持仓为派生)。更新 research 的 TARGET_ARCHITECTURE/DOMAIN_MODEL/DATA_PROVIDER_COMPARISON/IMPLEMENTATION_ROADMAP(冻结 Phase A/B 为 MVP)/OPEN_QUESTIONS，创建 PHASE_0_5_DECISION_REPORT.md。**未将任何未批准决策标为 Approved**；未编码/未引入依赖/未部署/未删研究证据。等待用户批准后进入 Phase A。 |
| 2026-12-23 | Phase 0 调研：GitHub 调研 5 个开源仓库（Sequoia-X/QuantitativeTrading/alphasift/stock-strategy-studio/AKShare），clone 至 gitignore 的 `reference/`（只读、未运行其脚本）。结论：一律自研、只借鉴设计；**Sequoia-X 无 LICENSE → 禁止复制源码**；保留 ADR-0001 后端选型（FastAPI）；数据源需按 `docs/data-sources.md` 核实授权。文档见 `docs/research/`。 |
| 2026-12-23 | 完成 Phase 0 仓库审计：`D:\Developer\AlphaPilot` 为空目录（非 git 仓库，无代码/文档）。交付 Phase 0 方案文档体系与 ADR-0001（技术栈选型，待用户确认）。尚未开始业务编码。 |
