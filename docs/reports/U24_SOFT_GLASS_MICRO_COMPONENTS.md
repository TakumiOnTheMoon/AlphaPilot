# U24 交付报告 — 软玻璃流光 AI 微组件替换（Thinking Pill / Morph Pill / Glow Input）

> 规范：`AGENTS.md` §6.1；基线：`deploy-v0.24.0`（`483a097`，U23 零依赖动效底座）。
> **零新增 npm 依赖、零后端/API 改动、零迁移**；全部 `data-testid` / `aria-*` 与既有交互语义保持兼容。

## 1. 新增 CSS 动效令牌与类（`frontend/src/app/globals.css`）

| 类 / 令牌 | 实现 | 约束 |
|-----------|------|------|
| `.ap-glow-ring` | `::before` 渐变扫光 + `transform: translate3d` 4.8s 循环（GPU 友好）；`::after` 1px 内缩表面遮罩形成 1px 流光描边；hover / focus-within / `data-active` 显现，失焦静默；浅色柔和蓝、深色低饱和蓝绿微光 | 不动文字层，`.ap-glass` 面板文字保持锐利；`--ap-glow-surface` 随主题切换 |
| `.ap-pill-surface` | 胶囊软玻璃表面（微圆角 / 展开态 16px）、双层柔阴影 + 细描边 + 内高光；深浅色令牌自适应 | 仅背景/阴影/描边，不引入折射 |
| `.ap-collapse-grid` | `grid-template-rows: 0fr → 1fr` + `opacity`，240ms / `--ap-ease-layout`；`[data-open="true"]` 展开 | 子元素 `min-height: 0; overflow: hidden` |
| `--ap-ease-spring` / `EASINGS.spring` | `cubic-bezier(0.22, 1.2, 0.36, 1)`，240ms 弹性 `transform` 过渡 | 与 `motion.ts` 令牌一一对应 |

`prefers-reduced-motion: reduce`：CSS 全局禁用 `.ap-glow-ring::before` 流光、`.ap-thinking-dot` 呼吸、`.ap-collapse-grid` / `.ap-tab-indicator` 过渡；JS `useReducedMotion` 同步关闭动效类并标记 `data-reduced-motion="true"`。

## 2. 组件落地与集成

- **新增 `frontend/src/components/ThinkingPill.tsx`**：运行态默认展开步骤清单（每步待执行/进行中/已完成圆点与勾选态）；完成态自动平滑收起为单行胶囊 `已完成 · 2.8s`，点击可重新展开。步骤状态由真实请求进度驱动，不伪造分析内容。
  - 接入 `EvidenceBriefCard.tsx`（AI 研究简报：保留原「正在汇总证据链…」文案与生成按钮「生成中…」）与 `TodayCockpit.tsx`（4 项并行任务逐项推进 + 实测耗时；保留所有卡片文案与 `data-testid`）。
- **修改 `CommandPalette.tsx` / `Nav.tsx`**：⌘K 面板输入行与顶栏 `Search (⌘K)` 输入条套用 `.ap-glow-ring`，`.ap-glass` 指针径向高光与原有测试断言保留。
- **修改 `Ui.tsx`**：抽取 `useMorphIndicator` 共享 FLIP 测量；`TabGroup` 滑块升级为 `.ap-pill-surface` + 弹性 `transform`，新增可选 `accentGlow` 属性；新增 `MorphPill` 档位切换组件（`aria-pressed` 语义），并接入 `PeriodicReportCard.tsx` 周/月报切换（保留全部 `data-testid` 与 `aria-pressed`）。

## 3. 验证与已知风险

- 门禁：`npm run lint`、`npm run typecheck`、`npm test`（**70 文件 / 222 项，0 失败**）、`npm run build`（17 路由）全绿；新增 `motion_system.test.tsx` 覆盖运行/完成/折叠展开、`reduced-motion` 降级、`accentGlow` 与 `MorphPill`。
- 风险：`.ap-glow-ring` 依赖 `::after` 内缩 1px 遮罩，需保证子元素自带内边距（顶栏与面板输入行已满足）；`grid-template-rows` 过渡在极旧浏览器退化为瞬时切换（不影响可读性）。
- 线上访问诊断：`deploy-v0.24.0` 部署与容器内 smoke test 均成功，源站经 Nginx Proxy Manager 直连返回 HTTP 200；公网 `https://alpha.takumionthemoon.top` 返回 Cloudflare `403 cf-mitigated: challenge`（「Just a moment…」验证页），属 Cloudflare 防护/DNS 代理层问题，非应用代码故障，需在 Cloudflare 控制台关闭「Under Attack」/调整 Bot Fight Mode 或将 DNS 代理改为「DNS only」。
