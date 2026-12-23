# QuantitativeTrading 评估

## 1. 基本信息
- 仓库：https://github.com/asmoyou/QuantitativeTrading ｜ 检查日期：2026-12-23
- 默认分支：`main` ｜ HEAD：`d0c92e0`（2026-04-21）
- License：**MIT**（`LICENSE`，"Copyright (c) 2026 QILIN YOU"）
- 语言：Python ｜ Stars：0 ｜ Forks：0 ｜ 活跃：**低**（2026-04 后基本未更新）
- 后端依赖（`requirements/base.txt`）：fastapi, uvicorn, sqlalchemy 2.0, pydantic-settings, passlib[bcrypt],
  python-jose, python-multipart, **celery, redis**, pandas, openpyxl, weasyprint, httpx, **tushare**, email-validator
- 前端（`frontend/package.json`）：**Vue3 + Vite + ECharts + Pinia + vue-router + TypeScript**
- 存储：关系库（SQLAlchemy + `db/migrations.py`）；任务：Celery Worker；部署：Docker Compose

## 2. 产品能力
- 全栈 A 股研究：行情同步、信号生成、回测、任务调度、报表导出。
- 后端目录：`api/routes/{auth,backtest,configs,dashboard,reports,signals,tasks}.py`；
  `services/{auth,backtest,market_sync,strategy,reports,tasks,tushare_client}.py`；`tasks/jobs.py`（Celery）。

## 3. 工程质量（【源码判断】）
- 分层清晰：api / services / models / schemas / tasks / db / core。
- 有 `tests/` 9 个（test_api/backtest/dashboard_service/market_sync/migrations/strategy_rules/strategy_service/task_queueing/tushare_client）。
- 有 `SECURITY.md`、`CONTRIBUTING.md`、`.github` 模板（无 CI workflow）。
- 回测（`services/backtest.py`）读日K、按日推进；策略参数含风控：`stop_loss_pct/take_profit_pct/max_positions/
  max_single_position_pct/slippage_pct/transaction_cost_pct`（`services/strategy.py` `DEFAULT_STRATEGY_PARAMS`）。

## 4. 关键代码定位
| 能力 | 文件 | 符号/说明 |
|------|------|----------|
| 回测 | `backend/app/services/backtest.py` | `_iter_backtest_bars_by_date`, 回测推进 |
| 策略参数 | `backend/app/services/strategy.py` | `DEFAULT_STRATEGY_PARAMS`（weights/risk/rules） |
| 任务队列 | `backend/app/tasks/jobs.py`, `core/celery_app.py` | Celery |
| 迁移 | `backend/app/db/migrations.py` | 轻量迁移 |
| 认证 | `backend/app/services/auth.py` + `core/security.py` | passlib + jose |

## 5. 复用结论
- **只借鉴设计**（建议自研；MIT 允许但架构/前端栈与我们不同）。
- 最值得借鉴：**全栈分层 + 回测风控参数 + 任务队列设计**；后端栈（FastAPI+SQLAlchemy）与我们一致。
- 风险：**活跃度低**（0 star，2026-04 后停滞）；Tushare 需授权；前端 Vue 与 ADR-0001(Next.js) 不一致。
