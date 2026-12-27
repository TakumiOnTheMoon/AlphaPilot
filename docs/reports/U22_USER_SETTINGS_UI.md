# U22 交付报告 — 统一「设置中心」多 Tab 工作台

> 规范：`AGENTS.md` §6.1；Commit `style(U22): add full multi-user settings center UI`。
> 基线：`3dcb60a`（F30）；纯前端聚合 F30 API，零新增依赖。

## 完成内容

- 新增 `frontend/src/app/settings/page.tsx` 与 `frontend/src/components/settings/`：
  - `SettingsOverviewHeader`：当前登录用户、加密主密钥就绪徽章（绿/琥珀）、已启用渠道数、偏好完成度与一键刷新。
  - `SettingsChannelsTab`：7 大渠道卡片（Telegram / 飞书突出），密码输入框、`****a3f9` 脱敏掩码与「留空保持不变」、启停开关、保存/测试连通性/删除与最近测试时间状态。
  - `SettingsApiKeysTab`：外部数据源与 LLM 凭证（Provider / Base URL / Model / 密钥密码框、启停、保存、测试与删除）。
  - `SettingsTradingTab`：本金、手续费、滑点、整手、偏离阈值、单资产上限、默认优化器、基准与回看窗口，带范围提示与「重置默认」。
  - `SettingsAlertsTab`：4 类哨兵规则开关/阈值、冷却时长、每日巡检/周报/月报与渠道勾选。
  - `SettingsUiTab`：默认首页（含 `/today`）、主题、小数位、表格密度与非敏感偏好 JSON 导出。
  - `SettingsCenter`：5 Tab 容器，`Promise.allSettled` 并行加载，失败温和降级。
- `Nav.tsx` 与 `CommandPalette.tsx` 增加「设置中心」入口与 ⌘K 跳转。
- 全站联动：新增 `hooks/useUserPreferences.ts`，`TodayCockpit.tsx`、`PortfolioStudioPanel.tsx`、`AlertRulesPanel.tsx` 优先读取后端 `/api/v1/settings/preferences`，未登录或加载失败时优雅回退默认值/localStorage。
- 单测 `frontend/src/test/user_settings.test.tsx`：概览徽章、7 渠道掩码与保存/测试、5 Tab 切换、偏好保存与缺主密钥琥珀提示。
