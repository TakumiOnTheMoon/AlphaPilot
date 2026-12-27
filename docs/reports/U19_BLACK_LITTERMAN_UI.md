# U19 交付报告 — `/portfolio` 观点融合面板

> 规范：`AGENTS.md` §6.1；Commit `style(U19): add Black-Litterman views workbench UI`。
> 基线：`f4d6697`（F27）；纯 CSS 低饱和语义色 + `tabular-nums`。

## 完成内容

- `PortfolioStudioPanel.tsx` 新增「BL 观点融合」Tab：先验方法选择（等权/逆波动率/ERC）、绝对/相对观点增删表单（标的、预期差值%、置信度滑块、观点列表）、先验均衡 vs BL 后验预期收益对比表与权重变化条（`+x.x% / -x.x%` 低饱和绿/红）。
- `lib/api.ts` 新增 `postBlackLitterman`、`BLViewInput`、`BlackLittermanResponse`。
- 扩展 `frontend/src/test/portfolio_studio.test.tsx`：观点添加、请求载荷校验与后验权重变化渲染。
