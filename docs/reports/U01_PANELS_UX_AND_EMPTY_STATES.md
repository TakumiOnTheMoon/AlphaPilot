# U01 交付报告 — 核心分析面板与 `/diagnostics` 视觉打磨

> 规范：`AGENTS.md` §6.1；Commit `style(U01): polish backtest, analytics, risk stress and diagnostics UI states`。
> 基线：`84cfac3`（A01）；遵循极简、克制、Apple-inspired 暗/亮自适应设计，无新增重依赖。

## 完成内容

### 1. 回测页与组合微调
- `app/backtest/page.tsx`：
  - 「执行模式」选择器对**全部 5 策略**统一展示（去除旧「仅 2 策略」限制与文案），统一为「无状态目标仓位（默认）」/「严格状态机（逐 bar 持仓）」；
  - 结果头部统一 `execution-model-badge`（严格状态机=翡翠绿，无状态=中性灰，附 tooltip 说明口径）；
  - `execution-fills-table` 数字列右对齐 + `tabular-nums`，原因码采用等宽轻量标签，补充空态引导 `execution-fills-empty`。
- `components/StrategyMixPanel.tsx`：全零权重时补充轻量提示 `mix-weight-hint`。

### 2. 标的详情页分析卡片与压力测试
- `components/SymbolAnalyticsCard.tsx`：
  - 加载态改为克制骨架屏 `analytics-skeleton`（替代纯文本）；
  - `Metric` 卡 `min-w-0` + `truncate` 防止窄屏裁切，`—` 值弱化显示并附 tooltip（缺基准/样本不足）；
  - 指标网格改 `grid-cols-2 sm:grid-cols-3 lg:grid-cols-6`（`gap-2 sm:gap-3`），趋势 SVG 边距 `pad=28` 防截断。
- `components/RiskStressPanel.tsx`：
  - 加载骨架 `stress-skeleton`，空态虚线边框层级；
  - VaR95/CVaR95 表头附 tooltip 说明；滚动图边距 `pad=20`。

### 3. 诊断页与数据质量巡检
- `app/diagnostics/page.tsx`：
  - 新增「预览待清理行数」按钮（`dry_run=true`），二次确认态展示待清理的过期冷却键/超期事件数；节流/锁跳过时给出清晰提示；
  - 异常事件流新增 `SeverityBadge` 微标（`info`/`warning`/`error`/`critical`）与 `tabular-nums` 等宽时间戳。
- `components/DataQualityAuditPanel.tsx`：问题分布增 `summary_counts`（按级别统计）、明细表严重级别微标 + 等宽日期/问题码/建议码。
- `lib/api.ts`：同步接口类型（`status`/`reason`/`dry_run`/`force_refresh`/`summary_counts`）。

### 4. 测试与验证
- 新增 `frontend/src/test/panels-ux.test.tsx`（dry-run 预览 + 级别微标）；扩展 `stateful-execution.test.tsx`（执行模式徽标）。
- `npm run typecheck` 通过；相关 7 项 Vitest 通过；全量门禁见总验收摘要。

## 影响与边界
- 仅视觉/交互与类型同步；未改业务计算口径与默认配置；无新迁移。
