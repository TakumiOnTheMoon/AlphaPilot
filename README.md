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

## 开发约定

- 密钥仅存 `.env.local` / `.env.deploy` / `.env.production`（gitignore）；仓库只允许 `*.example` 模板。
- 每次变更需通过质量门禁（lint / typecheck / tests / build），详见 AGENTS.md §7。

## 变更记录

| 日期 | 变更 |
|------|------|
| 2026-12-23 | Phase 0 启动：审计空仓库，创建方案文档体系与 ADR-0001（技术栈待确认） |

