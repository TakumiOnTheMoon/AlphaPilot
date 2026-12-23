# 目标架构（Target Architecture）

> 规范优先级：AGENTS.md > README.md > docs/。**Phase 0.5 更新**。
> 关联 ADR-0001（技术栈，待确认）、ADR-0003（PostgreSQL 目标库，Proposed）、ADR-0007（调度，Proposed）、
> ADR-0006（Provider，Proposed）；仅借鉴上游**设计**，不复用其源码。

## 1. 逻辑模块（融合任务书 §7）

```text
A-Share Research Platform
├── Web Application (Next.js + React + TS)
│   ├── Market Overview / Watchlists / Stock Detail
│   ├── Strategy Lab / Backtest Center
│   ├── AI Research / Portfolio / Alert Center / Settings
│
├── Backend API (FastAPI)
│   ├── Identity/User  Market Data  Securities  Financials/Announcements
│   ├── Indicators  Strategies  Backtests  AI Orchestration
│   ├── MCP Read-only Tools  Alerts  Notifications  Portfolio/Journal
│
├── Background Workers (APScheduler；暂不引入 Celery)
│   ├── 单一有效 Scheduler（DB 锁/领导者选举保证唯一）
│   ├── Data Ingestion  Data Quality  Indicator Calc
│   ├── Strategy Scan  Alert Evaluation  AI Jobs  Notification Delivery
│   └── 幂等键 + 并发锁 + 超时 + 有限重试 + 状态/失败记录
│
├── Provider Adapters
│   ├── Market Data Providers（capabilities/health/timeout/retry/rate-limit/quality/provenance）
│   ├── Financial/News Providers
│   ├── LLM Providers(OpenAI-compatible)  Notification Providers
│
└── Storage
    ├── **PostgreSQL（正式目标库）**（ADR-0003 Proposed）
    ├── SQLite（仅可选本地/单元测试夹具，非生产必经阶段）
    ├── 原始层(raw)/标准化层(standardized) 分离（ADR-0005）
    └── Audit / Job Records（运行记录、审计、证据链）
```


## 2. 各层与技术选择理由

| 层 | 选型 | 理由 / 替代 |
|----|------|-------------|
| 前端 | Next.js(React)+TS+Tailwind | 响应式/深浅色/图表；与 ADR-0001 一致。**替代**：Vue3(ECharts 参考自 QT) |
| API | FastAPI | 与量化生态一致，异步、类型化；与 QT 一致 |
| ORM/迁移 | SQLAlchemy2 + Alembic | 版本化迁移；QT 用 `migrations.py`，我们采用 Alembic |
| 任务 | **APScheduler**（MVP，ADR-0007 Proposed） | 单调度器 + worker 边界；暂不引入 Celery（研究证据不足以证明 MVP 需要） |
| 存储 | **PostgreSQL（正式目标库，ADR-0003 Proposed）**；SQLite 仅可测试 | 一次到位避免迁移；不引入 DWH/时序库（避免过度设计） |
| 数据源 | AKShare Adapter（**授权待核实**，R6） | MIT、活跃、覆盖广；其它源可扩展 |
| 时间语义 | 统一字段组 `business_time/disclosed_at/captured_at/updated_at/source/source_version/revision`（ADR-0004 Proposed） | 防未来函数、可追溯 |
| AI | OpenAI-compatible Provider + 证据链（ADR-0008 Proposed） | 用户自带 Base URL/Key/模型；不绑定厂商 |
| MCP | 只读 STDIO MCP | 借鉴 alphasift；工具限只读，无交易/写/Shell |


## 3. 模块边界（必须遵守）

- 前端**不得**直连第三方行情源（只经后端 API）。
- 业务模块**不得**绑定某一家 LLM 或数据供应商（Provider 抽象注入）。
- 策略引擎**不得**依赖 Web 组件；规则/策略条件用**白名单条件树**，**禁止执行用户代码**。
- 回测引擎**不得读取未来数据**（按披露时间对齐，防未来函数）。
- 通知系统**不得执行交易**（R1）；API 无交易端点（ADR-0002）。
- MCP 只开放**只读**工具；用户配置与系统默认配置分离。

## 4. 数据采集/计算/通知状态机（借鉴 Sequoia-X 的埋点思路，不复制源码）

- 采集：`data_ingestion_runs`（状态/错误/重试/行数/时间预算）。
- 规则：`alert_rule_runs`（输入摘要/结果/触发原因）。
- 通知：`notifications`（pending→sent/failed + retry_count + dedupe_key）。
- 重试有上限；幂等键 + 并发锁；失败不静默。

## 5. 与上游差异（为何不整体复用）

- 上游多为 **CLI/桌面**（Sequoia-X CLI、SSS Tkinter）或 **Vue 全栈**（QT），与我们 Next.js+FastAPI 目标不同。
- 上游领域模型偏"选股/回测"，缺少我们要求的**登录/2FA、观察规则通知、手动持仓与交易日志、AI 输出结构**。
- 因此决定：**自研后端 + 借鉴设计**；唯有 AKShare 作为第三方库依赖（**待授权核实**）。

## 6. Phase 0.5 决策冻结（均 **Proposed 待用户批准**）

| 编号 | 决策 | 状态 |
|------|------|------|
| ADR-0003 | PostgreSQL 为正式目标库；SQLite 仅可测试 | Proposed |
| ADR-0004 | 统一时间语义（防未来函数） | Proposed |
| ADR-0005 | 行情数据模型（内部 security_id / 原始-标准化 / 多源冲突 / 修订） | Proposed |
| ADR-0006 | MarketDataProvider 架构（capabilities/health/限流/溯源） | Proposed |
| ADR-0007 | APScheduler 单调度器 + worker 边界，暂不 Celery | Proposed |
| ADR-0008 | AI 证据链 + 只读 MCP 边界 | Proposed |
| ADR-0009 | 投资账本：流水为事实、持仓为派生 | Proposed |

> 冻结前 **不需要编码**；用户批准后方可进入 Phase A。

## 变更日志

| 日期 | 变更 |
|------|------|
| 2026-12-23 | 创建（Phase 0 研究） |
| 2026-12-23 | Phase 0.5：存储改为 PostgreSQL 目标库（ADR-0003）；调度边界（ADR-0007）；Provider 能力（ADR-0006）；时间语义（ADR-0004）；数据模型（ADR-0005）；AI 证据链（ADR-0008）；账本（ADR-0009）；决策冻结登记（均 Proposed） |

