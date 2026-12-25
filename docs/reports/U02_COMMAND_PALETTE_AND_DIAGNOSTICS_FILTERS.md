# U02 交付报告 — `⌘K` 全局命令面板升级 & `/diagnostics` 检索交互

> 规范：`AGENTS.md` §6.1；Commit `style(U02): enhance Cmd+K quick navigation and diagnostics filter controls`。
> 基线：`6f4c33e`（A02）；遵循极简、克制、Apple-inspired 暗/亮自适应设计。

## 完成内容

### 1. `⌘K` 命令面板快速跳转
- `components/CommandPalette.tsx`：
  - 「快速跳转」分组标题（`command-quick-group`），统一分组提示；
  - 补齐 `/diagnostics`「运维诊断与数据质量巡检」直达项，`/backtest` 等核心路由均可在分组中直达；
  - 保留 ↑↓ 选择 / Enter 跳转 / Esc 关闭键盘交互。

### 2. `/diagnostics` 任务历史与事件流筛选
- `app/diagnostics/page.tsx`：
  - 接入 A02 `/system/diagnostics/events` 与 `/system/diagnostics/jobs`：
    - 级别切换胶囊（全部 / `info` / `warning` / `critical`）替代原静态下拉；
    - 「加载更多」按钮按 `next_offset` 分页追加事件，显示 `已显示 x / total 条`；
    - 新增「任务运行历史」表（`sync_job_runs` 分页查询，开始时间/任务/状态/耗时/备注）。
  - 表格表头 `whitespace-nowrap` + 横向滚动，窄屏不折行；时间戳 `font-mono tabular-nums`。
- `lib/api.ts`：新增 `fetchDiagnosticEvents` / `fetchDiagnosticJobs` 与对应类型。

### 3. 测试与验证
- 扩展 `frontend/src/test/command-palette.test.tsx`（快速跳转分组、`/diagnostics` 键盘跳转与 Esc 关闭）。
- 扩展 `frontend/src/test/panels-ux.test.tsx`（级别胶囊筛选 + 加载更多分页）。
- 同步更新 `diagnostics-page.test.tsx` 与 `panels-ux.test.tsx` 的 fetch mock 以覆盖新接口。
- 局部门禁：`npm run typecheck` 通过；相关 3 文件 6 项测试通过。

## 影响与边界
- 仅交互与展示层；未改业务计算口径、默认配置或数据库迁移。
