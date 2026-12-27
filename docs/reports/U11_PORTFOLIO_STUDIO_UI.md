# U11 交付报告 — 独立 `/portfolio` 组合工作室（Apple 极简暗/亮自适应）

> 规范：`AGENTS.md` §6.1；Commit `style(U11): add interactive /portfolio studio workbench UI`。
> 基线：`e519361`（F18）；既有账本页功能零回归。

## 完成内容

### 1. 路由与导航
- `/portfolio` 页新增顶层「持仓与账本 / 组合工作室」切换（默认账本视图零回归），并支持 `?view=studio` 直达；`Nav.tsx` 与 `CommandPalette.tsx` 新增「组合工作室」入口与 ⌘K 跳转。
- 新增 `components/PortfolioStudioPanel.tsx`，纯 SVG 图表、零新增重依赖。

### 2. 三视图工作台
- **配置栏**：多标的胶囊选择（2~20 只）、自选标签一键导入/自选池导入、再平衡频率、优化方法（等权/逆波动率/最小方差/自定义）、单资产上限滑块、回看窗口、手续费/滑点 bps、时间区间。
- **Tab 1 回测与净值曲线**：4 张 KPI 微卡、组合 vs 等权基准双曲线 SVG（悬停准星 + 图例显隐）、水下回撤 SVG、最新目标权重横向分配条、Top 3 回撤区间表、最近调仓台账表（`tabular-nums` + 窄屏横向滚动）。
- **Tab 2 滚动 Walk-Forward**：训练/测试窗口滑块、样本外净值对比图、胜率/平均换手/样本外收益摘要卡、Fold-by-Fold 表现与权重演化表（低饱和度语义高亮超额收益）。
- **Tab 3 压力测试与导出**：4 张情景影响卡（预计回撤与 95% 日 VaR）、一键下载 `.md` 报告与 `.csv` 调仓台账、`localStorage` 本地组合预设保存/加载/删除。

### 3. 测试与验证
- `frontend/src/test/portfolio_studio.test.tsx`：配置提交、Tab 切换、SVG 曲线与权重表、Walk-Forward 折表、压力情景卡、导出与本地预设增删。
