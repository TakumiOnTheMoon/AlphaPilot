import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, fetchSecurities, fetchSecurity, fetchWatchlists } from "@/lib/api";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("api client", () => {
  it("fetchSecurities builds query string and parses response", async () => {
    const spy = vi.fn(async () => new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), { status: 200 }));
    vi.stubGlobal("fetch", spy);
    const res = await fetchSecurities({ q: "600000", industry: "银行", limit: 100 });
    expect(res.total).toBe(0);
    const calledUrl = (spy.mock.calls[0] as unknown[])[0] as string;
    expect(calledUrl).toContain("/api/v1/securities?");
    expect(calledUrl).toContain("q=600000");
  });

  it("throws ApiError with code on http error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ detail: { error: { code: "not_found", message: "missing" } } }), { status: 404 }),
      ),
    );
    await expect(fetchSecurity(999)).rejects.toBeInstanceOf(ApiError);
  });

  it("throws ApiError network_error when fetch rejects", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new Error("down"))));
    await expect(fetchWatchlists()).rejects.toMatchObject({ code: "network_error" });
  });
});
