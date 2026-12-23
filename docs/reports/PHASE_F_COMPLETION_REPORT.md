# Phase F 完成报告（真实数据源 AKShare 合规核实与可插拔适配器）

- **日期**：2026-12-23
- **授权**：Phase F；默认基线继续 `MockMarketDataProvider`；AKShare 作为**可选、按需启用**适配器；单用户本地模式（无认证）；不引入付费数据或私钥/券商凭证。
- **状态**：**已实现并通过本地完整质量门禁（69 passed / 0 skipped，无外网请求）**。
- **合规结论**：AKShare 库为 MIT，但软件许可证 ≠ 数据授权；其聚合的公开数据源条款各自独立。**仅限个人研究/学习/非商用（Personal Research）**，不得对外服务或再分发；详见 `docs/data-sources.md` §5 与 `docs/adr/ADR-0006-provider-architecture.md`（未改 `docs/decisions/` 历史原件）。

## 1. 交付范围

### Stage 1 合规核实与配置开关
- `docs/data-sources.md` §5 增补「AKShare 核实结论与风险边界」：来源、个人研究/非商用边界、限流/反爬、延迟/复权/覆盖、故障降级、准入结论。
- `docs/adr/ADR-0006-provider-architecture.md`「AKShare 定位」更新为 Phase F 核实结论（opt-in、非默认、非商用）。
- `backend/app/core/config.py` + `.env.example`：新增 `MARKET_DATA_PROVIDER=mock`（白名单 `mock|akshare`）与 `is_mock_provider`；`app/main.py` 启动日志明确打印当前数据源模式。

### Stage 2 可选 AKShare 适配器
- `backend/pyproject.toml`：`[project.optional-dependencies] akshare = ["akshare>=1.14,<2"]`，核心依赖与 CI 镜像不安装。
- `backend/app/providers/akshare.py`：`AKShareProvider` 严格实现 `MarketDataProvider` Protocol（capabilities/health/timeout/retry/rate-limit/coverage/provenance）：
  - `health_check` 仅本地检测依赖是否安装，**不发起网络请求**；Always 返回非商用边界提示。
  - `get_daily_bars` 将 A 股日线映射为 `BarDTO`：`business_time=trade_date`、`disclosed_at=17:00 Asia/Shanghai`（保守收盘披露代理）、`source="akshare"`、`source_version`、`revision=0`、`is_delayed=True`，经 `ProviderInvoker` 治理；超时/限流/403/字段缺失返回结构化 `ProviderError` 子类并记日志，不崩溃。
  - `list_instruments` / `trading_days` 同样经 invoker 与诊断计数。
- `backend/app/providers/factory.py`：`get_market_data_provider()` 按配置返回 `MockMarketDataProvider`（默认）或 `AKShareProvider`。
- `backend/app/worker/akshare_ingestion.py`：可选手动采集工作流，写入 `raw_market_data` + `market_bars`，经 `DataQualityValidator` 过滤异常 bar；与 Mock/其他源同日同标的冲突时**双向标记 `is_conflict`、绝不覆盖**既有记录；失败返回 `JobResult(status="failed")` 不崩溃。
- `/api/v1/data-health` 升级：动态返回 `active_provider_mode`、`mock_data`、`provider.capabilities`/`usage_boundary`/`diagnostics`。
- `backend/tests/test_akshare_provider.py`：7 个全离线单测（固定 fixture/注入 mock 模块），覆盖字段映射、时间语义、质量拦截、超时/限流/缺依赖/坏 schema、工厂切换与 `/data-health` 动态响应；`conftest.py` 增加隔离 fixture 防止 provider 环境泄漏。

### Stage 3 前端动态数据源标识
- `Nav.tsx` 顶栏徽章动态读取 `/api/v1/data-health`：`Mock Data` 或 `akshare (Personal Research)`，不再写死。
- `/system` 新增「当前数据源能力与风险提示」区块：capabilities、health、usage_boundary、diagnostics 与降级/合规风险提示。
- `frontend/src/test/provider-badge.test.tsx`：3 个 Vitest 用例覆盖动态徽章与能力/风险展示。

## 2. 测试与验证结果（实际执行）

| 检查 | 命令 | 结果 |
|------|------|------|
| Ruff lint / format | `ruff check app tests` / `ruff format --check app tests` | All checks passed / 61 files formatted |
| Mypy | `mypy app` | Success: 45 source files |
| Alembic 升降级 | `alembic upgrade head → downgrade -1 → upgrade head` | 0001→…→0005 与 0005→0004→0005 成功 |
| 后端测试 | `pytest -q`（PG16，**全程无外网请求**） | **69 passed, 0 skipped**（新增 7 离线单测） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test` | **31 passed**（10 文件） |
| 前端 build | `npm run build` | 成功（9 路由） |

- `.github/workflows/ci.yml` 无需修改；CI 不安装 `akshare` 可选依赖，默认 Mock，`pytest -q` 0 skipped。

## 3. 本地手动试跑 AKShare 沙盒步骤（个人研究专用）

> 仅在需要本地验证真实接口时执行；会产生外网请求并受目标站点限流影响，切勿用于对外服务或高频自动抓取。

```bash
cd backend
# 1) 仅在本机虚拟环境安装可选依赖（核心镜像/CI 不安装）
.venv/bin/python -m pip install -e ".[akshare]"

# 2) 编辑 backend/.env.local（gitignore，永不入库），显式 opt-in
#    MARKET_DATA_PROVIDER=akshare
#    同时可按需调低 QPS：PROVIDER_RATE_LIMIT_PER_SECOND=2

# 3) 启动后端并查看启动日志与数据健康
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
curl -s http://127.0.0.1:8000/api/v1/data-health | head -c 600
# 预期 active_provider_mode=akshare、provider.name=akshare、usage_boundary 含 Non-Commercial

# 4) 已有 Mock 数据与迁移就绪后，对单个已存在的标的试跑采集（不覆盖 Mock，冲突标记 is_conflict）
.venv/bin/python -c "from app.worker.akshare_ingestion import run_akshare_ingestion; print(run_akshare_ingestion(codes=[('600000', 'SH')]))"
# 或全量股票：.venv/bin/python -m app.worker.akshare_ingestion

# 5) 试跑结束后在 backend/.env.local 恢复 MARKET_DATA_PROVIDER=mock（CI/默认基线）
```

- 若未安装 `akshare` 或网络超时/限流：启动与 `/data-health` 均不崩溃，返回结构化状态并在顶栏/系统页提示；既有 Mock 记录继续可用。

## 4. 边界遵守与已知风险
- 未接入付费数据、券商接口、私钥或 SMTP/Telegram/Webhook；未改 `docs/decisions/` 历史 ADR、未复制 `reference/alphasift/` 代码。
- `disclosed_at` 使用 17:00 Asia/Shanghai 作为 A 股日线收盘披露的保守代理（防止未来函数），实际披露时间以源站为准；若需严格逐条披露时间需后续核实。
- AKShare 聚合源字段与可用性随目标站点变化；质量异常 bar 会被过滤，覆盖率不足时界面显示"暂无数据"而非伪造值。
- 未引入 Playwright E2E；AKShare 真实外网调用未在本地常驻执行（仅离线 fixture 测试）。

## 5. 下一步建议（待用户批准）
1. 确认后推送 Phase F 4 个提交并核对 CI（69 passed/0 skipped）。
2. 如需将 AKShare 用于更广泛个人研究，建议先按 `docs/data-sources.md` 逐接口核实频率与条款；商业用途需另行取得授权。
3. 是否授权下一阶段（策略/回测引擎或组合条件观察规则）；在此之前暂停。
