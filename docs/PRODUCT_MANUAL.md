# AlphaPilot 产品说明书（使用与运维视角）

> 适用版本：2026-12-27 当前 `origin/main` = `93e578d`（`S01`；迁移 head `0023_user_settings_center`）。
> 本文档面向**使用者与运维人员**，说明每个页面/功能的用途、操作方式与指标口径。
> **重要边界**：AlphaPilot 只做研究辅助与提醒，**不接入券商、不自动下单、不承诺收益**；所有分析均基于本地可信数据，缺失即显示 `None` / `—`，不伪造。

---

## 1. 产品概览与核心模块导航

AlphaPilot 是面向个人 A 股投资者的研究、行情分析、策略观察、风险提示与交易记录平台。所有分析、提醒仅供研究参考，用户须自行在**券商官方渠道手动下单**。

### 1.1 页面导航总览

左侧 `Nav` 菜单（桌面端分组侧边栏 / 移动端抽屉）与顶部栏（数据源徽标、实时报价状态、未读提醒、主题切换、⌘K 命令面板）组织全部功能：

| 菜单 / 路由 | 页面用途 | 适用场景 |
|-------------|----------|----------|
| `/` **市场总览** | 数据健康摘要、核心指数、活跃标的快照 | 每日开盘/收盘快速扫一眼全局 |
| `/today` **今日驾驶舱** | 市场环境徽章、偏离预警/BUY-SELL 笔数、风险集中度 Top4、巡检摘要与一键推送 | 一屏掌握今日组合与自选要点 |
| `/settings` **设置中心** | 7 渠道加密凭证、外部 API 凭证、交易默认、哨兵规则与订阅、界面偏好 | 多设备同步个人配置（需登录） |
| `/` **市场总览** | 行情概览、数据源订阅与信号速览 | 快速查看市场与策略信号 |
| `/screener` **多因子选股** | 多因子横截面评分 + 自定义权重 + 筛选方案持久化 + Rank IC 诊断 | 按动量/趋势/量能/低波筛选候选标的 |
| `/watchlist` **自选关注** | 自选股列表、标签/备注、实时报价、相关性 | 管理持续跟踪的标的池 |
| `/digest` **每日简报** | 盘后确定性汇总（行情/同步/告警摘要） | 收盘后复盘当日要点 |
| `/securities` **标的搜索** | 标的检索与列表 | 找到具体标的进入详情 |
| `/securities/[securityId]` **标的详情** | K 线图、溯源、AI 证据链、`SymbolAnalyticsCard`、`RiskStressPanel`、研究笔记 | 单标的深度研究与风险体检 |
| `/backtest` **回测实验室** | 5 策略回测、参数网格、稳健性、组合回测、多策略对比、组合微调、参数热力图、严格状态机 | 策略验证与组合权重研究 |
| `/alerts` **告警中心** | 观察规则与站内提醒 | 设置价格/涨跌幅/均线/量能等提醒 |
| `/portfolio` **组合与多账户** | 投资账本、持仓派生、交易复盘、对账、归因；组合工作室（BL 观点融合/蒙特卡洛/参数高原/对比擂台） | 记录交易、查看盈亏与归因、开展组合研究 |
| `/system` **系统状态** | 数据源、同步流水线、通知状态、MCP 白名单、数据健康体检 | 关注系统与数据运行状态 |
| `/diagnostics` **运维诊断** | DB 延迟/表容量、同步成功率、冷却后端、运行事件流、数据质量巡检 | 运维排障与数据质量巡检 |
| `/settings/security` **安全设置** | 会话管理、2FA、Passkey、审计时间线 | 账户安全与会话维护 |
| `/login` **登录** | 登录 / 2FA / Passkey | `AUTH_REQUIRED=true` 时使用 |

---

## 2. 核心功能操作指引与口径说明

### 2.1 回测实验室（`/backtest`）

顶部为「**内置策略 / 标的 / 参数 / 区间 / 资金 / 费用 / A 股规则**」表单，右侧/下方为结果区与多个 Tab（单标的、多标的组合、稳健性、组合合成、参数热力图、多策略对比、组合微调）。

#### 2.1.1 五个内置策略与参数

| 策略（`strategy`） | 中文名 | 参数 | 默认 | 含义 |
|--------------------|--------|------|------|------|
| `MA_CROSS` | 双均线交叉 | `fast_window` / `slow_window` | 5 / 20 | 快线上穿慢线满仓、下穿清仓 |
| `MOMENTUM` | N 日动量突破 | `lookback_window` / `threshold_pct` | 10 / 2.0 | 过去 N 日涨幅达阈值满仓，否则清仓 |
| `bollinger_reversion` | 布林带均值回归 | `window` / `num_std` | 20 / 2.0 | 收盘跌破下轨买入，回升中轨/上轨卖出 |
| `turtle_breakout` | 海龟唐奇安通道突破 | `entry_window` / `exit_window` | 20 / 10 | 收盘突破前 N 日最高价买入，跌破前 M 日最低价卖出 |
| `rsi_reversion` | RSI 超买超卖 | `rsi_window` / `oversold` / `overbought` | 14 / 30 / 70 | RSI 下穿超卖拐头买入，上穿超买卖出 |

**撮合与风控**（所有策略共用，Phase H 起）：T 日收盘信号、T+1 开盘成交；A 股 T+1、涨跌停（按板块自动识别 主板 10% / 科创创业 20% / 北交所 30% / ST ±5%）、停牌跳过、整手（100 股）、完整费用（最低佣金 5 元、卖出单边印花税、双向过户费）、滑点。

#### 2.1.2 两种执行模式（`execution_model`）

| 执行模式 | 取值 | 行为 | 适用场景 |
|----------|------|------|----------|
| 无状态目标仓位（默认） | `stateless_target_weight` | 每个 bar 依据**可见滑窗**独立重算目标仓位（1=满仓 / 0=空仓）；`turtle_breakout` 与 `rsi_reversion` 为**无状态近似**（不携带跨 bar 持仓状态） | 快速横向比较、参数网格、Walk-Forward、蒙特卡洛等批量研究 |
| 严格状态机 | `stateful_event` | 逐 bar 维护**真实持仓状态**：`turtle_breakout` 真·N 日突破开仓 / 跌破 M 日低点平仓（持仓期**不被滑窗提前踢出**）；`rsi_reversion` 跌破 oversold 开仓 / 升破 overbought 平仓 | 需要精确持仓与成交审计的复盘 |

- **切换位置**：`/backtest` 在 `turtle_breakout` / `rsi_reversion` 下会显示「执行模式」下拉框（无状态近似 / 严格状态机）。
- **无状态近似徽标**：`turtle_breakout` / `rsi_reversion` 结果头部会显示「无状态近似口径」徽标；切到严格状态机后显示执行统计面板。
- 默认值为 `stateless_target_weight`，**完全向后兼容**，既有回测零回归。

#### 2.1.3 成交明细与执行统计（严格状态机）

严格状态机结果新增：
- **执行统计卡片**：平均持仓天数、盈亏比（Profit Factor）、期望值（Expectancy）、最长连亏。
- **成交明细表**：日期 / 方向 / 价格 / 数量 / **原因码** / 持仓天数 / 已实现盈亏。原因码：`breakout_entry`、`channel_exit`、`rsi_oversold_entry`、`rsi_overbought_exit`。
- **接口响应默认截断 200 条**成交明细（`simulated_fills_truncated=true` 时提示）；**完整明细用「导出完整成交明细 CSV」**（`POST /api/v1/backtest/runs/execution-fills.csv`，UTF-8 BOM + 公式注入防护）。

#### 2.1.4 多策略对比与组合微调

- **多策略对比**（`POST /api/v1/backtest/compare-strategies`）：同一标的/区间一键跑全部 5 个策略，输出横向指标、最优夏普/最低回撤高亮与**口径说明**；`/export.csv` 导出（BOM + 防注入）。`turtle_breakout`/`rsi_reversion` 显示「无状态近似」徽标可展开口径说明。
- **组合微调**（`POST /api/v1/backtest/portfolio-mix`）：勾选已保存回测 1~5 条，拖动滑块/输入权重（自动归一化，全零拒绝），实时计算组合指标与**子策略相关性矩阵**（表对角=1、对称）。**纯模拟，不写账本**。

#### 2.1.5 其他能力

- **参数网格**（`/backtest/grid-search`）：仅按**样本内（IS）**指标排序（`in_sample_total_return` / `in_sample_sharpe` / `in_sample_calmar`），标注 OOS 衰减，防过拟合。
- **Walk-Forward / 蒙特卡洛**（`/backtest/walk-forward`、`/backtest/monte-carlo`）：滚动训练/测试与固定种子 Bootstrap 稳健性检验。
- **参数热力图**（`/backtest/param-heatmap`）：双参数 2~6 × 2~6 网格，识别高原/尖峰。
- **多标的等权组合**（`/backtest/portfolio-run`）：2~10 标的，支持定期再平衡（none/monthly/quarterly）。
- **策略预设**（`/backtest/presets`）：保存/加载/删除常用结构化参数。

---

### 2.2 单标的 Analytics 快照（`SymbolAnalyticsCard`，标的详情页）

基于本地**可信日线**（`quality_status=ok`、非冲突、已披露、未复权 `adjust_type=none`）计算的确定性快照，可通过 `/api/v1/research/{symbol}/analytics/snapshot`（`require_auth`）幂等 upsert，`/history`（`limit`≤180、`order=asc|desc`）查询历史。

| 指标 | 口径 |
|------|------|
| 年化波动率 | 日简单收益标准差 × √252 |
| 夏普比率 | （日收益均值 − 无风险日利率）/ 日收益标准差 × √252（默认无风险 2%） |
| 最大回撤 | 收盘价序列峰谷最大回撤 |
| 均线排列 | MA5/10/20/60 多空排列状态（多头/空头/纠缠） |
| RSI(14) | Wilder 平滑相对强弱指标 |
| 布林位置 | 最新收盘在 20 日 ±2σ 带内位置（0~1 夹紧） |
| 趋势评分 | 有界 −100~100 启发式（均线+动量+RSI 倾斜） |
| **Beta** | `Cov(r_s, r_b) / Var(r_b)`（提供基准且重叠 ≥20 交易日时计算） |
| **年化 Alpha** | 简化年化超额收益 `mean(r_s − beta·r_b) × 252` |
| **基准相关系数** | 日收益相对基准的皮尔逊相关系数 |

**基准缺失/样本不足时**：未提供 `benchmark_symbol`、共同交易日 <20 或基准方差为 0 时，**Beta / Alpha / 基准相关系数 / benchmark_window_days 返回 `None`**（前端显示 `—` 并附说明），**不抛错**。

前端卡片同时展示**SVG 趋势折线图**（切换查看 趋势评分 / 夏普比率 / 年化波动率），无快照时显示空态与「立即生成快照」按钮（可输入可选基准代码）。


---

### 2.3 压力测试模拟器（`RiskStressPanel`，标的详情页）

`POST /api/v1/research/risk/stress-test`（`require_auth`，纯参数/历史收益率冲击，**固定随机种子**可复现，不写账本）；`/export.csv` 可导出对比表（BOM + 防注入）。

| 情景（`scenario`） | 含义 |
|--------------------|------|
| `equity_crash_20` | 急跌 -20%（收益率序列中点一次性 −20% 冲击 + 波动率放大 ×1.5） |
| `vol_spike_2x` | 波动率翻倍（块重采样 + 波动率 ×2，`seed` 固定保证确定性） |
| `correlation_to_one` | 相关性收敛至 1.0（分散化失效，组合波动率升至独立策略波动率均值） |
| `liquidity_slippage` | 高滑点冲击（每次换手额外 15bps 成本重算净值与夏普） |

每个情景输出**冲击前后对比**：总收益、年化收益、夏普、最大回撤、**VaR 95%**、**CVaR 95%**。

- **VaR95 / CVaR95**：日收益分布左尾 5% 分位（VaR）与尾部均值（CVaR）；通常 `CVaR ≤ VaR`（更极端的平均损失）。均为收益口径（负值表示损失）。
- **滚动风险**：Rolling Volatility / Rolling Sharpe / Rolling MaxDrawdown（默认窗口 60）。
- **Top 5 回撤区间**：按深度排序，含起止/谷底/修复日期、深度、持续交易日、修复交易日（未修复则 `recovered=false`）。
- 前端：情景对比表 + Top 5 回撤时间条 + 滚动夏普 SVG 折线图；无数据时显示空态提示，点击「运行压力测试」触发。

---

### 2.4 数据质量深度巡检（`DataQualityAuditPanel`，`/diagnostics` 页）

`POST /api/v1/research/data-quality/audit`（`require_auth`，可按标的列表或抽样；摘要可选写入 `system_runtime_events`）；`GET /api/v1/research/data-quality/audit/latest` 读取最近一次报告。

| 问题码（`code`） | 严重级别 | 规则 | 修复建议码 |
|------------------|----------|------|------------|
| `missing_trading_days` | warning | 相邻交易日间隔 > `gap_threshold_days`（默认 5 天） | `RESYNC_RANGE` |
| `abnormal_jump` | warning | 单日涨跌幅绝对值 > `jump_threshold_pct`（默认 11%） | `MANUAL_REVIEW` |
| `ohlc_violation` | critical | `high < max(open,close)` 或 `low > min(open,close)` 或价格 ≤ 0 | `MANUAL_REVIEW` |
| `zero_volume_volatile` | warning | 成交量为 0 但价格波动 > 3% | `MANUAL_REVIEW` |
| `snapshot_stale` | info | 最新日线晚于最新 `symbol_analytics_snapshots.as_of_date` | `RECOMPUTE_SNAPSHOT` |

**修复建议码处理指引**：
- `RESYNC_RANGE`：调用受控历史回填 `POST /api/v1/system/backfill` 补齐缺口区间日线（仅 AKShare，默认 Mock 模式可忽略）。
- `RECOMPUTE_SNAPSHOT`：在标的详情页「分析快照」卡片点击「保存当前快照」（或批量快照刷新 `POST /api/v1/research/snapshots/batch`）重算快照。
- `MANUAL_REVIEW`：人工核验该日线（可能为真实涨跌停/退市/除权或脏数据），必要时修正数据源。

前端面板：问题分布（按 `code` 计数）、严重级别筛选下拉、明细表（标的/日期/类型/级别/信息/建议），并提供「复制修复建议」按钮。

---

### 2.5 系统诊断页（`/diagnostics`）

`GET /api/v1/system/diagnostics/summary`（`require_auth`）聚合返回；`POST /api/v1/system/diagnostics/cleanup`（`require_auth`）清理过期记录。

| 指标 | 解读 |
|------|------|
| **DB 延迟(ms)** | `SELECT 1` 往返耗时，用于判断数据库响应是否异常 |
| **Alembic 版本** | 当前迁移 head（应为 `0022_request_metrics_and_alerts`） |
| **关键表行数** | 白名单表：`symbol_analytics_snapshots`、`alert_cooldowns`、`sync_job_runs`、`system_runtime_events`、`backtest_runs`、`auth_audit_logs` |
| **近 24h / 7d 同步任务** | 运行次数、成功率、平均耗时、最近失败原因 |
| **冷却后端 + 有效冷却键** | 当前 `ALERT_COOLDOWN_BACKEND`（`memory`/`db`）与未过期冷却键数量 |
| **近期异常事件** | 最近 warning/error 运行事件（可按 `severity`/`source` 过滤） |

- **「一键清理过期记录」适用时机**：清理**已过期**的 `alert_cooldowns` 与超过 30 天的 `system_runtime_events`，防止表膨胀。属于安全清理（只删过期/超期行），建议定期或在事件/冷却键异常增多时执行；点击后需二次确认。
- 页内还挂载「数据质量巡检」面板（见 §2.4）。
- 可选慢请求：`REQUEST_LOG_SLOW_MS > 0` 时才记录超阈值慢请求事件（默认 `0` 零开销）。

---

## 3. 配置开关速查表

> 均位于本地 `.env.local` / 线上 `.env.production`（永不入库）；仓库仅 `.env.example` 脱敏模板。

| 环境变量 | 默认值 | 取值 | 启用建议 |
|----------|--------|------|----------|
| `AUTH_REQUIRED` | `false` | `true` / `false` | **线上务必 `true`**（启用 `require_auth` 权限收口）；CI/本地默认 `false` 保持零登录基线 |
| `AUTO_SYNC_ENABLED` | `false` | `true` / `false` | 需后台定时「增量日线→告警评估→每日简报」时开启（须 AKShare 同步启用 + `SCHEDULER_ENABLED`） |
| `NOTIFY_TELEGRAM_ENABLED` | `false` | `true` / `false` | 需要 Telegram 实时告警推送时开启（须配置 `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID`，密钥仅存 `.env.production`） |
| `REALTIME_QUOTES_MODE` | `disabled` | `disabled` / `direct` / `ingest` | 国内服务器直连腾讯主/新浪备用 `direct`；海外仅接收外部推送用 `ingest`（须 `QUOTES_INGEST_TOKEN`）；CI/本地保持 `disabled` 零外网 |
| `ALERT_COOLDOWN_BACKEND` | `memory` | `memory` / `db` | 单实例用 `memory`；**多实例部署必须切 `db`**（PostgreSQL `alert_cooldowns` 表，原子 `try_acquire` 跨实例共享） |
| `REQUEST_LOG_SLOW_MS` | `0` | 0 ~ 600000（毫秒） | `0` 关闭零开销；需排查慢接口时设为阈值（如 `800`），触发时记录 `slow_request` 运行事件到 `/diagnostics` |

> 其余（`MARKET_DATA_PROVIDER`、`AKSHARE_SYNC_ENABLED`、`BACKTEST_RISK_FREE_RATE` 等）见 `.env.example` 与 `docs/deployment.md`。

---

## 4. 已知限制与边界

- **严格状态机覆盖范围**：`stateful_event` 仅支持 `turtle_breakout` / `rsi_reversion`；其余策略会回退到 `stateless_target_weight`（对 `stateless` 导出成交明细 CSV 返回 `422`）。
- **响应截断**：回测接口响应中的 `simulated_fills` 默认截断至 **200 条**；完整成交明细务必使用 CSV 导出端点。
- **诊断事件 best-effort**：`record_runtime_event` 写库失败会被吞掉（仅记 warning 日志），**不影响业务请求**；不保证事件 100% 落库。
- **压力测试为参数冲击模拟**：基于日收益率序列的确定性冲击（如 `correlation_to_one` 用波动率放大近似分散化失效、`liquidity_slippage` 以符号翻转代理换手），非真实历史危机情景库，仅供抗压估计。
- **Analytics 基准口径**：`alpha_annualized` 为简化超额收益（非严格 CAPM）；未提供基准/重叠 <20/零方差时相关字段为 `None`，前端显示 `—`。
- **批量快照刷新**：单实例受 advisory lock 保护；`dry_run` 纯只读（不写快照表、不写 `sync_job_runs`）；单标的失败记入 `errors[]` 不中断整体。
- **清理接口幂等**：`/system/diagnostics/cleanup` 只删除过期 cooldown 与超期 runtime 事件，不触碰账本。
- **账本红线**：所有分析/回测/压力测试/诊断/巡检**均不写入 `ledger_transactions`**，不触发任何交易或下单。
- **数据源**：默认 `MARKET_DATA_PROVIDER=mock` 离线确定性数据；AKShare/BaoStock 仅用户授权后启用，**仅限个人研究/非商用**。



## 4. 权限与多用户配置中心（v0.23.0 / S01）

- **Default Deny（S01）**：`AUTH_REQUIRED=true` 时仅 10 条公开白名单（4 条极简存活探针 `{"status":"ok"}` + 6 条认证入口）免登录；同步触发、导出、通知推送、诊断、设置、`market/quotes/ingest` 与详细就绪探针等 165 条路由全部需登录（匿名 401）。游客态前端会隐藏/锁定写与配置入口并跳过私有请求，显示「登录以解锁」。完整清单见 `docs/reports/S01_GUEST_PERMISSION_HARDENING.md`。
- **个人加密配置中心（`/settings`）**：需登录访问；`SETTINGS_ENCRYPTION_KEY` 默认空，未配置主密钥时保存 Token/Webhook/Secret/API Key 返回 503 指引，绝不明文落库；读取仅展示 `enabled`、`configured`、末尾四位掩码 `****a3f9` 与最近测试结果；密码框留空表示保持原密钥。5 类偏好（交易默认、哨兵规则、订阅、界面、因子预设）按 `current_user.id` 隔离并在多设备同步。
- **OpenAPI 契约**：`docs/openapi.json` 为唯一契约源，前端类型 `frontend/src/lib/openapi-types.ts` 由 `npm run generate:types` 生成，CI 自动检查漂移。

