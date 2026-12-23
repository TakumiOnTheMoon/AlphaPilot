# ADR-0006：MarketDataProvider 架构（Capabilities/Health/限流/溯源）

- **决策编号**：ADR-0006
- **状态**：**Approved**（用户于 2026-12-23 在 Phase A 授权中批准；原草案状态与理由见下）
- **日期**：2026-12-23
- **决策者**：待用户批准
- **关联**：`docs/research/DATA_PROVIDER_COMPARISON.md`、`docs/data-sources.md`、ADR-0005

## 问题背景

Phase 0 的 `MarketDataProvider` 仅有基础方法，未定义 capabilities/health/限流/优先级/溯源/质量。
需完善以支撑多源、可观测、可替换。

## 候选方案

- A. 简单 Protocol（仅方法）——不足。
- B. **扩展 Protocol + Capability 声明 + Health/Rate/Retry/Quality/Provenance 元数据**（推荐）。
- C. 引入重型数据框架——不采用（过度设计）。

## 推荐方案：B（扩展 Protocol）

```python
class ProviderCapabilities:      # 声明该源支持什么
    instruments: bool; quotes: bool; daily_bars: bool
    intraday_bars: bool; financials: bool; announcements: bool
    adjust_modes: set[str];      # {none, qfq, hfq}
    trading_calendar: bool; realtime: bool

class MarketDataProvider(Protocol):
    name: str
    capabilities: ProviderCapabilities
    def health_check(self) -> HealthStatus: ...
    def list_instruments(self) -> list[Instrument]: ...
    def get_quotes(self, security_ids: list[int]) -> list[Quote]: ...
    def get_bars(self, security_id: int, timeframe: str,
                 start: date | None, end: date | None,
                 adjust: str) -> list[Bar]: ...
    def get_financial_data(self, security_id: int, report_period: str | None = None): ...
    def get_announcements(self, security_id: int, range): ...
    def trading_days(self, start: date, end: date) -> set[date] | None: ...
```

### 其它必须能力（Provider/调用层）

- **Health Check**：检测连通/授权/可用性；暴露状态（供系统状态页）。
- **Timeout**：单次调用超时；整体**时间预算**（deadline，防无限阻塞）。
- **Retry**：有限重试 + 指数退避 + 上限；权限拒绝/预算耗尽不重试（借鉴 Sequoia-X 设计，不复制源码）。
- **Rate Limit**：客户端限流（按配置 QPS/并发）；触发限流时退避。
- **Data Coverage**：覆盖率检查（某日/某交易所覆盖不足 → 标记 quality 问题，不静默当作完整）。
- **Data Quality**：输出 `quality_status`；异常（OHLC/越界/缺失）标记而非覆盖。
- **Source Priority**：多源优先级配置驱动（标准化/展示选择）；保留所有源原始记录。
- **Data Provenance**：每条数据带 `source`/`captured_at`/`source_version`/`revision`（见 ADR-0004）。

## AKShare 定位（红线 R6）

- AKShare 仍为**候选 Adapter**；**未核实数据授权前不得标记为"已通过"**，不得作为生产默认源。
- 先通过 `docs/data-sources.md` 待核实清单（授权/频率/延迟/复权/历史覆盖）后再启用。

## 技术影响

- Provider 工厂 + 配置选择；能力声明驱动 UI（如数据源支持哪些字段）；
- 调用统一经过一个 `ProviderInvoker`（超时/重试/限流/日志/预算）；
- 数据源状态对系统状态页可见。

## 成本与维护影响

- 每个新源实现 Protocol 并登记 capabilities；需维护源优先级配置。
- 限流/退避/预算逻辑增加一些复杂度，但避免"无限等待/被封"。

## 替代方案

- 引入商业 SDK/框架：不采纳（成本/授权/锁定）。

## 需要用户批准的事项

- 批准扩展后的 `MarketDataProvider` 接口与能力声明清单。
- 明确 **AKShare 授权状态为"待核实"**（不批准其为生产默认源，直到核实）。
- 批准源优先级与多源冲突策略（配合 ADR-0005）。
