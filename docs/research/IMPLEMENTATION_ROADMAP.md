# 实施路线图与验收（Implementation Roadmap — Phase 0.5 冻结草案）

> 规范优先级：AGENTS.md > README.md > docs/。按依赖关系排序；不一次性启动所有阶段。
> **本阶段不编码**；以下为 Phase 1–N 的计划与验收标准。
> **Phase 0.5 冻结**：**Phase A/B 为第一版核心（MVP）**；策略、回测、AI/MCP、提醒、持仓管理
> 按路线图**后续推进**，**未经用户批准不得扩大 MVP 范围**。

## 已冻结的 MVP 范围（Phase A/B）

| Phase | 范围（冻结） |
|-------|-------------|
| **Phase A** | 证券主数据、交易日历、数据 Provider（含 capabilities/health/限流/溯源）、日线行情、数据质量 |
| **Phase B** | 市场总览、自选股、个股详情、财务、公告、基础指标、搜索 |

> **不属于 MVP（延后）**：策略中心（C）、回测中心（D）、AI/MCP（E）、提醒与投资记录（F）、稳定性优化（G）。
> 上表外功能未经用户批准不得纳入 MVP。

## Phase A — 数据基础

交付：证券主数据（`securities`，内部 `security_id`）；交易日历；`MarketDataProvider` 接口
（capabilities/health/timeout/retry/rate-limit/coverage/quality/source-priority/provenance，
ADR-0006）+ AKShare Adapter（**授权核实后**）；数据质量检查；行情缓存与历史日线存储；
`data_ingestion_runs`；统一时间语义字段（ADR-0004）；原始层/标准化层（ADR-0005）。
验收：
- Provider 契约测试通过；证券主数据可查询（含 code/交易所映射）；非交易日/午休状态正确；
- 每条数据带 `source`/`captured_at`/`business_time`/`disclosed_at`(适用)/`adjust_type`/`quality_status`/`revision`；
- 数据源失败显示状态不伪造（R3）；质量检查覆盖缺失/重复/OHLC 异常/越界/时序；
- 多源冲突保留证据（不覆盖）；AKShare 未核实授权前不作为生产默认源。

## Phase B — 研究工作台

交付：市场总览、自选股与分组、个股详情、财务与公告、基础技术指标、搜索（代码/名称/拼音）。
验收：页面展示真实可追溯数据及更新时间与数据源；空/加载/错误/过期/部分数据状态齐全；移动端可读；
搜索支持代码/名称/拼音（数据源允许时）。

## Phase C — 策略中心（非 MVP，延后）
交付：指标注册表；**声明式策略配置**（YAML/JSON）；条件组合（AND/OR，白名单类型）；全市场扫描；
`strategy_definitions/versions/runs` 记录。
验收：不执行任意用户代码；策略可复现（版本+参数+数据版本）；无未来函数。

## Phase D — 回测中心（非 MVP，延后）
交付：回测数据集；A 股交易约束（T+1/涨跌停/停牌/交易日历）；成本模型（佣金/印花税/滑点/整手）；
回测报告；样本内/外切分。
验收：回测偏差检查通过；报告含全部指标与假设；明确标注"历史模拟、非未来收益"；
仅用 `disclosed_at <= 回测时点` 的数据（防未来函数，ADR-0004）。

## Phase E — AI 研究与 MCP（非 MVP，延后）
交付：OpenAI-compatible Provider；连接测试；研究上下文构建；**结构化研究报告**（8 段结构）；
**只读 MCP 工具**；AI 证据链（`ai_analysis_runs`，ADR-0008）。
验收：AI 仅基于提供数据；引用附来源+时间；缺失信息明示；无交易/写/Shell 工具；脱敏。

## Phase F — 提醒与个人投资记录（非 MVP，延后）
交付：规则引擎（去重/冷却/运行记录）；站内通知；邮件/消息 Provider（可选）；手动持仓（流水为事实、
持仓为派生，ADR-0009）；交易日志与复盘；导入/导出。
验收：规则可创建/暂停/修改/删除；触发产生站内通知+原因；持仓计算口径标注（分批/部分卖出/送转/复权）；
修改历史保留轨迹。

## Phase G — 稳定性与体验（非 MVP，延后）
交付：性能、移动端、可访问性、数据质量监控、备份恢复、回归测试、用户/运维文档。

## Phase 0.5 前置（进入 Phase A 前必须用户批准）

- ADR-0003（PostgreSQL 目标库）、ADR-0004（时间语义）、ADR-0005（行情模型）、
  ADR-0006（Provider）、ADR-0007（调度）、ADR-0008（AI 证据链）、ADR-0009（账本）——均 **Proposed**；
- 数据源授权核实（AKShare 保持"待核实"）；是否可用 PG 环境。

## 质量门禁（每阶段结束前）

lint / typecheck / unit / integration（有环境时）/ build / E2E smoke；
**不得删测试或跳过类型检查制造通过**。

## 依赖排序

`Phase A`（数据可信）→ `B`（工作台，**A/B = MVP 核心闭环**）→ `C` → `D` → `E` → `F` → `G`。
C/D/E/F/G 视用户确认推进。

## 变更日志

| 日期 | 变更 |
|------|------|
| 2026-12-23 | 创建（Phase 0 研究） |
| 2026-12-23 | Phase 0.5：冻结 Phase A/B 为 MVP 核心（不扩大范围）；Phase A 验收补充时间语义/原始-标准化/质量/冲突；C–G 标注"非 MVP，延后"；增加进入 Phase A 的前置批准条件 |

