# AlphaPilot 产品需求与原型规格说明书（PRD & System Specs）

> 版本：v1.1（2026-12-27；覆盖 Phase A–Y + v0.15.0–v0.23.0 / S01）
> 状态：**Approved-as-Spec**（后续阶段唯一产品规格源；实现冲突时以 `AGENTS.md` 红线为准）
> 适用范围：AlphaPilot 个人/小微量化投研终端（A 股、离线优先、可插拔真实数据源）
> 关联文档：`docs/specs/UI_UX_DESIGN_SPEC.md`、`docs/system-architecture.md`、`docs/api-specification.md`、`AGENTS.md`

---

## 1. 产品定位与目标用户

### 1.1 一句话定位
AlphaPilot 是面向**个人及小微量化交易者**的**离线级量化投研、多账户账本管理与决策闭环终端**：以确定性计算、可追溯证据链、严格防未来函数和“只读研究、不做交易”为边界，覆盖「选股 → 回测/稳健性检验 → 自选跟踪 → 告警/简报 → 账本复盘」的完整研究工作流。

### 1.2 目标用户
| 用户画像 | 核心诉求 | 典型场景 |
|----------|----------|----------|
| 个人 A 股研究者 | 有体系地验证策略想法、避免拍脑袋 | 多因子选股、Walk-Forward/蒙特卡洛稳健性检验、回测对比 |
| 小微量化/半自动交易者 | 记录真实成交、复盘胜率与资金效率 | CSV 导入成交流水、多账户对账、FIFO 已平仓统计、月度热力图 |
| 投研工具爱好者/自托管用户 | 数据与隐私自主、本地部署、无券商凭据风险 | Docker Compose 自托管、Mock 离线基线、可选 AKShare 个人研究数据源 |

### 1.3 非目标（明确不做）
- ❌ 不接券商交易接口、不自动下单/撤单/调仓/代客交易（R1/R2）
- ❌ 不存储券商密码、验证码、交易凭据
- ❌ 不提供收益承诺、确定性买卖指令或面向公众的投顾服务
- ❌ 不伪造行情、财务、新闻、研报、回测或 AI 结果（缺失即“暂无数据”）
- ❌ 不默认第三方数据源免费/稳定/可商用（R6）；不执行用户输入代码（无 `eval`/`exec`）

### 1.4 产品原则
1. **事实与派生分离**：账本流水 `ledger_transactions` 是唯一事实源（append-only/冲正），持仓、盈亏、统计均为可重放派生结果。
2. **确定性优先**：因子评分、回测、网格搜索、Walk-Forward、蒙特卡洛均使用确定性算法与固定种子；同输入必得同输出。
3. **防未来函数**：任何信号/评分/回测只使用 `disclosed_at <= as_of` 的已披露数据。
4. **证据链可追溯**：AI 研究结论、告警触发、每日简报的每条判断必须绑定可核查数据引用或明确标注数据缺失。
5. **本地面向安全**：默认 Mock 离线；认证可选（密码 + 可选 TOTP 2FA + 可选 Passkey）；密钥只存本地环境变量。

---

## 2. 核心模块全景原型规格

系统共 13 个前端路由，按侧边栏四大分组组织；后端以领域纯函数 + REST API + 迁移为核心。

### 2.1 模块一：行情与多因子选股

**路由**：市场总览 `/`、多因子选股 `/screener`、自选关注 `/watchlist`、标的搜索/详情 `/securities`、`/securities/[securityId]`

**功能规格**
- **市场总览**：数据源徽章、指数行情、涨跌异动、数据质量告警、最近任务状态与数据健康摘要；空数据显示“暂无数据”。
- **选股器**：
  - 基础筛选：板块（主板/创业板/科创板/北交所/全部）、是否含 ST、涨跌幅区间、N 日动量、是否站上 MA20、行业。
  - 多因子横截面打分：四类因子（动量、趋势、量能、低波）权重可调；权重校验（非负、总和 > 0）并自动归一化。
  - 输出：综合评分（0~100）、分项评分、原始因子值、横截面排名；缺失因子按中性 50 分处理。
  - 筛选方案（Phase R）：登录后可保存/加载/删除 `screener_presets`（筛选条件 + 权重，仅配置，不写账本）。
  - 一键联动：多选 2~10 只带入组合回测；单行一键回测/新建告警/相关笔记。
- **自选股（Phase S 增强）**：代码/名称/行业/最新价/涨跌幅/质量徽章/相关性矩阵；每只自选股支持短标签（`tags_json` 数组）与备注（`note`），支持按标签一键筛选。
- **标的详情**：K 线（OHLCV + MA5/10/20/60 + 个人 B/S 标记，未登录隐藏个人标记）、数据溯源、质量状态、证据链简报、研究笔记。
- **全局搜索（Phase S）**：`⌘K / Ctrl+K` 命令面板支持本地股票代码/名称模糊搜索（限 10 条、零外网请求），直达个股详情或 13 个页面。

**数据与接口**
- `GET /api/v1/market/overview`、`GET /api/v1/securities`、`GET /api/v1/securities/{id}`、`GET /api/v1/securities/{id}/bars`、`GET /api/v1/securities/{id}/chart-data`
- `GET /api/v1/market/screener`、`POST /api/v1/market/screener/score`、`GET/POST/DELETE /api/v1/market/screener/presets*`（`require_auth`）
- `GET /api/v1/watchlists`、`POST /api/v1/watchlists/items`、`PATCH /api/v1/watchlists/items/{id}`、`DELETE /api/v1/watchlists/items/{id}`、`GET /api/v1/market/search?q=`
- `GET /api/v1/data-health`

**验收口径**
- 所有数据仅来自已入库 `market_bars`（`adjust_type=none`、非冲突、已披露、`quality_status=ok`），不允许网络访问。
- 因子评分对缺失数据不抛异常、退化为中性分；权重非法返回 422。
- 股票搜索不超过 10 条，代码/名称模糊匹配，无结果返回空列表。

### 2.2 模块二：多标的 / 单标的回测实验室

**路由**：回测实验室 `/backtest`（策略预设嵌入同页）

**功能规格**
- **策略白名单**：`MA_CROSS`（双均线交叉）、`MOMENTUM`（N 日动量突破）；参数范围严格校验，禁止动态代码。
- **撮合与真实度**：
  - T 日收盘生成信号（仅可见历史），T+1 开盘成交。
  - A 股 T+1 卖出限制、涨跌停拦截（主板 ±10%、创业板/科创板 ±20%、北交所 ±30%、ST/*ST ±5%）、停牌跳过（`SUSPENDED_SKIPPED`）。
  - 费用模型：佣金（含最低 5 元）、卖出单边印花税、双向过户费、滑点（bps）；整数手（100 股）。
  - 输出拦截原因、跳过质量 K 线数、费用拆解、模拟成交明细。
- **参数网格**：最多 25 组合；必须提供 IS/OOS 切分；严格按样本内指标排序（总收益/夏普/卡玛三选一），输出 OOS 衰减标注。
- **组合回测**：2~10 标的等权；`rebalance_freq=none|monthly|quarterly`；周期末信号、下一交易日开盘按 active 标的等权调仓；T+1/涨跌停/停牌/费用/现金约束；基准对比。
- **回测诊断（Phase R）**：日收益分布直方图、均值/中位数/偏度/标准差、95% 日度 VaR、滚动 60 日夏普与波动率、Top 3 回撤区间；Phase S 增补平均仓位利用率、闲置现金比例、费用拖累比（Drag Ratio）。
- **稳健性检验（Phase S）**：
  - **Walk-Forward 步进检验**：`train_days/test_days/step_days` 滑动窗口；每窗训练期网格寻优、紧接测试期 OOS 验证；拼接纯 OOS 净值曲线；输出各窗 IS/OOS 夏普、最大回撤、收益与平均性能衰减率。
  - **蒙特卡洛 / Bootstrap 压力测试**：基于回测日收益序列有放回重抽样；默认 `seed=42`、500 条路径；输出 5%/25%/50%/75%/95% 分位终值与分位净值带、极端回撤分布、95% 极端最大回撤与尾部生存概率。
- **历史横向对比（Phase S）**：多选 2~4 条已保存回测记录，日期对齐 + 归一化净值曲线、核心指标矩阵、各指标最优项高亮。
- **策略预设**：保存/加载/删除单标的或组合策略配置（结构化参数，不执行交易）。

**数据与接口**
- `GET /api/v1/backtest/strategies`
- `POST /api/v1/backtest/runs`、`GET /api/v1/backtest/runs`、`GET /api/v1/backtest/runs/{id}`、`GET /api/v1/backtest/runs/compare?ids=1,2,3`
- `POST /api/v1/backtest/grid-search`、`POST /api/v1/backtest/portfolio-run`
- `POST /api/v1/backtest/walk-forward`、`POST /api/v1/backtest/monte-carlo`
- `GET/POST/DELETE /api/v1/backtest/presets*`

**验收口径**
- 所有回测/稳健性检验接口为只读模拟（除显式回测记录落库与策略配置外），绝不写 `ledger_transactions`。
- 模拟结果必须附带“历史模拟、不构成投资建议/收益保证”声明。
- 相同输入与种子必须得到完全一致的蒙特卡洛分位结果。

### 2.3 模块三：多账户账本与归因

**路由**：组合与多账户 `/portfolio`

**功能规格**
- **多账户**：账户注册/切换/`ALL` 汇总；账户列表对不一致流水返回 `ledger_valid=false` 容错。
- **流水录入**：BUY/SELL/DIVIDEND/SPLIT/RIGHTS/FEE/ADJUST/REVERSAL；`idempotency_key` 幂等；冲正通过 `reverses_tx_id`，禁静默删除。
- **券商 CSV 导入**：preview（只读分类合法/重复/错误）→ commit（单事务、幂等指纹 `csv:<sha256>`、按账户+备注区分、重复跳过、失败回滚）；支持 `DIVIDEND`/`SPLIT`。
- **持仓派生**：加权平均成本、已实现/未实现盈亏、现金流、总市值；未估值持仓按成本计入并标注。
- **收益归因**：板块/行业权重、基准买入持有对比、已实现+未实现-费用贡献、Top 盈/亏。
- **FIFO 交易日志统计**：已平仓交易配对、胜率、盈亏比、平均持仓天数、换手率、费用率；区间 `ALL|1M|3M|6M|YTD|1Y`；CSV 导出。
- **组合风险体检**：月度收益矩阵热力图、集中度 CR1/CR3/CR5/HHI、当前/最大回撤与修复天数、规则化风险提示。
- **账本对账**：会计恒等式校验、`is_balanced`/`difference`/容差、未估值列表、CSV/JSON 导出。
- **相关性矩阵**：2~15 标的、窗口 60/120/250、共同有效交易日对齐、高相关对 (>0.7) 提示。

**数据与接口**
- `GET/POST /api/v1/accounts`、`GET/POST /api/v1/ledger/transactions`、`POST /api/v1/ledger/transactions/{id}/reverse`
- `GET /api/v1/portfolio/positions`、`/journal-stats`、`/attribution`、`/risk-report`、`/reconciliation-report`、`/correlation`
- `GET/POST /api/v1/portfolio/accounts`、`GET /api/v1/portfolio/summary`
- `POST /api/v1/portfolio/import/preview`、`POST /api/v1/portfolio/import/commit`

**验收口径**
- 账本接口无物理删除；冲正/CSV 幂等重复不产生重复流水。
- 风险体检与对账只读可重复计算；数值与账本重放一致。
- 未登录且 `AUTH_REQUIRED=true` 时不泄露任何个人账本数据。

### 2.4 模块四：站内告警、每日复盘简报与 AI 研究笔记联动

**路由**：告警中心 `/alerts`、每日简报 `/digest`、个股详情内研究笔记

**功能规格**
- **告警规则**：白名单条件（价格上下穿、涨跌幅、均线交叉 `MA_CROSS`、量能异动 `VOLUME_SPIKE` 等）；冷却期与幂等去重；触发事件绑定证据快照。
- **通知**：站内 `alert_events` + 日志；同步失败/部分失败写入站内告警（`行情同步异常`）；默认无外部 SMTP/Telegram/Webhook 推送。
- **每日简报**：确定性组装（市场概览、自选动态、持仓/告警摘要等），无新闻/财务数据时不伪造，缺失即提示暂无数据；可按交易日生成/查询。
- **AI 研究简报与笔记**：`EvidenceRef` 证据链 + 结构化 `ResearchBrief`；确定性 Provider（无 LLM Key 可用）；每条结论绑定证据；支持按 `symbol` 筛选笔记。
- **研究笔记联动**：回测结果可沉淀为结构化草稿；个股详情展示相关笔记与证据链。
- **只读 MCP**：白名单只读工具（行情/自选/账本摘要/告警/回测等），拒绝写库、Shell、文件与交易能力。

**数据与接口**
- `GET/POST/PATCH/DELETE /api/v1/alerts/rules*`、`POST /api/v1/alerts/evaluate`、`GET /api/v1/alerts/events*`
- `GET /api/v1/digest/list`、`GET /api/v1/digest/{trade_date}`、`POST /api/v1/digest/generate`
- `GET /api/v1/ai/brief`、`GET /api/v1/ai/notes`、`GET /api/v1/mcp/tools`、`POST /api/v1/mcp/rpc`

**验收口径**
- 告警只使用已披露数据；重复触发按幂等键去重；规则不得执行用户代码。
- 简报/证据链中不得出现伪造新闻、财务数字或外部来源。
- MCP 仅暴露只读白名单，写操作/危险能力必须拒绝。

### 2.5 模块五：权限与多级认证

**路由**：登录 `/login`、安全设置 `/settings/security`

**功能规格**
- **基础登录**：`AUTH_REQUIRED` 默认 `false`（本地单用户 Mock 基线）；启用后用户名 + PBKDF2 密码哈希 + HMAC 签名 HttpOnly Cookie；管理员由 `python -m app.worker.create_admin` 创建。
- **可选 TOTP 2FA**：RFC 6238；setup → 首次 6 位码 enable → 一次性返回 8 个恢复码（仅存哈希）；登录两步挑战（5 分钟 `mfa_challenge_token`）→ TOTP/恢复码验证 → 真正会话；关闭需重新验证密码或动态码；密钥加密存储。
- **可选 Passkey / WebAuthn**：登录用户可注册/列出/解绑多个 Passkey；注册与登录均使用短时（默认 5 分钟）单次挑战；验证签名与 `sign_count` 防重放；Passkey 登录成功后直接签发会话，不再触发 TOTP。
- **安全边界**：未配置 `AUTH_SECRET_KEY` / `WEBAUTHN_ORIGIN` 时相关接口返回 503 而非绕过；受保护页面对游客展示 `AuthRequiredNotice`，不发起受保护请求。

**数据与接口**
- `POST /api/v1/auth/login`、`POST /api/v1/auth/logout`、`GET /api/v1/auth/me`
- `GET /api/v1/auth/2fa/status`、`POST /api/v1/auth/2fa/setup|enable|disable|verify-login`
- `POST /api/v1/auth/passkey/register/options|register/verify|login/options|login/verify`、`GET /api/v1/auth/passkey/list`、`DELETE /api/v1/auth/passkey/{id}`

**验收口径**
- `AUTH_REQUIRED=false` 时既有只读研究/回测能力无需登录即可使用，不破坏 Mock 基线与 CI。
- 2FA 与 Passkey 均不影响未启用用户的单步登录流程。
- 挑战单次消费、过期失效；恢复码不可复用；日志与响应不得泄露密钥/哈希。

---

## 3. 端到端核心流程

### 3.1 研究闭环（选股 → 验证 → 跟踪）
1. `/screener` 设置筛选与因子权重 → 查看综合评分/分项/排名 → 保存为筛选方案。
2. 多选 2~10 只 →「一键带入组合回测」→ `/backtest` 执行组合回测（可选再平衡）。
3. 在「稳健性检验」Tab 运行 Walk-Forward 与蒙特卡洛，评估 OOS 衰减与尾部风险。
4. 保存策略预设；将标的加入自选并打标签/写备注；为关键价位/均线/量能创建告警。
5. 每日查看 `/digest` 简报与 `/alerts` 提醒；必要时在个股详情查看证据链与笔记。

### 3.2 真实交易复盘闭环
1. 在 `/portfolio` 选择/新建账户 → 手工录入或 CSV 导入成交流水（预览确认）。
2. 查看持仓派生、归因、FIFO 日志统计、风险体检与账本对账。
3. 导出复盘数据；错误流水使用冲正而非删除。
4. （可选）在 `/settings/security` 启用 TOTP / Passkey 保护账本与配置。

### 3.3 状态与异常处理约定
- 加载中/空态/错误态统一使用 `LoadingState` / `EmptyState` / `ErrorState`，错误信息来自 `ApiError` 的 `code: message`。
- 所有模拟/评分/统计接口只读；写操作仅有账本流水（append-only/冲正）、配置预设、自选标签/告警规则、认证状态。
- 未登录且启用认证时，受保护页面仅渲染 `AuthRequiredNotice`，不得先发受保护请求再显示 401。

---

## 4. 数据流与核心算法推导

### 4.1 多因子横截面 0~100 分位标准化
对每个标的，仅用已入库的未复权、非冲突、已披露日线计算原始因子：

- 动量：`mom20 = (close_t / close_{t-20} - 1) × 100%`，`mom60` 同理；数据不足则 `None`。
- 趋势：`trend20 = (close_t - MA20) / MA20 × 100%`，`trend60`（MA60）同理。
- 量能：`volume_ratio = avg(volume_{t-4..t}) / avg(volume_{t-19..t})`（20 日区间内 5 日均量 / 20 日均量）。
- 低波：`vol20 = stdev(daily_simple_returns_{20}) × sqrt(252) × 100%`（反向打分）。

横截面标准化（`percentile_scores`）：
1. 过滤 `None`/非有限值，得到有效样本数 `n`；
2. 按因子值升序排序（并列取平均秩 `avg_rank = (i + j) / 2`）；
3. 每个样本分位得分：`score = avg_rank / (n - 1) × 100`；


- [x] 历史回测 2~4 条横向对比 + 资金效率诊断
- [x] 迁移 `0016_watchlist_tags`、自选标签/备注、本地搜索、全局 `⌘K` 命令面板
- [x] 本地全量门禁通过（0 skipped、仅本地 commit，未 push/未打 tag）

## 10. v0.20.0–v0.23.0 与 S01 增量产品规格（2026-12-27 同步）

- **v0.20.0**：4 类哨兵规则（持仓偏离/市场状态切换/5 策略共振跃升/回撤与波动率突破）Dry-Run 评估与可选同步收尾分发；二维参数高原扫描（8 邻域稳健分抑制尖峰过拟合）；周报/月报 Markdown 拼装、预览、导出与一键推送；前端 lint 脚本收敛。
- **v0.21.0**：Black-Litterman 绝对/相对观点融合（先验均衡 + 置信度映射 Ω + 后验权重）、固定种子蒙特卡洛路径锥与 VaR/CVaR 尾部风险、2~4 组合对比擂台、6 因子 Spearman Rank IC 诊断。
- **今日驾驶舱（`af74b60` / `/today`）**：零后端改动的聚合首页，`Promise.allSettled` 并行聚合 F21/F19/F22/F13，卡片级降级、Deep Link、一键推送；无组合预设时温和空态引导。
- **v0.23.0（多用户全量配置中心）**：3 张用户级表（`0023_user_settings_center`），`SETTINGS_ENCRYPTION_KEY=""` 默认空、未配置时禁止写入加密凭证；敏感字段（7 渠道 Token/Webhook/Secret 与外部 API Key）仅对称加密落库，读取仅返回 `enabled`/`configured`/`masked_hint`/`last_tested_at`/`last_test_ok`；5 类偏好（交易默认、哨兵规则、周期订阅、界面偏好、因子预设）强类型边界校验；`/settings` 5 Tab 工作台与 `TodayCockpit`/`PortfolioStudioPanel`/`AlertRulesPanel` 后端偏好优先、本地回退。
- **A23 契约链路**：`backend/scripts/export_openapi.py` 离线确定性导出 `docs/openapi.json` → `npm run generate:types` 生成 `frontend/src/lib/openapi-types.ts`，CI 双向漂移检查。
- **S01 Default Deny 权限契约**：`AUTH_REQUIRED=true` 时全量 175 条路由仅 10 条公开白名单（4 条极简存活探针 `{"status":"ok"}` + 6 条认证入口），其余 165 条（含同步触发、导出、通知、诊断、设置、ingest 与详细就绪探针）强制 `require_auth`/`require_authenticated_user`，匿名统一 401；`test_auth_coverage.py` 采用白名单校验，新增未挂鉴权路由将导致 CI 失败；前端游客态隐藏写/同步/配置入口并跳过私有请求，展示「登录以解锁」。

4. 反向因子（低波）取 `100 - score`；有效样本 `n ≤ 1` 时所有标的取中性 `50`；缺失值固定 `50` 且不参与排名。

因子合成：`momentum = (mom20_score + mom60_score)/2`，`trend = (trend20_score + trend60_score)/2`，`volume = volume_score`，`low_volatility = low_vol_score`。
权重校验：仅允许四类因子键；权重必须有限且非负；总和必须 > 0；归一化为 `w_i = raw_i / Σ raw`。
综合分：`total = round(Σ w_i × factor_score_i, 2)`；按 `(-total, security_id)` 稳定排序得到 `rank`（从 1 开始）。

### 4.2 蒙特卡洛 Bootstrap 重抽样机制
输入为历史回测净值曲线导出的日简单收益率序列 `r_1..r_T`（百分比或小数单位统一处理）：

1. 固定伪随机数种子（默认 `seed = 42`），保证同输入 + 同参数可复现。
2. 对每条路径 `p = 1..N`（默认 `N = 500`）：从历史日收益中有放回独立抽取 `T` 个样本 `r_{p,1..T}`；按 `equity_{p,0} = initial_equity`，`equity_{p,t} = equity_{p,t-1} × (1 + r_{p,t})` 递推合成路径净值。
3. 每个时间点 `t` 对所有路径的净值排序，按线性插值取分位数 `5% / 25% / 50% / 75% / 95%`，形成扇形置信带与中位数路径。
4. 每条路径统计最大回撤 `MDD_p = max_t (1 - equity_{p,t} / max_{s≤t} equity_{p,s})`，得到极端回撤分布；`95% 极端最大回撤` 取回撤分布的 95% 分位（更坏尾部）。
5. 尾部生存概率：终值不低于初始净值（或设定阈值）的路径数 / 总路径数；同时输出 5%/25%/50%/75%/95% 分位终值。
6. 无收益样本/空曲线安全返回空结构；参数越界（路径数/种子/窗口）返回 422。

### 4.3 FIFO 平仓、持仓天数与盈亏推导（交易日志统计）
输入为账本流水事件按 `(business_time, id)` 升序重放：

1. 跳过 `REVERSAL` 行及被冲正的原交易（`reverses_tx_id` 集合）；费用 = `fee + tax + other_fee`。
2. `BUY / RIGHTS`：新增批次 `Lot{quantity=q, cost_per_share=(q × price + charges)/q, opened_at=business_time}`；累计投入成本与买入成交额。
3. `SPLIT`：按比例 `ratio` 扩张所有批次数量 `q ← q × (1 + ratio)`，同时每股成本 `cost_per_share ← cost_per_share / (1 + ratio)`，总成本不变。
4. `SELL`：按 FIFO 依次消耗最早批次，直到卖完或批次耗尽。对每个匹配片段：
   - 分摊卖出费用：`sell_charge = charges × (matched / sell_qty)`；
   - 成本基础：`cost_basis = matched × lot.cost_per_share`；
   - 已实现盈亏：`realized = matched × sell_price - sell_charge - cost_basis`；
   - 持仓天数：`holding_days = max(0, (close_time - lot.opened_at).days)`；
   - 收益率：`return_pct = realized / cost_basis × 100%`。
5. 一次卖出与多个批次匹配会产生多条已平仓记录；区间筛选仅过滤统计与展示（`close_time >= since`），FIFO 批次始终从全量历史构建以保证成本正确。
6. 统计口径：胜率 = 盈利平仓数 / 总平仓数；盈亏比 = 平均盈利 / |平均亏损|；平均持仓天数 = 所有平仓记录均值；换手率 = `(买入成交额 + 卖出成交额) / 累计投入成本`；费用率 = 累计费用 / 买入成交额 × 100%。

### 4.4 账本会计恒等式对账
由账本流水重放得到现金 `cash`、持仓市值 `Σ market_value`、已实现盈亏 `realized_pnl`、分红 `dividends`、未实现盈亏 `unrealized_pnl`：

- 左侧：`left = realized_pnl + dividends + unrealized_pnl`
- 右侧：`right = cash + total_market_value`
- 残差：`difference = round(left - right, 2)`
- 平账判定：`is_balanced = |difference| ≤ tolerance`（默认 1 分 `0.01`）。
- 未估值持仓（无可用收盘价）：市值按成本计入、未实现按 0 计入，并在 `unvalued_positions` 中标注，避免伪造估值。
- 说明：买入费用已资本化进含费成本，因此费用已反映在已实现/未实现盈亏中，`fees` 仅作信息展示，不重复出现在恒等式左侧。

### 4.5 TOTP 2FA 注册与验证时序
1. **绑定**：已登录用户调用 `POST /auth/2fa/setup` → 服务端生成随机 Base32 密钥，加密存储，返回 `secret + otpauth_uri`（此时未启用）。
2. **启用**：`POST /auth/2fa/enable` 提交 6 位动态码 → 服务端用当前时间步长及容许窗口验证；成功则标记 `totp_enabled=true`、记录验证时间，并生成 8 个一次性恢复码（仅保存哈希）仅本次响应返回。
3. **登录**：`POST /auth/login` 校验用户名/密码；若已启用 2FA，则不下发会话 Cookie，只返回短时 `mfa_challenge_token` 与 `mfa_required=true`；前端进入第二步。
4. **验证**：`POST /auth/2fa/verify-login` 携带挑战 token + 动态码/恢复码；校验挑战有效性、TOTP 或恢复码（成功即消费）后，签发正常 HttpOnly 会话 Cookie。
5. **关闭**：`POST /auth/2fa/disable` 需再次校验当前密码或有效 TOTP 动态码。

### 4.6 WebAuthn / Passkey 注册与验证时序
1. **注册选项**：已登录用户调用 `POST /auth/passkey/register/options`；服务端按 `rp_id/rp_name` 生成注册选项，排除已绑定凭据，保存短时（默认 300s）单次挑战并返回 `challenge_id + options`。
2. **注册验证**：浏览器 `navigator.credentials.create()` 生成 attestation；`POST /auth/passkey/register/verify` 携带 `challenge_id + credential`；服务端消费挑战、校验 origin/rpId/attestation 与签名，持久化 `credential_id/public_key/sign_count/transports/device_name`。
3. **登录选项**：`POST /auth/passkey/login/options`（可选用户名）返回认证选项 + 单次挑战；若用户已绑定多个 Passkey 则下发 allowCredentials。
4. **登录验证**：浏览器 `navigator.credentials.get()` 生成 assertion；`POST /auth/passkey/login/verify` 校验挑战、签名与 `sign_count` 单调递增（防重放）；成功后直接签发正常会话 Cookie（不再触发 TOTP）。
5. **管理**：登录用户可 `GET /auth/passkey/list` 查看设备信息与最近使用时间，`DELETE /auth/passkey/{id}` 解绑；挑战默认进程内存储，单实例部署语义明确。

---

## 5. 非功能需求与质量基线

| 维度 | 要求 |
|------|------|
| 可复现性 | 除认证挑战随机数与种子外，评分/回测/网格/Walk-Forward/蒙特卡洛（固定 seed）结果确定可复现 |
| 性能 | 选股/回测接口在 15 标的 × 130~500 日 Mock 数据上秒级返回；前端图表使用原生 SVG 无重型依赖 |
| 可访问性 | 语义化按钮/表单 label；键盘可关闭命令面板/抽屉；颜色不作为唯一信息载体 |
| 安全性 | 无 `eval`/`exec`；密钥不入库不入 Git；密码/恢复码/挑战仅存哈希或短时内存；无券商接口 |
| 可逆性 | 每个 Alembic 迁移支持 `upgrade → downgrade -1 → upgrade`；配置类表可删，账本事实不可静默删改 |
| 可观测性 | 任务落 `job_runs`、同步落 `market_sync_runs`、告警落 `alert_events`；同步失败自动转站内告警 |
| 质量门禁 | 后端 ruff / format / mypy / Alembic 往返 / pytest 0 skipped；前端 tsc / vitest / build；CI 强制 PostgreSQL 16 |

## 6. 接口与错误规范（摘要）
- 统一前缀 `/api/v1`；错误体 `{"detail":{"error":{"code":"...","message":"..."}}}`。
- 常见错误码：`validation_error` 422、`not_found` 404、`duplicate_preset` 409、`unauthorized` 401、`auth_not_configured`/`passkey_not_configured` 503。
- 分页参数 `limit/offset`；列表响应统一含 `items/total/limit/offset`（或既定数组结构）。
- 权限契约（S01 起）：`AUTH_REQUIRED=true` 时采用 **Default Deny**，仅公开白名单 10 条（极简存活探针 + 认证入口）免登录；其余全部 165 条路由强制 `require_auth`/`require_authenticated_user`，匿名统一 401（详见 `docs/reports/S01_GUEST_PERMISSION_HARDENING.md`）。`AUTH_REQUIRED=false` 保留本地单用户基线。

## 7. 演进与验收清单（Phase S 范围）
- [x] PRD & UI 设计系统进入 `docs/specs/` 作为规格源
- [x] 全站金融终端 UI 焕新（自适应深浅色、分组侧边栏、顶栏命令区、图表统一）
- [x] Walk-Forward 步进检验 + 蒙特卡洛 Bootstrap + `/backtest` 稳健性 Tab
