# Phase E 完成报告（观察规则与站内提醒引擎）

- **日期**：2026-12-23
- **授权**：Phase E（对齐 `docs/alert-rule-engine.md`、`docs/notification-design.md`）；单用户本地模式（无认证）；复用 `MockMarketDataProvider` 行情与 Phase A `APScheduler` 单调度器/`job_runs`；AKShare 仍“待核实”。
- **状态**：**已实现并通过本地完整质量门禁（含 PostgreSQL 集成测试，0 skipped）**。
- **硬性边界**：默认仅站内通知（DB 持久化）+ 控制台/日志适配器；无真实 SMTP/Telegram/Webhook Token；规则只读观察，**严禁自动下单或修改账本流水**；未触碰复杂策略回测引擎、`docs/decisions/` 历史 ADR 与 `reference/` 代码。

## 1. 交付范围

### Stage 1 模型、迁移与求值引擎
- **迁移**：`backend/alembic/versions/0005_alerts_and_notifications.py`（`0004_ai_evidence` → `0005_alerts_and_notifications`，PG 升降级通过）。
- **模型**：`alert_rules`（名称唯一、可空 `security_id` 支持全局质量告警、`rule_type`、JSONB `params`、启用状态、`cooldown_minutes`、`last_triggered_at`）；`alert_events`（规则 ID 可空+`rule_name` 快照、标的范围、`triggered_at`/`business_time`/`disclosed_at`、唯一 `idempotency_key`、消息摘要、JSONB `evidence_refs`、`channel="in_app"`、`is_read`/`read_at`）。
- **纯函数引擎**：`backend/app/domain/alerts.py`（`AlertRuleInput`/`AlertBarInput`/`AlertCandidate`/`evaluate_rules`）：
  - 严格经 `is_point_in_time_available` 按 `disclosed_at` 防未来函数；价格类规则仅采信 `quality_status == "ok"` 且非冲突 bar（保守策略）。
  - 4 类白名单规则：`PRICE_ABOVE`、`PRICE_BELOW`、`PCT_CHANGE_ABOVE`、`QUALITY_ALERT`；**每条触发事件绑定 `EvidenceRef`**（`market_bars` 记录 ID/source/revision/disclosed_at/quality_status）。
  - 冷却期去重 + 确定性幂等键 `alert:{rule_id}:{business_time}:{rule_type}`；不执行任何用户输入代码。
- **通知抽象**：`app/providers/notification.py`：`NotificationProvider` Protocol + `InAppNotificationProvider` + `ConsoleNotificationProvider`（仅日志与站内持久化，无外部推送）。
- **Worker**：`app/worker/alert_job.py` 复用 `run_job` 幂等/锁/状态落 `job_runs`，支持 CLI（`python -m app.worker.alert_job`）与 API 手动触发；`register_alert_job` 挂入 `SchedulerBoundary.start`（每 15 分钟，测试环境 SCHEDULER_ENABLED=false 不常驻）。

### Stage 2 REST API 与 MCP 扩展
| 方法 | 路径 | 说明 |
|------|------|------|
| GET / POST | `/api/v1/alerts/rules` | 规则列表 / 新建（结构化参数校验，拒绝未知字段与代码注入） |
| PATCH / DELETE | `/api/v1/alerts/rules/{rule_id}` | 启停/改阈值/冷却期；删除规则配置（历史 `alert_events` 保留 `rule_name` 快照） |
| POST | `/api/v1/alerts/evaluate` | 手动触发一次扫描（走 `run_job`），返回扫描/触发/跳过计数 |
| GET | `/api/v1/alerts/events` | 按 `is_read`/`rule_id`/`security_id` 筛选与分页，含证据链 |
| POST | `/api/v1/alerts/events/{event_id}/read` | 标记站内通知已读 |

- **MCP 只读白名单扩展**：新增 `get_alert_events`（6 个只读工具），**未暴露任何规则创建/修改/删除或交易工具**；非白名单工具仍返回 JSON-RPC `-32601` 并记拒绝日志。

### Stage 3 前端提醒中心
- `Nav.tsx` 新增「提醒中心（`/alerts`）」与未读数量徽章。
- `/alerts` 页面：4 类规则新增/启停/删除、一键扫描反馈（标注 Mock Data）、站内通知列表（摘要、标的跳转、证据链 `source`/`disclosed_at`/`quality_status`、一键标为已读）；`lib/alert-form.ts` 纯表单校验。

## 2. 测试与验证结果（实际执行）

| 检查 | 命令 | 结果 |
|------|------|------|
| Ruff lint / format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 57 files formatted |
| Mypy | `mypy app` | Success: 42 source files |
| Alembic 升降级 | `alembic upgrade head → downgrade -1 → upgrade head` | 0001→…→0005 与 0005→0004→0005 成功 |
| 后端测试 | `pytest -q`（PG16） | **62 passed, 0 skipped**（新增 7 DB-free 单测 + 3 PG 集成用例；适配 0004 迁移测试以应对 0005 成为 head） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test` | **28 passed**（9 文件） |
| 前端 build | `npm run build` | 成功（9 路由，含 `/alerts`） |
| 实机联调 | uvicorn + next dev + curl | 建规则→扫描（`triggered=1`）→`alert_events` 落库含完整证据→`/alerts` HTTP 200；联调进程已关闭 |

- `.github/workflows/ci.yml` 无需修改（`downgrade -1` 现覆盖 `0005↔0004`，pytest 0 skipped 门禁保留）。

## 3. 边界遵守与已知风险
- 通知仅站内 + 日志；无 SMTP/Telegram/Webhook 凭据或外部推送（R5）。
- 引擎无任何下单、撤单、账本写入能力（R1）；规则参数仅白名单数值/状态列表，无 `eval` 与代码执行。
- 价格类规则在质量非 `ok` 或冲突日不触发（保守策略），可能导致极端行情下延迟提醒；质量告警规则独立覆盖此类情形。
- 未引入 Playwright E2E；响应式布局沿用 Tailwind 栅格与表格横向滚动。

## 4. 下一步建议（待用户批准）
1. 推送后核对 CI：backend 62 passed/0 skipped、frontend 28 passed/build 通过。
2. 是否授权下一阶段（复杂策略/规则组合、回测引擎、或核实真实数据源后扩展观察标的）；在此之前暂停。
