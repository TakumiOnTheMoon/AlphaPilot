# 行情数据 Provider 方案对比（Data Provider Comparison）

> 规范优先级：AGENTS.md > README.md > docs/。调研日期 2026-12-23。

## 1. 各项目的数据源方案（实查）

| 项目 | 使用的数据源 | 抽象/接口 | 证据 |
|------|-------------|-----------|------|
| Sequoia-X | akshare / baostock / tushare / tickflow | **Protocol 接口** + `providers/{akshare,baostock,tushare,tickflow}.py` | `sequoia_x/data/providers/base.py` 的 `MarketDataProvider(Protocol)`、`create_provider()` |
| QuantitativeTrading | tushare（`tushare_client.py`）、`market_sync.py` | 服务层封装 | `backend/app/services/tushare_client.py` |
| alphasift | akshare / yfinance / tushare / efinance / baostock | 多源 + `source_guard.py`/`source_history.py` | `pyproject.toml`；`alphasift/source_guard.py` |
| stock-strategy-studio | akshare（多通道），`core/datafeed.py`/`importer.py` | 本地 DataFeed | `core/datafeed.py`、`requirements.txt` |
| AKShare | 多公开源封装为 Python 函数（`stock|spot|calendar|bond|research|…`） | 库级函数 | GitHub Contents API 目录 |

## 2. 统一 Provider 接口（Phase 0.5 完善，ADR-0006 Proposed）

> 参考 Sequoia-X 的 Protocol 设计（**借鉴设计，不复制其源码**；其无许可证）。
> Phase 0.5 扩展：**capabilities / health / timeout / retry / rate limit / coverage / quality /
> source priority / provenance**。**AKShare 仍为候选 Adapter，授权状态=待核实（不得标记已通过）。**

```python
class ProviderCapabilities:
    instruments: bool; quotes: bool; daily_bars: bool
    intraday_bars: bool; financials: bool; announcements: bool
    adjust_modes: set[str]          # {none, qfq, hfq}
    trading_calendar: bool; realtime: bool

class MarketDataProvider(Protocol):
    name: str
    capabilities: ProviderCapabilities
    def health_check(self) -> HealthStatus: ...
    def list_instruments(self) -> list[Instrument]: ...
    def get_quotes(self, security_ids: list[int]) -> list[Quote]: ...
    def get_bars(self, security_id: int, timeframe: str,
                 start: date | None, end: date | None, adjust: str) -> list[Bar]: ...
    def get_financial_data(self, security_id: int, report_period: str | None = None): ...
    def get_announcements(self, security_id: int, range): ...
    def trading_days(self, start: date, end: date) -> set[date] | None: ...
```

### 调用治理（统一 ProviderInvoker）

| 能力 | 说明 |
|------|------|
| Capabilities | 声明该源支持哪些数据类型/复权口径/实时性 |
| Health Check | 连通/授权/可用性；暴露到系统状态页 |
| Timeout | 单调用超时 + 整体时间预算（deadline） |
| Retry | 有限重试 + 指数退避 + 上限；权限拒绝/预算耗尽不重试 |
| Rate Limit | 客户端限流（QPS/并发），触发限流退避 |
| Data Coverage | 覆盖不足 → 标 `quality_status`，不静默当作完整 |
| Data Quality | 输出 `quality_status`（缺失/OHLC 异常/越界/冲突） |
| Source Priority | 配置驱动源优先级（标准化/展示选择）；保留所有源 |
| Data Provenance | 每行带 `source/captured_at/source_version/revision`（ADR-0004） |

> 采用 Python `Protocol` + 数据类；Provider 通过工厂注入（配置驱动），业务不依赖单一供应商。

## 3. 候选数据源对比（含待核实项）

| 维度 | akshare | tushare | baostock | tickflow | yfinance |
|------|---------|---------|----------|----------|----------|
| 覆盖 A 股 | 广 | 广（需 token） | A 股 | A 股 | 国际（A 股有限） |
| 实时/延迟 | ⚠️ 待核实 | ⚠️ 待核实（积分/延时） | 延迟/收盘 | ⚠️ 待核实 | 延迟 |
| 历史 K 线 | 广 | 广 | 广 | ⚠️ | 广 |
| 财务/公告/新闻 | 有（质量参差） | 有（积分） | 财务有 | 无 | 有限 |
| 复权 | 支持（qfq/hfq） | 支持 | 支持 | ⚠️ | 支持 |
| 授权/再分发 | **⚠️ 高危待核实** | 需注册+授权 | ⚠️ | ⚠️ | ⚠️ |
| 稳定性 | 随目标站点变化 | 依赖积分 | 尚可 | 较新 | 需网络 |
| 活跃 | 高（23.8k★） | 商业 | 中 | 新 | 高 |

> 详细待核实清单见 `docs/data-sources.md` §2–§3。**未完成授权核实前不得作为生产默认源**
> （AKShare 授权状态保持 **待核实**，本阶段不标记通过）。

## 4. 结论与建议

- **MVP 默认候选**：**AKShare Adapter**（MIT、活跃、覆盖广），但必须通过 `docs/data-sources.md`
  的授权/频率/延迟/复权核实后才可用于**生产展示**；核实前先做**松耦合接口 + 本地缓存/示例**。
- 支持**多源可切换**：Provider 工厂 + 配置；保留来源、采集时间、复权口径、数据质量状态字段。
- **不得假设免费/稳定/可商用**（R6）。
- **Phase A 交付**：`MarketDataProvider` 接口（含 capabilities/health/限流/溯源）、AKShare adapter（沙盒验证）、
  数据质量检查、证券主数据、交易日历。

## 变更日志

| 日期 | 变更 |
|------|------|
| 2026-12-23 | 创建（Phase 0 研究） |
| 2026-12-23 | Phase 0.5：扩展 Provider 接口（capabilities/health/timeout/retry/rate-limit/coverage/quality/source-priority/provenance）；`security_id` 参数化；AKShare 明确"授权待核实"（引用 ADR-0006 Proposed） |

