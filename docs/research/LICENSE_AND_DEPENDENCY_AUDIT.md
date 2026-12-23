# 许可证与依赖审查（License & Dependency Audit）

> 规范优先级：AGENTS.md > README.md > docs/。调研日期 2026-12-23。
> **许可证审查是代码复用的前置条件**；软件许可证 ≠ 数据授权。

## 1. 许可证矩阵（以 LICENSE 文件实测为准，非 README 徽章）

| 项目 | LICENSE 文件 | 许可证 | 商用 | 署名/NOTICE | 数据授权风险 | 建议 |
|------|-------------|--------|------|-------------|--------------|------|
| Sequoia-X | **不存在**（目录无 LICENSE；GitHub API `license: null`） | **无许可证** | 默认保留全部权利 | 无 | 高（其数据来自第三方） | **禁止复制源码；仅借鉴设计** |
| QuantitativeTrading | `LICENSE`（MIT，"Copyright (c) 2026 QILIN YOU"） | MIT | 允许 | 需保留版权声明 | 中（依赖 Tushare，需自行授权） | 可参考/适配（仍建议自研） |
| alphasift | `LICENSE`（Apache-2.0） | Apache-2.0 | 允许 | 需保留 NOTICE/声明；专利条款 | 中（akshare/yfinance/tushare 等数据源各自授权） | 可参考/适配；优先借鉴设计 |
| stock-strategy-studio | `LICENSE`（MIT，"Copyright (c) 2026 Languangxun"） | MIT | 允许 | 需保留版权声明 | 中（akshare 数据 + 附带 `libbtcore.so` 二进制、样例数据） | 可参考（注意二进制/样例数据另审） |
| AKShare | MIT（GitHub API `license.spdx_id = MIT`） | MIT | 允许（**库**） | 需保留版权声明 | **高：数据源取数方式与再分发需核实** | 候选数据源，使用前核实条款 |

> **Sequoia-X 无 LICENSE**：按版权法默认"保留所有权利"，**不得复制其源码**（哪怕片段）。
> 它可作为**设计参考**（阅读源码理解思路并自行实现），但不得把代码搬进主项目。

## 2. 子目录/配件许可证

| 项目 | 需注意项 |
|------|----------|
| stock-strategy-studio | `core/native/libbtcore.so` 为预编译二进制；`sample_data/` 可能含第三方数据；`strategies/plugins` 插件机制 |
| alphasift | `strategies/`、`patterns/` YAML 配置（Apache-2.0 下，署名+NOTICE） |
| Sequoia-X | 无 LICENSE，其 `docs/superpowers`、策略实现均不可复制 |
| AKShare | 数据本身来自多家公开源，**软件 MIT 不改变数据源条款**，须按 `docs/data-sources.md` 核实 |

## 3. 主要依赖许可证（顶层，需引入前复核传递依赖）

| 依赖 | 出现在 | 许可证（公开常识，需以实际 lock 文件为准 ⚠️） |
|------|--------|-------------------------------------------|
| fastapi / uvicorn / pydantic / SQLAlchemy | QT | MIT / BSD（宽松） |
| celery / redis | QT | BSD / MIT |
| pandas / numpy | 多 | BSD |
| akshare / baostock / tushare / yfinance / efinance | Sequoia-X/alphasift | MIT（库）；数据源另行授权 |
| ta-lib | (Sequoia-X topics) | BSD（需本地编译，含 C 库） |
| passlib[bcrypt] / python-jose | QT | BSD / MIT |
| mcp | alphasift |（需查 PyPI 元数据 ⚠️ 待核实） |
| echanrs / vue / vite | QT 前端 | MIT |

> ⚠️ 上表为**依赖许可证初判**；真正引入前必须用 lock 文件（`uv.lock`/`package-lock`）逐项核对，
> 并检查是否有 GPL/AGPL 或限制性条款（`uv.lock` 较大，本次未逐条核验 = 待办）。

## 4. 数据授权风险（重点，红线 R6）

- 5 个项目都涉及 **akshare / tushare / baostock / tickflow / yfinance / efinance** 等数据渠道。
- **软件许可证 ≠ 数据授权**：即使库是 MIT，其抓取的数据源可能有各自的 ToS/频率限制/禁止再分发条款。
- 结论：**任何数据源在进入生产展示前，必须按 `docs/data-sources.md` 的待核实清单完成授权确认**。

## 5. 供应链与脚本安全

- 本次**未执行**任何上游安装脚本、启动脚本或测试（遵守 Phase 0 禁止项）。
- 上游仓库中 `Dockerfile`、`crontab`、`scripts/`、`launch.sh` 未运行。
- 引入任何上游依赖前须检查 `pre-commit`、`postinstall` 等钩子。

## 6. 结论

1. **Sequoia-X：只借鉴设计，严禁复制源码**（无许可证）。
2. 其余项目：许可证宽松（MIT/Apache-2.0），但本阶段一律**只借鉴设计/做参考**，不直接搬运源码；
   若未来要复用某段代码，须在该 PR 中记录来源、许可证与署名，并通过评审。
3. **数据结构化/接口抽象仍以自研为主**（与 ADR-0001 技术栈与领域模型对齐）。
