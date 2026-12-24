import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  isTradingSessionClient,
  parseQuoteSseEvent,
  quoteKey,
  toQuoteSymbol,
  useRealtimeQuotes,
} from "@/hooks/useRealtimeQuotes";

class MockEventSource {
  static instances: MockEventSource[] = [];
  url: string;
  closed = false;
  onopen: ((event: Event) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  listeners: Record<string, Array<(event: MessageEvent) => void>> = {};

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }

  addEventListener(name: string, handler: (event: MessageEvent) => void) {
    (this.listeners[name] ??= []).push(handler);
  }

  close() {
    this.closed = true;
  }

  emit(name: string, data: string) {
    for (const handler of this.listeners[name] ?? []) {
      handler({ data } as MessageEvent);
    }
  }
}

function jsonResponse(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200 });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  MockEventSource.instances = [];
});

describe("Phase T useRealtimeQuotes", () => {
  it("normalizes symbols, trading sessions and SSE payloads", () => {
    expect(toQuoteSymbol("600000")).toBe("600000.SH");
    expect(toQuoteSymbol("sz000001")).toBe("000001.SZ");
    expect(toQuoteSymbol("600000.SH")).toBe("600000.SH");
    expect(quoteKey("600000", "sh")).toBe("600000.SH");

    expect(isTradingSessionClient(new Date("2026-12-24T01:15:00Z"))).toBe(true); // 09:15 CST
    expect(isTradingSessionClient(new Date("2026-12-24T03:31:00Z"))).toBe(false); // 11:31 CST
    expect(isTradingSessionClient(new Date("2026-12-24T07:05:00Z"))).toBe(true); // 15:05 CST
    expect(isTradingSessionClient(new Date("2026-12-26T02:00:00Z"))).toBe(false); // Sat

    const snapshot = parseQuoteSseEvent(
      "snapshot",
      JSON.stringify({ quotes: [{ symbol: "600000.SH", price: 10.5 }] }),
    );
    expect(snapshot).toHaveLength(1);
    expect(parseQuoteSseEvent("quote", JSON.stringify({ symbol: "600000.SH", price: 10.6 }))).toHaveLength(1);
    expect(parseQuoteSseEvent("quote", "not json")).toEqual([]);
  });

  it("falls back gracefully when realtime mode is disabled", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ mode: "disabled", count: 0, items: [], quotes: [], as_of: "2026-12-24T00:00:00Z" }),
      ),
    );
    const { result } = renderHook(() => useRealtimeQuotes({ symbols: ["600000.SH"] }));
    await waitFor(() => expect(result.current.status).toBe("disabled"));
    expect(result.current.mode).toBe("disabled");
    expect(result.current.quotes).toEqual({});
  });

  it("subscribes via EventSource, applies quotes, flashes and closes on unmount", async () => {
    vi.stubGlobal("EventSource", MockEventSource);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        expect(url).toContain("/api/v1/market/quotes/latest");
        return jsonResponse({
          mode: "ingest",
          count: 1,
          items: [
            {
              symbol: "600000.SH",
              code: "600000",
              exchange: "SH",
              name: "浦发银行",
              price: 10.0,
              change_pct: 1.0,
              volume: 100,
              timestamp: "2026-12-24T10:00:00+08:00",
              source: "pusher",
            },
          ],
          quotes: [],
          as_of: "2026-12-24T02:00:00Z",
        });
      }),
    );
    const { result, unmount } = renderHook(() => useRealtimeQuotes({ symbols: ["600000.SH"] }));
    await waitFor(() => expect(result.current.mode).toBe("ingest"));
    await waitFor(() => expect(result.current.quotes["600000.SH"]?.price).toBe(10.0));
    expect(MockEventSource.instances).toHaveLength(1);
    const source = MockEventSource.instances[0];
    expect(source.url).toContain("/api/v1/market/quotes/stream?symbols=600000.SH");

    act(() => {
      source.emit(
        "quote",
        JSON.stringify({
          symbol: "600000.SH",
          code: "600000",
          exchange: "SH",
          name: "浦发银行",
          price: 10.5,
          change_pct: 2.5,
          volume: 200,
          timestamp: "2026-12-24T10:00:05+08:00",
          source: "pusher",
        }),
      );
    });
    await waitFor(() => expect(result.current.quotes["600000.SH"]?.price).toBe(10.5));
    expect(result.current.flashes["600000.SH"]).toBe("up");

    act(() => {
      source.emit(
        "quote",
        JSON.stringify({
          symbol: "600000.SH",
          code: "600000",
          exchange: "SH",
          price: 9.8,
          change_pct: -1.0,
          volume: 300,
          timestamp: "2026-12-24T10:00:10+08:00",
          source: "pusher",
        }),
      );
    });
    await waitFor(() => expect(result.current.quotes["600000.SH"]?.price).toBe(9.8));
    expect(result.current.flashes["600000.SH"]).toBe("down");

    unmount();
    expect(source.closed).toBe(true);
  });
});
