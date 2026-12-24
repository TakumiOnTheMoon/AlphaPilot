import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  downloadCsv,
  exportBacktestCsv,
  exportLedgerCsv,
  exportWatchlistCsv,
} from "@/lib/api";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Phase U Stage 5 CSV export downloads", () => {
  it("downloads blob with credentials and triggers a temporary anchor", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) => new Response("code,name\n600000,ok\n", {
      status: 200,
      headers: { "Content-Type": "text/csv; charset=utf-8" },
    }));
    vi.stubGlobal("fetch", fetchMock);
    const createUrl = vi.fn(() => "blob:phase-u");
    const revokeUrl = vi.fn();
    const originalCreate = URL.createObjectURL;
    const originalRevoke = URL.revokeObjectURL;
    Object.defineProperty(URL, "createObjectURL", { value: createUrl, configurable: true });
    Object.defineProperty(URL, "revokeObjectURL", { value: revokeUrl, configurable: true });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    try {
      await exportLedgerCsv(3);
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/export/ledger.csv?account_id=3"),
        expect.objectContaining({ credentials: "include", cache: "no-store" }),
      );
      expect(createUrl).toHaveBeenCalledTimes(1);
      expect(clickSpy).toHaveBeenCalledTimes(1);
      expect(revokeUrl).toHaveBeenCalledWith("blob:phase-u");

      await exportWatchlistCsv();
      await exportBacktestCsv(9);
      const urls = fetchMock.mock.calls.map((c) => String(c[0]));
      expect(urls.some((u) => u.includes("/api/v1/export/watchlist.csv"))).toBe(true);
      expect(urls.some((u) => u.includes("/api/v1/export/backtest/9.csv"))).toBe(true);
    } finally {
      Object.defineProperty(URL, "createObjectURL", {
        value: originalCreate,
        configurable: true,
      });
      Object.defineProperty(URL, "revokeObjectURL", {
        value: originalRevoke,
        configurable: true,
      });
      clickSpy.mockRestore();
    }
  });

  it("throws ApiError for unauthorized export replies", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({ detail: { error: { code: "unauthorized", message: "请先登录" } } }),
          { status: 401, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    await expect(downloadCsv("/api/v1/export/ledger.csv", "ledger.csv")).rejects.toMatchObject({
      code: "unauthorized",
      status: 401,
    });
    await expect(exportWatchlistCsv()).rejects.toBeInstanceOf(ApiError);
  });
});
