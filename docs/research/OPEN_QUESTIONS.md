# 待用户决策事项（Open Questions — Phase 0.5 更新）

> 规范优先级：AGENTS.md > README.md > docs/。仅列**确实影响架构或成本**的选择。
> **Phase 0.5：下列问题与 `docs/adr/` ADR-0003～ADR-0009（均为 Proposed）相关联，需用户明确批准。**

## A. 重大架构决策（详见 ADR，均 Proposed）

| ADR | 决策 | 状态 | 需用户批准 |
|-----|------|------|-----------|
| ADR-0003 | **PostgreSQL 为正式目标库**；SQLite 仅可选测试 | Proposed | 是否批准；本地/CI 是否可用 PG；是否保留 SQLite 仅测试 |
| ADR-0004 | 统一时间语义（`business_time/disclosed_at/captured_at/...`） | Proposed | 批准字段组 + 按 `disclosed_at` 判可用 |
| ADR-0005 | 行情模型（内部 `security_id`/原始-标准化/多源冲突/修订） | Proposed | 批准模型与冲突/修订策略 |
| ADR-0006 | MarketDataProvider（capabilities/health/限流/溯源） | Proposed | 批准接口；确认 AKShare"授权待核实" |
| ADR-0007 | APScheduler 单调度器 + worker 边界，暂不 Celery | Proposed | 批准调度边界 |
| ADR-0008 | AI 证据链 + 只读 MCP 边界 | Proposed | 批准证据链字段与只读白名单 |
| ADR-0009 | 投资账本：流水为事实、持仓为派生 | Proposed | 批准原则与情形覆盖 |

## B. 其它选择

| # | 问题 | 选项 | 建议 |
|---|------|------|------|
| 1 | **是否确认保留 ADR-0001 技术栈**（FastAPI + SQLAlchemy） | 确认 / 调整 | 确认 |
| 2 | **前端框架**：Next.js(ADR-0001) vs Vue3+ECharts | Next.js / Vue | 建议 Next.js |
| 3 | **数据源授权核实**（AKShare 是否通过 `data-sources.md`） | AKShare / Tushare / 其它 | 先核实再定默认源 |
| 4 | **是否引入付费数据（Tushare Pro 等）** | 是 / 否 | 引入前须确认 |
| 5 | **回测范围**：是否纳入 MVP（Phase D）还是延后 | 纳入/延后 | 建议延后（非 MVP） |
| 6 | **MCP 范围**：是否 Phase E 即开放只读 MCP | 是/延后 | 只读、延后于 AI Provider |
| 7 | **2FA / Passkey**：是否 MVP 即做 | 是/延后 | 先用户名密码+会话，2FA 后续评估 |
| 8 | **是否初始化 git 仓库** | 是/否 | 是 |
| 9 | **是否允许后续复用某上游代码片段**（MIT/Apache） | 允许/仅设计 | 默认仅借鉴设计；若复用须记录来源与署名 |
| 10 | **是否保留 `reference/` 克隆** | 保留/清理 | 已 gitignore，研究后可删除 |

> **决策后再进入 Phase 1/Phase A 编码**；本阶段到此暂停，等待用户审阅与明确批准。

## 变更日志

| 日期 | 变更 |
|------|------|
| 2026-12-23 | 创建（Phase 0 研究） |
| 2026-12-23 | Phase 0.5：新增 A 组（ADR-0003～0009 批准清单）；标注技术栈/数据源/调度等与 ADR 关联；保持均未 Approved |

