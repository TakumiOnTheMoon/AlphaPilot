# U18 交付报告 — 周期复盘导出卡片

> 规范：`AGENTS.md` §6.1；Commit `style(U18): add periodic review report card UI`。
> 基线：`319fb63`（F26）；挂载至 `/diagnostics` 顶部与 `/portfolio`。

## 完成内容

- 新增 `components/PeriodicReportCard.tsx`：`周报 / 月报` 切换、实时 Markdown 预览、一键复制（`navigator.clipboard`）、一键下载 `.md`（经 `exportPostCsv`）、一键推送到已启用渠道（复用 F23 分发接口）。
- `lib/api.ts` 新增 `postPeriodicReportPreview` / `exportPeriodicReportMd` 与类型。
- 单测 `frontend/src/test/periodic_report_card.test.tsx`：周期切换、复制、下载与推送。
