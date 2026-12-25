# U06 交付报告 — 顶栏极简健康微标 & 空态一键行动引导

> 规范：`AGENTS.md` §6.1；Commit `style(U06): add subtle nav health indicator and actionable empty-state CTAs`。
> 基线：`cd6c020`（A06）；遵循极简、克制、Apple-inspired 暗/亮自适应设计。

## 完成内容

### 1. 顶栏极简后端状态微点
- `lib/api.ts` 新增 `fetchHealthLive()`；`components/Nav.tsx` 新增 `HealthIndicator`，每 60s 低频轮询 `/health/live`。
- 正常时低调翡翠绿微点；连接/探针失败时显示琥珀微点 + 「后端异常」文案；悬停/点击提示当前后端状态并直达 `/diagnostics`。

### 2. 核心空态一键行动引导
- `AnalyticsLeaderboard.tsx`：无快照且无标签筛选时提供「前往标的详情生成快照」链接（`/securities`）；有标签筛选时保留「清空标签筛选」。
- `DataQualityAuditPanel.tsx`：首次未巡检时展示空态卡片与「立即执行首次巡检」按钮；无匹配问题时同样提供一键重新巡检。

### 3. 测试与验证
- 新增 `frontend/src/test/nav_health_dot.test.tsx`（正常/异常态、颜色与 `/diagnostics` 链接）。
- 扩展 `analytics-leaderboard.test.tsx`、`data-quality-audit.test.tsx`（空态 CTA 渲染与点击触发）。
- 顺手修复 `backtest_bookmarks_dryrun.test.tsx` 在 Node 26 下 `vi.unstubAllGlobals()` 清空 `window.localStorage` 导致 `afterEach` 抛错的基线兼容问题（改为先 `localStorage?.clear()` 再恢复全局）。

## 影响与边界
- 仅交互与样式，无业务计算口径/默认配置/迁移变更；未触碰账本与后端接口。
