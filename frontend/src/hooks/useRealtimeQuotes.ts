"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { API_BASE, fetchLatestQuotes, type RealtimeQuoteOut } from "@/lib/api";

export type RealtimeMode = "disabled" | "direct" | "ingest" | "unknown";
export type RealtimeStatus = "connecting" | "live" | "closed" | "disabled" | "fallback";
export type QuoteFlashDirection = "up" | "down";

export interface UseRealtimeQuotesResult {
  mode: RealtimeMode;
  status: RealtimeStatus;
  quotes: Record<string, RealtimeQuoteOut>;
  flashes: Record<string, QuoteFlashDirection>;
}

export function toQuoteSymbol(symbol: string): string {
  const token = symbol.trim().toUpperCase();
  if (token.includes(".")) return token;
  if (/^\d{6}$/.test(token)) {
    if (token[0] === "6") return `${token}.SH`;
    if (token[0] === "0" || token[0] === "3") return `${token}.SZ`;
    if (token[0] === "4" || token[0] === "8") return `${token}.BJ`;
    return `${token}.SH`;
  }
  if (token.length === 8 && /^\d{6}$/.test(token.slice(2))) {
    return `${token.slice(2)}.${token.slice(0, 2)}`;
  }
  return token;
}

export function quoteKey(code: string, exchange: string): string {
  return `${code.trim()}.${exchange.trim().toUpperCase()}`;
}

/** A-share session in Asia/Shanghai using fixed UTC+8 conversion (no DST). */
export function isTradingSessionClient(now: Date = new Date()): boolean {
  const shanghai = new Date(now.getTime() + 8 * 60 * 60 * 1000);
  const day = shanghai.getUTCDay();
  if (day === 0 || day === 6) return false;
  const minutes = shanghai.getUTCHours() * 60 + shanghai.getUTCMinutes();
  return (
    (minutes >= 9 * 60 + 15 && minutes <= 11 * 60 + 30) ||
    (minutes >= 13 * 60 && minutes <= 15 * 60 + 5)
  );
}

export function parseQuoteSseEvent(
  eventName: string,
  rawData: string | undefined,
): RealtimeQuoteOut[] {
  if (!rawData) return [];
  try {
    const parsed = JSON.parse(rawData) as unknown;
    if (eventName === "snapshot") {
      const body = parsed as { quotes?: unknown };
      return Array.isArray(body?.quotes) ? (body.quotes as RealtimeQuoteOut[]) : [];
    }
    if (eventName === "quote" && parsed && typeof parsed === "object") {
      const quote = parsed as RealtimeQuoteOut;
      return Number.isFinite(Number(quote.price)) ? [quote] : [];
    }
  } catch {
    // ignore malformed SSE payload
  }
  return [];
}

export function useRealtimeQuotes({
  symbols,
  enabled = true,
}: {
  symbols: string[];
  enabled?: boolean;
}): UseRealtimeQuotesResult {
  const normalized = useMemo(
    () => Array.from(new Set(symbols.map(toQuoteSymbol).filter(Boolean))).sort(),
    [symbols],
  );
  const symbolsKey = normalized.join(",");
  const [mode, setMode] = useState<RealtimeMode>("unknown");
  const [status, setStatus] = useState<RealtimeStatus>("connecting");
  const [quotes, setQuotes] = useState<Record<string, RealtimeQuoteOut>>({});
  const [flashes, setFlashes] = useState<Record<string, QuoteFlashDirection>>({});
  const prevPriceRef = useRef<Record<string, number>>({});
  const flashTimersRef = useRef<Record<string, ReturnType<typeof setTimeout>>>({});

  const applyQuotes = useCallback((incoming: RealtimeQuoteOut[]) => {
    if (!incoming.length) return;
    const nextQuotes: Record<string, RealtimeQuoteOut> = {};
    const nextFlashes: Record<string, QuoteFlashDirection> = {};
    for (const item of incoming) {
      if (!item || item.price === null || item.price === undefined) continue;
      const key = toQuoteSymbol(String(item.symbol || `${item.code}.${item.exchange}`));
      const price = Number(item.price);
      if (!Number.isFinite(price)) continue;
      nextQuotes[key] = { ...item, symbol: key, price };
      const prevPrice = prevPriceRef.current[key];
      if (prevPrice !== undefined && price !== prevPrice) {
        nextFlashes[key] = price > prevPrice ? "up" : "down";
      }
      prevPriceRef.current[key] = price;
    }
    if (Object.keys(nextQuotes).length === 0) return;
    setQuotes((prev) => ({ ...prev, ...nextQuotes }));
    if (Object.keys(nextFlashes).length > 0) {
      setFlashes((prev) => ({ ...prev, ...nextFlashes }));
      for (const [key, direction] of Object.entries(nextFlashes)) {
        const existing = flashTimersRef.current[key];
        if (existing) clearTimeout(existing);
        flashTimersRef.current[key] = setTimeout(() => {
          setFlashes((prev) => {
            if (prev[key] !== direction) return prev;
            const copy = { ...prev };
            delete copy[key];
            return copy;
          });
        }, 700);
      }
    }
  }, []);

  useEffect(() => {
    if (!enabled || normalized.length === 0) {
      setStatus("disabled");
      return;
    }
    let cancelled = false;
    let source: EventSource | null = null;
    setStatus("connecting");
    setMode("unknown");

    async function connect() {
      try {
        const latest = await fetchLatestQuotes(normalized);
        if (cancelled) return;
        const responseMode = latest?.mode;
        if (responseMode !== "direct" && responseMode !== "ingest") {
          setMode(responseMode === "disabled" ? "disabled" : "unknown");
          setStatus(responseMode === "disabled" ? "disabled" : "fallback");
          return;
        }
        setMode(responseMode);
        const initial = latest?.items ?? latest?.quotes ?? [];
        if (initial.length > 0) applyQuotes(initial);
        if (typeof EventSource === "undefined") {
          setStatus("fallback");
          return;
        }
        const url = `${API_BASE}/api/v1/market/quotes/stream?symbols=${encodeURIComponent(normalized.join(","))}`;
        source = new EventSource(url);
        const markLive = () => setStatus(isTradingSessionClient() ? "live" : "closed");
        source.onopen = markLive;
        source.onerror = () => {
          if (!cancelled) setStatus("fallback");
        };
        source.addEventListener("snapshot", (event) => {
          if (cancelled) return;
          applyQuotes(parseQuoteSseEvent("snapshot", (event as MessageEvent).data));
          markLive();
        });
        source.addEventListener("quote", (event) => {
          if (cancelled) return;
          applyQuotes(parseQuoteSseEvent("quote", (event as MessageEvent).data));
          markLive();
        });
      } catch {
        if (!cancelled) setStatus("fallback");
      }
    }

    void connect();
    return () => {
      cancelled = true;
      if (source) source.close();
      for (const timer of Object.values(flashTimersRef.current)) clearTimeout(timer);
      flashTimersRef.current = {};
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbolsKey, enabled, applyQuotes]);

  return { mode, status, quotes, flashes };
}

