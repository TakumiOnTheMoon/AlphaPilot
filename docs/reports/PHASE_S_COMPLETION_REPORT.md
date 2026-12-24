# Phase S 完成报告（PRD/规格补齐 + 金融终端 UI 焕新 + 量化稳健性进阶）

> 日期：2026-12-24
> 基线：`b0ac13c`（Phase R / `deploy-v0.9.0`）
> 状态：**本地完成并全量门禁通过；未 push、未打 `deploy-v0.10.0`**（按任务边界等待验收）

---

## 1. 本次交付范围

| Stage | 内容 | 关键提交 |
|-------|------|----------|
| Stage 0 | 补齐唯一规格源：`docs/specs/PRODUCT_REQUIREMENTS_DOCUMENT.md`、`docs/specs/UI_UX_DESIGN_SPEC.md`；同步 docs 索引/交接上下文/AGENTS | `1eb412f` |
| Stage 1 | 自适应深浅色主题系统（System/Light/Dark + 首屏防闪烁 + 顶栏一键切换）、分组侧边栏+顶栏+移动抽屉、共享 UI 基座与原生 SVG 图表质感升级 | `04d8d3b` |
| Stage 2 | Walk-Forward 步进检验 + 蒙特卡洛 Bootstrap 压力测试（领域纯函数 + API + `/backtest` 稳健性 Tab + FanChart/分窗柱状图 + 测试） | `8ed20cd` |
| Stage 3 | 回测历史 2~4 条横向对比 API/视图（对齐归一化净值、指标矩阵、最优高亮）+ 资金效率/费用拖累诊断 | `be3a831` |
| Stage 4 | 迁移 `0016_watchlist_tags`、自选标签/备注 CRUD、本地 `/market/search`、全局 `⌘K` 命令面板、`/watchlist` 标签筛选/编辑 UI + 测试 | `62bd32a` |
| Stage 5 | 全量本地门禁（PG16 临时 schema）、本报告与文档收尾 | 本次提交 |

**红线遵守**：`AUTH_REQUIRED` 默认仍为 `false`；CI/测试锁死 Mock Provider（零外网请求）；无 `eval`/`exec`；未改 `docs/decisions/` 历史 ADR；未提交真实 `.env`/密钥；未接入券商接口；未改账本写入路径（新增 API 全部只读或仅配置表）；前端零新增重型依赖（沿用 Tailwind + 原生 SVG）。

---

## 2. Stage 0：产品与设计规格源

- `docs/specs/PRODUCT_REQUIREMENTS_DOCUMENT.md`：产品定位/目标用户/非目标、五大模块原型规格（行情与多因子选股、回测实验室、多账户账本与归因、告警/简报/AI 笔记、权限与多级认证）、端到端流程、算法推导（因子横截面 0~100 分位标准化、蒙特卡洛 Bootstrap、FIFO 平仓/持仓天数/盈亏、账本会计恒等式、TOTP 与 WebAuthn 时序）、非功能需求与验收口径。
- `docs/specs/UI_UX_DESIGN_SPEC.md`：深浅色 tokens（`#0b0e14/#131722/#1f2937`、`#f8fafc/#ffffff/#e2e8f0`）、极细边框、A 股柔红/翡翠绿语义色、`tabular-nums`、侧边栏分组+顶栏+移动抽屉、`⌘K`、公共组件、原生 SVG 网格/渐隐/准星与可访问性规范。
- 同步更新 `docs/README.md`、`docs/HANDOFF_CONTEXT.md`、`AGENTS.md`（阶段列表、目录职责 `docs/specs/`、架构现状与文档索引）。

---

## 3. Stage 1：自适应金融终端 UI

- 主题系统：`ThemeProvider.tsx`（`system|light|dark`，`localStorage: alphapilot-theme`，监听 `matchMedia`，应用 `html.dark` + `data-theme` + `color-scheme`）；`layout.tsx` 首屏内联脚本防闪烁；`tailwind.config.ts` 切换 `darkMode: "class"`。
- 导航骨架：`Nav.tsx` 重构为固定分组侧边栏 + sticky 顶栏（`Search (⌘K)`、数据源徽章、未读入口、主题切换、认证区）+ 移动端抽屉；保留全部既有 `data-testid`（`provider-badge`、`unread-badge`、`auth-*`、`security-link`）。
- 全站质感：`Ui.tsx` 提供 `Card/SectionCard/StatGrid/StatCard/TabGroup/Badge/TableShell/EmptyHint`；统一 `StateViews`；全站批量替换为极细分隔线/深色卡片色；`EquityCurveChart` 增加渐变面积、细网格、悬停准星与双值 Tooltip；K 线/热力图/相关性矩阵统一柔红/翡翠绿配色；全局 `tabular-nums` 与滚动条微调。
- 测试：新增 `src/test/theme.test.ts`；既有 Vitest 断言保持 100% 通过。

---

## 4. Stage 2：策略稳健性检验

**领域纯函数** `backend/app/domain/backtest_robustness.py`
- `run_walk_forward`：按 `train_days/test_days/step_days` 滚动切分可信 `market_bars`；每窗仅用训练窗口做参数网格寻优（按 `in_sample_total_return|sharpe|calmar`），随后在紧邻测试窗口独立执行 OOS；训练期严格早于测试期（无未来函数）；按 running equity 缩放拼接纯 OOS 曲线；输出每窗最优参数、IS/OOS 指标、衰减、平均 IS/OOS 收益与夏普、平均衰减率。
- `run_monte_carlo`：固定 `seed=42`、默认 500 路径、有放回重抽样日收益（百分比）、可选 horizon；输出 5/25/50/75/95 分位扇形曲线、终值分位、回撤分位、95% 极端最大回撤、尾部生存概率/亏损概率；空输入安全返回空结构、非法参数抛 `ValueError`。

**API（只读，不写账本）**
- `POST /api/v1/backtest/walk-forward`
- `POST /api/v1/backtest/monte-carlo`（支持 `run_id` / `returns` / `equity_curve` 三选一）

**前端**
- `/backtest` 新增「稳健性检验」Tab（`RobustnessPanel.tsx`）：Walk-Forward 参数表单、指标卡、分窗表、`WindowComparisonChart.tsx`（IS/OOS 并列柱状图）；选择已存回测运行蒙特卡洛，`FanChart.tsx` 渲染 5%~95%/25%~75% 置信带 + 中位数路径 + 终值分位，展示 95% 极端回撤与尾部生存概率。
- 测试：`tests/test_backtest_robustness.py`（5 项 DB-free）、`tests/test_pg_phase_s.py`（API 集成）、`src/test/robustness.test.tsx`（3 项）。

---

## 5. Stage 3：回测横向对比 + 资金效率诊断

**领域纯函数**
- `backtest_analytics.py` 新增：`compute_position_utilization`（按 `cash/equity` 或 `position*close` 推导平均仓位利用率与闲置现金比例）、`compute_fee_diagnostics`（总费用、费用拖累比 `fee_drag_ratio_pct`、相对收益费用拖累 `fee_drag_ratio_of_gain_pct`）、年化波动率；`build_backtest_analytics(..., trades=...)` 向下兼容。
- 新增 `backend/app/domain/backtest_compare.py`：2~4 条运行的共同交易日对齐（无交集时回退并集前向填充）、基线归一化净值、指标矩阵（年化/夏普/卡玛/最大回撤/胜率/换手/费用拖累/年化波动率/仓位利用率）、按 `higher/lower/none` 标出最优项；校验数量与重复 ID。

**API**
- `GET /api/v1/backtest/runs/compare?ids=1,2,3`（`require_auth`；声明在 `/backtest/runs/{run_id}` 之前避免路由冲突；非法/重复 ID 422，缺失 404）。

**前端**
- `/backtest` 历史回测记录新增多选复选框（2~4 条）与「对比策略」按钮；`BacktestComparePanel.tsx` + `BacktestCompareChart.tsx` 展示归一化多线对比（悬停数值对齐）、指标矩阵与最优高亮（★最优）、资金效率徽章。
- 测试：`tests/test_backtest_compare.py`（2 项 DB-free）、`test_backtest_analytics.py` 资金效率断言、`test_pg_phase_s.py` 对比 API 集成、`src/test/backtest-compare.test.tsx`（2 项）。

---

## 6. Stage 4：自选标签/备注 + 本地搜索 + 全局命令面板

**数据库迁移**
- `0016_watchlist_tags.py`：`watchlist_items` 新增 `tags_json JSONB NOT NULL DEFAULT '[]'::jsonb` + GIN 索引 `ix_watchlist_items_tags_json`；`note` 列此前已存在（0002）；可逆（downgrade 删除索引与列）。

**领域与 API**
- `domain/watchlist_tags.py`：标签 trim/# 前缀清理、大小写不敏感去重、最多 8 个/单个 ≤20 字符、备注 ≤1000 字符的纯函数校验。
- `GET /watchlists` 返回 `tags` 与 `tags_json`；`POST /watchlists/items` 支持 `tags`/备注；新增 `PATCH /watchlists/items/{id}`（备注/标签全量更新）、`POST /watchlists/items/{id}/tags`（追加）、`DELETE /watchlists/items/{id}/tags/{tag}`（删除单个标签），均 `require_auth` 且不触碰账本。
- `GET /api/v1/market/search?q=`：本地代码/名称模糊匹配，最多 10 条，空查询/无结果返回空列表，零外网请求。

**前端**
- `CommandPalette.tsx`：`⌘K / Ctrl+K` 唤起、`ESC` 关闭、实时本地股票搜索直达 `/securities/[id]`、快捷跳转页面、加载策略预设与最新每日简报；支持 ↑/↓/Enter 键盘操作；挂载于 `layout.tsx`；顶栏显示 `Search (⌘K)`。
- `/watchlist`：标签一键筛选、表格展示标签/备注、内联编辑标签与备注、单个标签移除。
- 测试：`tests/test_watchlist_tags.py`（3 项 DB-free）、`test_pg_phase_s.py`（迁移 0016 往返 + 标签/备注/搜索 API）、`src/test/command-palette.test.tsx`（2 项）、`src/test/watchlist-tags.test.tsx`（1 项）。

---

## 7. Stage 5：本地门禁结果

| 检查 | 结果 |
|------|------|
| `ruff check app tests` | All checks passed |
| `ruff format --check app tests` | **138 files already formatted** |
| `mypy app` | Success: no issues found in **84 source files** |
| Alembic 全量往返（全新 PG16 临时 schema） | `upgrade head`（head `0016_watchlist_tags`）→ `downgrade -1`（回到 `0015_screener_presets`）→ `upgrade head` 通过 |
| `pytest -q -p no:warnings`（全新 PG16 临时 schema） | **285 passed / 0 skipped / 0 failed**（进度点 72+72+72+69=285；无 `s/F/E` 字符） |
| `npm run typecheck` | 通过 |
| `npm run test` | **32 文件 / 129 项测试通过** |
| `npm run build` | 成功（13 路由 / 14 页面，`/backtest` 22.6 kB、`/watchlist` 3.61 kB） |

> 说明：本地 PostgreSQL 用户无 `CREATE DATABASE` 权限，门禁通过临时 schema（`DATABASE_URL` 的 `options=-csearch_path=...`）执行并已清理；CI 使用 PostgreSQL 16 service，预期通过。

---

## 8. Git 提交记录（仅本地，未 push）

- `1eb412f` docs(phase-s): add PRD, UI/UX design spec and align docs index
- `04d8d3b` feat(phase-s): adaptive terminal UI theme, grouped sidebar/topbar and chart polish
- `8ed20cd` feat(phase-s): walk-forward and monte carlo robustness APIs with SVG panels
- `be3a831` feat(phase-s): backtest run comparison, capital efficiency and drag diagnostics
- `62bd32a` feat(phase-s): watchlist tags/notes (0016), local search and global command palette
- 本次文档提交：Phase S 完成报告 + 索引/交接/AGENTS 收尾

---

## 9. 待验收与 CI 验证事项

- 用户确认后执行 `git push origin main`，等待 GitHub Actions `CI`（确认 PG16 下 `0015↔0016` 往返、全量 pytest 0 skipped、前端 129 项测试与 build）。
- CI 全绿后再打 `deploy-v0.10.0` tag 并观察 `Deploy (AlphaPilot)`（自动 `alembic upgrade head` 应用 `0016_watchlist_tags`、smoke test、PG 隔离校验）。
- 已知边界：Walk-Forward 每个训练窗口仅使用窗口内行情计算信号（不引入窗口外热身历史）；蒙特卡洛为历史收益 Bootstrap，不代表真实未来分布；横向对比仅支持已保存的单标的回测记录（2~4 条）。

