# A18 交付报告 — 纯函数周期复盘报告拼装器

> 规范：`AGENTS.md` §6.1；Commit `refactor(A18): add unified periodic Markdown report builder`。
> 基线：`0b10aca`（U17）；零 DB/IO，纯标准库。

## 完成内容

- `backend/app/domain/report_builder.py::build_periodic_report`：统一拼装 `weekly`/`monthly` 结构化 JSON + Markdown 周期复盘，覆盖 6 大板块（周期概览、市场环境 Regime、组合风险占比 `%RC`、Top 3 回撤、自选股多头共振、下周期调仓建议）与免责声明。
- 对缺失子模块优雅降级为「无数据」，绝不抛异常；非法 `period` 返回 `ValueError`。
- 单测 `backend/tests/test_report_builder.py`：完整拼装、全缺失降级、非法周期校验。
