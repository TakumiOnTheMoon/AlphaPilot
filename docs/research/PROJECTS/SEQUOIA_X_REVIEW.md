# Sequoia-X 评估

## 1. 基本信息
- 仓库：https://github.com/sngyai/Sequoia-X ｜ 检查日期：2026-12-23
- 默认分支：`master` ｜ HEAD：`6a74fed`（2026-12-21）
- License：**无 LICENSE 文件**（GitHub API `license: null`）⚠️
- 语言：Python ≥3.10 ｜ Stars：9473 ｜ Forks：1819 ｜ 活跃：高（2026-12-21 推送）
- 依赖：`akshare`, `baostock`, `tickflow`, `pydantic-settings`, `python-dotenv`, `rich`, `pandas`, `requests`（`pyproject.toml`）
- 存储：SQLite（`data/engine.py` 建 `stock_daily`/`stock_instrument`/`stock_no_trade`）
- 运行：CLI `main.py` + `crontab`（`15 19 * * 1-5`）+ Dockerfile
- 测试：`tests/` 12 个测试文件（pytest + hypothesis + pytest-mock）

## 2. 产品能力
- 定位：A 股**收盘后自动选股 + 飞书推送**（无 Web 全栈）。
- 内置策略：TurtleTrade / MaVolume / HighTightFlag / LimitUpShakeout / UptrendLimitDown / RpsBreakout / PrivatePlacement。
- 数据源可切换（TickFlow 默认 + BaoStock/AkShare/Tushare），带备用顺序。

## 3. 工程质量（【源码判断】）
- 目录清晰：`core/ data/ strategy/ notify/`。
- **Provider 抽象**：`data/providers/base.py` 的 `MarketDataProvider(Protocol)` + `create_provider()`；
  含 `ProviderError/AccessDenied/RetriesExhausted`、**时间预算**（`provider_deadline`/`remaining_provider_time`）、重试退避。
- 数据质量：【已验证】`engine.py` 校验 OHLC 有限/非负、范围校验、覆盖率检查（`_check_daily_coverage`/`_check_exchange_coverage`）、
  停牌表 `stock_no_trade`、交易日历 `trading_days()`。
- 有 `ruff` + `pytest` 配置。测试较全。

## 4. 关键代码定位（证据）
| 能力 | 文件 | 符号 |
|------|------|------|
| Provider 接口 | `sequoia_x/data/providers/base.py` | `MarketDataProvider`, `Instrument`, `DailyBar`, `provider_deadline` |
| 数据引擎 | `sequoia_x/data/engine.py` | `DataEngine`, `_write_batch`, `_check_daily_coverage` |
| 策略基类 | `sequoia_x/strategy/base.py` | `BaseStrategy(ABC).run()` |
| 通知 | `sequoia_x/notify/feishu.py` | 飞书推送 |

## 5. 复用结论
- **只借鉴设计**（**禁止复制源码**，因无许可证）。
- 可借鉴：Provider Protocol、时间预算/重试边界、数据覆盖率质量检查、停牌表、交易日历思路。
- 不适用点：CLI 为主、无 Web/登录/规则通知/持仓等；无许可证是硬性不可复用。
- 许可证风险：**高**（无 LICENSE → 默认保留所有权利）。
