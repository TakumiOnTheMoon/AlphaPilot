import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { EvidenceBriefCard } from "@/components/EvidenceBriefCard";

const brief = {
  security_id: 1,
  code: "600000",
  name: "浦发银行(MOCK)",
  as_of: null,
  generated_at: "2026-06-30T10:00:00Z",
  generation_mode: "deterministic_mock",
  provider: "deterministic_mock",
  model: "deterministic-rules-v1",
  prompt_version: "evidence-brief-v1",
  data_source: "mock",
  input_snapshot: "security:1|as_of:latest",
  data_snapshot: "bars:130|source:mock",
  summary: "最新收盘 9.98，区间变动 +1.20%；质量告警 0 条。",
  statements: [
    {
      kind: "fact",
      label: "最新可用收盘价",
      text: "9.98",
      evidence_refs: [
        {
          table: "market_bars",
          record_id: 101,
          source: "mock",
          source_version: "mock-v1",
          revision: 0,
          business_time: "2026-06-30",
          disclosed_at: "2026-06-30T09:00:00Z",
          captured_at: "2026-06-30T09:00:00Z",
          quality_status: "ok",
          field: "close",
        },
      ],
    },
  ],
  evidence_refs: [],
  uncertainties: ["仅覆盖 Mock 日线行情"],
  notice: "不构成投资建议。",
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("EvidenceBriefCard", () => {
  it("generates brief and renders conclusions with traceable EvidenceRef", async () => {
    const spy = vi.fn(async () => new Response(JSON.stringify({ note_id: 1, brief }), { status: 200 }));
    vi.stubGlobal("fetch", spy);
    render(<EvidenceBriefCard securityId={1} />);
    expect(screen.getByText("Deterministic / Mock Data")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "生成研究简报" }));
    await waitFor(() => expect(screen.getByTestId("brief-summary")).toBeInTheDocument());
    expect(screen.getByTestId("brief-thinking-pill")).toHaveAttribute("data-status", "done");
    expect(screen.getByTestId("brief-thinking-pill-status")).toHaveTextContent("已完成");
    expect(screen.getByText("最新可用收盘价")).toBeInTheDocument();
    expect(screen.getByText("market_bars#101")).toBeInTheDocument();
    expect(screen.getByText("mock/mock-v1")).toBeInTheDocument();
    expect(screen.getByText("2026-06-30")).toBeInTheDocument();
    expect(screen.getByTestId("quality-badge")).toHaveTextContent("正常");
    expect(screen.getByText("不构成投资建议。")).toBeInTheDocument();
    expect((spy.mock.calls[0] as unknown[])[0]).toContain("/api/v1/ai/brief");
  });

  it("shows error state when backend rejects", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new Error("down"))));
    render(<EvidenceBriefCard securityId={1} />);
    fireEvent.click(screen.getByRole("button", { name: "生成研究简报" }));
    await waitFor(() => expect(screen.getByTestId("error-state")).toBeInTheDocument());
  });
});
