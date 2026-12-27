# A12 交付报告 — 纯函数调仓计划核心

> 规范：`AGENTS.md` §6.1；Commit `refactor(A12): add pure-Python rebalance trade planner core`。
> 基线：`27433bd`（B03）；纯标准库、零 DB/IO，不接券商、不写账本。

## 完成内容

- `backend/app/domain/rebalance_planner.py::build_rebalance_plan`：按当前持仓/现金/目标权重/价格计算 `current_value`、`current_weight`、`target_value`、`target_weight`、`drift_pct`；仅当 `|drift_pct| >= drift_threshold` 且预估交易额 `>= min_trade_amount` 生成 `BUY`/`SELL`，其余 `HOLD`。
- 卖出优先释放现金，买入按 `lot_size` 向下取整并受现金（含手续费 + 滑点）上限约束，确保 `projected_cash >= 0`；输出 `orders[]`、`summary`（总买卖额、总费用、总换手率、调仓前后现金/权益）与 `params`。
- 单测 `backend/tests/test_rebalance_planner.py`：正常调仓、阈值过滤、整手取整、现金不足保护、非法参数异常。
