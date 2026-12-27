# F18 交付报告 — 组合压力测试 & 完整 Markdown 报告 / 调仓台账 CSV 导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F18): add portfolio stress tests, Markdown report and rebalance CSV exports`。
> 基线：`a15b328`（F17）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 压力测试 `domain/portfolio_stress.py` + `POST /api/v1/portfolio/stress-test`（`require_auth`）
- 基于当前目标权重与 A11 收缩协方差计算 4 组确定性情景：
  - `market_crash_10` / `market_crash_20`：全资产同步 `-10%` / `-20%`；
  - `vol_spike_2x`：波动率翻倍且两两相关系数向 `0.9` 收缩，输出年化波动率变化与 95% 参数日 VaR（`1.645 * σ_daily`）；
  - `worst_historical_20d`：回放共同历史区间最差连续 20 个交易日真实组合累计回撤与发生区间。

### 2. 完整 Markdown 研究报告 `POST /api/v1/portfolio/report/export.md`（`require_auth`）
- 汇总资产池与参数、核心绩效对比表（组合 vs 等权基准）、Top 3 回撤期、Walk-Forward 摘要、压力测试表，明确标注「研究模拟用途，不构成投资建议」；`text/markdown; charset=utf-8` + `no-store`。

### 3. 调仓台账 CSV `POST /api/v1/portfolio/rebalance/export.csv`（`require_auth`）
- 复用 `services/csv_export.py::safe_csv_response`：UTF-8 BOM + 公式注入防护，字段 `date,turnover,cost_pct,pre_weights,target_weights`，显式 `no-store`。

### 4. 缓存策略、测试与验证
- `cache_headers.py` 将全部 5 个组合工作室计算与导出路径加入 `no-store` 名单；auth coverage 新增 3 条 401 断言。
- `backend/tests/test_portfolio_stress_export.py`：4 类压力情景数学正确性、MD 章节完整性、CSV BOM/防注入与 `no-store` 响应头。
