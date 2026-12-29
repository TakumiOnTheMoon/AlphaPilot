# U23 交付报告 — 动效库核心用法适配与缓动节奏调优

> 规范：`AGENTS.md` §6.1；关联 `docs/specs/UI_UX_DESIGN_SPEC.md` §7.1。
> 基线：`11cab9e`（deploy-v0.23.0）；**零新增运行时依赖**，纯前端视觉/交互改动，不触碰后端、账本与交易红线。

## 1. 8 个开源库学习结论与适配决策

| 库 | 核心用法 / 交互特性 | 本项目决策 |
|----|--------------------|-----------|
| Liquid Glass React (`rdev/liquid-glass-react`) | `displacementScale` / `blurAmount` / `saturation` / `elasticity` / `mouseContainer`，SVG 位移折射 | **降级采纳**：仅用于 ⌘K 命令面板的 `.ap-glass`（blur 20px + saturate 140% + 指针径向高光），禁用折射弯折文字；Safari/Firefox 位移兼容不完整，金融终端可读性优先 |
| Motion (`motiondivision/motion`) | `layout` / `layoutId` 共享元素 FLIP + 弹簧过渡 | **思想采纳**：`TabGroup` 单胶囊 `transform/width` 缓冲 240ms，零依赖替代重型运行时 |
| NumberFlow (`barvian/number-flow`) | 数字逐位滚动（odometer）、单位对齐 | **实现采纳**：`RollingNumber` 仅对变化数字位做垂直滚入，真实文本节点保持最终值，`tabular-nums` 不抖动 |
| dnd kit (`clauderic/dnd-kit`) | `DndContext` / `useSortable` / `SortableContext` / 传感器与拖拽覆盖层 | **排除**：自选表格无持久化排序字段，本地拖拽刷新即丢失会造成误导；不引入 3+ 依赖 |
| Animate UI (`imskyleen/animate-ui`) | Radix/Motion 驱动的开关回弹、等待完成态、图标居中 | **模式采纳**：`TodayCockpit` 推送与 `PeriodicReportCard` 复制按钮的按压 + 勾选完成态（900ms） |
| React Bits (`DavidHDev/react-bits`) | SplitText 逐字入场、动态背景（复制即用模式） | **克制采纳**：`/today` 四卡 6px / 280ms / 45ms 错峰入场；不采用逐字动画与动态底图以免抢戏 |
| Magic UI (`magicuidesign/magic-ui`) | 复制按钮微交互、Number Ticker、进度条、copy-paste 分发 | **模式采纳**：复制勾选回弹 + 零依赖 copy-paste 落地方式 |
| Bézier Easing (`gre/bezier-easing`) | `BezierEasing(x1,y1,x2,y2)`，Newton-Raphson + 二分投影 | **内核采纳**：`src/lib/motion.ts` 纯 TS 实现 + CSS 令牌一一对应 |

## 2. 缓动节奏调参

- `snap` `cubic-bezier(0.2, 0, 0, 1)` / 160ms：起步快、线性收尾，按压与主题图标不拖泥带水。
- `layout` `cubic-bezier(0.22, 1, 0.36, 1)` / 240ms：强减速无过冲，标签胶囊让位自然但不晃眼。
- `tick` `cubic-bezier(0.16, 1, 0.3, 1)` / 420ms：数字逐位滚动长尾收敛，避免高频行情刷新造成闪烁。
- `reveal` `cubic-bezier(0.22, 1, 0.36, 1)` / 280ms + 45ms 错峰：低幅度 6px 入场。
- 完成态 900ms：足够让用户感知“已成功”，不阻塞后续操作。
- `prefers-reduced-motion: reduce`：CSS 全局压缩 + JS `useReducedMotion` 双层关闭动画；首屏不触发数字滚动。

## 3. 关键文件变更

- 新增 `frontend/src/lib/motion.ts`、`frontend/src/hooks/useReducedMotion.ts`、`frontend/src/components/RollingNumber.tsx`、`frontend/src/test/motion_system.test.tsx`。
- 修改 `frontend/src/app/globals.css`、`frontend/src/components/Ui.tsx`（`TabGroup` / `StatCard` / 按钮常量）、`CommandPalette.tsx`、`TodayCockpit.tsx`、`PeriodicReportCard.tsx`、`Nav.tsx`。
- 更新 `docs/specs/UI_UX_DESIGN_SPEC.md` §7.1；既有测试补充完成态与玻璃层断言。

## 4. 验证与风险

- 门禁：`npm run typecheck` + `npm test`（70 文件 / 216 项）+ `npm run lint` + `npm run build` 全部通过。
- 风险：`.ap-glass` 的 `backdrop-filter` 在极旧浏览器退化为半透明纯色（不影响可读性）；FLIP 胶囊依赖浏览器布局测量，SSR 首帧不渲染胶囊并在水合后即时定位，无闪烁。
- 后续：若未来自选排序需持久化，可在后端新增 `sort_order` 后再评估引入 `dnd-kit`。
