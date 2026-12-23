# Phase 0 研究文档：开源项目调研与融合设计

> 规范优先级：AGENTS.md > README.md > docs/。本目录是 Phase 0（Research & Architecture Assessment）
> 的开源项目调研交付。**只读调研，未做代码融合、未改业务代码、未部署。**
>
> 调研日期：2026-12-23。上游源码克隆于被 Git 忽略的 `reference/` 目录（不入库、不修改）。

## 调研方法

1. 通过 GitHub REST API 核对仓库元数据（默认分支、许可证、活跃度、语言）。
2. 将 4 个可克隆仓库 `--depth 1` 克隆到 `reference/`（Sequoia-X、QuantitativeTrading、alphasift、
   stock-strategy-studio）。**未执行任何上游脚本/安装/运行**。
3. 静态阅读根目录、依赖文件、LICENSE、核心源码模块与测试清单，记录 commit SHA 作证据。
4. AKShare 通过 GitHub Contents API 核对其仓库结构（未克隆）。

## 证据等级约定

- **【已验证】** 直接来自 LICENSE 文件 / 依赖文件 / 源码路径的事实。
- **【源码判断】** 基于阅读代码得出的判断。
- **【假设/待运行验证】** 需运行验证方可确认。
- **【待核实】** 未确认（如数据源授权、商用条款）。

## 文档索引

| 文档 | 内容 |
|------|------|
| [OPEN_SOURCE_PROJECT_MATRIX.md](OPEN_SOURCE_PROJECT_MATRIX.md) | 5 个仓库总览、评分矩阵、结论 |
| [LICENSE_AND_DEPENDENCY_AUDIT.md](LICENSE_AND_DEPENDENCY_AUDIT.md) | 许可证矩阵与依赖/数据授权风险 |
| [DATA_PROVIDER_COMPARISON.md](DATA_PROVIDER_COMPARISON.md) | 行情数据 Provider 方案对比与接口草案 |
| [STRATEGY_AND_BACKTEST_REVIEW.md](STRATEGY_AND_BACKTEST_REVIEW.md) | 策略/指标/回测（含 A 股交易制度）评估 |
| [AI_AND_MCP_REVIEW.md](AI_AND_MCP_REVIEW.md) | AI 与只读 MCP 方案评估 |
| [INTEGRATION_DECISION_MATRIX.md](INTEGRATION_DECISION_MATRIX.md) | 逐模块融合决策矩阵 |
| [TARGET_ARCHITECTURE.md](TARGET_ARCHITECTURE.md) | 目标架构（前端/API/数据/策略/AI/任务） |
| [DOMAIN_MODEL.md](DOMAIN_MODEL.md) | 领域模型与 ER 图 |
| [IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) | Phase 1–N 实施路线图与验收标准 |
| [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md) | 待用户决策事项 |
| [PHASE_0_5_DECISION_REPORT.md](PHASE_0_5_DECISION_REPORT.md) | **Phase 0.5 决策冻结报告**（冲突/ADR/模型/MVP/风险/批准清单） |
| [PROJECTS/](PROJECTS/) | 五个项目逐仓库评估单 |

> Phase 0.5 的 ADR（**均 Proposed，待用户批准**）在 [`../adr/`](../adr/README.md)。

## 重要结论速览

- **无项目可直接整体采用**；推荐 **FastAPI + SQLAlchemy（保留 ADR-0001 后端选型）**，
  融合其「设计」而非「源码」。
- **Sequoia-X 无 LICENSE（`license: null`）→ 只能借鉴设计，禁止复制源码**（红线，见许可证审计）。
- **最值得借鉴**：Sequoia-X（行情 Provider 抽象/数据质量）、QuantitativeTrading（全栈 + 回测 + 任务）、
  alphasift（声明式 YAML 策略 + 只读 MCP + OpenAI-compatible 客户端）、
  stock-strategy-studio（A 股手续费/滑点回测模型）、AKShare（数据源）。
- **推荐保留 ADR-0001 技术栈**（FastAPI 后端），前端建议 Next.js（见 OPEN_QUESTIONS 的 Vue 备选）。
