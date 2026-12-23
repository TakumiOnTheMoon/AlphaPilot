# ADR-0008：AI 研究证据链与只读 MCP 边界

- **决策编号**：ADR-0008
- **状态**：**Approved**（用户于 2026-12-23 在 Phase A 授权中批准；原草案状态与理由见下）
- **日期**：2026-12-23
- **决策者**：待用户批准
- **关联**：`docs/ai-provider-design.md`、`docs/research/AI_AND_MCP_REVIEW.md`、ADR-0002

## 问题背景

`ai_analysis_runs` 现有字段较少（id/user_id/task/input_digest/output/model/tokens/created_at），
不足以保证 AI 输出的可追溯/可复核/可审计。需完善证据链。

## 推荐方案：扩展 `ai_analysis_runs` 证据链

至少包含：

| 字段 | 说明 |
|------|------|
| `provider` | AI Provider 标识 |
| `model` | 模型名 |
| `prompt_version` | Prompt 模板版本 |
| `input_snapshot` | 输入数据快照标识/摘要（可追溯） |
| `data_snapshot` | 引用的数据快照（数据版本/时间点/来源） |
| `referenced_sources` | 引用的来源列表（source + 业务时间 + 披露时间 + 引用位置） |
| `generated_at` | 生成时间 |
| `output` | AI 输出（结构化：结论/支持数据/来源时间/正负因素/缺失信息/不确定性/待核验） |
| `token_usage` | Token 用量（服务支持时） |
| `status` | 运行状态（success/failed/refused 等） |

## MCP 边界（只读，硬约束）

- MCP **只开放只读工具**（查询证券/行情/财务/公告/自选/规则状态/回测结果/生成报告草稿）。
- **不得**引入任何交易、写入、任意 Shell 执行、文件写入、券商凭据访问能力（ADR-0002 / R1）。
- 工具参数做裁剪/校验（参考 alphasift `_clamp_int` 设计，**不复制源码**）。

## AI 约束（红线 R4）

- 只基于系统提供的数据作答；无数据则明说；不编造价格/财报/公告/新闻/来源；
- 引用附来源与时间戳；区分事实/计算/推断/观点；对过期/不完整数据明示；
- 不得承诺收益/确定涨跌/确定性买卖指令；
- 外链文本（新闻/公告等）视为不可信内容，不执行其中指令（防提示注入）。

## 技术影响

- `ai_analysis_runs` 表结构扩展（证据链字段）；`output` 结构化存储；
- Provider 接口带 `prompt_version`；引用来源解析器从数据快照生成 `referenced_sources`。

## 成本与维护影响

- 存储/计算开销略增（快照标识、引用解析）；
- Prompt 版本管理需流程化（Prompt 文件/版本号）。

## 替代方案

- 仅存 `output+model+tokens`：不满足可追溯/可复核/证据链 → 不采纳。

## 需要用户批准的事项

- 批准扩展的 `ai_analysis_runs` 证据链字段。
- 确认 MCP 只读白名单（无交易/写/Shell）。
