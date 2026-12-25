# U04 交付报告 — 快捷键速查弹窗 & `/diagnostics` 配置卡与移动端打磨

> 规范：`AGENTS.md` §6.1；Commit `style(U04): add shortcut help modal, diagnostics config badges and mobile polish`。
> 基线：`e4baf20`（A04）；遵循极简、克制、Apple-inspired 暗/亮自适应设计。

## 完成内容

### 1. 全局快捷键速查弹窗
- 新增 `components/ShortcutHelpModal.tsx`：按 `?` 键唤起（输入框/文本域/下拉/可编辑节点聚焦时忽略），列出 `⌘K/Ctrl+K`、`↑/↓`、`Enter`、`Esc`、`?` 五类快捷键；`Esc` 或遮罩/关闭按钮关闭；提供 `aria-label` 与 `focus-visible` 焦点环。
- `CommandPalette.tsx` 集成该弹窗并修复命令面板关闭时的渲染短路，底栏补 `? 快捷键` 提示。

### 2. `/diagnostics` 运行开关状态卡
- 新增 `components/RuntimeConfigCard.tsx`，挂载 `/diagnostics` 顶部：接入 A04 `/api/v1/system/diagnostics/config`（严格白名单脱敏），以只读徽标展示版本、认证、自动同步、同步巡检、实时报价、冷却后端、慢请求阈值与限流开关。
- `lib/api.ts` 新增 `fetchRuntimeConfig` 与类型。

### 3. 移动端与细节收口
- 本批新增组件（书签、Dry-Run、配置卡）统一 `flex-wrap` 换行、`overflow-x-auto` 横向滚动、`whitespace-nowrap` 表头、`focus-visible` 与 `aria-label`，触控按钮保持 ≥24px 高度间距。

### 4. 测试与验证
- 新增 `frontend/src/test/shortcut_help_config.test.tsx`（`?` 唤起/输入框忽略/`Esc` 关闭、运行开关卡渲染）。
- 相关测试通过；`npm run typecheck` 通过。

## 影响与边界
- 仅 UI/UX 与交互；未改业务计算口径、默认配置或迁移；配置卡只读白名单字段。
