import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Nav } from "@/components/Nav";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function stubHealth(ok: boolean) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/health/live")) {
        return ok ? jsonResponse({ status: "ok" }) : jsonResponse({}, 503);
      }
      return jsonResponse({});
    }),
  );
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("U06 nav health indicator", () => {
  it("shows a subtle emerald dot and diagnostics link when backend is healthy", async () => {
    stubHealth(true);
    render(<Nav />);
    await waitFor(() =>
      expect(screen.getByTestId("nav-health-indicator")).toHaveAttribute("data-health", "ok"),
    );
    const indicator = screen.getByTestId("nav-health-indicator");
    expect(indicator).toHaveAttribute("href", "/diagnostics");
    expect(screen.getByTestId("nav-health-dot").className).toContain("bg-emerald");
  });

  it("shows an amber dot and status hint when backend liveness fails", async () => {
    stubHealth(false);
    render(<Nav />);
    await waitFor(() =>
      expect(screen.getByTestId("nav-health-indicator")).toHaveAttribute("data-health", "error"),
    );
    const indicator = screen.getByTestId("nav-health-indicator");
    expect(indicator).toHaveAttribute("href", "/diagnostics");
    expect(screen.getByTestId("nav-health-dot").className).toContain("bg-amber");
    expect(screen.getByText("后端异常")).toBeInTheDocument();
  });
});
