# U10 交付报告 — 交互式「因子实验室」工作台

> 规范：`AGENTS.md` §6.1；Commit `style(U10): add interactive multi-factor lab workbench UI`。
> 基线：`119be84`（F15）；遵循极简、克制、Apple-inspired 暗/亮自适应设计。

## 完成内容

### 1. 挂载与零回归
- `/screener` 新增「经典选股器 / 因子实验室」Tab（默认经典视图），既有筛选/评分/方案/一键带入回测等功能零回归。

### 2. `components/FactorLabPanel.tsx`
- **权重调参区**：6 因子滑动条（自动归一化百分比提示）+「一键均衡 / 偏动量 / 偏低波防御」3 个预设 + `Z-Score / Min-Max` 切换 + 标签筛选，350ms 防抖自动重算。
- **硬过滤胶囊条**：`夏普 ≥ 0.5`、`回撤 ≤ 25%`、`共振 ≥ 2`、`RSI ≤ 70` 快捷切换。
- **结果矩阵表**：`tabular-nums` 对齐、总分与 Top 3 微标、行内纯 CSS 因子得分条形拆解、覆盖率提示。
- **验证摘要卡**：Top vs Bottom 收益价差微卡 +「导出评分 CSV」按钮 + `localStorage` 本地个人因子方案保存/切换（≤8 个）。

### 3. 测试与验证
- `frontend/src/test/factor_lab_panel.test.tsx`：预设切换、过滤胶囊触发、评分矩阵与分组验证卡渲染、本地方案保存、CSV 导出触发。
