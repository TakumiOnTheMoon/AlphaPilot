# AlphaPilot 文档地图

> 规范优先级：**AGENTS.md > README.md > docs/**。文档与实现同步；只改代码不更新文档视为缺陷。
> 当前已完成 **Phase A / Phase B / Phase C / Phase D / Phase E / Phase F / Phase G / Phase H / Phase J / Phase K / Phase L / Phase M / Phase N / Phase O / Phase P / Phase Q / Phase R / Phase S / Phase T / Phase U / Phase V / Phase W / Phase X / Phase Y**（Phase Y 已完成；默认 Mock 数据，AKShare 仅可选个人研究/非商用）；文档与实现同步更新。

## 文档索引

### 验收与长期维护三件套（Phase W → Y 增量收口）
| 文档 | 内容 |
|------|------|
| [PRODUCT_MANUAL.md](PRODUCT_MANUAL.md) | **产品说明书（使用与运维视角）**：页面导航、回测策略/执行模式/成交明细、Analytics 快照指标口径、压力测试 4 情景、数据质量 5 类巡检、/diagnostics 诊断、配置开关速查、已知限制 |
| [PROTOTYPES_AND_IA.md](PROTOTYPES_AND_IA.md) | **原型图与信息架构图**：全局 Sitemap/Nav 流转、回测/标的详情/诊断页低保真原型、stateful_event 状态机与告警冷却时序（Mermaid） |
| [reports/INCREMENTAL_TEST_CASES_W_TO_Y.md](reports/INCREMENTAL_TEST_CASES_W_TO_Y.md) | **增量测试用例矩阵与验收报告（0018→0022）**：按模块编号的自动/人工用例、边界与异常专项、最新门禁实测数据、发版后人工抽查签核表 |

### 唯一规格源（Specs）
| 文档 | 内容 |
|------|------|
| [specs/PRODUCT_REQUIREMENTS_DOCUMENT.md](specs/PRODUCT_REQUIREMENTS_DOCUMENT.md) | **完整产品需求与原型规格（PRD）**：定位/用户、五大模块规格、端到端流程、因子标准化/蒙特卡洛 Bootstrap/FIFO/会计恒等式/2FA/WebAuthn 算法推导与验收口径 |
| [specs/UI_UX_DESIGN_SPEC.md](specs/UI_UX_DESIGN_SPEC.md) | **现代金融终端 UI/UX 设计系统**：自适应深浅色 tokens、极细边框、A 股语义色、`tabular-nums`、分组侧边栏+顶栏+⌘K、公共组件与原生 SVG 图表/A11y 规范 |

### 产品与范围
| 文档 | 内容 |
|------|------|
| [PHASE0_AUDIT_AND_PLAN.md](PHASE0_AUDIT_AND_PLAN.md) | **Phase 0 主交付**：仓库审计、差距分析、架构建议、数据源调研计划、MVP 与路线图 |
| [product-requirements.md](product-requirements.md) | 产品需求（功能模块、核心流程、指标口径） |
| [product-scope.md](product-scope.md) | 产品边界与 MVP 不含项 |
| [user-flows.md](user-flows.md) | 核心用户流程 |

### 架构与数据
| 文档 | 内容 |
|------|------|
| [system-architecture.md](system-architecture.md) | 系统分层、模块职责、依赖关系 |
| [data-architecture.md](data-architecture.md) | 数据架构、统一数据模型、数据质量与存储 |
| [domain-model.md](domain-model.md) | 核心领域模型与实体关系 |
| [data-sources.md](data-sources.md) | 数据源候选评估、授权/频率/复权/历史覆盖与待核实清单 |
| [api-specification.md](api-specification.md) | API 契约（REST 草案） |

### 关键子系统
| 文档 | 内容 |
|------|------|
| [alert-rule-engine.md](alert-rule-engine.md) | 观察规则引擎：规则表达式、去重、冷却、模拟 |
| [ai-provider-design.md](ai-provider-design.md) | AI Provider 配置与输出约束 |
| [notification-design.md](notification-design.md) | 通知抽象层与渠道 |
| [authentication-requirements.md](authentication-requirements.md) | 登录与账户产品要求 |
| [ux-design.md](ux-design.md) | 视觉与交互设计原则 |

### 质量与运维
| 文档 | 内容 |
|------|------|
| [test-strategy.md](test-strategy.md) | 分层测试策略与质量门禁 |
| [test-cases.md](test-cases.md) | 测试用例清单（单元/集成/E2E/边界） |
| [operations-runbook.md](operations-runbook.md) | 运维手册：备份、恢复、故障处理 |
| [deployment.md](deployment.md) | 部署说明 |
| [privacy-and-data-handling.md](privacy-and-data-handling.md) | 隐私与数据处理 |

### 规划与决策
| 文档 | 内容 |
|------|------|
| [roadmap.md](roadmap.md) | 分阶段路线图与 MVP 验收标准 |
| [decisions/](decisions/README.md) | 原架构决策历史位置（已合并至 `adr/`；保留历史/转发） |
| [adr/README.md](adr/README.md) | **ADR 统一目录（ADR-0001～0009 + 0100 模板）索引与状态** |
| [research/PHASE_0_5_DECISION_REPORT.md](research/PHASE_0_5_DECISION_REPORT.md) | **Phase 0.5 决策冻结报告**（冲突清单/ADR/模型/MVP/风险/批准清单） |

### 实施报告
| 文档 | 内容 |
|------|------|
| [reports/PHASE_A_PREFLIGHT_REPORT.md](reports/PHASE_A_PREFLIGHT_REPORT.md) | Phase A 预检报告（仓库/ADR 状态/Git/阻塞项） |
| [reports/PHASE_A_COMPLETION_REPORT.md](reports/PHASE_A_COMPLETION_REPORT.md) | Phase A 完成报告（数据基础） |
| [reports/PHASE_B_COMPLETION_REPORT.md](reports/PHASE_B_COMPLETION_REPORT.md) | **Phase B 完成报告（MVP 研究工作台）** |
| [reports/PHASE_C_COMPLETION_REPORT.md](reports/PHASE_C_COMPLETION_REPORT.md) | **Phase C 完成报告（投资账本与持仓派生层）** |
| [reports/PHASE_D_COMPLETION_REPORT.md](reports/PHASE_D_COMPLETION_REPORT.md) | **Phase D 完成报告（AI 证据链与只读 MCP 服务）** |
| [reports/PHASE_E_COMPLETION_REPORT.md](reports/PHASE_E_COMPLETION_REPORT.md) | **Phase E 完成报告（观察规则与站内提醒引擎）** |
| [reports/PHASE_F_COMPLETION_REPORT.md](reports/PHASE_F_COMPLETION_REPORT.md) | **Phase F 完成报告（AKShare 合规核实与可插拔适配器）** |
| [reports/PHASE_G_COMPLETION_REPORT.md](reports/PHASE_G_COMPLETION_REPORT.md) | **Phase G 完成报告（确定性策略与最小回测引擎）** |
| [reports/PHASE_H_COMPLETION_REPORT.md](reports/PHASE_H_COMPLETION_REPORT.md) | **Phase H 完成报告（回测拟真度增强）** |
| [reports/PHASE_J_COMPLETION_REPORT.md](reports/PHASE_J_COMPLETION_REPORT.md) | **Phase J 完成报告（板块规则自动识别与参数网格防过拟合）** |
| [reports/PHASE_K_COMPLETION_REPORT.md](reports/PHASE_K_COMPLETION_REPORT.md) | **Phase K 完成报告（AKShare 合规启用与每日行情同步）** |
| [reports/PHASE_L_COMPLETION_REPORT.md](reports/PHASE_L_COMPLETION_REPORT.md) | **Phase L 完成报告（受控历史回填、同步失败告警与风险调整回测）** |
| [reports/PHASE_M_COMPLETION_REPORT.md](reports/PHASE_M_COMPLETION_REPORT.md) | **Phase M 完成报告（券商 CSV 成交流水导入与组合收益归因）** |
| [reports/PHASE_N_COMPLETION_REPORT.md](reports/PHASE_N_COMPLETION_REPORT.md) | **Phase N 完成报告（组合深水区 + BaoStock 双源兜底 + 组合回测 + 登录认证）** |
| [reports/PHASE_O_COMPLETION_REPORT.md](reports/PHASE_O_COMPLETION_REPORT.md) | **Phase O 完成报告（可选 TOTP 2FA + Passkey 登录 + 交易日志统计 + 扩展告警 + 选股器）** |
| [reports/PHASE_P_COMPLETION_REPORT.md](reports/PHASE_P_COMPLETION_REPORT.md) | **Phase P 完成报告（选股→回测→自选串联 + 策略预设 + 风险体检热力图 + 账本对账 + 研究笔记联动）** |
| [reports/PHASE_Q_COMPLETION_REPORT.md](reports/PHASE_Q_COMPLETION_REPORT.md) | **Phase Q 完成报告（多账户账本 + 个股图表/K 线组件 + 每日简报）** |
| [reports/PHASE_R_COMPLETION_REPORT.md](reports/PHASE_R_COMPLETION_REPORT.md) | **Phase R 完成报告（多因子评分 + 再平衡/回测诊断 + 相关性矩阵与数据健康度升级）** |
| [reports/PHASE_S_COMPLETION_REPORT.md](reports/PHASE_S_COMPLETION_REPORT.md) | **Phase S 完成报告（PRD/UI 规格补齐 + 金融终端自适应主题焕新 + Walk-Forward/蒙特卡洛稳健性 + 回测横向对比/资金效率 + 自选标签/⌘K 命令面板）** |
| [reports/PHASE_T_COMPLETION_REPORT.md](reports/PHASE_T_COMPLETION_REPORT.md) | **Phase T 完成报告（盘后自动同步流水线 + 双模式实时报价 Direct/Ingest + SSE + 独立推送脚本 + 前端实时闪烁与系统卡片）** |
| [reports/PHASE_U_COMPLETION_REPORT.md](reports/PHASE_U_COMPLETION_REPORT.md) | **Phase U 完成报告（权限收口 + Telegram 实时告警 + 会话安全中心 + 组合策略权重回测/参数热力图 + 安全 CSV 导出）** |
| [reports/PHASE_V_COMPLETION_REPORT.md](reports/PHASE_V_COMPLETION_REPORT.md) | **Phase V 完成报告（FIFO 交易复盘盈亏归因 + 选股自定义因子权重 + 系统数据健康体检）** |
| [reports/PHASE_W_COMPLETION_REPORT.md](reports/PHASE_W_COMPLETION_REPORT.md) | **Phase W 完成报告（策略库扩展 + 单标的 Analytics 快照持久化 + 告警冷却/实时报价广播抽象层）** |
| [reports/PHASE_X_COMPLETION_REPORT.md](reports/PHASE_X_COMPLETION_REPORT.md) | **Phase X 完成报告（Analytics 基准增强 + 多策略对比/组合微调 + PG 冷却后端 + 快照批量刷新）** |
| [reports/PHASE_Y_COMPLETION_REPORT.md](reports/PHASE_Y_COMPLETION_REPORT.md) | **Phase Y 完成报告（严格状态机回测 + 可观测性诊断 + 压力测试 + 数据质量巡检）** |
| [reports/F01_STATEFUL_ALL_AND_QUALITY_HOOK.md](reports/F01_STATEFUL_ALL_AND_QUALITY_HOOK.md) | **F01 交付报告（stateful_event 全 5 策略扩展 + 同步后置巡检钩子 + summary_counts）** |
| [reports/A01_DIAGNOSTICS_CACHE_AND_MAINTENANCE.md](reports/A01_DIAGNOSTICS_CACHE_AND_MAINTENANCE.md) | **A01 交付报告（诊断表行数 TTL 缓存 + advisory lock/节流低频清理 + dry_run）** |
| [reports/U01_PANELS_UX_AND_EMPTY_STATES.md](reports/U01_PANELS_UX_AND_EMPTY_STATES.md) | **U01 交付报告（回测/分析/压力测试/诊断面板视觉与空态打磨）** |
| [reports/F02_ANALYTICS_LEADERBOARD_AND_MIX_EXPORT.md](reports/F02_ANALYTICS_LEADERBOARD_AND_MIX_EXPORT.md) | **F02 交付报告（跨标的 Analytics 评分榜 + 组合微调 CSV 导出）** |
| [reports/A02_DIAGNOSTICS_PAGINATION_AND_BOUNDS.md](reports/A02_DIAGNOSTICS_PAGINATION_AND_BOUNDS.md) | **A02 交付报告（分页 jobs/events API + 诊断时间跨度与 payload 边界）** |
| [reports/U02_COMMAND_PALETTE_AND_DIAGNOSTICS_FILTERS.md](reports/U02_COMMAND_PALETTE_AND_DIAGNOSTICS_FILTERS.md) | **U02 交付报告（⌘K 快速跳转 + 诊断事件流筛选与加载更多）** |
| [reports/F03_BATCH_STRESS_AND_QUALITY_EXPORT.md](reports/F03_BATCH_STRESS_AND_QUALITY_EXPORT.md) | **F03 交付报告（多标的压力测试对比 + 数据质量巡检 CSV 导出）** |
| [reports/A03_CSV_EXPORT_CONSOLIDATION.md](reports/A03_CSV_EXPORT_CONSOLIDATION.md) | **A03 交付报告（CSV 安全导出工具收敛 + 诊断运行时元信息）** |
| [reports/U03_LEADERBOARD_AND_A11Y_POLISH.md](reports/U03_LEADERBOARD_AND_A11Y_POLISH.md) | **U03 交付报告（排行榜空态与对齐 + 全局键盘可访问性打磨）** |
| [reports/F04_BACKTEST_BOOKMARKS_AND_ALERT_DRYRUN.md](reports/F04_BACKTEST_BOOKMARKS_AND_ALERT_DRYRUN.md) | **F04 交付报告（本地回测书签 + 告警规则 Dry-Run 预览）** |
| [reports/A04_RATE_LIMIT_AND_SAFE_CONFIG_CHECK.md](reports/A04_RATE_LIMIT_AND_SAFE_CONFIG_CHECK.md) | **A04 交付报告（进程内限流 + 脱敏运行时配置自检）** |
| [reports/U04_SHORTCUT_HELP_AND_CONFIG_CARD.md](reports/U04_SHORTCUT_HELP_AND_CONFIG_CARD.md) | **U04 交付报告（快捷键速查弹窗 + 诊断配置卡与移动端打磨）** |
| [reports/F05_ANALYTICS_DIFF_AND_HEATMAP_EXPORT.md](reports/F05_ANALYTICS_DIFF_AND_HEATMAP_EXPORT.md) | **F05 交付报告（单标的快照 Diff 对比 + 参数热力图 CSV 导出）** |
| [reports/A05_HEALTH_PROBES_AND_ERROR_CODES.md](reports/A05_HEALTH_PROBES_AND_ERROR_CODES.md) | **A05 交付报告（live/ready 探针 + 统一 error_code）** |
| [reports/U05_DIAGNOSTICS_ANCHORS_AND_DIFF_UI.md](reports/U05_DIAGNOSTICS_ANCHORS_AND_DIFF_UI.md) | **U05 交付报告（诊断页锚点导航 + 书签对比表收口）** |
| [reports/F06_LEADERBOARD_EXPORT_AND_LATEST_SIGNALS.md](reports/F06_LEADERBOARD_EXPORT_AND_LATEST_SIGNALS.md) | **F06 交付报告（Analytics 排行榜 CSV 导出 + 单标的多策略最新信号速览）** |
| [reports/A06_CACHE_HEADERS_AND_BATCH_GUARDS.md](reports/A06_CACHE_HEADERS_AND_BATCH_GUARDS.md) | **A06 交付报告（只读接口缓存头规范 + 批量/计算接口 422 上限守卫）** |
| [reports/U06_HEALTH_DOT_AND_EMPTY_CTAS.md](reports/U06_HEALTH_DOT_AND_EMPTY_CTAS.md) | **U06 交付报告（顶栏健康微点 + 空态一键行动引导）** |
| [reports/F07_MULTI_SYMBOL_SIGNAL_MATRIX.md](reports/F07_MULTI_SYMBOL_SIGNAL_MATRIX.md) | **F07 交付报告（多标的 5 策略信号矩阵 + CSV 导出）** |
| [reports/F08_MULTI_STRATEGY_COMPARE.md](reports/F08_MULTI_STRATEGY_COMPARE.md) | **F08 交付报告（单标的五策略同台回测对决）** |
| [reports/A07_SIGNAL_CACHE_AND_MODE_ALIGNMENT.md](reports/A07_SIGNAL_CACHE_AND_MODE_ALIGNMENT.md) | **A07 交付报告（信号 TTL 缓存 + execution_mode 与缓存头对齐）** |
| [reports/U07_SIGNAL_MATRIX_AND_STRATEGY_PK_UI.md](reports/U07_SIGNAL_MATRIX_AND_STRATEGY_PK_UI.md) | **U07 交付报告（信号矩阵面板 + 五策略 PK 视图）** |
| [reports/U08_CORRELATION_HEATMAP_AND_BLEND_CURVES_UI.md](reports/U08_CORRELATION_HEATMAP_AND_BLEND_CURVES_UI.md) | **U08 交付报告（相关性热力矩阵 + 策略叠加净值曲线视图）** |
| [reports/A08_EQUITY_METRICS_HELPER.md](reports/A08_EQUITY_METRICS_HELPER.md) | **A08 交付报告（净值指标与回撤区间 helper 收敛）** |
| [reports/F11_BACKTEST_REPORT_EXPORT.md](reports/F11_BACKTEST_REPORT_EXPORT.md) | **F11 交付报告（Markdown 回测研究报告导出）** |
| [reports/F12_RISK_ATTRIBUTION_AND_DRAWDOWNS.md](reports/F12_RISK_ATTRIBUTION_AND_DRAWDOWNS.md) | **F12 交付报告（组合风险归因、月度收益矩阵与 Top 3 回撤）** |
| [reports/U09_REPORT_EXPORT_AND_ATTRIBUTION_UI.md](reports/U09_REPORT_EXPORT_AND_ATTRIBUTION_UI.md) | **U09 交付报告（报告导出/打印与风险归因视图）** |
| [reports/F13_WATCHLIST_DIGEST_PREVIEW.md](reports/F13_WATCHLIST_DIGEST_PREVIEW.md) | **F13 交付报告（自选股每日巡检摘要零副作用预览）** |
| [reports/A09_OPTIONAL_DIGEST_SYNC_HOOK.md](reports/A09_OPTIONAL_DIGEST_SYNC_HOOK.md) | **A09 交付报告（可选定时巡检 Telegram 推送钩子）** |
| [reports/A10_FACTOR_ENGINE_CORE.md](reports/A10_FACTOR_ENGINE_CORE.md) | **A10 交付报告（纯函数多因子截面评分引擎）** |
| [reports/F14_MULTI_FACTOR_SCORECARD_API.md](reports/F14_MULTI_FACTOR_SCORECARD_API.md) | **F14 交付报告（多因子选股评分卡 API）** |
| [reports/F15_FACTOR_VALIDATION_AND_EXPORT.md](reports/F15_FACTOR_VALIDATION_AND_EXPORT.md) | **F15 交付报告（因子分组验证与评分卡 CSV 导出）** |
| [reports/U10_FACTOR_LAB_WORKBENCH_UI.md](reports/U10_FACTOR_LAB_WORKBENCH_UI.md) | **U10 交付报告（交互式因子实验室工作台）** |
| [reports/A11_PORTFOLIO_OPTIMIZER_CORE.md](reports/A11_PORTFOLIO_OPTIMIZER_CORE.md) | **A11 交付报告（纯 Python 矩阵与组合权重优化核心）** |
| [reports/F16_PORTFOLIO_REBALANCE_BACKTEST.md](reports/F16_PORTFOLIO_REBALANCE_BACKTEST.md) | **F16 交付报告（多资产漂移再平衡回测引擎）** |
| [reports/F17_PORTFOLIO_WALK_FORWARD.md](reports/F17_PORTFOLIO_WALK_FORWARD.md) | **F17 交付报告（滚动样本外优化验证）** |
| [reports/F18_PORTFOLIO_STRESS_AND_EXPORTS.md](reports/F18_PORTFOLIO_STRESS_AND_EXPORTS.md) | **F18 交付报告（压力测试与 MD/CSV 导出）** |
| [reports/U11_PORTFOLIO_STUDIO_UI.md](reports/U11_PORTFOLIO_STUDIO_UI.md) | **U11 交付报告（交互式组合工作室 UI）** |
| [reports/B03_FRONTEND_CI_FIX.md](reports/B03_FRONTEND_CI_FIX.md) | **B03 交付报告（修复 CI / frontend 测试竞态）** |
| [reports/A12_REBALANCE_PLANNER_CORE.md](reports/A12_REBALANCE_PLANNER_CORE.md) | **A12 交付报告（纯函数调仓计划核心）** |
| [reports/F19_REBALANCE_PLAN_API.md](reports/F19_REBALANCE_PLAN_API.md) | **F19 交付报告（调仓计划 API）** |
| [reports/F20_REBALANCE_PLAN_EXPORT.md](reports/F20_REBALANCE_PLAN_EXPORT.md) | **F20 交付报告（调仓清单 CSV 导出）** |
| [reports/U12_REBALANCE_PLAN_UI.md](reports/U12_REBALANCE_PLAN_UI.md) | **U12 交付报告（组合工作室调仓计划 Tab）** |
| [reports/A13_REGIME_DETECTOR_CORE.md](reports/A13_REGIME_DETECTOR_CORE.md) | **A13 交付报告（Trend × Volatility 市场状态检测器）** |
| [reports/F21_REGIME_ANALYSIS_API.md](reports/F21_REGIME_ANALYSIS_API.md) | **F21 交付报告（市场状态分析与自适应降仓 API）** |
| [reports/U13_REGIME_RIBBON_UI.md](reports/U13_REGIME_RIBBON_UI.md) | **U13 交付报告（市场状态条与环境徽章）** |
| [reports/A14_ERC_AND_RISK_CONTRIBUTION.md](reports/A14_ERC_AND_RISK_CONTRIBUTION.md) | **A14 交付报告（ERC 风险平价与相关性/风险贡献）** |
| [reports/F22_CORRELATION_RISK_API.md](reports/F22_CORRELATION_RISK_API.md) | **F22 交付报告（相关性矩阵与风险预算 API）** |
| [reports/U14_CORRELATION_AND_RISK_PARITY_UI.md](reports/U14_CORRELATION_AND_RISK_PARITY_UI.md) | **U14 交付报告（相关性热力矩阵与风险平价双柱条）** |
| [reports/A15_MULTI_CHANNEL_NOTIFIER.md](reports/A15_MULTI_CHANNEL_NOTIFIER.md) | **A15 交付报告（统一多渠道推送适配器）** |
| [reports/F23_MULTI_CHANNEL_NOTIFICATIONS_API.md](reports/F23_MULTI_CHANNEL_NOTIFICATIONS_API.md) | **F23 交付报告（推送渠道状态/测试/分发 API）** |
| [reports/U15_NOTIFICATION_CHANNELS_UI.md](reports/U15_NOTIFICATION_CHANNELS_UI.md) | **U15 交付报告（多渠道推送中心 UI）** |
| [reports/A16_ALERT_RULES_ENGINE.md](reports/A16_ALERT_RULES_ENGINE.md) | **A16 交付报告（纯函数哨兵规则引擎）** |
| [reports/F24_ALERT_RULES_API_AND_HOOK.md](reports/F24_ALERT_RULES_API_AND_HOOK.md) | **F24 交付报告（哨兵规则 Dry-Run API 与同步钩子）** |
| [reports/U16_ALERT_RULES_UI.md](reports/U16_ALERT_RULES_UI.md) | **U16 交付报告（哨兵规则视图）** |
| [reports/A17_SENSITIVITY_SCANNER_CORE.md](reports/A17_SENSITIVITY_SCANNER_CORE.md) | **A17 交付报告（二维参数高原扫描器）** |
| [reports/F25_SENSITIVITY_API_AND_EXPORT.md](reports/F25_SENSITIVITY_API_AND_EXPORT.md) | **F25 交付报告（参数高原扫描 API 与 CSV 导出）** |
| [reports/U17_SENSITIVITY_HEATMAP_UI.md](reports/U17_SENSITIVITY_HEATMAP_UI.md) | **U17 交付报告（参数高原热力矩阵 UI）** |
| [reports/A18_PERIODIC_REPORT_BUILDER.md](reports/A18_PERIODIC_REPORT_BUILDER.md) | **A18 交付报告（纯函数周期复盘报告拼装器）** |
| [reports/F26_PERIODIC_REPORT_API.md](reports/F26_PERIODIC_REPORT_API.md) | **F26 交付报告（周期复盘预览/导出/分发 API）** |
| [reports/U18_PERIODIC_REPORT_UI.md](reports/U18_PERIODIC_REPORT_UI.md) | **U18 交付报告（周期复盘导出卡片 UI）** |
| [reports/B04_FRONTEND_LINT_CLEANUP.md](reports/B04_FRONTEND_LINT_CLEANUP.md) | **B04 交付报告（前端 lint 脚本收敛）** |
| [reports/A19_BLACK_LITTERMAN_CORE.md](reports/A19_BLACK_LITTERMAN_CORE.md) | **A19 交付报告（纯 Python Black-Litterman 核心）** |
| [reports/F27_BLACK_LITTERMAN_API.md](reports/F27_BLACK_LITTERMAN_API.md) | **F27 交付报告（Black-Litterman 观点融合 API）** |
| [reports/U19_BLACK_LITTERMAN_UI.md](reports/U19_BLACK_LITTERMAN_UI.md) | **U19 交付报告（BL 观点融合面板）** |
| [reports/A20_MONTE_CARLO_CORE.md](reports/A20_MONTE_CARLO_CORE.md) | **A20 交付报告（纯 Python 蒙特卡洛与 CVaR 引擎）** |
| [reports/F28_MONTE_CARLO_API.md](reports/F28_MONTE_CARLO_API.md) | **F28 交付报告（蒙特卡洛尾部风险 API）** |
| [reports/U20_MONTE_CARLO_UI.md](reports/U20_MONTE_CARLO_UI.md) | **U20 交付报告（SVG 蒙特卡洛置信锥 UI）** |
| [reports/A21_RANK_IC_AND_PORTFOLIO_ARENA.md](reports/A21_RANK_IC_AND_PORTFOLIO_ARENA.md) | **A21 交付报告（Rank IC 与组合擂台核心）** |
| [reports/F29_ARENA_AND_FACTOR_IC_API.md](reports/F29_ARENA_AND_FACTOR_IC_API.md) | **F29 交付报告（组合擂台与因子 Rank IC API）** |
| [reports/U21_ARENA_AND_IC_UI.md](reports/U21_ARENA_AND_IC_UI.md) | **U21 交付报告（组合擂台与因子 IC UI）** |
| [reports/TODAY_COCKPIT_UI.md](reports/TODAY_COCKPIT_UI.md) | **今日驾驶舱交付报告（零后端改动聚合首页）** |
| [reports/A22_USER_SETTINGS_CORE.md](reports/A22_USER_SETTINGS_CORE.md) | **A22 交付报告（多用户加密配置 Schema 与服务层）** |
| [reports/F30_USER_SETTINGS_API.md](reports/F30_USER_SETTINGS_API.md) | **F30 交付报告（全量配置中心 API）** |
| [reports/U22_USER_SETTINGS_UI.md](reports/U22_USER_SETTINGS_UI.md) | **U22 交付报告（统一设置中心多 Tab UI）** |
| [reports/V023_MULTI_USER_SETTINGS.md](reports/V023_MULTI_USER_SETTINGS.md) | **v0.23.0 交付汇总（A22 / F30 / U22）** |
| [reports/A23_OPENAPI_TYPES_CI.md](reports/A23_OPENAPI_TYPES_CI.md) | **A23 交付报告（OpenAPI → TypeScript 类型生成与 CI 契约漂移检查）** |
| [reports/S01_GUEST_PERMISSION_HARDENING.md](reports/S01_GUEST_PERMISSION_HARDENING.md) | **S01 交付报告（游客权限 Default Deny 与公开只读白名单）** |
| [HANDOFF_CONTEXT.md](HANDOFF_CONTEXT.md) | **开发交接上下文（给下一个开发 Agent 的现状快照/接手步骤）** |

### Phase A 工程文档（新增）
| 文档 | 内容 |
|------|------|
| [setup-and-development.md](setup-and-development.md) | 开发/环境搭建、backend/frontend 运行与验证 |
| [data-model-phase-a.md](data-model-phase-a.md) | Phase A 数据模型与 Alembic 迁移 |
| [provider-and-quality-phase-a.md](provider-and-quality-phase-a.md) | Provider 契约、治理、Mock、数据质量、调度/任务 |

### Phase 0 开源调研（Research & Architecture Assessment）
| 文档 | 内容 |
|------|------|
| [research/README.md](research/README.md) | 调研方法、证据等级、文档索引 |
| [research/OPEN_SOURCE_PROJECT_MATRIX.md](research/OPEN_SOURCE_PROJECT_MATRIX.md) | 5 仓库总览/评分/结论 |
| [research/LICENSE_AND_DEPENDENCY_AUDIT.md](research/LICENSE_AND_DEPENDENCY_AUDIT.md) | 许可证与依赖/数据授权审计 |
| [research/DATA_PROVIDER_COMPARISON.md](research/DATA_PROVIDER_COMPARISON.md) | 数据 Provider 对比与接口草案 |
| [research/STRATEGY_AND_BACKTEST_REVIEW.md](research/STRATEGY_AND_BACKTEST_REVIEW.md) | 策略/指标/回测（A 股制度） |
| [research/AI_AND_MCP_REVIEW.md](research/AI_AND_MCP_REVIEW.md) | AI 与只读 MCP 评估 |
| [research/INTEGRATION_DECISION_MATRIX.md](research/INTEGRATION_DECISION_MATRIX.md) | 逐模块融合决策矩阵 |
| [research/TARGET_ARCHITECTURE.md](research/TARGET_ARCHITECTURE.md) | 目标架构 |
| [research/DOMAIN_MODEL.md](research/DOMAIN_MODEL.md) | 领域模型 ER |
| [research/IMPLEMENTATION_ROADMAP.md](research/IMPLEMENTATION_ROADMAP.md) | Phase 1–N 路线图与验收 |
| [research/OPEN_QUESTIONS.md](research/OPEN_QUESTIONS.md) | 待用户决策事项 |
| [research/PROJECTS/](research/PROJECTS/) | 五个项目逐仓库评估单 |

## 维护约定

- 新增/修改功能须同步更新对应文档，禁止只改代码不更新文档。
- 重大架构或选型变更须新增 ADR（见 `decisions/ADR-0001-template.md`）。
- 文档链接使用相对路径；改名须同步更新本索引与 `README.md`。
