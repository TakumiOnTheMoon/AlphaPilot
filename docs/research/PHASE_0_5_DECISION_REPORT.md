# Phase 0.5：架构决策冻结 — 决策报告

> 规范优先级：AGENTS.md > README.md > docs/。**本阶段只审查与更新文档**；未写业务代码、
> 未引入依赖、未部署、未初始化/改写 Git、未删除任何研究证据。
> **所有新决策均为 Proposed（草案），等待用户批准；未将任何未批准决策标为 Approved。**

## 1. 架构冲突清单（审查现有文档发现）

| # | 冲突/缺失 | 涉及文档 | 处理 |
|---|-----------|----------|------|
| C1 | 数据库路线：`SQLite(MVP)→PostgreSQL`（ADR-0001/`data-architecture`/`system-architecture`/`TARGET_ARCHITECTURE`）vs Phase 0.5 推荐"PG 为正式目标库" | 多处 | 新增 ADR-0003（Proposed）统一；更新 TARGET_ARCHITECTURE |
| C2 | 领域模型两处并存且字段不一致：`docs/domain-model.md`（`security_code`、无 security_id）vs `docs/research/DOMAIN_MODEL.md` | 两处 | 以 research/DOMAIN_MODEL 为冻结草案（Proposed），引用 ADR-0005；`domain-model.md` 留待批准后同步 |
| C3 | 时间字段零散（`trade_date`/`report_period`/`captured_at`/`disclosed_at` 无“披露时间 vs 业务时间”语义） | DOMAIN_MODEL、data-architecture | ADR-0004 统一时间语义（Proposed） |
| C4 | 行情表主键以 `security_code` 为主、无 `security_id`/`revision`/`source` 在键内、冲突/修订策略缺失 | DOMAIN_MODEL、data-architecture | ADR-0005（Proposed） |
| C5 | Provider 接口过简（无 capabilities/health/timeout/retry/rate-limit/coverage/quality/source-priority/provenance） | DATA_PROVIDER_COMPARISON、system-architecture | ADR-0006（Proposed） |
| C6 | 调度未明确进程边界/单调度器/幂等/锁/状态；`system-architecture` 仅简提；QT 的 Celery 是否采用未定 | system-architecture、TARGET_ARCHITECTURE | ADR-0007（Proposed） |
| C7 | `ai_analysis_runs` 字段过少，无 prompt_version/data_snapshot/referenced_sources 等证据链 | domain-model、ai-provider-design | ADR-0008（Proposed） |
| C8 | 投资账本未明确"流水为事实/持仓为派生"及边界情形（送转/配股/手续费/手工调整/审计） | domain-model、product-requirements | ADR-0009（Proposed） |
| C9 | `docs/decisions/` 与任务书建议的 `docs/adr/` 路径双轨；ADR 编号在两处（decisions/ADR-0001、ADR-0002 与模板也叫 ADR-0001-template） | docs/decisions、docs/adr | 新增 `docs/adr/` 并登记；`decisions/` 保留不删（研究证据/原 ADR）；后续统一映射待用户决 |
| C10 | ADR-0001 含 `SQLite(MVP)→PG` 表述与 ADR-0003 不一致 | decisions/ADR-0001 | ADR-0001 保持"待确认"；ADR-0003 细化；需用户确认后同步（未改 ADR-0001 正文，防擅改） |
| C11 | MVP 边界：原 roadmap Phase 2 与 research Phase A/B 命名/粒度不同（A/B/C… vs 1–6） | roadmap、IMPLEMENTATION_ROADMAP | IMPLEMENTATION_ROADMAP 冻结 A/B 为 MVP；roadmap 映射留给后续，未擅改 |
| C12 | 数据源授权：AKShare 被称为"候选/默认候选"，措辞易被误读为已通过 | DATA_PROVIDER_COMPARISON、data-sources | 标注**授权=待核实**，不标通过（R6） |

> 未删除任何原始研究证据、上游 commit SHA、许可证结论（Sequoia-X 无 LICENSE → 仅借鉴设计）。

## 2. 重大决策 ADR 草案（均 Proposed，待批准）

| ADR | 标题 | 推荐 | 状态 |
|-----|------|------|------|
| [ADR-0003](../adr/ADR-0003-database-postgresql-target.md) | PostgreSQL 正式目标库，SQLite 仅可测试 | 推荐 | Proposed |
| [ADR-0004](../adr/ADR-0004-time-semantics.md) | 统一时间语义（防未来函数） | 推荐 | Proposed |
| [ADR-0005](../adr/ADR-0005-market-data-model.md) | 行情数据模型 | 推荐 | Proposed |
| [ADR-0006](../adr/ADR-0006-provider-architecture.md) | Provider 架构 | 推荐 | Proposed |
| [ADR-0007](../adr/ADR-0007-job-scheduling.md) | 任务调度 | 推荐 | Proposed |
| [ADR-0008](../adr/ADR-0008-ai-evidence-chain.md) | AI 证据链 + 只读 MCP | 推荐 | Proposed |
| [ADR-0009](../adr/ADR-0009-portfolio-ledger.md) | 投资账本 | 推荐 | Proposed |

## 3. 更新后的领域模型（摘要）

见 [DOMAIN_MODEL.md](DOMAIN_MODEL.md)（Phase 0.5 冻结草案）：
统一时间语义字段组；内部 `security_id`；原始层/标准化层；`daily_bars/intraday_bars/quotes` 唯一约束草案
（含 `adjust_type/source/revision`）；`quality_status` 枚举；多源冲突"保留证据+源优先级"；修订追加；
AI 证据链字段；账本"流水为事实、持仓为派生"。

## 4. 更新后的 MVP 边界

见 [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md)（冻结）：
- **MVP = Phase A（数据基础） + Phase B（研究工作台）**。
- C 策略、D 回测、E AI/MCP、F 提醒与投资记录、G 稳定性与体验：**非 MVP，延后**；未经用户批准不得扩大。

## 5. 数据源接入策略（R6 红线）

- **AKShare 授权状态 = 待核实**（不得标记通过）；核实前不得作生产默认源，也不得对外展示/再分发。
- 接入前须过 `docs/data-sources.md` 待核实清单（授权/频率/延迟/复权/历史覆盖/成本/稳定性）。
- 接入方式：`MarketDataProvider` Protocol + Capabilities + 统一 `ProviderInvoker`（超时/重试/限流/预算/日志）；
  多源可切换（工厂+配置），保留来源/采集时间/复权口径/质量状态。
- 多源冲突：保留各源记录 + 标 `conflict` + 源优先级选择；**不简单覆盖**。
- 数据源故障：显示最后更新时间与状态，不伪造（R3）。

## 6. 风险与未解决问题

| 风险 | 说明 | 缓解 |
|------|------|------|
| 数据授权未核实（R6） | AKShare/其它源许可 ≠ 数据授权 | Phase A 前核实；不标通过 |
| PG 运维/环境 | 当前本机无 docker/psql；PG 可用性未确认 | 用户确认 PG 环境；CI 需 PG |
| SQLite 双轨迁移 | PG 专有 DDL 与 SQLite 测试差异 | 明确迁移条件分支；避免 PG-only DDL 外泄 |
| 时间语义落地成本 | 需数据源映射披露时间（可能缺失） | 统一包装层；缺披露时间保守标记/排除 |
| 多源/修订/原始层存储量 | 数据量增大 | PG 索引/必要时分区；先不引入 DWH |
| 调度单实例/并发 | 多实例重复调度 | 单调度器锁/领导者选举 + 幂等键 |
| 上游许可证/代码 | 严禁复制 Sequoia-X；其余仅借鉴 | 复用须 PR 记录来源+署名+评审 |
| 未审批决策被误用 | 全部 ADR 目前仅 Proposed | 文档明确标注；批准前不编码 |

**未解决问题**：ADR-0001 与 ADR-0003 的表述一致性待用户确认后同步；`docs/decisions` 与 `docs/adr`
路径双轨待用户决定统一策略（本次未擅改 decisions 正文，避免改动"待确认"决策）。

## 7. 文档变更清单（本阶段）

| 文件 | 变更 |
|------|------|
| `docs/adr/README.md`（新） | ADR 索引 + 状态说明 + 变更日志 |
| `docs/adr/ADR-0003..ADR-0009*.md`（新 7 篇） | 重大决策 ADR 草案（Proposed） |
| `docs/research/PHASE_0_5_DECISION_REPORT.md`（新） | 本报告 |
| `docs/research/TARGET_ARCHITECTURE.md` | 存储改 PG 目标库；调度边界；时间/Provider/AI 引用；决策冻结登记；变更日志 |
| `docs/research/DOMAIN_MODEL.md` | 统一时间语义；security_id；原始-标准化；质量/冲突/修订；AI 证据链；账本；变更日志 |
| `docs/research/DATA_PROVIDER_COMPARISON.md` | Provider 扩展（capabilities/health/限流/溯源）；AKShare 授权待核实；变更日志 |
| `docs/research/IMPLEMENTATION_ROADMAP.md` | 冻结 Phase A/B 为 MVP；C–G 延后；Phase A 验收细化；变更日志 |
| `docs/research/OPEN_QUESTIONS.md` | 新增 A 组（ADR 批准清单）；更新 B 组；变更日志 |
| `docs/README.md` | 增加 `docs/adr/` 与 Phase 0.5 报告索引 |
| `AGENTS.md` | 决策记录（ADR 摘要）追加 Phase 0.5 |
| `README.md` | 文档索引追加 research 报告与 adr |

> **未修改**：任何原始研究证据、上游 commit SHA、许可证结论；`docs/decisions/` 原 ADR 正文未改（防擅改待确认决策）。

## 8. 用户需要明确批准的决策清单

必须由用户批准（**Proposed**，批准后才可进入编码）：

1. **ADR-0003**：PostgreSQL 为正式目标库（SQLite 仅可选测试）——是否批准；本地/CI 是否可用 PG。
2. **ADR-0004**：统一时间语义字段组 + 按 `disclosed_at` 判可用（防未来函数）。
3. **ADR-0005**：行情模型（内部 `security_id`、原始/标准化层、多源冲突保留、修订策略）。
4. **ADR-0006**：Provider 接口与能力清单；确认 **AKShare 授权=待核实**（不标通过）。
5. **ADR-0007**：APScheduler 单调度器 + worker 边界，暂不引入 Celery。
6. **ADR-0008**：AI 证据链字段 + 只读 MCP 白名单（无交易/写/Shell）。
7. **ADR-0009**：投资账本（流水为事实、持仓为派生）与情形覆盖。
8. 其它：技术栈 ADR-0001 确认、前端框架、数据源授权、付费数据、是否纳入回测/MCP/2FA、是否初始化 git。

> 完成批准后，方可进入 **Phase 1 / Phase A** 编码。**在本阶段到此暂停，等待用户审阅与批准。**
