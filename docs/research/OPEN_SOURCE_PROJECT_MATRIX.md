# 开源项目总览与评分矩阵

> 规范优先级：AGENTS.md > README.md > docs/。调研日期 2026-12-23。
> 证据等级见 `README.md`。所有仓库元数据来自 GitHub REST API（已核实）。

## 1. 仓库元数据（GitHub API 实测）

| 项目 | 默认分支 | 主语言 | 许可证 | Stars | Forks | 最近推送(pushed_at) | 最近克隆 HEAD |
|------|---------|--------|--------|-------|-------|---------------------|--------------|
| [sngyai/Sequoia-X](https://github.com/sngyai/Sequoia-X) | master | Python | **null（无 LICENSE 文件）** | 9473 | 1819 | 2026-12-21 | `6a74fed`（2026-12-21） |
| [asmoyou/QuantitativeTrading](https://github.com/asmoyou/QuantitativeTrading) | main | Python | MIT | 0 | 0 | 2026-04-21 | `d0c92e0`（2026-04-21） |
| [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) | main | Python | Apache-2.0 | 820 | 367 | 2026-12-23 | `7bab387`（2026-12-21） |
| [Languangxun/stock-strategy-studio](https://github.com/Languangxun/stock-strategy-studio) | main | Python | MIT | 0 | 0 | 2026-12-05 | `70df998`（2026-12-05） |
| [akfamily/akshare](https://github.com/akfamily/akshare) | main | Python | MIT | 23853 | 3630 | 2026-12-21 | （未克隆，API 核对） |

## 2. 产品定位简述（对应任务书 §1 十项能力）

| 项目 | 解决的定位 | 与我们产品的位置 |
|------|-----------|-----------------|
| Sequoia-X | A 股收盘后自动选股 + 飞书推送（**CLI/批处理，无 Web 全栈**） | 参考：行情 Provider、数据质量、策略基类 |
| QuantitativeTrading | A 股全栈研究：行情同步/信号/回测/调度/报表导出 | 参考：全栈分层 + 回测 + 任务队列 |
| alphasift | 7 市场 AI 量化选股 + MCP + 公开验真（声明式 YAML 策略） | 参考：声明式策略、只读 MCP、OpenAI-compatible |
| stock-strategy-studio | 本地策略研究/回测工坊（自定义策略编辑器、Rust 加速） | 参考：回测手续费/滑点模型、指标目录 |
| AKShare | 开源财经数据接口库（A 股等多数据） | 候选数据源（须核实授权/授权风险） |

## 3. 技术栈实查（依赖文件证据）

| 项目 | 后端 | 前端 | 数据库 | 任务/部署 | 即可见依赖证据 |
|------|------|------|--------|-----------|---------------|
| Sequoia-X | Python≥3.10，pydantic-settings, pandas, rich | 无 | SQLite（`engine.py` 建表 `stock_daily`/`stock_instrument`/`stock_no_trade`） | `crontab` 定时 + Dockerfile | `pyproject.toml`：akshare/baostock/tickflow/pydantic-settings/pandas/requests |
| QuantitativeTrading | FastAPI+SQLAlchemy2+Celery+Redis | Vue3+Vite+ECharts+Pinia | 关系库（SQLAlchemy，`migrations.py`） | Celery Worker + Docker Compose | `requirements/base.txt`：fastapi/sqlalchemy/celery/redis/tushare/passlib… |
| alphasift | Python≥3.10，CLI，零依赖 STDIO MCP | Web dashboard（`workbench_ui.py`） | 本地文件存储（`store.py`） | GitHub workflows（ci/docker/publish） | `pyproject.toml`：pandas/akshare/yfinance/tushare/efinance/baostock |
| stock-strategy-studio | Python + **Rust 加速 libbtcore.so**，Tkinter GUI | Tkinter（桌面） | 本地文件（`sample_data`） | `.desktop` 启动 | `requirements.txt`：akshare/pandas/numpy/tkinterdnd2/paramiko |
| AKShare | Python 库（`akshare/stock|spot|calendar|bond|…`） | 无 | 无（库） | ReadTheDocs 文档 | LICENSE MIT |

## 4. 评分矩阵（1–5，权重按任务书 §10）

| 维度(权重) | Sequoia-X | QuantitativeTrading | alphasift | stock-strategy-studio | AKShare |
|------------|-----------|---------------------|-----------|-----------------------|---------|
| 功能匹配(20%) | 4 | 5 | 4 | 4 | 5 |
| 架构清晰(15%) | 4 | 4 | 3 | 3 | 3 |
| 代码质量(15%) | 4 | 4 | 3 | 3 | 4 |
| 测试与工程(15%) | 3 | 4 | 5 | 4 | 3 |
| A股适配(15%) | 3 | 4 | 3 | 4 | 5 |
| 活跃度(5%) | 4 | 1 | 5 | 2 | 5 |
| 许可证与依赖(10%) | **1** | 2 | 5 | 5 | 5 |
| 集成成本(5%) | 4 | 4 | 4 | 3 | 5 |
| **加权总分** | **≈3.2** | **≈3.6** | **≈3.9** | **≈3.8** | **≈4.5** |

> 评分仅作参考，**不等于采用结论**。Sequoia-X 因**无 LICENSE**，许可证一项计 1 分，总分再高也
> **不得直接复制源码**（见 `LICENSE_AND_DEPENDENCY_AUDIT.md`）。

## 5. 最终结论（回答任务书 §11 必答题）

- **最适合整体架构参考**：**QuantitativeTrading**（FastAPI + SQLAlchemy + Celery 分层齐全、有
  tests、有 migrations、有 tasks），与 ADR-0001 的建议后端一致。
- **最值得借鉴策略/数据引擎**：**Sequoia-X**（`MarketDataProvider` Protocol `providers/base.py`）
  和 **alphasift**（声明式 YAML 策略 `strategies/*.yaml`）。
- **最值得借鉴 AI/MCP**：**alphasift**（`mcp.py` 零依赖 STDIO MCP server；`llm_client.py`
  OpenAI-compatible + 脱敏；`black` 红线条目清晰）。
- **最值得借鉴回测/策略编辑器**：**stock-strategy-studio**（`core/backtest.py` 的 A 股费用/
  滑点/整手/印花税模型）+ `alphasift` 的 YAML 策略声明式配置。
- **数据源**：**AKShare**（MIT，活跃）作为候选数据源之一；须先核实授权/延迟/复权（见 `DATA_PROVIDER_COMPARISON.md` 与 `docs/data-sources.md`）。
- **是否需要独立 Python 计算服务**：**否**（后端已是 Python FastAPI，计算同进程/后台 worker），不需要引入异构技术栈。
- **是否保持原技术栈**：**是**。保留 ADR-0001（FastAPI+SQLAlchemy+Alembic+APScheduler；SQLite→PG）。
- **最小可行融合方案**：自研后端（借鉴设计） + AKShare adapter（核实后） + 声明式规则/策略 + 只读 MCP。
- **第一阶段应该实现**：见 `IMPLEMENTATION_ROADMAP.md` 的 Phase A/B。
- **只应借鉴设计、不应引入源码**：**Sequoia-X（无 LICENSE）**、以及其它项目的“源码”均建议
  仅作参考（我们技术栈/领域模型不同，且多数项目架构与我们不完全一致）。
