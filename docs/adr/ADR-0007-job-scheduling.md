# ADR-0007：任务调度（APScheduler 单调度器 + Worker 边界，暂不引入 Celery）

- **决策编号**：ADR-0007
- **状态**：**Approved**（用户于 2026-12-23 在 Phase A 授权中批准；原草案状态与理由见下）
- **日期**：2026-12-23
- **决策者**：待用户批准
- **关联**：`docs/system-architecture.md`、`docs/research/TARGET_ARCHITECTURE.md`

## 问题背景

需要明确定时任务的进程边界、单调度器约束、幂等/锁/超时/重试/状态/可观测性。
上游 QuantitativeTrading 用 Celery+Redis；需判断 MVP 是否需要。

## 候选方案

| 方案 | 说明 |
|------|------|
| A. **APScheduler 单调度器 + 同进程/独立 worker**（推荐 MVP） | 运维简单，无 Redis/Celery |
| B. Celery + Redis（QT 方案） | 分布式可扩展，但增加依赖/运维 |
| C. 纯 cron 外部调度 | 无状态管理 |

## 推荐方案：A（APScheduler），暂不引入 Celery

**研究证据结论**：MVP 阶段暂无"必须分布式/跨机/高并发"的证据；上游 Celery 方案服务于其自身
需求（回测并行等）。**MVP 用 APScheduler**；若后续回测/大规模扫描确有需要，再按 ADR 评估 Celery。

## 进程边界（必须定义）

1. **单一有效 Scheduler**：同一时间只有一个调度实例（避免多实例重复调度）。
   - 单机：同一进程内单实例；若多 worker 进程，通过 **DB 锁/领导者选举**保证"单一有效调度者"。
2. **Worker 边界**：任务可**在调度器进程内同步/线程执行**，或派发给**独立 worker 进程**；
   定义清晰边界（API 进程只接收请求；调度/worker 不在 API 进程内阻塞）。
3. **不重复执行**：幂等键 + 并发锁（DB 唯一约束/`SELECT FOR UPDATE`/advisory lock）。

## 必须定义（任务治理）

- **幂等任务**：任务有幂等键（如 `job + target + date`），重复触发不产生重复副作用。
- **并发锁**：同任务同一目标只允许一个执行（锁表/`advisory lock`/唯一约束）。
- **超时**：单任务执行有超时与时间预算；超时标 `timeout` 并终止。
- **重试**：有限重试（最大次数 + 退避）；权限拒绝/不可重试错误不重试。
- **任务状态**：`pending/running/success/failed/timeout/skipped`。
- **失败记录**：错误原因/堆栈/重试次数写入运行记录表。
- **可观测性**：结构化日志（任务名/目标/耗时/状态/错误码）；运行记录表（`data_ingestion_runs` 等）。

## 任务分类（不同类各自状态/日志/失败处理）

数据采集、数据质量、指标计算、策略扫描、规则评估、AI 分析、通知投递。

## 技术影响

- 新增运行记录表（已有 `data_ingestion_runs`，规则/通知已有对应）；锁可用 PG advisory lock；
- Scheduler 与 API 进程边界在部署文档中明确。

## 成本与维护影响

- 无 Redis/Celery 运维成本；单实例限制需注意（横向扩展时需锁/选举）。

## 替代方案

- Celery+Redis：延后；如在 Phase D 回测并行/大规模扫描出现明确瓶颈再评估（届时新增 ADR）。

## 需要用户批准的事项

- 批准"APScheduler MVP + 暂不引入 Celery"。
- 批准单一有效 Scheduler 与 worker 进程边界、幂等/锁/超时/重试/状态/可观测性规则。
