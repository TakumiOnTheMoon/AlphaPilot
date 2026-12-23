# stock-strategy-studio 评估

## 1. 基本信息
- 仓库：https://github.com/Languangxun/stock-strategy-studio ｜ 检查日期：2026-12-23
- 默认分支：`main` ｜ HEAD：`70df998`（2026-12-05）
- License：**MIT**（`LICENSE`，"Copyright (c) 2026 Languangxun"）
- 语言：Python（+ **Rust 加速 `core/native/libbtcore.so`**）｜ Stars：0 ｜ Forks：0 ｜ 活跃：中低
- 依赖（`requirements.txt`）：akshare≥1.17, pandas, numpy, tkinterdnd2, paramiko（`lightgbm` 可选）
- GUI：Tkinter；入口 `app.py`/`gui.py`/`cli.py`/`launch.sh`（桌面）

## 2. 产品能力
- 本地策略研究与回测工坊：AKShare 多通道行情、自定义策略编辑器、全市场逐股回测、
  Rust 加速、AKQuant 项目生成、SSH 自动部署。

## 3. 工程质量（【源码判断】）
- `core/`：`backtest.py`、`datafeed.py`、`indicators.py`、`indicator_catalog.py`、`market.py`、
  `params.py`、`strategy_api.py`、`rust_engine.py`、`model_api.py`、`importer.py`、`quant_generator.py`。
- **A 股回测费用模型明确**（`core/backtest.py` `BacktestConfig`）：
  `commission_rate=0.00025, min_commission=5.0, stamp_tax_rate=0.0005, transfer_fee_rate=0.00001,
  slippage_bps=5.0, lot_size=100, position_pct=0.95, stop_loss_pct, take_profit_pct, max_hold_days`。
- 测试：`tests/` 12 个（test_backtest/datafeed/export/importer/market/model_api/native/quant_generator/
  remote_deploy/settings/strategies/custom_strategy）。
- 风险：含预编译二进制 `libbtcore.so`、`sample_data/`、`remote_deploy`（SSH 部署）。

## 4. 关键代码定位
| 能力 | 文件 | 符号/说明 |
|------|------|----------|
| 回测费用/滑点 | `core/backtest.py` | `BacktestConfig`, `_buy_fee`, `_sell_fee` |
| 指标目录 | `core/indicator_catalog.py`, `core/indicators.py` | — |
| 策略接口 | `core/strategy_api.py` | `normalize_signals` |
| Rust 加速 | `core/rust_engine.py`, `rust/` | — |

## 5. 复用结论
- **只借鉴设计**（MIT 允许，但 Tkinter 桌面 + Rust 二进制与我们的 Web 栈不匹配）。
- 最值得借鉴：**A 股回测费用/印花税/过户费/滑点/整手模型**、**指标目录思路**。
- 风险：预编译二进制（需审查/不建议直接引入）、样例数据授权、SSH 部署脚本（不得运行）。
