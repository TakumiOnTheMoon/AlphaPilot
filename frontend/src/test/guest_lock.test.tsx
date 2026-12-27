import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import TodayCockpit from "@/components/TodayCockpit";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("S01 guest lock", () => {
  it("does not fire private API requests when AUTH_REQUIRED=true and visitor is anonymous", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/auth/me")) {
        return new Response(JSON.stringify({ auth_required: true, authenticated: false, username: null, role: "guest" }), { status: 200 });
      }
      return new Response("{}", { status: 401 });
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("localStorage", { getItem: () => null });
    render(<TodayCockpit />);
    await waitFor(() => expect(screen.getByTestId("today-guest-notice")).toBeInTheDocument());
    expect(fetchMock.mock.calls.length).toBeGreaterThan(0);
    expect(fetchMock.mock.calls.every((c) => String(c[0]).includes("/api/v1/auth/me"))).toBe(true);
  });
});
