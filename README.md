# AlphaPilot — A股投资分析与交易辅助平台

> 面向个人 A 股投资者的**研究、行情分析、策略观察、风险提示与交易记录**平台。
> 系统只提供信息整理、分析辅助和提醒；**用户自行判断并通过券商官方渠道手动下单**。
>
> **明确禁止**：接入券商交易接口、自动下单/撤单/调仓、代客交易或任何绕过券商授权的交易行为。
>
> 规范优先级：**AGENTS.md > README.md > docs/**。

## 当前状态

| 阶段 | 内容 | 状态 |
|------|------|------|
| Phase 0–J | 部分 | ✅ 已完成（数据基础 / 研究工作台 / 账本 / AI 证据链与 MCP / 提醒 / AKShare 适配器 / 回测与拟真度 / 板块规则与参数网格） |
| **Phase K** | **AKShare 合规启用与每日行情同步（个人研究/非商用，默认关闭）** | ✅ 已完成（本地质量门禁通过；默认仍为 Mock 离线模式） |
| **Phase T** | **盘后自动同步流水线（APScheduler + Advisory Lock）+ 双模式实时报价（Direct 直连 / Ingest 推送 + SSE）** | ✅ 已发布 `deploy-v0.11.0`（默认关闭安全基线；迁移 `0017_sync_job_runs`） |
| **Phase U** | **权限收口 + Telegram 实时告警 + 会话安全中心 + 组合策略权重回测/参数热力图 + 安全 CSV 导出** | ✅ 本地完成（默认安全基线不变；未 push/未打 tag，等待验收） |

> 当前系统默认为**单用户本地 Mock 模式**；AKShare 为**可选 opt-in 个人研究/非商用数据源**（需显式安装与双开关启用，详见 `docs/data-sources.md` §5–§6）。系统不接入券商交易接口、不自动下单。

## 核心原则

- 数据可追溯、结论可解释、风险优先、模块解耦、配置驱动、可测试、可审计。
- 不伪造行情、财务、新闻、研报、回测结果或 AI 分析结果。
- 数据缺失即显示"暂无数据"，不用于生产界面填充模拟数字。

## 目录结构（Phase 0 目标）

```text
AlphaPilot/
├── AGENTS.md            # 最高执行规范
├── README.md            # 本文件
├── .env.example         # 环境变量模板（不含真实密钥）
├── .gitignore
└── docs/                # 工程文档体系（见 docs/README.md）
    └── decisions/       # 架构决策记录（ADR）
```

## 文档索引

完整文档地图见 **[docs/README.md](docs/README.md)**。常用入口：

| 文档 | 内容 |
|------|------|
| [AGENTS.md](AGENTS.md) | 最高规范：红线、边界、命名、执行规范、ADR 摘要 |
| [docs/README.md](docs/README.md) | 文档地图与维护约定 |
| [docs/PHASE0_AUDIT_AND_PLAN.md](docs/PHASE0_AUDIT_AND_PLAN.md) | Phase 0 审计报告：现状、差距、架构建议、数据源调研、MVP 与路线图 |
| [docs/product-requirements.md](docs/product-requirements.md) | 产品需求 |
| [docs/product-scope.md](docs/product-scope.md) | 范围与边界（含 MVP 不含项） |
| [docs/system-architecture.md](docs/system-architecture.md) | 系统架构与分层 |
| [docs/data-architecture.md](docs/data-architecture.md) | 数据架构与统一数据模型 |
| [docs/data-sources.md](docs/data-sources.md) | 数据源候选评估与待核实清单 |
| [docs/alert-rule-engine.md](docs/alert-rule-engine.md) | 观察规则与提醒引擎 |
| [docs/ai-provider-design.md](docs/ai-provider-design.md) | AI Provider 配置与输出约束 |
| [docs/authentication-requirements.md](docs/authentication-requirements.md) | 登录与账户产品要求 |
| [docs/roadmap.md](docs/roadmap.md) | 分阶段路线图与 MVP 验收 |
| [docs/research/README.md](docs/research/README.md) | Phase 0 开源项目调研与融合设计（5 仓库评估/许可证/决策矩阵） |
| [docs/research/PHASE_0_5_DECISION_REPORT.md](docs/research/PHASE_0_5_DECISION_REPORT.md) | Phase 0.5 架构决策冻结报告（ADR 草案/冲突/风险/批准清单） |
| [docs/adr/README.md](docs/adr/README.md) | ADR 统一目录（ADR-0001～0009 + 0100 模板）索引与状态 |
| [docs/reports/PHASE_A_PREFLIGHT_REPORT.md](docs/reports/PHASE_A_PREFLIGHT_REPORT.md) | Phase A 预检报告（阻塞项：ADR-0001 未批准） |
| [docs/reports/PHASE_A_COMPLETION_REPORT.md](docs/reports/PHASE_A_COMPLETION_REPORT.md) | Phase A 状态报告（完成范围/阻塞/DoD 实际状态） |
| [docs/reports/PHASE_K_COMPLETION_REPORT.md](docs/reports/PHASE_K_COMPLETION_REPORT.md) | **Phase K 完成报告（AKShare 合规启用与每日行情同步）** |

## 环境配置与敏感信息隔离

真实配置只存在于本地/服务器，**永不入库**；仓库只提交 `*.example` 脱敏模板。

| 模板（入库） | 本地真实配置（gitignore） | 用途 |
|--------------|---------------------------|------|
| `.env.example` | `.env.local` | 后端本地开发（数据库/Provider/调度等） |
| `backend/.env.example` | `backend/.env` | 后端进程可直接读取的本地配置 |
| `frontend/.env.example` | `frontend/.env.local` | 前端 `NEXT_PUBLIC_API_BASE` |
| `.env.deploy.example` | `.env.deploy` | SSH 部署连接与远端目录/端口（本地） |
| `.env.production.example` | `.env.production` | 服务器生产配置（`mode 600`，随机强密码） |

## Phase T：盘后自动同步与双模式实时报价（开源部署兼容）

### 盘后自动同步流水线
- 默认 `AUTO_SYNC_ENABLED=false`（CI/本地零外网、Mock 安全）；开启后由单 APScheduler 在交易日
  `AUTO_SYNC_CRON_HOUR:AUTO_SYNC_CRON_MINUTE`（默认 `15:35 Asia/Shanghai`）执行：
  **增量日 K 同步（Mock 下自动跳过）→ 告警规则评估 → 每日复盘简报生成**。
- PostgreSQL `pg_try_advisory_lock` 防止多请求/多实例并发；异常按 `AUTO_SYNC_RETRY_MAX` 指数退避重试，
  结果审计落 `sync_job_runs`（迁移 `0017_sync_job_runs`），不写 `ledger_transactions`、不接券商。
- 观测/手动触发：
  - `GET /api/v1/system/sync-status`（启用态、cron、`next_run_at`、实时模式、最近 20 条历史）；
  - `POST /api/v1/system/auto-sync/run`（始终可手动一键补跑，共用 advisory lock 与审计）；
  - `POST /api/v1/system/sync-now`（`AUTO_SYNC_ENABLED=true` 时走同一流水线；默认关闭时保持既有 AKShare 手动同步语义）。

### 双模式实时报价（默认 `disabled`）
| 模式 | 适用部署 | 行为 |
|------|----------|------|
| `disabled`（默认） | 本地 / CI / 不需要实时 | 无后台轮询、无推送接口；前端平滑降级展示最新日 K 收盘 |
| `direct` | 国内服务器（可访问腾讯/新浪） | 后端交易时段内按 `REALTIME_POLL_INTERVAL_SECONDS` 批量拉取腾讯（主）/新浪（备）；连续失败 3 次自动降级至新浪 |
| `ingest` | 海外服务器（无法直连数据源） | 后端不外拉；仅开放 `POST /api/v1/market/quotes/ingest`，校验 `X-Ingest-Token`（`hmac.compare_digest`）写内存缓存并 SSE 广播 |

- 实时数据仅保存在内存报价缓存 `LatestQuoteStore`（`symbol/price/change_pct/volume/timestamp/source`），**绝不高频写 PostgreSQL**。
- API：`GET /api/v1/market/quotes/latest?symbols=600000.SH,000001.SZ`（首屏快照/降级）、
  `GET /api/v1/market/quotes/stream?symbols=...`（SSE `text/event-stream`，断线自动清理订阅）。
- 前端 `useRealtimeQuotes`：优先 `EventSource` 订阅，模式关闭或连接失败时平滑回退最新日 K 收盘；价格变化以柔红（涨）/翡翠绿（跌）短暂闪烁；顶栏显示 `实时 / 已休市 / 未启用` 状态圆点。

### 国内设备独立推送脚本（海外 `ingest` 部署）
`scripts/quote_pusher.py` 仅用 Python 标准库（`urllib`/`json`/`time`），放国内可联网设备运行即可；**不自动部署到任何外部设备**：

```bash
TARGET_URL="https://alpha.takumionthemoon.top" \
INGEST_TOKEN="<与后端 QUOTES_INGEST_TOKEN 一致>" \
SYMBOLS="600000.SH,000001.SZ" \
INTERVAL_SECONDS=15 \
python3 scripts/quote_pusher.py
```

- 脚本自带交易时段休眠与腾讯→新浪连续失败 3 次降级；推送目标若未以 `/ingest` 结尾会自动补全为 `/api/v1/market/quotes/ingest`。
- 线上启用示例（`.env.production`，重启后端生效）：
  - 国内直连：`REALTIME_QUOTES_MODE=direct`（默认每 5 秒轮询）
  - 海外推送：`REALTIME_QUOTES_MODE=ingest` + 强随机 `QUOTES_INGEST_TOKEN=<secret>`
  - 自动同步：`AUTO_SYNC_ENABLED=true`（可配合现有 `SCHEDULER_ENABLED=true`；即使仅开 `AUTO_SYNC_ENABLED` 也会启动单调度器注册 cron）

### 3 步初始化

```bash
# 1) 从模板生成缺失的本地配置（不覆盖已有文件；敏感文件自动 chmod 600）
bash scripts/init_env.sh
# 需要同时生成 .env.production（随机 POSTGRES_PASSWORD，不回显）：
bash scripts/init_env.sh --with-prod
# 2) 按需编辑 .env.local / backend/.env / frontend/.env.local / .env.deploy
# 3) 提交前安全自检：确认真实配置未被追踪、未被 Git 忽略规则放行
```

### 提交前安全自检

```bash
git status --short                                 # 不应出现任何真实 .env / 密钥文件
git check-ignore -v .env.deploy .env.production backend/.env frontend/.env.local
git ls-files | grep -E '\.env(\.|$)'               # 只应出现 *.example
```

> 红线 R5：`.env.local`、`.env.deploy`、`.env.production`、`*.pem`、`*.key` 均不得提交、不得输出到汇报或日志。
> 部署与回滚详见 [docs/deployment-guide.md](docs/deployment-guide.md)。

## Phase U：权限收口、Telegram 告警、安全中心、组合回测与安全导出

- **权限收口**：`AUTH_REQUIRED=true` 时除 health/ready、`/auth/me`、登录/登出/Passkey 登录/2FA 校验白名单与独立 `X-Ingest-Token` 的报价 ingest 外，全部业务路由统一 `require_auth`；前端未登录访问受保护页自动重定向 `/login?next=...`（防开放重定向），未登录禁用 ⌘K 与股票搜索。
- **Telegram 通知（默认关闭）**：`NOTIFY_TELEGRAM_ENABLED=false`、`TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID`、`ALERT_NOTIFY_COOLDOWN_MINUTES=30`；仅标准库 `urllib.request`，支持可注入 transport。自动同步结束摘要、实时报价价格类告警（内存冷却 + 站内 `alert_events` + 可选 Telegram）；`GET /system/notification-status`、`POST /system/notification-test`，`/system` 新增通知通道卡片。
- **安全中心（迁移 `0018_auth_sessions_audit`）**：`auth_sessions` + `auth_audit_logs`；登录/Passkey/2FA/登出写入会话与审计（不记密码/令牌）；`GET /auth/sessions`、`DELETE /auth/sessions/{id}`、`POST /auth/sessions/revoke-others`、`GET /auth/audit-logs`；`/settings/security` 新增活跃会话管理与登录时间线。
- **组合策略合成与热力图**：`POST /api/v1/backtest/portfolio-combine`（2~5 条已保存回测、共同交易日对齐、权重归一化、相关性矩阵）与 `POST /api/v1/backtest/param-heatmap`（双参数 2~6、≤36 格，识别稳定高原/孤立尖峰）；`/backtest` 新增「组合合成」「参数热力图」Tab 与原生 SVG `ParameterHeatmap`。
- **安全 CSV 导出**：`GET /api/v1/export/ledger.csv`、`/export/watchlist.csv`、`/export/backtest/{run_id}.csv`（`require_auth`；字符串以 `=`/`+`/`-`/`@` 开头统一前缀 `'` 防公式注入），`/portfolio`、`/watchlist`、`/backtest` 提供导出按钮。

## 开发约定

- 密钥仅存 `.env.local` / `.env.deploy` / `.env.production`（gitignore）；仓库只允许 `*.example` 模板。
- 每次变更需通过质量门禁（lint / typecheck / tests / build），详见 AGENTS.md §7。

## 变更记录

| 日期 | 变更 |
|------|------|
| 2026-12-23 | Phase 0 启动：审计空仓库，创建方案文档体系与 ADR-0001（技术栈待确认） |

