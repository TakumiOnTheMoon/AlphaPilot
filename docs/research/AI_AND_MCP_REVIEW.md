# AI 与 MCP 评估（AI & MCP Review）

> 规范优先级：AGENTS.md > README.md > docs/。调研日期 2026-12-23。

## 1. 上游 AI/MCP 实现（实查）

| 项目 | AI 能力 | MCP | 证据 |
|------|---------|-----|------|
| alphasift | **OpenAI-compatible 客户端**（多网关：openai/deepseek/gemini/anthropic/ollama/openrouter/dashscope/qwen/zhipu/moonshot/aihubmix）；含**密钥脱敏正则** | **零依赖 STDIO MCP**（MCP 2024-11-05） | `alphasift/llm_client.py`、`mcp.py`、`server.json` |
| QuantitativeTrading | 无 LLM | 无 | — |
| Sequoia-X | 无 LLM | 无 | — |
| stock-strategy-studio | 有 `core/model_api.py` 模型插件接口（LightGBM 可选），非 LLM | 无 | `core/model_api.py` |

## 2. alphasift 值得借鉴的设计要点

- `llm_client.py`：`_GATEWAYS` 网关映射 + `_BASE_URL_ENV` 环境变量；`_SECRET_LIKE` 正则用于**日志脱敏**（不打印密钥）。
- `mcp.py`：零依赖 STDIO MCP，工具参数用 `_clamp_int`/`_optional_*` 校验（有限数值、边界）。
- `result_schema.py`、`report.py`：结构化结果字段。
- 多语言 README + `CITATION.cff` + `SECURITY.md`：工程规范较好。

## 3. 本仓库 AI 边界（红线，与任务书 §5.4 一致）

- **只开放只读 MCP 工具**：查询证券基础信息、行情与历史 K 线、财务摘要、公告列表、自选股、
  观察规则状态、历史回测结果、生成研究报告草稿。
- **禁止**：任何交易工具；AI 不得拥有下单/撤单/调仓权限；不得访问券商凭据（ADR-0002）。
- 工具需清晰定义**输入/输出 schema** 与只读边界；参数做裁剪/校验（借鉴 alphasift 的 `_clamp_int` 思路，**不复制源码**）。

## 4. 只读 MCP 工具草案（Phase E）

| 工具 | 输入 | 输出 | 只读 |
|------|------|------|------|
| `get_security` | code | 名称/交易所/行业/上市状态 | ✅ |
| `get_quotes` | codes[] | 行情 + 时间 + 来源 + 是否延迟 | ✅ |
| `get_bars` | code, timeframe, range, adjust | K 线 + 复权口径 | ✅ |
| `get_financials` | code, report_period | 财务摘要 + 口径 + 单位 | ✅ |
| `list_announcements` | code, range | 公告（附来源时间） | ✅ |
| `get_watchlist` | group? | 自选列表 | ✅ |
| `get_alert_status` | rule_id? | 规则状态/最近触发 | ✅ |
| `get_backtest_result` | run_id | 回测结果（标历史模拟） | ✅ |
| `draft_research_report` | code/task | 研究报告草稿（附来源与待核验项） | ✅（只生成草稿） |

## 5. 结论

- **最适合借鉴 AI/MCP**：**alphasift**（OpenAI-compatible 客户端 + 只读 STDIO MCP + 脱敏）。
- 但本仓库需**自行实现** Provider 接口，并叠加**任务书要求的输出结构**：
  结论摘要 / 支持数据 / 数据时间与来源 / 正向因素 / 负向因素与风险 / 尚缺信息 / 不确定性与反例 / 待核验事项。
- 约束：只能基于系统提供的数据；无数据则明说；外链文本视为不可信内容（防提示注入）；
  引用需附来源与时间戳（红线 R4）。
- **不引入**任何写入类/交易类 MCP 工具。
