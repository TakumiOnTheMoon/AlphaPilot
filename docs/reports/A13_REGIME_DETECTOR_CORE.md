# A13 交付报告 — 纯函数 Trend × Volatility 市场状态检测器

> 规范：`AGENTS.md` §6.1；Commit `refactor(A13): add pure-Python Trend x Volatility regime detector`。
> 基线：`1367351`（U12）；纯标准库、零 DB/IO、无未来函数。

## 完成内容

- `backend/app/domain/regime_detector.py::detect_market_regimes`：价格相对 `trend_window`（默认 60）均线 + 动量区分 `bull`/`bear`；`vol_window`（默认 20）滚动年化波动率相对**扩展历史中位数**（不含未来数据）区分 `low_vol`/`high_vol`，输出 4 类状态 `bull_low_vol` / `bull_high_vol` / `bear_low_vol` / `bear_high_vol`；返回逐日 `regimes[]`、连续区间压缩 `segments[]` 与 `current_regime`。
- `compute_regime_attribution`：按 4 类状态统计天数、占比、累计收益、年化收益、夏普与最大回撤。
- 单测 `backend/tests/test_regime_detector.py`：4 状态分类、区间压缩连续性、分状态归因、样本不足降级、长度不一致异常。
