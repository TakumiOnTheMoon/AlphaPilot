// Typed API client for the AlphaPilot backend (centralized error handling).
// Phase B: read-only research workbench. Mock/demo data only.

export interface HealthResponse {
  status: string;
  app: string;
}

export interface ReadyResponse {
  status: string;
  app: string;
  database_type: string;
  database_reachable: boolean;
  database_error: string | null;
}

export interface SecuritySummary {
  security_id: number;
  code: string;
  exchange: string;
  name: string;
  security_type: string;
  listing_status: string;
  industry: string | null;
  latest_close: number | null;
  latest_trade_date: string | null;
  change_pct: number | null;
  quality_status: string | null;
  source: string | null;
}

export interface SecurityListResponse {
  items: SecuritySummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface BarPoint {
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  amount: number;
  adjust_type: string;
  business_time: string;
  disclosed_at: string | null;
  captured_at: string;
  source: string;
  source_version: string | null;
  revision: number;
  quality_status: string;
  is_conflict: boolean;
}

export interface SecurityDetail {
  security_id: number;
  code: string;
  exchange: string;
  name: string;
  security_type: string;
  listing_status: string;
  industry: string | null;
  currency: string;
  listing_date: string | null;
  source: string | null;
  latest: BarPoint | null;
  quality_status: string | null;
}

export interface BarsResponse {
  security_id: number;
  adjust_type: string;
  as_of: string | null;
  items: BarPoint[];
  total: number;
}

export interface WatchlistItemOut {
  id: number;
  security_id: number;
  code: string;
  exchange: string;
  name: string;
  industry: string | null;
  latest_close: number | null;
  change_pct: number | null;
  quality_status: string | null;
  sort_order: number;
  note: string | null;
  added_at: string;
}

export interface WatchlistOut {
  id: number;
  name: string;
  is_default: boolean;
  items: WatchlistItemOut[];
}

export interface MarketOverview {
  mock_data: boolean;
  universe_size: number;
  index_count: number;
  latest_disclosed_at: string | null;
  latest_trade_date: string | null;
  quality_alert_count: number;
  conflict_count: number;
  last_job_status: string | null;
  indices: SecuritySummary[];
  top_movers: SecuritySummary[];
}

export interface JobRunOut {
  id: number;
  job_name: string;
  status: string;
  attempt: number;
  started_at: string | null;
  finished_at: string | null;
  rows_processed: number;
  error: string | null;
}

export interface ProviderHealthOut {
  name: string;
  healthy: boolean;
  message: string;
  is_mock: boolean;
}

export interface DataHealthResponse {
  mock_data: boolean;
  provider: ProviderHealthOut;
  job_runs: JobRunOut[];
  quality_alert_count: number;
  conflict_count: number;
  latest_disclosed_at: string | null;
}

export interface ApiErrorShape {
  error?: { code: string; message: string };
  detail?: { error?: { code: string; message: string } };
}

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(message: string, code: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { cache: "no-store", ...init });
  } catch (err) {
    throw new ApiError(err instanceof Error ? err.message : "network error", "network_error", 0);
  }
  if (!response.ok) {
    let code = "http_error";
    let message = `HTTP ${response.status}`;
    try {
      const data = (await response.json()) as ApiErrorShape;
      const errObj = data.error ?? data.detail?.error;
      if (errObj) {
        code = errObj.code;
        message = errObj.message;
      }
    } catch {
      // ignore parse error
    }
    throw new ApiError(message, code, response.status);
  }
  return (await response.json()) as T;
}

function getJson<T>(path: string): Promise<T> {
  return request<T>(path);
}

function postJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function deleteJson<T>(path: string): Promise<T> {
  return request<T>(path, { method: "DELETE" });
}

export function fetchHealth(): Promise<HealthResponse> {
  return getJson<HealthResponse>("/health");
}

export function fetchReady(): Promise<ReadyResponse> {
  return getJson<ReadyResponse>("/ready");
}

export function fetchMarketOverview(): Promise<MarketOverview> {
  return getJson<MarketOverview>("/api/v1/market/overview");
}

export interface SecurityQuery {
  q?: string;
  market?: string;
  industry?: string;
  status?: string;
  limit?: number;
  offset?: number;
}

export function fetchSecurities(query: SecurityQuery = {}): Promise<SecurityListResponse> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && v !== "") params.set(k, String(v));
  }
  const qs = params.toString();
  return getJson<SecurityListResponse>(`/api/v1/securities${qs ? `?${qs}` : ""}`);
}

export function fetchSecurity(securityId: number): Promise<SecurityDetail> {
  return getJson<SecurityDetail>(`/api/v1/securities/${securityId}`);
}

export function fetchSecurityBars(
  securityId: number,
  opts: { start?: string; end?: string; adjustType?: string; asOf?: string; limit?: number } = {},
): Promise<BarsResponse> {
  const params = new URLSearchParams();
  if (opts.start) params.set("start", opts.start);
  if (opts.end) params.set("end", opts.end);
  if (opts.adjustType) params.set("adjust_type", opts.adjustType);
  if (opts.asOf) params.set("as_of", opts.asOf);
  if (opts.limit) params.set("limit", String(opts.limit));
  const qs = params.toString();
  return getJson<BarsResponse>(`/api/v1/securities/${securityId}/bars${qs ? `?${qs}` : ""}`);
}

export function fetchWatchlists(): Promise<WatchlistOut[]> {
  return getJson<WatchlistOut[]>("/api/v1/watchlists");
}

export function addWatchlistItem(securityId: number, note?: string): Promise<WatchlistItemOut> {
  return postJson<WatchlistItemOut>("/api/v1/watchlists/items", { security_id: securityId, note });
}

export function removeWatchlistItem(itemId: number): Promise<{ deleted: boolean; id: number }> {
  return deleteJson<{ deleted: boolean; id: number }>(`/api/v1/watchlists/items/${itemId}`);
}

export function fetchDataHealth(): Promise<DataHealthResponse> {
  return getJson<DataHealthResponse>("/api/v1/data-health");
}

