import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ReconciliationCard, { buildReconciliationCsv } from "@/components/ReconciliationCard";
import ResearchNotesPanel from "@/components/ResearchNotesPanel";
import type { ReconciliationReport } from "@/lib/api";

const balanced: ReconciliationReport = {
  data_source: "mock",
  cost_basis_method: "weighted_average",
  note: "账本对账说明",
  as_of: "2026-06-30",
  period_start: "2026-01-10",
  period_end: "2026-06-30",
  cash: -383,
  total_market_value: 550,
  total_cost: 502.5,
  realized_pnl: 94.5,
  unrealized_pnl: 47.5,
  dividends: 25,
  fees: 8,
  invested_cost: 1005,
  left_side: 167,
  right_side: 167,
  difference: 0,
  tolerance: 0.01,
  is_balanced: true,
  unvalued_positions: [],
  positions: [
    {
      security_id: 1,
      code: "600000",
      name: "测试银行(MOCK)",
      quantity: 50,
      avg_cost: 10.05,
      total_cost: 502.5,
      latest_close: 11,
      market_value: 550,
      unrealized_pnl: 47.5,
    },
  ],
  transaction_count: 3,
  active_transaction_count: 3,
};

describe("ReconciliationCard", () => {
  it("shows the balanced badge and expands position details", () => {
    render(<ReconciliationCard report={balanced} />);
    expect(screen.getByTestId("recon-badge")).toHaveTextContent("已平账");
    expect(screen.getByTestId("recon-left")).toHaveTextContent("167.00");
    expect(screen.getByTestId("recon-right")).toHaveTextContent("167.00");
    expect(screen.queryByTestId("recon-positions")).toBeNull();
    fireEvent.click(screen.getByTestId("recon-toggle"));
    expect(screen.getByTestId("recon-pos-1")).toHaveTextContent("600000");
  });

  it("shows the unbalanced badge and unvalued warning", () => {
    render(
      <ReconciliationCard
        report={{
          ...balanced,
          is_balanced: false,
          difference: 12.34,
          unvalued_positions: ["600000 无价"],
        }}
      />,
    );
    expect(screen.getByTestId("recon-badge")).toHaveTextContent("存在差额");
    expect(screen.getByTestId("recon-unvalued")).toHaveTextContent("600000 无价");
    expect(screen.getByTestId("recon-difference")).toHaveTextContent("12.34");
  });
});

describe("buildReconciliationCsv", () => {
  it("includes summary rows and position rows", () => {
    const csv = buildReconciliationCsv(balanced);
    expect(csv).toContain("summary,is_balanced,true");
    expect(csv).toContain("summary,left_side,167");
    expect(csv).toContain("position,600000,测试银行(MOCK)");
    expect(csv.split("\n").length).toBeGreaterThan(15);
  });
});

describe("ResearchNotesPanel", () => {
  it("renders an empty state when there are no notes", async () => {
    const original = globalThis.fetch;
    globalThis.fetch = (async () => new Response("[]", { status: 200 })) as typeof fetch;
    try {
      render(<ResearchNotesPanel securityId={1} />);
      expect(await screen.findByTestId("research-notes-empty")).toBeInTheDocument();
      expect(screen.getByTestId("research-notes-count")).toHaveTextContent("共 0 条");
    } finally {
      globalThis.fetch = original;
    }
  });

  it("lists notes with provider badges and evidence counts", async () => {
    const original = globalThis.fetch;
    globalThis.fetch = (async () =>
      new Response(
        JSON.stringify([
          {
            id: 7,
            security_id: 1,
            code: "600000",
            name: "测试银行(MOCK)",
            query_params: { source: "backtest" },
            as_of: null,
            provider: "deterministic_mock",
            model: "deterministic-rules-v1",
            prompt_version: "evidence-brief-v1",
            input_snapshot: "snap",
            data_snapshot: "snap",
            summary: "回测笔记草稿",
            evidence_refs: [],
            statements: [{ kind: "fact", label: "a", text: "b", evidence_refs: [] }],
            status: "success",
            captured_at: "2026-07-01T10:00:00Z",
          },
        ]),
        { status: 200 },
      )) as typeof fetch;
    try {
      render(<ResearchNotesPanel securityId={1} />);
      expect(await screen.findByTestId("research-note-7")).toHaveTextContent("回测笔记草稿");
      expect(screen.getByTestId("research-note-7")).toHaveTextContent("backtest");
      expect(screen.getByTestId("research-note-7")).toHaveTextContent("证据 0 条");
    } finally {
      globalThis.fetch = original;
    }
  });
});
