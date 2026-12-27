# U15 交付报告 — 前端多渠道推送中心面板

> 规范：`AGENTS.md` §6.1；Commit `style(U15): add multi-channel notification center UI`。
> 基线：`2cd4a0c`（F23）；仅展示脱敏状态徽章，绝不显示 URL/Token/Secret。

## 完成内容

- 新增 `components/NotificationChannelsPanel.tsx` 并挂载至 `/diagnostics` 独立区块：7 大平台状态卡片（启用/未配置徽章）、每渠道「发送测试」按钮与脱敏回执（成功/失败码/耗时）、多选渠道一键分发「当前巡检摘要 / 调仓计划摘要 / 自定义研究摘要」。
- `/portfolio` 调仓计划 Tab 新增「推送到…」按钮与渠道管理链接；`/screener` 顶部新增「推送到…」快捷入口。
- 单测 `frontend/src/test/notification_channels_panel.test.tsx`：7 卡片状态、测试发送回执、一键分发与未配置渠道按钮隐藏。
