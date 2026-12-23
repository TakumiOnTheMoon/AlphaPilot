# AKShare 评估

## 1. 基本信息
- 仓库：https://github.com/akfamily/akshare ｜ 检查日期：2026-12-23
- 默认分支：`main` ｜ 最近推送：2026-12-21（GitHub API）
- License：**MIT**（GitHub API `license.spdx_id = MIT`）
- 语言：Python ｜ Stars：23853 ｜ Forks：3630 ｜ 活跃：**高**
- 结构（Contents API 核对 `akshare/`）：`stock/`、`spot/`、`calendar/`、`bond/`、`alternative/`、
  `research/`、`utils/`、`request.py` 等（库级函数集合）
- 文档：ReadTheDocs（`akshare.akfamily.xyz`）；`pyproject.toml` + `uv.lock`；`tests/`

## 2. 产品能力
- 开源财经数据接口库（多市场/多品类：股票/指数/基金/期货/债券/宏观等），Python 函数返回 DataFrame。
- 覆盖 A 股行情、历史、财务、公告、指数等（具体字段随源变化）。

## 3. 工程质量（【源码判断】）
- 成熟活跃的库项目（23.8k★，持续更新，pre-commit、ReadTheDocs、uv lock）。
- 但：数据来自众多公开源，**稳定性/延迟/字段一致性随目标站点变化**；属"接口库"，不是应用系统。

## 4. 定位与使用方式
- 作为**第三方数据依赖**用于 `MarketDataProvider` 的一个 Adapter（AKShare Adapter），
  业务不直接裸调其函数（经 Adapter 转换 + 数据质量校验 + 来源/时间/复权口径标注）。
- 接口示例（参考）：
  - 证券列表 / 行情快照 / 日 K（含复权参数）/ 指数 / 交易日历 / 财务摘要 / 公告。

## 5. 复用结论
- **适配后复用（作为依赖）**：按 MIT 使用其库 API，封装进我们的 Adapter。
- **必须核实**：数据源授权、频率限制、延迟、复权口径、历史覆盖（见 `docs/data-sources.md`）。
- 风险：**数据授权/再分发（R6）** 是主要风险；须确保合规后再用于生产展示。
