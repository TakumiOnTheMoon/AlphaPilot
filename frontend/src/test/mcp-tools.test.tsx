import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SystemHealthPage from "@/app/system/page";

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200 });
}

const health = {
  mock_data: true,
  provider: { name: "mock", healthy: true, message: "ok", is_mock: true },
  job_runs: [],
  quality_alert_count: 0,
  conflict_count: 0,
  latest_disclosed_at: null,
};

const tools = {
  read_only: true,
  no_trading: true,
  no_shell: true,
  safety_boundary: "只读白名单",
  forbidden_capabilities: ["write_database", "broker_trading", "shell_exec"],
  tools: [
    {
      name: "get_market_overview",
      description: "读取市场总览",
      input_schema: { type: "object", properties: {} },
      read_only: true,
      side_effects: "none",
    },
    {
      name: "build_evidence_brief",
      description: "生成证据简报",
      input_schema: { type: "object", properties: {} },
      read_only: true,
      side_effects: "none",
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("SystemHealthPage MCP whitelist", () => {
  it("lists read-only tools with safety badges", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/api/v1/mcp/tools") ? jsonResponse(tools) : jsonResponse(health),
      ),
    );
    render(<SystemHealthPage />);
    await waitFor(() => expect(screen.getByTestId("mcp-whitelist")).toBeInTheDocument());
    expect(screen.getByText("只读")).toBeInTheDocument();
    expect(screen.getByText("无交易")).toBeInTheDocument();
    expect(screen.getByText("无 Shell")).toBeInTheDocument();
    expect(screen.getByText("get_market_overview")).toBeInTheDocument();
    expect(screen.getByText("build_evidence_brief")).toBeInTheDocument();
    expect(screen.getAllByText("read_only / none").length).toBe(2);
  });
});
