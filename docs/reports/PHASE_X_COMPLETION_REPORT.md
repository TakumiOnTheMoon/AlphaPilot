# Phase X 完成报告 — Analytics 基准增强 + 多策略对比/组合微调 + PG 冷却后端 + 快照批量刷新

> 状态：**本地完成，待验收**；仅本地 commit（未 push、未打 deploy tag）。
> 基线：`main` = `c2ded6f`（Phase W 已推送，迁移 `0019_symbol_analytics_snapshots`）。
> 规范：`AGENTS.md > README.md > docs/`；红线 R1–R8 全程保持。

## 0. 交付摘要

| Stage | 内容 | 状态 |
|------|------|------|
| Stage 1 | 单标的 Analytics 快照增强：迁移 `0020`（基准字段）、领域层 date-aligned Beta/相关系数/年化 Alpha、API 支持可选 `benchmark_symbol`、前端指标+SVG 趋势图 | ✅ |
| Stage 2 | 多策略同标的对比：`compare_strategies_on_symbol`（5 策略 + 无状态口径 caveat）、`POST /backtest/compare-strategies` + CSV 导出、前端「多策略对比」面板 | ✅ |
| Stage 3 | `AlertCooldownStore` 的 PostgreSQL 持久化后端：迁移 `0021_alert_cooldowns`、`PostgresCooldownStore`（原子 `try_acquire`）、`ALERT_COOLDOWN_BACKEND` 配置 | ✅ |
| Stage 4 | Analytics 快照批量刷新：`POST /research/snapshots/batch`（advisory lock + `sync_job_runs` + 单标的容错 + dry_run）、`GET .../batch/status` | ✅ |
| Stage 5 | 多策略组合权重微调器与相关性矩阵：`portfolio_mix.py`、`POST /backtest/portfolio-mix`、前端 `StrategyMixPanel` | ✅ |
| Stage 6 | 全量门禁、文档收口、结构化总汇报 | ✅ |

## 1. Stage 1：Analytics 快照增强

- 迁移 `backend/alembic/versions/0020_analytics_benchmark_fields.py`（`0020↔0019` 可逆）：给 `symbol_analytics_snapshots` 增加可空列 `benchmark_symbol(VARCHAR32)`、`alpha_annualized(FLOAT)`、`correlation_to_benchmark(FLOAT)`、`benchmark_window_days(INTEGER)`；保留唯一约束 `(symbol, as_of_date)`。
- 模型 `SymbolAnalyticsSnapshot` 增加对应可空字段。
- 领域层 `app/domain/analytics.py`（DB-free）：
  - `compute_correlation`、`compute_benchmark_metrics`（按交易日**严格内连接对齐**，重叠 ≥ `min_overlap=20` 才计算）；
  - `beta = Cov(r_s, r_b)/Var(r_b)`（`Var(r_b)==0` 返回 None）、`correlation_to_benchmark`（Pearson）、`alpha_annualized = mean(r_s - beta*r_b)*252`；未传基准/重叠不足/零方差 → None，不抛错；
  - `compute_symbol_analytics` 新增 `benchmark_bars`/`benchmark_symbol` 参数。
- API `app/api/research.py` + `schemas.py`：
  - `POST /research/{symbol}/analytics/snapshot` 支持可选 `benchmark_symbol`（查询参数或请求体）；
  - `GET /research/{symbol}/analytics/history` 返回新字段，`limit` 上限 180、新增 `order=asc|desc`。
- 前端：`SymbolAnalyticsCard.tsx` 展示 Beta / 年化 Alpha / 基准相关系数（None 显示 `—` + tooltip）、SVG 趋势折线图（切换 趋势评分 / 夏普 / 年化波动率）、无快照空态 + 「立即生成快照」按钮 + 可选基准输入。
- 测试：`tests/test_analytics_domain.py`（正/负相关、零方差、日期错位、样本不足）、`tests/test_pg_phase_x.py`（0020 列、基准快照幂等持久化）、`frontend/src/test/symbol-analytics.test.tsx`（空态、基准渲染、指标切换）。

## 2. Stage 2：多策略同标的对比

- 领域层 `app/domain/strategy_compare.py`：`compare_strategies_on_symbol(...)` 在相同标的/区间/费用与 A 股规则下逐策略回测，默认一键跑全部 5 个策略；每行附 `execution_model="stateless_target_weight"` 与 `caveat`（明确 `turtle_breakout`/`rsi_reversion` 的无状态近似持仓口径）；输出 `best_sharpe` / `lowest_drawdown`。
- API `app/api/backtest.py` + `backtest_schemas.py`：
  - `POST /backtest/compare-strategies`（`require_auth`）：横向对比指标 + 净值序列 + 口径说明；
  - `POST /backtest/compare-strategies/export.csv`（`require_auth`）：`render_csv` 公式注入防护 + UTF-8 BOM。
- 前端：`StrategyComparePanel.tsx` 挂载 `/backtest`「多策略对比」Tab（可排序对比表 + 最优夏普/最低回撤 ★ 高亮 + 无状态近似口径徽标可展开 + 导出对比 CSV）；单策略结果头部为 turtle/rsi 渲染「无状态近似口径」徽标。
- 测试：`tests/test_backtest_compare_x.py`（5 策略一致性、caveat、CSV 防注入）、`tests/test_pg_phase_x.py`（API + CSV 导出）、`frontend/src/test/strategy-compare.test.tsx`（排序 + 口径徽标）。

## 3. Stage 3：AlertCooldownStore 的 PostgreSQL 持久化后端

- 迁移 `backend/alembic/versions/0021_alert_cooldowns.py`（`0021↔0020` 可逆）：表 `alert_cooldowns(alert_key PK VARCHAR191, expires_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL default now())` + 索引 `ix_alert_cooldowns_expires_at`。
- 模型 `AlertCooldown`（`app/db/models.py` + `__init__` 导出）。
- `app/services/quote_abstractions.py`：
  - `AlertCooldownStore` Protocol 增补 `try_acquire`（原子检查并占位）；`InMemoryCooldownStore` 同步实现；
  - 新增 `PostgresCooldownStore`：`try_acquire` 用 PostgreSQL 原子 `INSERT ... ON CONFLICT (alert_key) DO UPDATE ... WHERE alert_cooldowns.expires_at <= now() RETURNING alert_key`，只有过期才能刷新并返回「可发送」；提供 `cleanup_expired()`；`mark`/`is_cooling_down`/`clear` 兼容；
  - `configure_cooldown_backend(settings)` 按 `ALERT_COOLDOWN_BACKEND`（`memory`|`db`）选择并注入实现（保留 `get_/set_*` 测试钩子）。
- 配置 `app/core/config.py`：`alert_cooldown_backend: Literal["memory","db"] = "memory"`；`app/main.py` lifespan 在 `db` 时激活 PG store；`realtime_quotes.py` 通过 `_acquire_cooldown` 优先走 `try_acquire`（原子），回退旧 `is_cooling_down+mark`。
- `.env.example` 增补 `ALERT_COOLDOWN_BACKEND=memory`。
- 测试：`tests/test_pg_alert_cooldown.py`（冷却拦截、过期重触发刷新、双 store 共享 DB 不重复、`cleanup_expired`、`configure_cooldown_backend` 选择）。

## 4. Stage 4：Analytics 快照批量刷新与任务追踪

- 服务 `app/services/snapshot_batch.py`：`run_snapshot_batch(symbols?, tag?, benchmark_symbol?, dry_run)`；`resolve_batch_targets`（显式列表 > 自选 tag 过滤 > 全部自选）；专用连接 `pg_try_advisory_lock(728391045188)` 防并发重入；复用 `sync_job_runs` 记录；单标的异常记入 `errors[]` 不中断；`dry_run` 只返回待处理清单 + 锁状态、不写快照表。
- API `app/api/research.py` + `schemas.py`：
  - `POST /research/snapshots/batch`（`require_auth`）：返回 `status(success|partial|failed|skipped|dry_run)`、`succeeded/failed/skipped`、`errors[]`、`results[]`、`run_id`；
  - `GET /research/snapshots/batch/status`（`require_auth`）：最近一次批量任务摘要。
- 测试：`tests/test_pg_snapshot_batch_x.py`（dry_run 不写快照、部分缺数据容错 + `sync_job_runs` 记录、advisory lock 持锁时 skipped）。

## 5. Stage 5：多策略组合权重微调器与相关性矩阵（纯模拟）

- 领域层 `app/domain/portfolio_mix.py`：`normalize_mix_weights`（非负、归一化、拒绝全零）、`mix_strategy_returns`（组合总收益/年化/夏普/最大回撤 + 两两 Pearson 相关性矩阵，对角线=1，对称）。
- API `app/api/backtest.py` + `backtest_schemas.py`：`POST /backtest/portfolio-mix`（`require_auth`，纯模拟，接受 `returns` 或已存 `run_id`，不写账本）。
- 前端：`StrategyMixPanel.tsx` 挂载 `/backtest`「组合微调」Tab（勾选 1~5 条已存回测、滑块/数字权重、等权分配、防抖实时指标 + 相关性矩阵热力表）。
- 测试：`tests/test_portfolio_mix_x.py`（权重归一化/全零拒绝、单策略退化、相关性对称/对角 1）、`tests/test_pg_phase_x.py`（portfolio-mix API 与 422 校验）、`frontend/src/test/strategy-mix.test.tsx`（等权按钮 + 相关性矩阵）。

## 6. Stage 6：本地门禁实际结果

| 检查 | 实际结果 |
|------|----------|
| `ruff check app tests` | All checks passed |
| `ruff format --check app tests` | **182 files already formatted** |
| `mypy app` | Success: no issues found in **103 source files** |
| Alembic（全新 PG17 临时 schema） | `upgrade head` → `0021_alert_cooldowns`；`downgrade 0019`；`upgrade head` 再次通过；`heads` 单一 head `0021` |
| `pytest -p no:warnings`（全新 PG 临时 schema，单次运行） | **448 passed / 0 skipped / 0 failed**（55.50s） |
| `npm run typecheck` | 通过 |
| `npm run test` | **45 文件 / 161 项通过** |
| `npm run build` | 成功（Compiled successfully，14/14 静态页） |

- 默认基线不变：`AUTH_REQUIRED=false`、`AUTO_SYNC_ENABLED=false`、`NOTIFY_TELEGRAM_ENABLED=false`、`REALTIME_QUOTES_MODE=disabled`、`ALERT_COOLDOWN_BACKEND=memory`；Mock 零外网、无 skipped。
- 未触碰 `ledger_transactions` 与既有记账逻辑；未引入 Redis/Celery 等重依赖（持久化统一 PostgreSQL）；未修改 `docs/decisions/` 历史 ADR；未提交真实 `.env`/密钥；未接券商交易。

## 7. Git 提交记录（本地，随后自动 push，未打 deploy tag）

- `b044209` `feat(phase-x): analytics benchmark beta/correlation/alpha (0020) and trend chart`
- `4a0cea8` `feat(phase-x): multi-strategy comparison API/CSV, stateless caveats and compare panel`
- `9c04817` `feat(phase-x): PostgreSQL alert cooldown store (0021) with atomic try_acquire and cleanup`
- `33ba2bb` `feat(phase-x): batch analytics snapshot refresh with advisory lock and job tracking`
- `4dd0b94` `feat(phase-x): multi-strategy weight mixer and correlation matrix (portfolio-mix)`
- 文档/测试修复提交：见 `git log` 最后一次 `docs(phase-x)` / `fix(phase-x)` 提交

## 8. 已知边界 / 风险

- 基准 Beta/相关系数/年化 Alpha 需 ≥20 个共同交易日且基准方差 >0，否则返回 None（不抛错）；`alpha_annualized` 为简化年化超额收益，非严格 CAPM。
- `PostgresCooldownStore.last_fired` 返回的是 `expires_at`（无法还原原始触发时间），语义为「最近占位到期时间」；原子冷却以 `try_acquire` 为准。
- 批量快照刷新单实例受 advisory lock 保护；`dry_run` 纯只读（不写 `sync_job_runs`）；部分失败时 `status=partial`。
- `portfolio-mix` 按子策略日收益最短长度尾部对齐；权重自动归一化、全零拒绝。
- 本地门禁使用临时 schema（`DATABASE_URL` 连接参数 `options=-csearch_path=...`），幂等 seed 测试按全新 schema 单次执行。

## 9. 下一步建议

1. 用户验收 Phase X；确认后 `git push origin main` → 等 CI 全绿（重点确认 PG 下 `0020`/`0021` 迁移往返、448 后端测试 0 skipped、161 前端测试与 build）→ 再按需打 `deploy-v0.13.0`。
2. 可选后续：将 `PostgresCooldownStore` 在线上切到 `ALERT_COOLDOWN_BACKEND=db`；批量快照刷新接入前端一键入口；`portfolio-mix` 增加净值曲线对比图。


