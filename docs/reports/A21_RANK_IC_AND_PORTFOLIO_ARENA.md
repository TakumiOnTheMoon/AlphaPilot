# A21 交付报告 — Spearman Rank IC 与组合擂台对比核心

> 规范：`AGENTS.md` §6.1；Commit `refactor(A21): add Spearman Rank IC and multi-portfolio arena helpers`。
> 基线：`892a908`（U20）；纯标准库，零 DB/IO。

## 完成内容

- 扩展 `domain/factor_engine.py`：`compute_spearman_rank_ic`（并列值平均秩、零方差返回 `None`）、`compute_factor_ic_summary`（6 大因子 `rank_ic`/`ic_abs`/`sample_count`/`coverage_pct` 与 `effective`/`weak`/`reversed` 方向提示）。
- 扩展 `domain/portfolio_backtest.py`：`compare_portfolio_strategies(dates, prices_by_symbol, configs)` 同起止日与归一化净值 `1.0` 对比 2~4 套组合配置，输出净值曲线、绩效表与两两超额胜率。
- 单测 `backend/tests/test_rank_ic_and_arena.py`：并列秩、完全正负相关 `±1.0`、零方差保护、6 因子诊断与多组合对齐。
