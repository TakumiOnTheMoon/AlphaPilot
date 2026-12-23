import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SystemStatusPage from "@/app/page";

function mockFetch(ok: boolean) {
  return vi.fn(async (url: string) => {
    if (!ok) {
      throw new Error("network down");
    }
    if (url.endsWith("/health")) {
      return new Response(JSON.stringify({ status: "ok", app: "AlphaPilot" }), { status: 200 });
    }
    return new Response(
      JSON.stringify({
        status: "ok",
        app: "AlphaPilot",
        database_type: "postgresql",
        database_reachable: true,
        database_error: null,
      }),
      { status: 200 },
    );
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("SystemStatusPage", () => {
  it("shows backend health when reachable", async () => {
    vi.stubGlobal("fetch", mockFetch(true));
    render(<SystemStatusPage />);
    await waitFor(() => expect(screen.getByTestId("status-ok")).toBeInTheDocument());
    expect(screen.getByText(/reachable/i)).toBeInTheDocument();
  });

  it("shows an error state when backend unreachable", async () => {
    vi.stubGlobal("fetch", mockFetch(false));
    render(<SystemStatusPage />);
    await waitFor(() => expect(screen.getByTestId("status-error")).toBeInTheDocument());
  });
});
