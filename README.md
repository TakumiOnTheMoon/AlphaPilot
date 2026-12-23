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
| **Phase 0** | 仓库审计与方案设计（文档体系 + ADR） | ✅ 进行中（仓库为空，greenfield） |
| Phase 1 | 项目基础设施（结构/配置/DB/登录/CI） | ⏳ 待用户确认 Phase 0 后启动 |
| Phase 2–6 | 行情与自选股 / 规则与通知 / AI 助手 / 持仓复盘 / 优化 | ⏳ 计划中 |

> ⚠️ 当前仓库**尚无业务代码**；本阶段仅产出方案与设计文档。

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

## 开发约定

- 密钥仅存 `.env.local`（gitignore）；仓库只允许 `.env.example` 模板。
- 每次变更需通过质量门禁（lint / typecheck / tests / build），详见 AGENTS.md §7。

## 变更记录

| 日期 | 变更 |
|------|------|
| 2026-12-23 | Phase 0 启动：审计空仓库，创建方案文档体系与 ADR-0001（技术栈待确认） |
