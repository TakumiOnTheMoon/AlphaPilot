"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, fetchHealth, fetchReady, type HealthResponse, type ReadyResponse } from "@/lib/api";

type LoadState = "loading" | "ok" | "error";

export default function SystemStatusPage() {
  const [state, setState] = useState<LoadState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [ready, setReady] = useState<ReadyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState("loading");
    setError(null);
    try {
      const h = await fetchHealth();
      const r = await fetchReady();
      setHealth(h);
      setReady(r);
      setState("ok");
    } catch (err) {
      setError(err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error");
      setState("error");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <main className="mx-auto max-w-2xl p-8">
      <h1 className="text-2xl font-semibold">AlphaPilot — System Status</h1>
      <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
        Phase A foundation check (backend /health &amp; /ready).
      </p>

      <div className="mt-6 rounded-lg border border-slate-200 p-4 dark:border-slate-700">
        {state === "loading" && (
          <p data-testid="status-loading">Loading…</p>
        )}
        {state === "error" && (
          <div data-testid="status-error" className="text-red-600 dark:text-red-400">
            <p>Backend unreachable</p>
            <p className="text-sm">{error}</p>
            <button
              type="button"
              onClick={() => void load()}
              className="mt-3 rounded bg-slate-800 px-3 py-1 text-sm text-white dark:bg-slate-200 dark:text-slate-900"
            >
              Retry
            </button>
          </div>
        )}
        {state === "ok" && (
          <div data-testid="status-ok">
            <p>
              Backend health: <strong>{health?.status}</strong>
            </p>
            <p className="mt-2">
              Database ({ready?.database_type}): <strong>{ready?.database_reachable ? "reachable" : "unreachable"}</strong>
            </p>
          </div>
        )}
      </div>
    </main>
  );
}
