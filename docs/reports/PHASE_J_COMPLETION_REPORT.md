# Phase J 完成报告（板块规则自动识别与参数网格防过拟合）

- **日期**：2026-12-23
- **授权**：Phase J（不含数据库备份/恢复脚本）；继续使用 `MockMarketDataProvider` 跑单测与 CI（无外网依赖）；单用户本地模式；**不新增迁移**（沿用 `0007`，表结构无破坏性变更）。
- **状态**：**已实现并通过本地完整质量门禁（pytest 94 passed / 0 skipped，frontend 40 passed + build 成功）**。
- **硬性边界**：无 `eval`/`exec`；不写 `ledger_transactions`；无券商下单接口；未改 `docs/decisions/` 历史 ADR、未复制 `reference/` 代码；`POST /api/v1/backtest/runs` 保持向后兼容。

## 1. 交付范围

### Stage 1 A 股板块涨跌停自动识别
- 新增纯函数模块 `backend/app/domain/market_rules.py`：
  - 主板（`60xxxx` / `00xxxx`）→ `±10%`；科创板（`688xxx`）/ 创业板（`30xxxx`）→ `±20%`；北交所（`8xxxxx` / `4xxxxx`）→ `±30%`；指数/无法识别 → 回退默认配置并标记 `board_type="UNKNOWN"`。
  - `normalize_code` / `detect_board_type` / `infer_board_limits`，无 I/O、无正则注入、无代码执行。
- 引擎接入 `app/domain/backtest.py`：
  - `validate_market_rules(rules, code=…, exchange=…, security_type=…)` 在未显式给出 `limit_up_pct`/`limit_down_pct` 时按标的代码自动推断，显式参数始终优先覆盖；
  - `run_backtest` / `run_parameter_grid` 新增 `code`/`exchange`/`security_type` 参数；`market_rules` 返回快照记录实际生效的 `board_type` 与涨跌停阈值（API 落库/返回）。
  - `POST /api/v1/backtest/runs` 自动传入标的 `code/exchange/security_type`，旧请求缺省行为不变（无代码时为 UNKNOWN/10%）。
- DB-free 单测 `backend/tests/test_market_rules.py`（5 例）：主板、科创、创业、北交所、未知回退、显式覆盖、半覆盖。

### Stage 2 确定性参数网格扫描 + IS/OOS 防过拟合
- `run_parameter_grid(...)`（`app/domain/backtest.py`）+ `MAX_GRID_COMBINATIONS = 25`：
  - 仅白名单策略（`MA_CROSS` 的 `fast_window`/`slow_window`；`MOMENTUM` 的 `lookback_window`/`threshold_pct`），默认网格 3×3；单次最多 25 组，超限直接报错（防阻塞单实例 API）；
  - 自动过滤非法组合（如 `fast_window >= slow_window`），记录 `skipped_invalid`；全部非法时报错；
  - **必须传入 `split_date` 或 `in_sample_ratio`**（互斥）；每组独立计算 IS / OOS 指标；
  - **防过拟合排序**：严格按 **样本内总收益**（并列时按 IS 年化）排序，**绝不按 OOS 选参**；每行标注 `oos_degradation = round(IS总收益 − OOS总收益, 2)`；`sort_by="in_sample_total_return_pct"`。
- API：`POST /api/v1/backtest/grid-search`（只读计算，`persist` 可选默认 `false`；为 true 时把每个候选落 `backtest_runs`，返回 `persisted_run_ids`；绝不写 `ledger_transactions`）。
- DB-free 单测 `backend/tests/test_backtest_grid.py`（5 例）：必须切分、25 组上限、非法组合过滤、**仅按 IS 排序（构造 IS 高/OOS 差 与 IS 低/OOS 高 两组验证）**、退化值计算、默认网格、`collect_results`。
- PG 集成 `backend/tests/test_pg_phase_j.py`：API 板块推断（600000 MAIN 10% / 300750 CHINEXT 20%）、显式覆盖、grid API 端到端（422 无切分/超限、过滤、IS 降序、退化值、persist 落库）、`ledger_transactions` 零污染。

### Stage 3 前端 `/backtest` 参数网格扫描
- 「参数网格扫描（防过拟合：仅按样本内指标排序）」区块：候选参数列表（MA_CROSS 快/慢线；MOMENTUM 回看/阈值，逗号分隔）、复用主表单样本外切分日期、运行按钮。
- 对比表：排名(按IS)、参数组合、IS 总收益/最大回撤、OOS 总收益/最大回撤、过拟合退化(IS−OOS)、**点击「回填参数」** 一键写回主表单再执行完整回测。
- A 股规则面板新增「**自动识别板块涨跌停**」开关（默认开；开启时请求不传阈值，由后端按代码推断；关闭时可手动覆盖 10/20/30%）。
- 前端测试：修复并规范化 `backtest-form.test.ts`（7 例，含网格校验/解析/payload），`backtest-page.test.tsx` 新增网格渲染 + 回填用例（共 2 例）。

## 2. 测试与验证结果（实际执行）

| 检查 | 命令 | 结果 |
|------|------|------|
| Ruff lint / format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 72 files formatted |
| Mypy | `mypy app` | Success: 49 source files |
| Alembic 升降级 | `alembic upgrade head → downgrade -1 → upgrade head` | 无新迁移，仍到 `0007_backtest_realism (head)`，切换正常 |
| 后端测试 | `pytest -q`（PG16，**无外网请求**） | **94 passed, 0 skipped**（新增 market_rules 5 + grid 5 + pg_phase_j 3） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test` | **40 passed**（12 文件） |
| 前端 build | `npm run build` | 成功（10 路由，`/backtest` 9.8 kB） |

## 3. 已知局限 / 风险
- 网格按 IS 总收益排序（当前指标未含夏普/波动率；排序键字段为 `in_sample_total_return_pct`，并列时按 IS 年化），未做多目标（夏普/回撤惩罚）排序。
- 板块识别依据代码前缀（未接入交易所板块清单/ST 特殊 5% 规则）；ST、风险警示、退市整理期、新股首日等特殊涨跌停幅度未自动识别，可用显式参数覆盖。
- 网格 `persist=true` 会把每组候选都写入 `backtest_runs`（最多 25 条），默认 `false` 不落库。
- 无 `eval`/`exec`、无账本写入、无券商接口；历史模拟不构成投资建议；未做 Playwright E2E。

## 4. 下一步建议（待用户批准）
1. 确认后 push 并打 `deploy-v0.2.0` 发布（部署 workflow 已跑通；注意部署前同步本阶段新代码）。
2. 可选：开启 opt-in AKShare 个人研究非商用数据的定时同步与前端展示（须先复核合规边界 `docs/data-sources.md` §5）。
3. 可选：网格排序加入风险调整指标（夏普/最大回撤惩罚）与参数敏感性检查；ST/退市整理期等特殊涨跌停自动识别。
