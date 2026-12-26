# U08 交付报告 — 相关性热力矩阵面板 & 资金曲线叠加对比视图

> 规范：`AGENTS.md` §6.1；Commit `style(U08): add correlation matrix heatmap and strategy blend curve UI`。
> 基线：`cd30cea`（F10）；遵循极简、克制、Apple-inspired 暗/亮自适应设计。

## 完成内容

### 1. 相关性热力矩阵面板（`components/CorrelationMatrixPanel.tsx`）
- 挂载于 `/diagnostics` 并加入锚点导航「相关性矩阵」；支持多标的胶囊勾选（2~20）、`60 / 120 / 250` 天回看切换、低饱和度语义热力配色（柔和玫红正相关 / 中性灰近零 / 柔和青蓝负相关）、`tabular-nums` 且窄屏可横向滚动。
- 摘要微卡展示平均相关系数、最高正相关对、最低相关对与共同交易日；提供「导出矩阵 CSV」按钮。

### 2. 多策略权重叠加与资金曲线对比面板（`components/StrategyBlendPanel.tsx`）
- 挂载于 `/backtest` 新增「权重叠加」Tab；5 策略权重输入 + 「一键等权」+ 自动归一化百分比提示 + 口径切换。
- 纯 SVG 响应式折线图绘制组合净值主曲线与各子策略半透明参考曲线，支持悬停准星与图例显隐切换；组合绩效对比表与 `degraded_strategies` 提示。零新增图表依赖。

### 3. 测试与验证
- 新增 `frontend/src/test/correlation_matrix_panel.test.tsx`（热力矩阵渲染、摘要、回看切换、CSV 导出）。
- 新增 `frontend/src/test/strategy_blend_panel.test.tsx`（等权、权重提交、多曲线 SVG 与图例显隐）。

## 影响与边界
- 仅 UI/交互扩展，无业务计算口径/默认配置/迁移变更；未触碰账本。
