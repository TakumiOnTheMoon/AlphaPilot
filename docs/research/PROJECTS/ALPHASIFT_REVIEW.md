# alphasift 评估

## 1. 基本信息
- 仓库：https://github.com/ZhuLinsen/alphasift ｜ 检查日期：2026-12-23
- 默认分支：`main` ｜ HEAD：`7bab387`（2026-12-21）；GitHub `pushed_at` 2026-12-23
- License：**Apache-2.0**（`LICENSE`，含 NOTICE/专利条款）
- 语言：Python ≥3.10 ｜ Stars：820 ｜ Forks：367 ｜ 活跃：**高**
- 依赖（`pyproject.toml`）：pandas, pyyaml, efinance, **akshare**, baostock, **tushare**, yfinance, requests, **mcp**
- 有 `CITATION.cff`、`SECURITY.md`、`CONTRIBUTING.md`、多语言 README、`SKILL.md`、`server.json`
- 部署：Dockerfile / docker-compose；CI：`.github/workflows/{ci,docker,publish,publish-mcp,track-record}.yml`

## 2. 产品能力
- 7 市场（CN/US/HK/JP/KR/TW/IN）AI 量化选股；YAML 多因子策略；公告排雷；
  **14 工具 STDIO MCP**；T+N 公开验真（track-record）；LLM 排序（可选）。

## 3. 工程质量（【源码判断】）
- 模块极多：`pipeline.py`、`strategy.py`、`filter.py`、`ranker.py`、`risk.py`、`scorer.py`、`mcp.py`、
  `llm_client.py`、`store.py`、`report.py`、`result_schema.py`、`source_guard.py` 等。
- **测试丰富**：`tests/` 60+ 文件（test_mcp/test_llm_client/test_risk_control/test_pipeline_* 等）。
- 工程规范好（ruff/pytest、多语言 README、CI 多 workflow）。

## 4. 关键代码定位
| 能力 | 文件 | 符号/说明 |
|------|------|----------|
| 声明式策略 | `strategies/*.yaml`（如 `balanced_alpha.yaml`） | `hard_filters/factor_weights/scoring_profile/risk_profile` |
| OpenAI-compatible | `alphasift/llm_client.py` | `_GATEWAYS`, `_SECRET_LIKE`（脱敏） |
| MCP server | `alphasift/mcp.py` | `MCP_PROTOCOL_VERSION=2024-11-05`, 参数 `_clamp_int` |
| 策略模板/卡片 | `alphasift/strategy_templates.py`, `strategy_cards.py` | — |

## 5. 复用结论
- **只借鉴设计 / 参考**（Apache-2.0 允许商用，但本仓库自研；若复用需保留 NOTICE/署名）。
- 最值得借鉴：**声明式 YAML 策略**、**OpenAI-compatible 多网关客户端 + 密钥脱敏**、**只读 STDIO MCP 与参数裁剪**。
- 风险：多市场/多数据源（akshare/yfinance/tushare…）**数据授权需逐一核实**；模块多、耦合需评估。
