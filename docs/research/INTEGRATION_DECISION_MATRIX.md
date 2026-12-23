# 融合决策矩阵（Integration Decision Matrix）

> 规范优先级：AGENTS.md > README.md > docs/。逐模块决策（不复用上游源码，除非明确标注）。
> 复用方式：**可直接复用 / 适配后复用 / 只借鉴设计 / 自行实现 / 不建议采用**。

| 能力模块 | 候选来源 | 复用方式 | 适配工作 | 许可证风险 | 技术风险 | 优先级 |
|----------|---------|----------|----------|------------|----------|--------|
| 行情 Provider | Sequoia-X(设计) / AKShare(数据) | **只借鉴设计 + 自研 adapter** | 定义 `MarketDataProvider` Protocol；AKShare adapter；多源工厂 | Sequoia-X 无 LICENSE → 仅设计；AKShare MIT | 数据授权待核实（R6） | **P0** |
| 证券主数据 | 自研（参考 Sequoia-X `Instrument`） | **自行实现** | 统一 code/exchange/name/listed_on | 低 | 代码映射需校验 | **P0** |
| 技术指标 | 自研（参考 SSS `indicator_catalog` 思路） | **自行实现**（规则：不执行用户代码） | 指标注册表 + warm-up/缺失处理 | 低 | 未来函数 | P1 |
| 策略引擎 | alphasift(声明式 YAML 思路) / Sequoia-X(BaseStrategy) | **只借鉴设计 + 自研** | 声明式条件树 + 白名单条件类型 | 低 | 无任意代码执行 | P1 |
| 回测引擎 | stock-strategy-studio(费用模型) / alphasift(评价) | **只借鉴设计 + 自研** | A 股 T+1/涨跌停/停牌/费用/滑点/复权/防未来函数 | 低 | 回测偏差高 | P1 |
| AI / MCP | alphasift(llm_client/mcp) | **只借鉴设计 + 自研 Provider** | OpenAI-compatible + 只读 MCP + 输出结构 + 脱敏 | Apache-2.0（可兼容） | 幻觉/越权 | P1（AI）/P2（MCP） |
| 任务调度 | QuantitativeTrading(Celery) / 自研 APScheduler | **只借鉴设计** | 幂等/状态/重试/并发锁 | 低 | 并发/重复 | **P0**（数据采集） |
| 通知 | Sequoia-X(feishu 思路) | **自行实现**（统一 NotificationProvider） | 站内优先；邮件/Telegram 可选 | 低 | 重复提醒 | P1 |
| UI 组件 | QuantitativeTrading(Vue/ECharts 参考) | **自行实现**（Next.js/TS，按 ADR-0001） | 响应式 + 深浅色 + 图表 | 低 | 前后端语言 | P1 |
| 认证/用户 | QuantitativeTrading(passlib/jose 参考) | **自行实现**（成熟框架） | 登录/会话/审计/2FA 评估 | 低 | 安全 | P1 |
| 持仓/交易日志 | 自研 | **自行实现** | 分批/部分卖出/复权/送转/变更轨迹 | 低 | 计算口径 | P2 |

## 每项决策的回答（任务书 §8）

- **为什么选它**：与任务书功能匹配且与 ADR-0001（FastAPI 生态）一致；Sequoia-X 的 Provider/数据质量、
  alphasift 的声明式策略与 MCP、SSS 的费用模型最有参考价值。
- **复用源码 vs 只参考设计**：**一律只参考设计**（除 AKShare 作为**第三方库依赖**，按其许可使用）。
  Sequoia-X 无 LICENSE → 绝不复制源码。
- **需改的接口/数据模型**：统一 `MarketDataProvider`；策略改为**声明式条件树**；回测增加 A 股约束；
  数据类附来源/时间/复权口径/质量状态。
- **新增依赖与维护成本**：后端依赖 FastAPI/SQLAlchemy/APScheduler/AKShare（待授权）等；维护自研为主。
- **不采用的替代方案**：直接 fork 上游项目（不采用：栈不匹配、无 Web 全栈/许可证等）。
- **如何验证引入成功**：Phase A/B 验收 + 自动化测试；见 `IMPLEMENTATION_ROADMAP.md`。

## 明确不采用

- ❌ 整体复制/直接 fork 任一上游仓库（栈/架构/许可证/需求不匹配）。
- ❌ **复制 Sequoia-X 源码**（无许可证）。
- ❌ 任何上游的**交易/下单类**能力（本项目红线 R1；且上游均无券商交易接口实现，但需显式排除）。
- ❌ 未核实授权的数据源直接上线（R6）。
