# AlphaPilot 原型图与信息架构图（Prototypes & IA）

> 适用版本：2026-12-27 当前 `origin/main` = `93e578d`（`S01`；迁移 head `0023_user_settings_center`）。
> 所有图表使用 **GitHub / VS Code 原生可渲染的 Mermaid**；线框为低保真 Markdown 结构示意，用于验收与实现对齐（实际 UI 遵循 `docs/specs/UI_UX_DESIGN_SPEC.md`）。

---

## 1. 全局信息架构图（Sitemap / Navigation Flow）

```mermaid
flowchart TD
    Root(["AlphaPilot 应用"]) --> Nav["Nav 侧边栏 + 顶栏<br/>(数据源徽标 / 实时报价 / 未读提醒 / 主题 / ⌘K)"]

    Nav --> Overview["/ 市场总览"]
    Nav --> Screener["/screener 多因子选股"]
    Nav --> Watchlist["/watchlist 自选关注"]
    Nav --> Digest["/digest 每日简报"]
    Nav --> Securities["/securities 标的搜索"]
    Securities --> Detail["/securities/[securityId] 标的详情"]
    Watchlist --> Detail
    Nav --> Backtest["/backtest 回测实验室"]
    Nav --> Alerts["/alerts 告警中心"]
    Nav --> Portfolio["/portfolio 组合与多账户"]
    Nav --> System["/system 系统状态"]
    Nav --> Diagnostics["/diagnostics 运维诊断"]
    Nav --> Security_settings["/settings/security 安全设置"]
    Nav --> Login["/login 登录"]

    Screener -->|一键带入回测| Backtest
    Screener -->|新建告警| Alerts
    Watchlist -->|查看详情| Detail
    Detail -->|压力测试/分析快照| Diagnostics
    System --> Diagnostics
    Login -->|AUTH_REQUIRED=true 未登录重定向| Nav
```

**顶栏 ≤ 移动端**：侧边栏折叠为抽屉（`Nav` 汉堡按钮），其余布局自适应深浅色主题与窄屏。

---

## 2. 关键页面低保真原型布局

### 2.1 回测实验室 `/backtest`

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Nav │ 数据源徽标 · 实时状态 ● · 未读提醒 · 主题 · ⌘K                        │
├──────────────────┬───────────────────────────────────────────────────────┤
│ 回测表单          │ 结果区 Tab：单标的 | 组合 | 稳健性 | 组合合成 | 热力图 │
│ 标的 / 策略下拉   │          | 多策略对比 | 组合微调                      │
│ 参数（随策略变化）│ ─────────────────────────────────────────────────────  │
│ 执行模式切换      │ [单标的]  回测结果 #id · 策略 · 标的  ● 无状态近似徽标 │
│  (turtle/rsi)     │  ┌────────┬────────┬────────┬────────┐              │
│ 开始/结束日期     │  │总收益  │年化    │夏普    │最大回撤│ 指标卡         │
│ 初始资金/费率/滑点│  └────────┴────────┴────────┴────────┘              │
│ A 股规则 (T+1/涨停)│ [严格状态机面板] 平均持仓|盈亏比|期望值|最长连亏     │
│ 基准 / 切分日期   │    成交明细表: 日期 方向 价格 数量 原因码 持仓 盈亏    │
│ [执行回测]        │    [导出完整成交明细 CSV]                              │
│                  │ 净值曲线 SVG (策略 vs 基准 + IS/OOS 切分线)            │
│                  │                                                        │
│ ── 多策略对比 Tab ──  可排序对比表 (最优夏普★/最低回撤★) + 口径徽标 + CSV  │
│ ── 组合微调 Tab ────  勾选1~5回测 · 权重滑块 · [等权分配]                 │
│                       组合指标卡 + 子策略相关性矩阵热力表                  │
└──────────────────┴───────────────────────────────────────────────────────┘
```

状态流转（Tab 覆盖 `page.tsx` 的 `tab` state）：表单 `submit` → `POST /backtest/runs` → `current` 结果；
`execution_model=stateful_event` 时渲染 `[data-testid=stateful-execution-panel]`（统计卡 + 成交明细表）。


### 2.2 标的详情页 `/securities/[securityId]`

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Nav │ 数据源徽标 · 实时 ● · 未读 · 主题 · ⌘K                                 │
├──────────────────────────────────────────────────────────────────────────┤
│ 标的头部：代码 名称 · 最新价/涨跌(HF 实时闪烁) · 质量徽标                   │
│ ── K 线图 KlineChart (蜡烛/折线 · 均线 · B/S · 十字准星 · 成交量 · 1M/3M...) │
│ ── 行情溯源表（来源 / 披露时间 / 质量 / 冲突）                              │
│ ── 证据链 EvidenceBriefCard（AI 证据链 · 每条结论绑定证据）                 │
│ ── 分析快照 SymbolAnalyticsCard                                           │
│    [可选基准输入] [保存当前快照 / 立即生成快照]                             │
│    指标卡：波动率 Beta 夏普 最大回撤 均线排列 RSI 布林位置 趋势评分          │
│            年化Alpha 基准相关系数 最新收盘 MA20                             │
│    趋势图 SVG：[趋势评分][夏普比率][年化波动率] 切换                         │
│    历史对比表（近 N 条，tabular-nums）                                      │
│ ── 压力测试 RiskStressPanel                                                │
│    [运行压力测试] 情景对比表(前→后) · Top5 回撤时间条 · 滚动夏普 SVG        │
│ ── 研究笔记 ResearchNotesPanel                                            │
└──────────────────────────────────────────────────────────────────────────┘
```

`SymbolAnalyticsCard` 在 `benchmark_symbol` 缺失或重叠<20 时，Beta/ Alpha/相关系数显示 `—`（tooltip 说明）。

---

### 2.3 系统诊断页 `/diagnostics`

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Nav │ 数据源徽标 · 实时 ● · 未读 · 主题 · ⌘K                                 │
├──────────────────────────────────────────────────────────────────────────┤
│ 运维诊断  [轻量自闭环 · 本地 PostgreSQL]                       [刷新]      │
│ ┌──────────┬──────────┬──────────┬──────────┐                           │
│ │DB延迟(ms)│Alembic版本│冷却后端  │有效冷却键│   概览卡片                 │
│ └──────────┴──────────┴──────────┴──────────┘                           │
│ 关键表行数：symbol_analytics_snapshots / alert_cooldowns / sync_job_runs  │
│             system_runtime_events / backtest_runs / auth_audit_logs       │
│ ┌────────────────────────┬────────────────────────┐                     │
│ │近 24h 同步任务 成功率 │近 7d 同步任务 成功率    │  SyncCard            │
│ │平均耗时 / 最近失败     │平均耗时 / 最近失败      │                     │
│ └────────────────────────┴────────────────────────┘                     │
│ ── 数据质量巡检 DataQualityAuditPanel                                     │
│    [运行数据质量巡检] 问题分布 · [严重级别筛选▼] · 明细表 · [复制修复建议]  │
│ ── 近期异常事件                                                           │
│    [级别▼] [来源过滤]                          [一键清理过期记录]          │
│    (确认态) 确认清理过期 alert_cooldowns 与超 30 天运行事件？[确认][取消]  │
│    事件表：时间 级别 类型 来源 信息                                        │
└──────────────────────────────────────────────────────────────────────────┘
```

「一键清理过期记录」需二次确认；清理只删除过期 `alert_cooldowns` 与超期 `system_runtime_events`。


---

## 3. 核心业务时序 / 状态图

### 3.1 `stateful_event` 逐 bar 状态机流转（`turtle_breakout` / `rsi_reversion`）

```mermaid
stateDiagram-v2
    [*] --> Flat

    state "空仓 (flat)" as Flat
    state "持仓 (long)" as Long

    Flat --> Long: turtle_breakout<br/>close > 前 N 日最高价<br/>reason=breakout_entry
    Flat --> Long: rsi_reversion<br/>RSI <= oversold<br/>reason=rsi_oversold_entry

    Long --> Long: 持仓期内不因滑窗过期被踢出
    Long --> Flat: turtle_breakout<br/>close < 前 M 日最低价<br/>reason=channel_exit
    Long --> Flat: rsi_reversion<br/>RSI >= overbought<br/>reason=rsi_overbought_exit

    note right of Long
      每 bar 先按上一 bar 收盘信号在 T+1 开盘成交
      （T+1/涨跌停/停牌/整手/费用仍生效）
      产出 SimulatedFill(date, side, price, quantity,
                          reason, holding_days, realized_pnl)
    end note
```

> 与 `stateless_target_weight` 的区别：无状态模式每 bar 依据可见滑窗重算目标仓位，`turtle_breakout`/`rsi_reversion` 为**近似持仓**（突破滑出窗口后会提前回到 flat）；严格状态机仅在**通道/阈值反向突破**时才平仓。

### 3.2 实时报价告警冷却流转（`memory` vs `db` 后端）

```mermaid
sequenceDiagram
    participant Quote as 实时报价 (Direct/Ingest)
    participant Engine as evaluate_realtime_quote_alerts
    participant Store as AlertCooldownStore
    participant DB as PostgreSQL alert_cooldowns
    participant Evt as alert_events (+ 可选 Telegram)

    Quote->>Engine: 最新报价 (symbol, price, change_pct)
    Engine->>Engine: 匹配规则 + 计算命中
    alt 命中
        alt ALERT_COOLDOWN_BACKEND = memory
            Engine->>Store: InMemoryCooldownStore.try_acquire(key, now, cooldown)
            Store-->>Engine: True / False (内存字典，单实例)
        else ALERT_COOLDOWN_BACKEND = db
            Engine->>Store: PostgresCooldownStore.try_acquire(key, now, cooldown)
            Store->>DB: INSERT ... ON CONFLICT (alert_key) DO UPDATE
            Note over DB: WHERE expires_at <= now() RETURNING alert_key
            DB-->>Store: 行存在(已占位) / 无行(过期则刷新)
            Store-->>Engine: True(可发送) / False(冷却中，多实例共享)
        end
        alt try_acquire = True
            Engine->>Evt: 写入 alert_events (幂等键 realtime:rule:symbol:分钟桶)
            Engine->>Evt: 可选 notify_alert_triggered (Telegram)
        else 冷却中
            Engine-->>Quote: 跳过（不重复告警）
        end
    else 未命中
        Engine-->>Quote: 无动作
    end
```

**说明**：
- `memory` 默认后端：进程内字典，单实例零外部依赖；多实例部署不共享冷却状态。
- `db` 后端：原子 `try_acquire` 通过 PostgreSQL `ON CONFLICT ... WHERE expires_at <= now()` 实现，多实例共享冷却；`cleanup_expired()` 清理过期行（`/system/diagnostics/cleanup` 亦会调用）。
- 冷却键数量与当前后端可在 `/diagnostics` 查看。



## 新增页面信息架构与游客态流程（v0.20–v0.23 / S01）

```mermaid
flowchart LR
  subgraph Today["/today 今日驾驶舱（4 卡并行 Promise.allSettled）"]
    T1["市场环境徽章 + 持续天数<br/>F21 regime/analyze"]
    T2["偏离预警 & 今日 BUY/SELL<br/>F19 rebalance/plan"]
    T3["风险集中度 Top4 + 分散化比率<br/>F22 correlation-risk"]
    T4["共振 Top5 + 快照变化 Top3 + 推送<br/>F13 digest/preview + F23"]
  end
  subgraph Settings["/settings 设置中心（5 Tab）"]
    S1["概览头：加密就绪徽章"]
    S2["推送渠道 ×7（加密凭证）"]
    S3["外部 API 与模型（加密凭证）"]
    S4["交易与组合默认参数"]
    S5["哨兵规则与订阅"]
    S6["界面与数据偏好 + JSON 导出"]
  end
  Today -->|Deep Link| Portfolio["/portfolio?view=studio"]
  Today -->|Deep Link| Screener["/screener"]
  Today -->|Deep Link| Diagnostics["/diagnostics"]
  Settings -.->|useUserPreferences 后端优先| Today
  Settings -.-> Portfolio
  Settings -.->|AlertRulesPanel| Diagnostics
```

### S01 游客态（Default Deny）流程

```mermaid
flowchart TD
  A["访问任意页面"] --> B["GET /api/v1/auth/me（公开白名单）"]
  B --> C{"AUTH_REQUIRED=true 且未登录?"}
  C -->|是| D["锁定写/同步/推送/配置入口<br/>隐藏受保护导航<br/>展示『登录以解锁』"]
  D --> E["跳过全部私有接口请求（零 401 风暴）"]
  C -->|否| F["正常加载私有 API 与偏好"]
```

### 低保真线框：`/today` 与 `/settings`

```text
┌──────────────────────────────────────────────┐
│ 今日驾驶舱        市场环境：[低波上涨] 持续 42 日 │
├─────────────────────────┬────────────────────┤
│ 偏离预警 & 今日调仓  →   │ 风险集中度 Top 4  → │
│ BUY 1 / SELL 1          │ 权重 vs %RC 双柱    │
├─────────────────────────┴────────────────────┤
│ 今日巡检摘要  共振 Top5 │ 快照变化 Top3 [推送] │
└──────────────────────────────────────────────┘

┌──────────────────────────────────────────────┐
│ 设置中心  [加密存储已就绪]  用户: alice [刷新]  │
│ [推送渠道][外部 API][交易默认][哨兵规则][界面] │
│  Telegram/飞书：密码框 ****a3f9（留空保持）   │
│  [保存] [测试连通性] [删除]                    │
└──────────────────────────────────────────────┘
```

