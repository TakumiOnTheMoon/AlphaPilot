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
  tags?: string[];
  tags_json?: string[];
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
  usage_boundary?: string | null;
  capabilities?: Record<string, unknown>;
  diagnostics?: Record<string, unknown>;
}

export interface DataHealthResponse {
  mock_data: boolean;
  active_provider_mode?: string;
  provider: ProviderHealthOut;
  job_runs: JobRunOut[];
  quality_alert_count: number;
  conflict_count: number;
  latest_disclosed_at: string | null;
  stock_count?: number;
  trusted_bar_count?: number;
  quality_ok_pct?: number | null;
  analysis_ready_symbols?: number;
  latest_trade_date?: string | null;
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
    response = await fetch(`${API_BASE}${path}`, { cache: "no-store", credentials: "include", ...init });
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

function putJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function patchJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function fetchHealth(): Promise<HealthResponse> {
  // Use the API-prefixed path so it routes through the same gateway as other endpoints
  // (the backend exposes /health both at root and under the api prefix).
  return getJson<HealthResponse>("/api/v1/health");
}

export function fetchReady(): Promise<ReadyResponse> {
  return getJson<ReadyResponse>("/api/v1/ready");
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

// ---- Phase Q Stage 2: chart data (OHLCV + MA5/10/20/60 + personal B/S markers) ----

export type ChartRange = "1m" | "3m" | "6m" | "1y";

export interface ChartBarPoint {
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  amount: number;
  ma5: number | null;
  ma10: number | null;
  ma20: number | null;
  ma60: number | null;
  source: string;
  quality_status: string;
}

export interface ChartMarker {
  trade_date: string;
  side: "B" | "S";
  price: number;
  quantity: number;
  tx_id: number;
  account_id: number | null;
  note: string | null;
}

export interface ChartDataResponse {
  security_id: number;
  code: string;
  exchange: string;
  name: string;
  security_type: string;
  range: ChartRange;
  adjust_type: string;
  data_source: string;
  start_date: string | null;
  end_date: string | null;
  ma_windows: number[];
  bars: ChartBarPoint[];
  markers: ChartMarker[];
  markers_visible: boolean;
  markers_note: string | null;
  notice: string;
}

export function fetchChartData(
  securityId: number,
  opts: { range?: ChartRange; adjustType?: string; accountId?: number } = {},
): Promise<ChartDataResponse> {
  const params = new URLSearchParams();
  if (opts.range) params.set("range", opts.range);
  if (opts.adjustType) params.set("adjust_type", opts.adjustType);
  if (opts.accountId !== undefined) params.set("account_id", String(opts.accountId));
  const qs = params.toString();
  return getJson<ChartDataResponse>(
    `/api/v1/securities/${securityId}/chart-data${qs ? `?${qs}` : ""}`,
  );
}

export function fetchWatchlists(): Promise<WatchlistOut[]> {
  return getJson<WatchlistOut[]>("/api/v1/watchlists");
}

export function addWatchlistItem(
  securityId: number,
  note?: string,
  tags?: string[],
): Promise<WatchlistItemOut> {
  return postJson<WatchlistItemOut>("/api/v1/watchlists/items", {
    security_id: securityId,
    note,
    tags: tags ?? [],
  });
}

export function updateWatchlistItem(
  itemId: number,
  payload: { note?: string | null; tags?: string[] },
): Promise<WatchlistItemOut> {
  return patchJson<WatchlistItemOut>(`/api/v1/watchlists/items/${itemId}`, payload);
}

export function appendWatchlistTags(itemId: number, tags: string[]): Promise<WatchlistItemOut> {
  return postJson<WatchlistItemOut>(`/api/v1/watchlists/items/${itemId}/tags`, { tags });
}

export function removeWatchlistTag(itemId: number, tag: string): Promise<WatchlistItemOut> {
  return deleteJson<WatchlistItemOut>(
    `/api/v1/watchlists/items/${itemId}/tags/${encodeURIComponent(tag)}`,
  );
}

export function removeWatchlistItem(itemId: number): Promise<{ deleted: boolean; id: number }> {
  return deleteJson<{ deleted: boolean; id: number }>(`/api/v1/watchlists/items/${itemId}`);
}

export interface MarketSearchItem {
  security_id: number;
  code: string;
  exchange: string;
  name: string;
  security_type: string;
  industry: string | null;
  latest_close: number | null;
  latest_trade_date: string | null;
  change_pct: number | null;
  quality_status: string | null;
}

export interface MarketSearchResponse {
  query: string;
  items: MarketSearchItem[];
  total: number;
  limit: number;
}

export function searchMarketSecurities(q: string): Promise<MarketSearchResponse> {
  return getJson<MarketSearchResponse>(`/api/v1/market/search?q=${encodeURIComponent(q)}`);
}

export function fetchDataHealth(): Promise<DataHealthResponse> {
  return getJson<DataHealthResponse>("/api/v1/data-health");
}


// ---- Phase C: accounts, append-only ledger, derived positions ----

export interface Account {
  id: number;
  name: string;
  currency: string;
  benchmark_note: string | null;
  is_default: boolean;
  created_at: string;
}

export type TransactionType =
  | "BUY"
  | "SELL"
  | "DIVIDEND"
  | "SPLIT"
  | "RIGHTS"
  | "FEE"
  | "ADJUSTMENT"
  | "REVERSAL";

export interface LedgerTransaction {
  id: number;
  account_id: number;
  security_id: number | null;
  tx_type: TransactionType;
  quantity: number | null;
  price: number | null;
  fee: number;
  tax: number;
  other_fee: number;
  business_time: string;
  captured_at: string;
  idempotency_key: string;
  reverses_tx_id: number | null;
  note: string | null;
  reason: string | null;
  is_reversed: boolean;
}

export interface TransactionListResponse {
  items: LedgerTransaction[];
  total: number;
  limit: number;
  offset: number;
}

export interface TransactionCreatePayload {
  account_id: number;
  security_id?: number | null;
  tx_type: Exclude<TransactionType, "REVERSAL">;
  quantity?: number | null;
  price?: number | null;
  fee?: number;
  tax?: number;
  other_fee?: number;
  business_time?: string;
  idempotency_key?: string;
  note?: string | null;
  reason?: string | null;
}

export interface Position {
  security_id: number;
  code: string;
  exchange: string;
  name: string;
  industry: string | null;
  quantity: number;
  avg_cost: number;
  total_cost: number;
  latest_close: number | null;
  latest_trade_date: string | null;
  market_value: number | null;
  unrealized_pnl: number | null;
  unrealized_pnl_pct: number | null;
  realized_pnl: number;
  cash_flow: number;
  dividends: number;
  fees: number;
  quality_status: string | null;
}

export interface PortfolioSummary {
  total_market_value: number;
  total_cost: number;
  realized_pnl: number;
  unrealized_pnl: number | null;
  cash_flow: number;
  dividends: number;
  fees: number;
  position_count: number;
  transaction_count: number;
  active_transaction_count: number;
}

export interface PortfolioPositionsResponse {
  data_source: string;
  cost_basis_method: string;
  fee_inclusive_cost: boolean;
  cost_basis_note: string;
  valuation_note: string;
  summary: PortfolioSummary;
  positions: Position[];
}

export function fetchAccounts(): Promise<Account[]> {
  return getJson<Account[]>("/api/v1/accounts");
}

export function createAccount(payload: {
  name: string;
  currency?: string;
  benchmark_note?: string | null;
  is_default?: boolean;
}): Promise<Account> {
  return postJson<Account>("/api/v1/accounts", payload);
}

export function fetchLedgerTransactions(
  query: {
    account_id?: number;
    security_id?: number;
    tx_type?: TransactionType;
    limit?: number;
    offset?: number;
  } = {},
): Promise<TransactionListResponse> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && String(v) !== "") params.set(k, String(v));
  }
  const qs = params.toString();
  return getJson<TransactionListResponse>(`/api/v1/ledger/transactions${qs ? `?${qs}` : ""}`);
}

export function createLedgerTransaction(payload: TransactionCreatePayload): Promise<LedgerTransaction> {
  return postJson<LedgerTransaction>("/api/v1/ledger/transactions", payload);
}

export function reverseLedgerTransaction(txId: number): Promise<LedgerTransaction> {
  return request<LedgerTransaction>(`/api/v1/ledger/transactions/${txId}/reverse`, {
    method: "POST",
  });
}

export function fetchPortfolioPositions(accountId?: number): Promise<PortfolioPositionsResponse> {
  const qs = accountId !== undefined ? `?account_id=${accountId}` : "";
  return getJson<PortfolioPositionsResponse>(`/api/v1/portfolio/positions${qs}`);
}

// ---- Phase M: broker CSV import (preview/commit) + attribution ----

export interface CsvPreviewRow {
  row_number: number;
  trade_date: string;
  code: string;
  side: string;
  quantity: number;
  price: number;
  commission: number;
  stamp_tax: number;
  transfer_fee: number;
  note: string | null;
  import_hash: string;
  duplicate: boolean;
}

export interface CsvPreviewError {
  row_number: number;
  reason: string;
}

export interface CsvImportPreviewResponse {
  total_rows: number;
  valid_count: number;
  duplicate_count: number;
  error_count: number;
  affected_security_count: number;
  header_map: Record<string, string>;
  valid_rows: CsvPreviewRow[];
  duplicate_rows: CsvPreviewRow[];
  errors: CsvPreviewError[];
  account_id: number | null;
}

export interface CsvImportCommitResponse {
  inserted_count: number;
  skipped_duplicate_count: number;
  skipped_error_count: number;
  affected_security_count: number;
  inserted_ids: number[];
  account_id: number | null;
}

export interface BoardWeight {
  board_type: string;
  market_value: number;
  weight_pct: number;
  position_count: number;
}

export interface IndustryWeight {
  industry: string;
  market_value: number;
  weight_pct: number;
  position_count: number;
}

export interface BenchmarkComparison {
  benchmark_security_id: number | null;
  benchmark_code: string | null;
  benchmark_name: string | null;
  start_date: string | null;
  end_date: string | null;
  invested_cost: number;
  portfolio_total_return_pct: number | null;
  benchmark_total_return_pct: number | null;
  excess_return_pct: number | null;
  portfolio_max_drawdown_pct: number | null;
  benchmark_max_drawdown_pct: number | null;
  note: string;
}

export interface AttributionItem {
  security_id: number;
  code: string;
  name: string;
  board_type: string;
  quantity: number;
  market_value: number | null;
  total_cost: number;
  unrealized_pnl: number | null;
  realized_pnl: number;
  fees: number;
  contribution: number;
  dividends: number;
  industry: string | null;
}

export interface PortfolioAttributionResponse {
  data_source: string;
  cost_basis_method: string;
  attribution_note: string;
  valuation_note: string;
  realized_pnl: number;
  unrealized_pnl: number | null;
  total_fees: number;
  dividends: number;
  cash_flow: number;
  total_market_value: number;
  total_cost: number;
  board_weights: BoardWeight[];
  industry_weights: IndustryWeight[];
  benchmark_comparison: BenchmarkComparison | null;
  top_gainers: AttributionItem[];
  top_losers: AttributionItem[];
  items: AttributionItem[];
}

export function previewCsvImport(
  csvText: string,
  accountId?: number,
): Promise<CsvImportPreviewResponse> {
  return postJson<CsvImportPreviewResponse>("/api/v1/portfolio/import/preview", {
    csv_text: csvText,
    account_id: accountId ?? null,
  });
}

export function commitCsvImport(
  csvText: string,
  accountId?: number,
): Promise<CsvImportCommitResponse> {
  return postJson<CsvImportCommitResponse>("/api/v1/portfolio/import/commit", {
    csv_text: csvText,
    account_id: accountId ?? null,
  });
}

export function fetchPortfolioAttribution(
  accountId?: number,
  benchmarkSecurityId?: number,
): Promise<PortfolioAttributionResponse> {
  const params: string[] = [];
  if (accountId !== undefined) params.push(`account_id=${accountId}`);
  if (benchmarkSecurityId !== undefined) params.push(`benchmark_security_id=${benchmarkSecurityId}`);
  const qs = params.length > 0 ? `?${params.join("&")}` : "";
  return getJson<PortfolioAttributionResponse>(`/api/v1/portfolio/attribution${qs}`);
}

// ---- Phase O: portfolio journal statistics (FIFO closed trades) ----

export type JournalRange = "ALL" | "1M" | "3M" | "6M" | "YTD" | "1Y";

export const JOURNAL_RANGES: JournalRange[] = ["ALL", "1M", "3M", "6M", "YTD", "1Y"];

export const JOURNAL_RANGE_LABELS: Record<JournalRange, string> = {
  ALL: "全部",
  "1M": "近 1 月",
  "3M": "近 3 月",
  "6M": "近 6 月",
  YTD: "年初至今",
  "1Y": "近 1 年",
};

export interface JournalTrade {
  security_id: number;
  code: string | null;
  name: string | null;
  open_time: string;
  close_time: string;
  quantity: number;
  entry_price: number;
  exit_price: number;
  pnl: number;
  fees: number;
  holding_days: number;
  return_pct: number;
}

export interface JournalStatsResponse {
  data_source: string;
  cost_basis_method: string;
  range: string;
  range_label: string;
  note: string;
  closed_trade_count: number;
  winning_trades: number;
  losing_trades: number;
  win_rate_pct: number | null;
  avg_win: number;
  avg_loss: number;
  profit_loss_ratio: number | null;
  avg_holding_days: number | null;
  max_win: number;
  max_loss: number;
  realized_pnl: number;
  total_fees: number;
  dividends: number;
  invested_cost: number;
  buy_turnover: number;
  sell_turnover: number;
  turnover_ratio: number | null;
  fee_ratio_pct: number | null;
  open_position_count: number;
  trades: JournalTrade[];
}

export function fetchJournalStats(params?: {
  account_id?: number;
  range?: JournalRange;
  trade_limit?: number;
}): Promise<JournalStatsResponse> {
  const q: string[] = [];
  if (params?.account_id !== undefined) q.push(`account_id=${params.account_id}`);
  if (params?.range) q.push(`range=${params.range}`);
  if (params?.trade_limit !== undefined) q.push(`trade_limit=${params.trade_limit}`);
  const qs = q.length > 0 ? `?${q.join("&")}` : "";
  return getJson<JournalStatsResponse>(`/api/v1/portfolio/journal-stats${qs}`);
}

// ---- Phase V Stage 1: FIFO trade review ----

export interface TradeReviewRow {
  trade_count: number;
  win_count: number;
  loss_count: number;
  win_rate_pct: number | null;
  net_pnl: number;
  avg_pnl: number;
  avg_win: number;
  avg_loss: number;
  profit_loss_ratio: number | null;
  max_win: number;
  max_loss: number;
  avg_holding_days: number | null;
}

export interface TradeReviewMonth extends TradeReviewRow {
  month: string;
}

export interface TradeReviewBucket extends TradeReviewRow {
  label: string;
  min_days: number;
  max_days: number | null;
}

export interface TradeReviewResponse {
  data_source: string;
  cost_basis_method: string;
  account_id: number | null;
  closed_trade_count: number;
  realized_pnl: number;
  win_rate_pct: number | null;
  avg_holding_days: number | null;
  max_consecutive_wins: number;
  max_consecutive_losses: number;
  avg_win: number;
  avg_loss: number;
  profit_loss_ratio: number | null;
  max_win: number;
  max_loss: number;
  monthly: TradeReviewMonth[];
  holding_buckets: TradeReviewBucket[];
  note: string;
}

export function fetchTradeReview(accountId?: number): Promise<TradeReviewResponse> {
  const qs = accountId !== undefined ? `?account_id=${accountId}` : "";
  return getJson<TradeReviewResponse>(`/api/v1/portfolio/trade-review${qs}`);
}

// ---- Phase P: portfolio risk check (monthly return matrix + concentration + drawdown) ----

export interface RiskPosition {
  security_id: number;
  code: string;
  name: string;
  board_type: string;
  industry: string | null;
  is_st: boolean;
  quantity: number;
  total_cost: number;
  market_value: number | null;
  weight_pct: number | null;
}

export interface MonthlyReturnCell {
  year: number;
  month: number;
  return_pct: number;
  start_equity: number;
  end_equity: number;
}

export interface DrawdownInfo {
  current_drawdown_pct: number;
  max_drawdown_pct: number;
  max_drawdown_start: string | null;
  max_drawdown_trough: string | null;
  recovery_days: number | null;
  recovered: boolean;
}

export interface RiskHint {
  code: string;
  level: "info" | "warning";
  message: string;
}

export interface PortfolioRiskReport {
  data_source: string;
  note: string;
  as_of: string | null;
  position_count: number;
  total_market_value: number;
  total_cost: number;
  cash: number;
  cash_share_pct: number | null;
  invested_share_pct: number | null;
  cr1_pct: number;
  cr3_pct: number;
  cr5_pct: number;
  hhi: number | null;
  top_positions: RiskPosition[];
  monthly_returns: MonthlyReturnCell[];
  drawdown: DrawdownInfo;
  hints: RiskHint[];
}

export function fetchPortfolioRiskReport(accountId?: number): Promise<PortfolioRiskReport> {
  const qs = accountId !== undefined ? `?account_id=${accountId}` : "";
  return getJson<PortfolioRiskReport>(`/api/v1/portfolio/risk-report${qs}`);
}

// ---- Phase Q: multi-account ledger management + aggregated summary ----

export interface PortfolioAccountSummary {
  id: number;
  name: string;
  broker_label: string | null;
  currency: string;
  is_default: boolean;
  note: string | null;
  ledger_account_id: number | null;
  position_count: number;
  transaction_count: number;
  total_market_value: number;
  cash: number;
  net_value: number;
  total_return: number;
  total_return_pct: number | null;
  position_ratio_pct: number | null;
  valuation_complete: boolean;
  ledger_valid?: boolean;
}

export interface PortfolioAccountsResponse {
  data_source: string;
  note: string;
  count: number;
  total_net_value: number;
  accounts: PortfolioAccountSummary[];
}

export interface PortfolioSummaryResponse {
  data_source: string;
  cost_basis_method: string;
  note: string;
  scope: "single" | "ALL";
  account_id: number | null;
  account_count: number;
  position_count: number;
  transaction_count: number;
  active_transaction_count: number;
  total_market_value: number;
  total_cost: number;
  cash: number;
  net_value: number;
  realized_pnl: number;
  unrealized_pnl: number | null;
  dividends: number;
  fees: number;
  total_return: number;
  total_return_pct: number | null;
  position_ratio_pct: number | null;
  valuation_complete: boolean;
  ledger_valid?: boolean;
  accounts: PortfolioAccountSummary[];
}

export function fetchPortfolioAccounts(): Promise<PortfolioAccountsResponse> {
  return getJson<PortfolioAccountsResponse>("/api/v1/portfolio/accounts");
}

export function createPortfolioAccount(payload: {
  name: string;
  broker_label?: string | null;
  currency?: string;
  is_default?: boolean;
  note?: string | null;
}): Promise<PortfolioAccountSummary> {
  return postJson<PortfolioAccountSummary>("/api/v1/portfolio/accounts", payload);
}

export function fetchPortfolioSummary(
  accountId?: number | "ALL",
): Promise<PortfolioSummaryResponse> {
  const qs = accountId !== undefined ? `?account_id=${encodeURIComponent(String(accountId))}` : "";
  return getJson<PortfolioSummaryResponse>(`/api/v1/portfolio/summary${qs}`);
}

// ---- Phase P: portfolio reconciliation report (ledger identity check + export) ----

export interface ReconciliationPosition {
  security_id: number;
  code: string;
  name: string;
  quantity: number;
  avg_cost: number;
  total_cost: number;
  latest_close: number | null;
  market_value: number | null;
  unrealized_pnl: number | null;
}

export interface ReconciliationReport {
  data_source: string;
  cost_basis_method: string;
  note: string;
  as_of: string | null;
  period_start: string | null;
  period_end: string | null;
  cash: number;
  total_market_value: number;
  total_cost: number;
  realized_pnl: number;
  unrealized_pnl: number | null;
  dividends: number;
  fees: number;
  invested_cost: number;
  left_side: number;
  right_side: number;
  difference: number;
  tolerance: number;
  is_balanced: boolean;
  unvalued_positions: string[];
  positions: ReconciliationPosition[];
  transaction_count: number;
  active_transaction_count: number;
}

export function fetchReconciliationReport(params?: {
  account_id?: number;
  as_of?: string;
}): Promise<ReconciliationReport> {
  const q: string[] = [];
  if (params?.account_id !== undefined) q.push(`account_id=${params.account_id}`);
  if (params?.as_of) q.push(`as_of=${params.as_of}`);
  const qs = q.length > 0 ? `?${q.join("&")}` : "";
  return getJson<ReconciliationReport>(`/api/v1/portfolio/reconciliation-report${qs}`);
}

// ---- Phase O: stock screener (read-only, no network) ----

export interface ScreenerItem {
  security_id: number;
  code: string;
  exchange: string;
  name: string;
  board_type: string;
  is_st: boolean;
  industry: string | null;
  latest_close: number | null;
  latest_trade_date: string | null;
  change_pct: number | null;
  momentum_pct: number | null;
  ma20: number | null;
  above_ma20: boolean | null;
  volume: number | null;
  score: number | null;
  quality_status: string | null;
}

export interface ScreenerResponse {
  items: ScreenerItem[];
  total: number;
  limit: number;
  offset: number;
  as_of: string | null;
  weights?: Partial<FactorWeights>;
  filters: Record<string, unknown>;
  note: string;
}

export interface ScreenerParams {
  board?: string;
  include_st?: boolean;
  only_st?: boolean;
  change_min?: number;
  change_max?: number;
  momentum_days?: number;
  momentum_min?: number;
  momentum_max?: number;
  above_ma20?: boolean;
  industry?: string;
  sort?: "change_pct" | "momentum_pct" | "close" | "score";
  order?: "asc" | "desc";
  limit?: number;
  offset?: number;
  weights?: FactorWeights;
}

export function fetchScreener(params?: ScreenerParams): Promise<ScreenerResponse> {
  const q: string[] = [];
  const push = (k: string, v: string | number | boolean | undefined) => {
    if (v !== undefined) q.push(`${k}=${encodeURIComponent(String(v))}`);
  };
  push("board", params?.board);
  push("include_st", params?.include_st);
  push("only_st", params?.only_st);
  push("change_min", params?.change_min);
  push("change_max", params?.change_max);
  push("momentum_days", params?.momentum_days);
  push("momentum_min", params?.momentum_min);
  push("momentum_max", params?.momentum_max);
  push("above_ma20", params?.above_ma20);
  push("industry", params?.industry);
  push("sort", params?.sort);
  push("order", params?.order);
  push("limit", params?.limit);
  push("offset", params?.offset);
  if (params?.weights) push("weights", JSON.stringify(params.weights));
  const qs = q.length > 0 ? `?${q.join("&")}` : "";
  return getJson<ScreenerResponse>(`/api/v1/market/screener${qs}`);
}

// ---- Phase R-1: multi-factor cross-sectional scoring + saved screener presets ----

export type FactorName = "momentum" | "trend" | "volume" | "low_volatility";

export const FACTOR_NAMES: FactorName[] = [
  "momentum",
  "trend",
  "volume",
  "low_volatility",
];

export const FACTOR_LABELS: Record<FactorName, string> = {
  momentum: "动量",
  trend: "趋势",
  volume: "量能",
  low_volatility: "低波",
};

export interface FactorWeights {
  momentum: number;
  trend: number;
  volume: number;
  low_volatility: number;
}

export interface ScreenerScorePayload {
  board?: string;
  include_st?: boolean;
  only_st?: boolean;
  change_min?: number;
  change_max?: number;
  momentum_days?: number;
  momentum_min?: number;
  momentum_max?: number;
  above_ma20?: boolean;
  industry?: string;
  weights?: Partial<FactorWeights>;
  limit?: number;
  offset?: number;
}

export interface ScreenerScoreItem extends ScreenerItem {
  factor_scores: Partial<Record<FactorName, number>>;
  factor_raw: Record<string, number | null>;
  total_score: number;
  rank: number;
}

export interface ScreenerScoreResponse {
  items: ScreenerScoreItem[];
  total: number;
  limit: number;
  offset: number;
  as_of: string | null;
  weights: Partial<FactorWeights>;
  filters: Record<string, unknown>;
  note: string;
}

export function fetchScreenerScore(
  payload: ScreenerScorePayload,
): Promise<ScreenerScoreResponse> {
  return postJson<ScreenerScoreResponse>("/api/v1/market/screener/score", payload);
}

export interface ScreenerPreset {
  id: number;
  name: string;
  filters_json: Record<string, unknown>;
  weights_json: Partial<FactorWeights>;
  created_at: string;
  updated_at: string;
}

export interface ScreenerPresetPayload {
  name: string;
  filters_json: Record<string, unknown>;
  weights_json: FactorWeights;
}

export function fetchScreenerPresets(): Promise<ScreenerPreset[]> {
  return getJson<ScreenerPreset[]>("/api/v1/market/screener/presets");
}

export function createScreenerPreset(
  payload: ScreenerPresetPayload,
): Promise<ScreenerPreset> {
  return postJson<ScreenerPreset>("/api/v1/market/screener/presets", payload);
}

export function deleteScreenerPreset(
  presetId: number,
): Promise<{ deleted: boolean; id: number }> {
  return deleteJson<{ deleted: boolean; id: number }>(
    `/api/v1/market/screener/presets/${presetId}`,
  );
}




// ---- Phase R-3: correlation matrix (portfolio holdings / public symbol list) ----

export type CorrelationWindow = 60 | 120 | 250;

export const CORRELATION_WINDOWS: CorrelationWindow[] = [60, 120, 250];

export interface CorrelationSymbol {
  security_id: number;
  code: string | null;
  name: string | null;
}

export interface CorrelationPair {
  a_security_id: number;
  b_security_id: number;
  a_code: string | null;
  b_code: string | null;
  correlation: number;
}

export interface CorrelationResponse {
  window: number;
  symbols: CorrelationSymbol[];
  matrix: (number | null)[][];
  common_dates: number;
  returns_used: number;
  start_date: string | null;
  end_date: string | null;
  insufficient_data: boolean;
  high_correlation_pairs: CorrelationPair[];
  note: string;
}

export function fetchPortfolioCorrelation(params: {
  account_id?: number;
  window?: CorrelationWindow;
}): Promise<CorrelationResponse> {
  const q: string[] = [];
  if (params.account_id !== undefined) q.push(`account_id=${params.account_id}`);
  if (params.window !== undefined) q.push(`window=${params.window}`);
  const qs = q.length > 0 ? `?${q.join("&")}` : "";
  return getJson<CorrelationResponse>(`/api/v1/portfolio/correlation${qs}`);
}

export function fetchMarketCorrelation(payload: {
  symbols: number[];
  window?: CorrelationWindow;
}): Promise<CorrelationResponse> {
  return postJson<CorrelationResponse>("/api/v1/market/correlation", payload);
}

// ---- Phase D: AI evidence chain & read-only MCP ----

export interface EvidenceRef {
  table: string;
  record_id: number;
  source: string;
  source_version: string | null;
  revision: number | null;
  business_time: string | null;
  disclosed_at: string | null;
  captured_at: string | null;
  quality_status: string | null;
  field: string | null;
}

export interface BriefStatement {
  kind: string;
  label: string;
  text: string;
  evidence_refs: EvidenceRef[];
}

export interface ResearchBrief {
  security_id: number;
  code: string;
  name: string;
  as_of: string | null;
  generated_at: string;
  generation_mode: string;
  provider: string;
  model: string;
  prompt_version: string;
  data_source: string;
  input_snapshot: string;
  data_snapshot: string;
  summary: string;
  statements: BriefStatement[];
  evidence_refs: EvidenceRef[];
  uncertainties: string[];
  notice: string;
}

export interface BriefResponse {
  note_id: number | null;
  brief: ResearchBrief;
}

export interface MCPToolDefinition {
  name: string;
  description: string;
  input_schema: Record<string, unknown>;
  read_only: boolean;
  side_effects: string;
}

export interface MCPToolsResponse {
  read_only: boolean;
  no_trading: boolean;
  no_shell: boolean;
  safety_boundary: string;
  forbidden_capabilities: string[];
  tools: MCPToolDefinition[];
}

export function createAiBrief(payload: {
  security_id: number;
  as_of?: string;
  account_id?: number;
  persist?: boolean;
}): Promise<BriefResponse> {
  return postJson<BriefResponse>("/api/v1/ai/brief", payload);
}

export function fetchMcpTools(): Promise<MCPToolsResponse> {
  return getJson<MCPToolsResponse>("/api/v1/mcp/tools");
}

// ---- Phase P: research notes list (by security / symbol) ----

export interface ResearchNote {
  id: number;
  security_id: number;
  code: string;
  name: string;
  query_params: Record<string, unknown>;
  as_of: string | null;
  provider: string;
  model: string;
  prompt_version: string;
  input_snapshot: string;
  data_snapshot: string;
  summary: string;
  evidence_refs: EvidenceRef[];
  statements: BriefStatement[];
  status: string;
  captured_at: string;
}

export function fetchResearchNotes(params?: {
  security_id?: number;
  symbol?: string;
  limit?: number;
  offset?: number;
}): Promise<ResearchNote[]> {
  const q: string[] = [];
  if (params?.security_id !== undefined) q.push(`security_id=${params.security_id}`);
  if (params?.symbol) q.push(`symbol=${encodeURIComponent(params.symbol)}`);
  if (params?.limit !== undefined) q.push(`limit=${params.limit}`);
  if (params?.offset !== undefined) q.push(`offset=${params.offset}`);
  const qs = q.length > 0 ? `?${q.join("&")}` : "";
  return getJson<ResearchNote[]>(`/api/v1/ai/notes${qs}`);
}



// ---- Phase E: observation rules and in-app alerts ----

export type AlertRuleType =
  | "PRICE_ABOVE"
  | "PRICE_BELOW"
  | "PCT_CHANGE_ABOVE"
  | "QUALITY_ALERT"
  | "MA_CROSS"
  | "VOLUME_SPIKE";

export interface AlertRule {
  id: number;
  name: string;
  security_id: number | null;
  rule_type: AlertRuleType;
  params: Record<string, unknown>;
  enabled: boolean;
  cooldown_minutes: number;
  last_triggered_at: string | null;
  created_at: string;
}

export interface AlertEvent {
  id: number;
  rule_id: number | null;
  rule_name: string;
  security_id: number | null;
  triggered_at: string;
  business_time: string | null;
  disclosed_at: string | null;
  idempotency_key: string;
  message: string;
  evidence_refs: EvidenceRef[];
  channel: string;
  is_read: boolean;
  read_at: string | null;
}

export interface AlertEventListResponse {
  items: AlertEvent[];
  total: number;
  limit: number;
  offset: number;
}

export interface EvaluateResponse {
  job_status: string;
  rows_processed: number;
  rules_scanned: number;
  triggered: number;
  skipped_disabled: number;
  skipped_no_data: number;
  skipped_cooldown: number;
  skipped_duplicate: number;
  skipped_no_hit: number;
}

export function fetchAlertRules(): Promise<AlertRule[]> {
  return getJson<AlertRule[]>("/api/v1/alerts/rules");
}

export function createAlertRule(payload: {
  name: string;
  security_id?: number | null;
  rule_type: AlertRuleType;
  params: Record<string, unknown>;
  cooldown_minutes?: number;
  enabled?: boolean;
}): Promise<AlertRule> {
  return postJson<AlertRule>("/api/v1/alerts/rules", payload);
}

export function patchAlertRule(
  ruleId: number,
  payload: { enabled?: boolean; params?: Record<string, unknown>; name?: string; cooldown_minutes?: number },
): Promise<AlertRule> {
  return request<AlertRule>(`/api/v1/alerts/rules/${ruleId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function deleteAlertRule(ruleId: number): Promise<{ deleted: boolean; id: number }> {
  return request<{ deleted: boolean; id: number }>(`/api/v1/alerts/rules/${ruleId}`, {
    method: "DELETE",
  });
}

export function evaluateAlerts(idempotencyKey?: string): Promise<EvaluateResponse> {
  return postJson<EvaluateResponse>("/api/v1/alerts/evaluate", {
    idempotency_key: idempotencyKey,
  });
}

export function fetchAlertEvents(
  query: {
    is_read?: boolean;
    rule_id?: number;
    security_id?: number;
    limit?: number;
    offset?: number;
  } = {},
): Promise<AlertEventListResponse> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && String(v) !== "") params.set(k, String(v));
  }
  const qs = params.toString();
  return getJson<AlertEventListResponse>(`/api/v1/alerts/events${qs ? `?${qs}` : ""}`);
}

export function markAlertEventRead(eventId: number): Promise<AlertEvent> {
  return request<AlertEvent>(`/api/v1/alerts/events/${eventId}/read`, { method: "POST" });
}



// ---- Phase G: deterministic strategy backtest ----

export type BacktestStrategy =
  | "MA_CROSS"
  | "MOMENTUM"
  | "bollinger_reversion"
  | "turtle_breakout"
  | "rsi_reversion";

export type RebalanceFreq = "none" | "monthly" | "quarterly";

export const REBALANCE_FREQ_LABELS: Record<RebalanceFreq, string> = {
  none: "不调仓",
  monthly: "月度",
  quarterly: "季度",
};

export interface StrategyDefinition {
  name: BacktestStrategy;
  label?: string | null;
  description: string;
  parameters: Record<string, { type: string; minimum: number; maximum: number; default: number }>;
}

export interface BacktestMetrics {
  total_return_pct: number;
  annualized_return_pct: number;
  max_drawdown_pct: number;
  sharpe_ratio?: number;
  calmar_ratio?: number;
  risk_free_rate?: number;
  trade_count: number;
  win_rate_pct: number;
  final_cash: number;
  bar_count: number;
  skipped_quality_bars: number;
  blocked_count?: number;
  blocked_by_reason?: Record<string, number>;
  start_date: string | null;
  end_date: string | null;
}

export interface SimulatedTrade {
  side: "BUY" | "SELL";
  signal_date: string;
  fill_date: string;
  fill_price: number;
  quantity: number;
  gross: number;
  fee: number;
  slippage_cost: number;
  cash_after: number;
  realized_pnl: number | null;
  commission?: number;
  stamp_tax?: number;
  transfer_fee?: number;
}

export interface EquityPoint {
  date: string;
  equity: number;
  cash: number;
  position: number;
  close: number;
}

export interface ReturnDistributionBucket {
  lower_pct: number;
  upper_pct: number;
  count: number;
}

export interface ReturnDistribution {
  mean_pct: number;
  median_pct: number;
  skewness: number;
  var_95_pct: number;
  std_pct: number;
  sample_size: number;
  histogram: ReturnDistributionBucket[];
}

export interface RollingMetricPoint {
  date: string;
  sharpe: number;
  annualized_volatility_pct: number;
}

export interface DrawdownPeriod {
  depth_pct: number;
  start_date: string;
  trough_date: string;
  recovery_date: string | null;
  recovery_days: number;
  recovered: boolean;
}

export interface BacktestAnalytics {
  return_distribution: ReturnDistribution;
  rolling: RollingMetricPoint[];
  top_drawdowns: DrawdownPeriod[];
  rolling_window: number;
  average_position_utilization_pct?: number | null;
  idle_cash_ratio_pct?: number | null;
  total_fees?: number;
  fee_drag_ratio_pct?: number;
  fee_drag_ratio_of_gain_pct?: number | null;
  annualized_volatility_pct?: number;
}

export interface BacktestRun {
  id: number;
  strategy_name: BacktestStrategy;
  params: Record<string, number>;
  security_id: number;
  code: string;
  name: string;
  start_date: string;
  end_date: string;
  initial_cash: number;
  fee_rate: number;
  slippage_bps: number;
  metrics: BacktestMetrics;
  equity_curve: EquityPoint[];
  trades: SimulatedTrade[];
  data_source: string;
  notice: string;
  captured_at: string;
  market_rules?: Record<string, unknown>;
  fee_model?: Record<string, number>;
  benchmark_security_id?: number | null;
  benchmark_metrics?: Record<string, number>;
  benchmark_curve?: EquityPoint[];
  split_config?: Record<string, unknown>;
  in_sample_metrics?: Record<string, number>;
  oos_metrics?: Record<string, number>;
  blocked_signals?: Array<{
    reason: string;
    side: string;
    signal_date: string;
    fill_date: string;
    detail: string;
  }>;
  analytics?: BacktestAnalytics;
  // Phase Y: execution model + stateful fill log & position stats.
  execution_model?: "stateless_target_weight" | "stateful_event";
  execution_stats?: ExecutionStats;
  simulated_fills?: SimulatedFill[];
  simulated_fills_truncated?: boolean;
}

export interface SimulatedFill {
  date: string;
  side: "BUY" | "SELL";
  price: number;
  quantity: number;
  reason: string;
  holding_days: number | null;
  realized_pnl: number | null;
}

export interface ExecutionStats {
  fill_count?: number;
  round_trips?: number;
  avg_holding_days?: number | null;
  max_consecutive_losses?: number;
  profit_factor?: number | null;
  expectancy?: number | null;
  win_rate_pct?: number;
  gross_profit?: number;
  gross_loss?: number;
}

export interface BacktestRunCreatePayload {
  security_id: number;
  strategy: BacktestStrategy;
  params: Record<string, number>;
  start_date?: string;
  end_date?: string;
  initial_cash: number;
  fee_rate: number;
  slippage_bps: number;
  market_rules?: Record<string, unknown>;
  fee_model?: Record<string, number>;
  benchmark_security_id?: number;
  split_date?: string;
  in_sample_ratio?: number;
  execution_model?: "stateless_target_weight" | "stateful_event";
}

export function fetchBacktestStrategies(): Promise<StrategyDefinition[]> {
  return getJson<StrategyDefinition[]>("/api/v1/backtest/strategies");
}

export function createBacktestRun(payload: BacktestRunCreatePayload): Promise<BacktestRun> {
  return postJson<BacktestRun>("/api/v1/backtest/runs", payload);
}

export function fetchBacktestRuns(
  query: { security_id?: number; strategy_name?: BacktestStrategy; limit?: number } = {},
): Promise<BacktestRun[]> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && String(v) !== "") params.set(k, String(v));
  }
  const qs = params.toString();
  return getJson<BacktestRun[]>(`/api/v1/backtest/runs${qs ? `?${qs}` : ""}`);
}



// ---- Phase J/L: deterministic parameter grid search (IS-ranked, anti-overfitting) ----

export type GridSortBy = "in_sample_total_return" | "in_sample_sharpe" | "in_sample_calmar";

export interface GridSearchPayload {
  security_id: number;
  strategy: BacktestStrategy;
  param_grid?: Record<string, number[]>;
  start_date?: string;
  end_date?: string;
  initial_cash: number;
  fee_rate: number;
  slippage_bps: number;
  risk_free_rate?: number;
  market_rules?: Record<string, unknown>;
  fee_model?: Record<string, number>;
  split_date?: string;
  in_sample_ratio?: number;
  sort_by?: GridSortBy;
  persist?: boolean;
}

export interface GridCandidate {
  rank: number;
  params: Record<string, number>;
  in_sample_metrics: BacktestMetrics;
  oos_metrics: BacktestMetrics;
  oos_degradation: number;
}

export interface GridSearchResponse {
  strategy: BacktestStrategy;
  total_combinations: number;
  evaluated: number;
  skipped_invalid: number;
  max_combinations: number;
  sort_by: string;
  risk_free_rate?: number;
  split_config: Record<string, unknown>;
  market_rules: Record<string, unknown>;
  fee_model: Record<string, number>;
  rows: GridCandidate[];
  notice: string;
  persisted_run_ids: number[];
}

export function runBacktestGridSearch(payload: GridSearchPayload): Promise<GridSearchResponse> {
  return postJson<GridSearchResponse>("/api/v1/backtest/grid-search", payload);
}

// ---- Phase N: multi-security equal-weight portfolio backtest ----

export interface PortfolioBacktestPayload {
  security_ids: number[];
  strategy: BacktestStrategy;
  params?: Record<string, number>;
  start_date?: string;
  end_date?: string;
  initial_cash: number;
  fee_rate: number;
  slippage_bps: number;
  risk_free_rate?: number;
  market_rules?: Record<string, unknown>;
  fee_model?: Record<string, number>;
  benchmark_security_id?: number;
  rebalance_freq?: RebalanceFreq;
}

export interface PortfolioBacktestSymbol {
  security_id: number;
  code: string | null;
  name: string | null;
  weight_pct: number;
  allocation: number;
  final_equity: number;
  total_return_pct: number;
  contribution_pct: number;
  trade_count: number;
  win_rate_pct: number;
  max_drawdown_pct: number;
  board_type: string;
  limit_up_pct: number;
}

export interface PortfolioEquityPoint {
  date: string;
  equity: number;
}

export interface PortfolioBacktestResponse {
  strategy: BacktestStrategy;
  params: Record<string, number>;
  symbols: PortfolioBacktestSymbol[];
  metrics: BacktestMetrics;
  equity_curve: PortfolioEquityPoint[];
  benchmark_security_id: number | null;
  benchmark_metrics: Record<string, unknown>;
  benchmark_curve: PortfolioEquityPoint[];
  data_source: string;
  fee_model: Record<string, number>;
  risk_free_rate?: number;
  rebalance_freq?: string;
  analytics?: BacktestAnalytics;
  notice: string;
}

export function runPortfolioBacktest(
  payload: PortfolioBacktestPayload,
): Promise<PortfolioBacktestResponse> {
  return postJson<PortfolioBacktestResponse>("/api/v1/backtest/portfolio-run", payload);
}

// ---- Phase P: saved strategy presets (single / portfolio) ----

export type StrategyPresetMode = "single" | "portfolio";

export interface StrategyPreset {
  id: number;
  name: string;
  mode: StrategyPresetMode;
  strategy_type: BacktestStrategy;
  params_json: Record<string, number>;
  symbols_json: number[];
  created_at: string;
}

export interface StrategyPresetPayload {
  name: string;
  mode: StrategyPresetMode;
  strategy_type: BacktestStrategy;
  params_json: Record<string, number>;
  symbols_json: number[];
}

export function fetchStrategyPresets(mode?: StrategyPresetMode): Promise<StrategyPreset[]> {
  const qs = mode ? `?mode=${mode}` : "";
  return getJson<StrategyPreset[]>(`/api/v1/backtest/presets${qs}`);
}

export function createStrategyPreset(payload: StrategyPresetPayload): Promise<StrategyPreset> {
  return postJson<StrategyPreset>("/api/v1/backtest/presets", payload);
}

export function deleteStrategyPreset(presetId: number): Promise<{ deleted: boolean; id: number }> {
  return deleteJson<{ deleted: boolean; id: number }>(`/api/v1/backtest/presets/${presetId}`);
}

// ---- Phase K: data source status and manual sync (AKShare opt-in, personal research) ----

export interface SyncErrorOut {
  target: string;
  error: string;
}

export interface SyncRunOut {
  id: number;
  provider: string;
  trigger: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  targets_count: number;
  bars_written: number;
  errors: SyncErrorOut[];
}

export interface DataSourceResponse {
  provider: string;
  is_mock: boolean;
  usage_boundary: string | null;
  akshare_installed: boolean;
  provider_healthy: boolean;
  provider_message: string;
  sync_enabled: boolean;
  scheduler_enabled: boolean;
  sync_cron: string;
  request_interval_sec: number;
  adjust: string;
  lookback_days: number;
  cooldown_sec: number;
  last_sync: SyncRunOut | null;
}

export interface SyncNowResponse {
  message: string;
  sync: SyncRunOut;
}

export function fetchDataSource(): Promise<DataSourceResponse> {
  return getJson<DataSourceResponse>("/api/v1/system/data-source");
}

export function triggerSyncNow(): Promise<SyncNowResponse> {
  return request<SyncNowResponse>("/api/v1/system/sync-now", { method: "POST" });
}

// ---- Phase L: controlled historical backfill & sync audit log ----

export interface BackfillPayload {
  security_codes?: string[];
  start_date: string;
  end_date: string;
}

export interface SyncRunListResponse {
  items: SyncRunOut[];
  total: number;
  limit: number;
  offset: number;
}

export function triggerBackfill(payload: BackfillPayload): Promise<SyncNowResponse> {
  return postJson<SyncNowResponse>("/api/v1/system/backfill", payload);
}

export function fetchSyncRuns(
  query: { limit?: number; offset?: number } = {},
): Promise<SyncRunListResponse> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null) params.set(k, String(v));
  }
  const qs = params.toString();
  return getJson<SyncRunListResponse>(`/api/v1/system/sync-runs${qs ? `?${qs}` : ""}`);
}

// ---- Phase N: login auth (AUTH_REQUIRED default off on the backend) ----

export interface AuthMe {
  auth_required: boolean;
  authenticated: boolean;
  username: string | null;
  role: string | null;
  user_id: number | null;
  expires_at: string | null;
  mfa_required?: boolean;
  mfa_challenge_token?: string | null;
  totp_enabled?: boolean;
}

export function fetchHealthLive(): Promise<{ status: string; app?: string }> {
  return getJson<{ status: string; app?: string }>("/health/live");
}

export function fetchAuthMe(): Promise<AuthMe> {
  return getJson<AuthMe>("/api/v1/auth/me");
}

export function loginAuth(username: string, password: string): Promise<AuthMe> {
  return postJson<AuthMe>("/api/v1/auth/login", { username, password });
}

export function logoutAuth(): Promise<AuthMe> {
  return postJson<AuthMe>("/api/v1/auth/logout", {});
}

// ---- Phase O: TOTP 2FA (non-mandatory) ----

export interface TotpStatus {
  totp_enabled: boolean;
  recovery_codes_remaining: number;
}

export interface TotpSetup {
  totp_enabled: boolean;
  secret: string;
  otpauth_uri: string;
  issuer: string;
  account: string;
}

export interface TotpEnableResponse {
  totp_enabled: boolean;
  recovery_codes: string[];
  recovery_codes_count: number;
}

export function fetchTotpStatus(): Promise<TotpStatus> {
  return getJson<TotpStatus>("/api/v1/auth/2fa/status");
}

export function setupTotp(): Promise<TotpSetup> {
  return postJson<TotpSetup>("/api/v1/auth/2fa/setup", {});
}

export function enableTotp(code: string): Promise<TotpEnableResponse> {
  return postJson<TotpEnableResponse>("/api/v1/auth/2fa/enable", { code });
}

export function disableTotp(payload: {
  password?: string;
  code?: string;
}): Promise<{ totp_enabled: boolean }> {
  return postJson<{ totp_enabled: boolean }>("/api/v1/auth/2fa/disable", payload);
}

export function verifyLogin2fa(mfaChallengeToken: string, code: string): Promise<AuthMe> {
  return postJson<AuthMe>("/api/v1/auth/2fa/verify-login", {
    mfa_challenge_token: mfaChallengeToken,
    code,
  });
}

// ---- Phase O: passkey / WebAuthn ----

export interface PasskeyOptionsResponse {
  challenge_id: string;
  options: Record<string, unknown>;
}

export interface PasskeyInfo {
  id: number;
  device_name: string | null;
  transports: string[];
  sign_count: number;
  created_at: string;
  last_used_at: string | null;
}

export function fetchPasskeyRegisterOptions(): Promise<PasskeyOptionsResponse> {
  return postJson<PasskeyOptionsResponse>("/api/v1/auth/passkey/register/options", {});
}

export function verifyPasskeyRegistration(payload: {
  challenge_id: string;
  credential: unknown;
  device_name?: string;
}): Promise<PasskeyInfo> {
  return postJson<PasskeyInfo>("/api/v1/auth/passkey/register/verify", payload);
}

export function fetchPasskeyLoginOptions(username?: string): Promise<PasskeyOptionsResponse> {
  return postJson<PasskeyOptionsResponse>("/api/v1/auth/passkey/login/options", {
    username: username ?? null,
  });
}

export function verifyPasskeyLogin(payload: {
  challenge_id: string;
  credential: unknown;
}): Promise<AuthMe> {
  return postJson<AuthMe>("/api/v1/auth/passkey/login/verify", payload);
}

export function fetchPasskeys(): Promise<PasskeyInfo[]> {
  return getJson<PasskeyInfo[]>("/api/v1/auth/passkey/list");
}

export function deletePasskey(passkeyId: number): Promise<{ deleted: boolean; id: number }> {
  return deleteJson<{ deleted: boolean; id: number }>(`/api/v1/auth/passkey/${passkeyId}`);
}

// ---- Phase Q Stage 3: deterministic daily digest ----

export interface DigestSection {
  key: string;
  title: string;
  lines: string[];
}

export interface DigestMarketSnapshot {
  trade_date: string;
  market_trade_date: string | null;
  indices: Array<{ code: string; name: string; close: number | null; change_pct: number | null }>;
  breadth: { advancers: number; decliners: number; flat: number; total: number };
  top_movers: Array<{ code: string; name: string; close: number | null; change_pct: number | null }>;
  quality_alert_count: number;
  conflict_count: number;
}

export interface DigestPortfolioSnapshot {
  has_data: boolean;
  account_count: number;
  position_count: number;
  net_value: number;
  total_return: number;
  total_return_pct: number | null;
  cash: number;
  valuation_complete: boolean;
}

export interface DigestAlertSnapshot {
  unread_count: number;
  recent: Array<{
    id: number;
    rule_name: string;
    message: string;
    triggered_at: string;
    is_read: boolean;
  }>;
}

export interface DailyDigest {
  id: number;
  trade_date: string;
  title: string;
  summary: string;
  sections: DigestSection[];
  warnings: string[];
  market_snapshot: DigestMarketSnapshot;
  portfolio_snapshot: DigestPortfolioSnapshot;
  alert_snapshot: DigestAlertSnapshot;
  evidence_refs: Array<Record<string, unknown>>;
  data_source: string;
  generated_at: string;
}

export interface DailyDigestListResponse {
  items: DailyDigest[];
  total: number;
  limit: number;
  offset: number;
}

export function fetchDailyDigests(
  query: { limit?: number; offset?: number } = {},
): Promise<DailyDigestListResponse> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null) params.set(k, String(v));
  }
  const qs = params.toString();
  return getJson<DailyDigestListResponse>(`/api/v1/digest/list${qs ? `?${qs}` : ""}`);
}

export function fetchDailyDigest(tradeDate: string): Promise<DailyDigest> {
  return getJson<DailyDigest>(`/api/v1/digest/${encodeURIComponent(tradeDate)}`);
}

export function generateDailyDigest(tradeDate?: string): Promise<DailyDigest> {
  return postJson<DailyDigest>("/api/v1/digest/generate", tradeDate ? { trade_date: tradeDate } : {});
}

// ---- Phase S: Walk-Forward + Monte Carlo robustness ----

export interface WalkForwardPayload {
  security_id: number;
  strategy: BacktestStrategy;
  param_grid?: Record<string, number[]>;
  train_days?: number;
  test_days?: number;
  step_days?: number;
  initial_cash?: number;
  fee_rate?: number;
  slippage_bps?: number;
  sort_by?: GridSortBy;
  max_combinations?: number;
}

export interface WalkForwardWindow {
  window_index: number;
  train_start: string;
  train_end: string;
  test_start: string;
  test_end: string;
  best_params: Record<string, number>;
  in_sample_metrics: BacktestMetrics;
  oos_metrics: BacktestMetrics;
  oos_degradation_pct: number;
  is_candidates_evaluated: number;
  is_skipped_invalid: number;
}

export interface WalkForwardResponse {
  strategy: BacktestStrategy;
  train_days: number;
  test_days: number;
  step_days: number;
  sort_by: string;
  window_count: number;
  windows: WalkForwardWindow[];
  oos_equity_curve: Array<{ date: string; equity: number; window?: number }>;
  oos_metrics: {
    total_return_pct?: number;
    max_drawdown_pct?: number;
    sharpe_ratio?: number;
    final_equity?: number;
    bar_count?: number;
  };
  avg_is_return_pct: number;
  avg_oos_return_pct: number;
  avg_is_sharpe: number;
  avg_oos_sharpe: number;
  avg_degradation_pct: number;
  avg_degradation_rate_pct: number;
  market_rules: Record<string, unknown>;
  fee_model: Record<string, number>;
  risk_free_rate: number;
  notice: string;
}

export function runWalkForward(payload: WalkForwardPayload): Promise<WalkForwardResponse> {
  return postJson<WalkForwardResponse>("/api/v1/backtest/walk-forward", payload);
}

export interface MonteCarloPayload {
  run_id?: number;
  returns?: number[];
  equity_curve?: Array<{ date: string; equity: number }>;
  n_paths?: number;
  seed?: number;
  horizon?: number;
  initial_equity?: number;
}

export interface FanPoint {
  index: number;
  p5: number;
  p25: number;
  p50: number;
  p75: number;
  p95: number;
}

export interface MonteCarloResponse {
  n_paths: number;
  seed: number;
  sample_size: number;
  horizon: number;
  initial_equity: number;
  percentiles: number[];
  fan_curve: FanPoint[];
  terminal_percentiles: Record<string, number>;
  max_drawdown_percentiles: Record<string, number>;
  extreme_max_drawdown_pct: number;
  tail_survival_probability: number;
  loss_probability: number;
  source: string;
  run_id: number | null;
  notice: string;
}

export function runMonteCarlo(payload: MonteCarloPayload): Promise<MonteCarloResponse> {
  return postJson<MonteCarloResponse>("/api/v1/backtest/monte-carlo", payload);
}

// ---- Phase S: saved backtest comparison ----

export interface CompareCurvePoint {
  date: string;
  equity: number;
  value: number;
}

export interface BacktestCompareCurve {
  run_id: number;
  code: string;
  name: string;
  strategy_name: string;
  points: CompareCurvePoint[];
}

export interface BacktestCompareItem {
  id: number;
  code: string;
  name: string;
  label: string;
  strategy_name: string;
  params: Record<string, number>;
  start_date: string;
  end_date: string;
  initial_cash: number;
  metrics: BacktestMetrics & Record<string, number | null>;
  normalized_curve: CompareCurvePoint[];
}

export interface BacktestCompareMetric {
  key: string;
  label: string;
  unit: string;
  better: "higher" | "lower" | "none";
  values: Record<string, number | null>;
  best_run_id: number | null;
}

export interface BacktestCompareResponse {
  run_ids: number[];
  aligned_dates: string[];
  date_range: { start?: string | null; end?: string | null; points?: number };
  items: BacktestCompareItem[];
  curves: BacktestCompareCurve[];
  metric_matrix: BacktestCompareMetric[];
  best_by_metric: Record<string, number | null>;
  notice: string;
}

export function fetchBacktestComparison(ids: number[]): Promise<BacktestCompareResponse> {
  return getJson<BacktestCompareResponse>(
    `/api/v1/backtest/runs/compare?ids=${ids.map((id) => encodeURIComponent(String(id))).join(",")}`,
  );
}

// ---- Phase T: auto sync pipeline status + realtime quotes ----

export interface AutoSyncRunOut {
  id: number;
  job_name: string;
  trigger_type: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  records_added: number;
  records_updated: number;
  error_message: string | null;
  details_json: Record<string, unknown>;
}

export interface AutoSyncStatusResponse {
  enabled: boolean;
  timezone: string;
  cron: string;
  retry_max: number;
  next_run_at: string | null;
  scheduler_enabled: boolean;
  realtime_quotes_mode?: "disabled" | "direct" | "ingest" | string;
  last_status: string | null;
  total: number;
  history: AutoSyncRunOut[];
}

export interface AutoSyncTriggerResponse {
  message: string;
  status: string;
  run: AutoSyncRunOut | null;
}

export function fetchAutoSyncStatus(): Promise<AutoSyncStatusResponse> {
  return getJson<AutoSyncStatusResponse>("/api/v1/system/sync-status");
}

export function triggerAutoSyncRun(): Promise<AutoSyncTriggerResponse> {
  return postJson<AutoSyncTriggerResponse>("/api/v1/system/auto-sync/run", {});
}

export interface RealtimeQuoteOut {
  symbol: string;
  code: string;
  exchange: string;
  name: string | null;
  price: number;
  change_pct: number;
  volume: number;
  timestamp: string;
  source: string;
}

export interface QuotesLatestResponse {
  mode: "disabled" | "direct" | "ingest";
  count: number;
  items: RealtimeQuoteOut[];
  quotes: RealtimeQuoteOut[];
  as_of: string;
}

export function fetchLatestQuotes(symbols?: string[]): Promise<QuotesLatestResponse> {
  const qs = symbols && symbols.length > 0 ? `?symbols=${encodeURIComponent(symbols.join(","))}` : "";
  return getJson<QuotesLatestResponse>(`/api/v1/market/quotes/latest${qs}`);
}

// ---- Phase U Stage 2: Telegram notification channel ----

export interface NotificationStatusResponse {
  enabled: boolean;
  state: "disabled" | "ready" | "incomplete" | string;
  telegram_configured: boolean;
  token_configured: boolean;
  chat_id_configured: boolean;
  alert_cooldown_minutes: number;
  channel: string;
}

export interface NotificationTestResponse {
  sent: boolean;
  message: string;
}

export function fetchNotificationStatus(): Promise<NotificationStatusResponse> {
  return getJson<NotificationStatusResponse>("/api/v1/system/notification-status");
}

export function sendNotificationTest(): Promise<NotificationTestResponse> {
  return postJson<NotificationTestResponse>("/api/v1/system/notification-test", {});
}

// ---- Phase U Stage 3: active sessions + auth audit logs ----

export interface AuthSessionInfo {
  id: number;
  ip_address: string | null;
  user_agent: string;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface AuthSessionListResponse {
  items: AuthSessionInfo[];
  total: number;
  current_session_id: number | null;
}

export interface AuthAuditLog {
  id: number;
  event_type: string;
  ip_address: string | null;
  user_agent: string;
  created_at: string;
}

export interface AuthAuditLogListResponse {
  items: AuthAuditLog[];
  total: number;
  limit: number;
}

export function fetchAuthSessions(): Promise<AuthSessionListResponse> {
  return getJson<AuthSessionListResponse>("/api/v1/auth/sessions");
}

export function revokeAuthSession(
  sessionId: number,
): Promise<{ revoked: boolean; id: number; current: boolean }> {
  return deleteJson<{ revoked: boolean; id: number; current: boolean }>(
    `/api/v1/auth/sessions/${sessionId}`,
  );
}

export function revokeOtherAuthSessions(): Promise<{
  revoked_count: number;
  current_session_id: number | null;
}> {
  return postJson<{ revoked_count: number; current_session_id: number | null }>(
    "/api/v1/auth/sessions/revoke-others",
    {},
  );
}

export function fetchAuthAuditLogs(limit = 30): Promise<AuthAuditLogListResponse> {
  return getJson<AuthAuditLogListResponse>(`/api/v1/auth/audit-logs?limit=${limit}`);
}

// ---- Admin-only multi-user management ----

export interface ManagedUser {
  id: number;
  username: string;
  role: "admin" | "viewer" | string;
  is_active: boolean;
  totp_enabled: boolean;
  recovery_codes_remaining: number;
  passkey_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface ManagedUserListResponse {
  items: ManagedUser[];
  total: number;
}

export interface CreateUserPayload {
  username: string;
  password?: string;
  role?: "admin" | "viewer";
  is_active?: boolean;
}

export interface UpdateUserPayload {
  username?: string;
  password?: string;
  role?: "admin" | "viewer";
  is_active?: boolean;
}

export interface CreateUserResponse {
  user: ManagedUser;
  generated_password: string | null;
  notice: string;
}

export function fetchManagedUsers(): Promise<ManagedUserListResponse> {
  return getJson<ManagedUserListResponse>("/api/v1/auth/users");
}

export function createManagedUser(payload: CreateUserPayload): Promise<CreateUserResponse> {
  return postJson<CreateUserResponse>("/api/v1/auth/users", payload);
}

export function updateManagedUser(userId: number, payload: UpdateUserPayload): Promise<ManagedUser> {
  return patchJson<ManagedUser>(`/api/v1/auth/users/${userId}`, payload);
}

// ---- Phase V Stage 3: local database health check ----

export interface SystemDataHealthResponse {
  status: "healthy" | "attention" | string;
  stock_count: number;
  bar_count: number;
  earliest_trade_date: string | null;
  latest_trade_date: string | null;
  recent_window_days: number;
  missing_trading_days: number;
  missing_dates: string[];
  sync_success_rate_7d: number | null;
  sync_success_count_7d: number;
  sync_failed_count_7d: number;
  sync_skipped_count_7d: number;
  alert_hits_7d: number;
  reasons: string[];
  as_of: string;
  note: string;
}

export function fetchSystemDataHealth(): Promise<SystemDataHealthResponse> {
  return getJson<SystemDataHealthResponse>("/api/v1/system/data-health");
}

// ---- Phase U Stage 4: combine saved runs + parameter sensitivity heatmap ----

export interface CombineRunItem {
  run_id: number;
  weight: number;
}

export interface CombineComponent {
  run_id: number;
  code: string;
  name: string;
  strategy_name: string;
  params: Record<string, number>;
  start_date: string;
  end_date: string;
  weight: number;
  weight_pct: number;
  normalized_total_return_pct: number;
  normalized_annualized_return_pct: number;
  annualized_volatility_pct: number;
  sample_size: number;
}

export interface PortfolioCombineResponse {
  run_ids: number[];
  weights: Record<string, number>;
  aligned_dates: string[];
  date_range: { start: string; end: string; points: number };
  equity_curve: Array<{ date: string; equity: number; value?: number }>;
  metrics: {
    total_return_pct: number;
    annualized_return_pct: number;
    sharpe_ratio: number;
    calmar_ratio: number;
    max_drawdown_pct: number;
    annualized_volatility_pct: number;
    final_equity: number;
    initial_cash: number;
    bar_count: number;
    risk_free_rate: number;
  };
  components: CombineComponent[];
  correlation: {
    run_ids: number[];
    labels: string[];
    matrix: (number | null)[][];
    sample_size: number;
  };
  notice: string;
}

export function combineBacktestRuns(
  items: CombineRunItem[],
  riskFreeRate?: number,
): Promise<PortfolioCombineResponse> {
  return postJson<PortfolioCombineResponse>("/api/v1/backtest/portfolio-combine", {
    items,
    risk_free_rate: riskFreeRate,
  });
}

export type HeatmapMetric = "sharpe" | "annualized" | "max_drawdown";

export interface ParamHeatmapCell {
  x_index: number;
  y_index: number;
  x: number | string;
  y: number | string;
  params: Record<string, unknown>;
  valid: boolean;
  error: string | null;
  total_return_pct: number | null;
  annualized_return_pct: number | null;
  sharpe_ratio: number | null;
  calmar_ratio: number | null;
  max_drawdown_pct: number | null;
  trade_count: number | null;
}

export interface ParamHeatmapResponse {
  strategy: string;
  x_param: string;
  y_param: string;
  x_values: number[];
  y_values: number[];
  metric: HeatmapMetric;
  metric_key: "sharpe_ratio" | "annualized_return_pct" | "max_drawdown_pct";
  metric_label: string;
  higher_is_better: boolean;
  cells: ParamHeatmapCell[];
  evaluated_count: number;
  skipped_invalid: number;
  max_cells: number;
  best_cell: { x: number; y: number; value: number; params: Record<string, unknown> };
  plateau_analysis: {
    is_plateau: boolean;
    neighbor_count: number;
    neighbor_average: number | null;
    best_value: number;
    quality: "plateau" | "isolated_peak";
    note: string;
  };
  risk_free_rate: number;
  notice: string;
}

export interface ParamHeatmapRequest {
  security_id: number;
  strategy: BacktestStrategy;
  x_param: string;
  x_values: number[];
  y_param: string;
  y_values: number[];
  fixed_params?: Record<string, number>;
  metric?: HeatmapMetric;
  start_date?: string;
  end_date?: string;
  initial_cash?: number;
  fee_rate?: number;
  slippage_bps?: number;
  risk_free_rate?: number;
}

export function runParamHeatmap(payload: ParamHeatmapRequest): Promise<ParamHeatmapResponse> {
  return postJson<ParamHeatmapResponse>("/api/v1/backtest/param-heatmap", payload);
}

// ---- Phase U Stage 5: authenticated CSV export downloads ----

export async function downloadCsv(path: string, filename: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      credentials: "include",
      cache: "no-store",
    });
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
  const blob = await response.blob();
  if (typeof URL.createObjectURL !== "function" || typeof document === "undefined") return;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function exportLedgerCsv(accountId?: number): Promise<void> {
  const qs = accountId !== undefined ? `?account_id=${encodeURIComponent(String(accountId))}` : "";
  return downloadCsv(`/api/v1/export/ledger.csv${qs}`, "ledger.csv");
}

export function exportWatchlistCsv(): Promise<void> {
  return downloadCsv("/api/v1/export/watchlist.csv", "watchlist.csv");
}

export function exportBacktestCsv(runId: number): Promise<void> {
  return downloadCsv(
    `/api/v1/export/backtest/${encodeURIComponent(String(runId))}.csv`,
    `backtest_${runId}.csv`,
  );
}

// ---- Phase W: per-symbol analytics snapshots ----

export interface SymbolAnalyticsMetrics {
  symbol: string;
  as_of_date: string | null;
  bar_count: number;
  last_close: number | null;
  annualized_volatility_pct: number | null;
  beta: number | null;
  sharpe_ratio: number | null;
  max_drawdown_pct: number | null;
  ma_alignment: string | null;
  ma5: number | null;
  ma10: number | null;
  ma20: number | null;
  ma60: number | null;
  rsi_14: number | null;
  bollinger_position: number | null;
  trend_score: number | null;
}

export interface SymbolAnalyticsSnapshot {
  id: number;
  symbol: string;
  as_of_date: string;
  metrics_json: SymbolAnalyticsMetrics;
  data_source: string;
  benchmark_symbol?: string | null;
  alpha_annualized?: number | null;
  correlation_to_benchmark?: number | null;
  benchmark_window_days?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
  notice?: string | null;
}

export interface SymbolAnalyticsHistoryResponse {
  symbol: string;
  items: SymbolAnalyticsSnapshot[];
  total: number;
  limit: number;
  notice?: string | null;
}

export function saveSymbolAnalyticsSnapshot(
  symbol: string | number,
  benchmarkSymbol?: string,
): Promise<SymbolAnalyticsSnapshot> {
  const qs = benchmarkSymbol ? `?benchmark_symbol=${encodeURIComponent(benchmarkSymbol)}` : "";
  return postJson<SymbolAnalyticsSnapshot>(
    `/api/v1/research/${encodeURIComponent(String(symbol))}/analytics/snapshot${qs}`,
    {},
  );
}

export function fetchSymbolAnalyticsHistory(
  symbol: string | number,
  limit = 30,
  order: "asc" | "desc" = "desc",
): Promise<SymbolAnalyticsHistoryResponse> {
  return getJson<SymbolAnalyticsHistoryResponse>(
    `/api/v1/research/${encodeURIComponent(String(symbol))}/analytics/history?limit=${limit}&order=${order}`,
  );
}

// ---- Phase X: multi-strategy comparison on a single symbol ----

export interface CompareStrategyRow {
  strategy: BacktestStrategy;
  label: string;
  params: Record<string, number>;
  execution_model: string;
  caveat: string;
  status: "ok" | "insufficient_data";
  metrics: BacktestMetrics;
  equity_curve: EquityPoint[];
  trades: SimulatedTrade[];
}

export interface CompareStrategiesResponse {
  security_id: number;
  code: string | null;
  name: string | null;
  rows: CompareStrategyRow[];
  best_sharpe: string | null;
  lowest_drawdown: string | null;
  best_sharpe_strategy: string | null;
  lowest_drawdown_strategy: string | null;
  execution_model: string;
  risk_free_rate: number;
  notice: string;
}

export interface CompareStrategiesPayload {
  security_id?: number;
  symbol?: number;
  start_date?: string;
  end_date?: string;
  initial_cash?: number;
  initial_capital?: number;
  fee_rate?: number;
  fee_bps?: number;
  slippage_bps?: number;
  execution_mode?: "stateless_target_weight" | "stateful_event" | "stateless" | "stateful";
}

export function compareStrategies(
  payload: CompareStrategiesPayload,
): Promise<CompareStrategiesResponse> {
  return postJson<CompareStrategiesResponse>("/api/v1/backtest/compare-strategies", payload);
}

export async function exportCompareStrategiesCsv(
  payload: CompareStrategiesPayload,
): Promise<void> {
  const response = await fetch(`${API_BASE}/api/v1/backtest/compare-strategies/export.csv`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let code = "export_failed";
    let message = `HTTP ${response.status}`;
    try {
      const data = await response.json();
      code = data?.detail?.error?.code ?? code;
      message = data?.detail?.error?.message ?? message;
    } catch {
      /* ignore */
    }
    throw new ApiError(message, code, response.status);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "compare_strategies.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// ---- Phase X Stage 5: multi-strategy weight mixer + correlation matrix ----

export interface PortfolioMixItem {
  strategy: string;
  label?: string;
  weight: number;
  returns?: number[];
  run_id?: number;
}

export interface PortfolioMixRequest {
  items: PortfolioMixItem[];
  risk_free_rate?: number;
}

export interface PortfolioMixResponse {
  weights: Record<string, number>;
  total_return_pct: number;
  annualized_return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  bar_count: number;
  equity_curve: number[];
  correlation_matrix: Record<string, Record<string, number | null>>;
  correlation_labels: string[];
  risk_free_rate: number;
  notice: string;
}

export function mixPortfolioStrategies(
  payload: PortfolioMixRequest,
): Promise<PortfolioMixResponse> {
  return postJson<PortfolioMixResponse>("/api/v1/backtest/portfolio-mix", payload);
}




// ---- Phase Y Stage 1: stateful execution fills CSV export ----

export async function exportExecutionFillsCsv(
  payload: BacktestRunCreatePayload,
): Promise<void> {
  const response = await fetch(`${API_BASE}/api/v1/backtest/runs/execution-fills.csv`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let code = "export_failed";
    let message = `HTTP ${response.status}`;
    try {
      const data = await response.json();
      code = data?.detail?.error?.code ?? code;
      message = data?.detail?.error?.message ?? message;
    } catch {
      /* ignore */
    }
    throw new ApiError(message, code, response.status);
  }
  const blob = await response.blob();
  if (typeof URL.createObjectURL !== "function" || typeof document === "undefined") return;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "execution_fills.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}


// ---- Phase Y Stage 2: system diagnostics ----

export interface TableCount {
  table: string;
  row_count: number;
}

export interface SyncHealth {
  window: string;
  total_runs: number;
  success_runs: number;
  success_rate_pct: number | null;
  avg_duration_ms: number | null;
  last_failure_message: string | null;
  last_failure_at: string | null;
}

export interface RuntimeEvent {
  id: number;
  event_type: string;
  severity: string;
  source: string;
  message: string;
  payload: Record<string, unknown>;
  created_at: string | null;
}

export interface DiagnosticsSummary {
  alembic_revision: string | null;
  db_latency_ms: number | null;
  db_reachable: boolean;
  table_counts: TableCount[];
  sync_24h: SyncHealth;
  sync_7d: SyncHealth;
  cooldown_backend: string;
  active_cooldown_keys: number;
  recent_events: RuntimeEvent[];
  recent_event_count: number;
  notice: string;
}

export interface DiagnosticsCleanupResponse {
  status?: string;
  expired_cooldowns_removed: number;
  old_events_removed: number;
  retention_days: number;
  reason?: string | null;
  notice: string;
}

export function fetchDiagnosticsSummary(params?: {
  severity?: string;
  source?: string;
  limit?: number;
  force_refresh?: boolean;
}): Promise<DiagnosticsSummary> {
  const query = new URLSearchParams();
  if (params?.severity) query.set("severity", params.severity);
  if (params?.source) query.set("source", params.source);
  if (params?.limit) query.set("limit", String(params.limit));
  if (params?.force_refresh) query.set("force_refresh", "true");
  const qs = query.toString();
  return getJson<DiagnosticsSummary>(
    `/api/v1/system/diagnostics/summary${qs ? `?${qs}` : ""}`,
  );
}

export interface DiagnosticEventItem {
  id: number;
  event_type: string;
  severity: string;
  source: string;
  message: string;
  payload: Record<string, unknown>;
  created_at: string | null;
}

export interface DiagnosticEventsResponse {
  items: DiagnosticEventItem[];
  total: number;
  limit: number;
  offset: number;
  next_offset: number | null;
  severity: string | null;
  source: string | null;
  event_type: string | null;
  notice: string;
}

export interface DiagnosticJobItem {
  id: number;
  job_name: string;
  trigger_type: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  records_added: number;
  records_updated: number;
  error_message: string | null;
}

export interface DiagnosticJobsResponse {
  items: DiagnosticJobItem[];
  total: number;
  limit: number;
  offset: number;
  job_name: string | null;
  status: string | null;
  notice: string;
}

export function fetchDiagnosticEvents(params?: {
  severity?: string;
  source?: string;
  event_type?: string;
  limit?: number;
  offset?: number;
}): Promise<DiagnosticEventsResponse> {
  const query = new URLSearchParams();
  if (params?.severity) query.set("severity", params.severity);
  if (params?.source) query.set("source", params.source);
  if (params?.event_type) query.set("event_type", params.event_type);
  if (params?.limit) query.set("limit", String(params.limit));
  if (params?.offset) query.set("offset", String(params.offset));
  const qs = query.toString();
  return getJson<DiagnosticEventsResponse>(`/api/v1/system/diagnostics/events${qs ? `?${qs}` : ""}`);
}

export function fetchDiagnosticJobs(params?: {
  job_name?: string;
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<DiagnosticJobsResponse> {
  const query = new URLSearchParams();
  if (params?.job_name) query.set("job_name", params.job_name);
  if (params?.status) query.set("status", params.status);
  if (params?.limit) query.set("limit", String(params.limit));
  if (params?.offset) query.set("offset", String(params.offset));
  const qs = query.toString();
  return getJson<DiagnosticJobsResponse>(`/api/v1/system/diagnostics/jobs${qs ? `?${qs}` : ""}`);
}

export function cleanupDiagnostics(
  retentionDays = 30,
  dryRun = false,
): Promise<DiagnosticsCleanupResponse> {
  return postJson<DiagnosticsCleanupResponse>(
    `/api/v1/system/diagnostics/cleanup?retention_days=${retentionDays}&dry_run=${dryRun}`,
    {},
  );
}


// ---- Phase Y Stage 3: stress test ----

export interface StressMetrics {
  total_return_pct: number | null;
  annualized_return_pct: number | null;
  sharpe_ratio: number | null;
  max_drawdown_pct: number | null;
  var_95: number | null;
  cvar_95: number | null;
}

export interface StressScenario {
  scenario: string;
  label: string;
  before: StressMetrics;
  after: StressMetrics;
  equity_curve: number[];
}

export interface StressDrawdown {
  start_date: string;
  trough_date: string;
  recovery_date: string | null;
  depth_pct: number;
  duration_days: number;
  recovery_days: number | null;
  recovered: boolean;
}

export interface StressTestResponse {
  security_id: number;
  code: string;
  name: string;
  scenarios: StressScenario[];
  rolling: Array<{
    index: number;
    rolling_volatility_pct: number;
    rolling_sharpe: number;
    rolling_max_drawdown_pct: number;
  }>;
  top_drawdowns: StressDrawdown[];
  window: number;
  notice: string;
}

export function runRiskStressTest(payload: {
  security_id: number;
  window?: number;
  scenarios?: string[];
}): Promise<StressTestResponse> {
  return postJson<StressTestResponse>("/api/v1/research/risk/stress-test", payload);
}


// ---- Phase Y Stage 4: data-quality audit ----

export interface DataQualityIssue {
  code: string;
  severity: string;
  trade_date: string;
  message: string;
  fix_code: string;
  detail: Record<string, unknown>;
}

export interface DataQualityReport {
  symbol: string;
  security_id: number | null;
  code: string | null;
  name: string | null;
  bar_count: number;
  issue_count: number;
  issues: DataQualityIssue[];
  by_severity: Record<string, number>;
  by_code: Record<string, number>;
}

export interface DataQualityAuditResponse {
  audited_symbols: number;
  total_issues: number;
  by_severity: Record<string, number>;
  by_code: Record<string, number>;
  summary_counts?: Record<string, number>;
  reports: DataQualityReport[];
  generated_at: string | null;
  notice: string;
}

export interface BatchStressRow {
  security_id: number;
  code: string;
  name: string;
  scenarios: Array<{
    scenario: string;
    label: string;
    after: StressMetrics;
  }>;
}

export interface BatchStressResponse {
  requested: number;
  succeeded: number;
  failed: number;
  rows: BatchStressRow[];
  errors: Array<{ security_id: number; error: string }>;
  notice: string;
}

export function runBatchStressTest(payload: {
  symbols: number[];
  scenario?: string[];
}): Promise<BatchStressResponse> {
  return postJson<BatchStressResponse>("/api/v1/research/risk/stress-test/batch", payload);
}

export function downloadDataQualityAuditCsv(): Promise<void> {
  return downloadCsv("/api/v1/research/data-quality/audit/latest/export.csv", "data_quality_audit.csv");
}

export function runDataQualityAudit(payload: {
  security_ids?: number[];
  limit?: number;
  persist?: boolean;
}): Promise<DataQualityAuditResponse> {
  return postJson<DataQualityAuditResponse>("/api/v1/research/data-quality/audit", payload);
}

export function fetchLatestDataQualityAudit(): Promise<DataQualityAuditResponse> {
  return getJson<DataQualityAuditResponse>("/api/v1/research/data-quality/audit/latest");
}


// ---- F02: analytics leaderboard & portfolio-mix CSV export ----

export interface AnalyticsLeaderboardRow {
  symbol: string;
  security_id: number | null;
  code: string | null;
  name: string | null;
  as_of_date: string;
  trend_score: number | null;
  sharpe_ratio: number | null;
  annualized_volatility_pct: number | null;
  max_drawdown_pct: number | null;
  beta: number | null;
  alpha_annualized: number | null;
  correlation_to_benchmark: number | null;
  benchmark_symbol: string | null;
  data_source: string | null;
}

export interface AnalyticsLeaderboardResponse {
  sort_by: string;
  order: "asc" | "desc";
  tag: string | null;
  limit: number;
  total: number;
  items: AnalyticsLeaderboardRow[];
  notice: string | null;
}

export function fetchAnalyticsLeaderboard(params?: {
  sort_by?: string;
  order?: "asc" | "desc";
  tag?: string;
  limit?: number;
}): Promise<AnalyticsLeaderboardResponse> {
  const query = new URLSearchParams();
  if (params?.sort_by) query.set("sort_by", params.sort_by);
  if (params?.order) query.set("order", params.order);
  if (params?.tag) query.set("tag", params.tag);
  if (params?.limit) query.set("limit", String(params.limit));
  const qs = query.toString();
  return getJson<AnalyticsLeaderboardResponse>(
    `/api/v1/research/analytics/leaderboard${qs ? `?${qs}` : ""}`,
  );
}

export async function exportPortfolioMixCsv(payload: PortfolioMixRequest): Promise<void> {
  const response = await fetch(`${API_BASE}/api/v1/backtest/portfolio-mix/export.csv`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let code = "export_failed";
    let message = `HTTP ${response.status}`;
    try {
      const data = await response.json();
      code = data?.detail?.error?.code ?? code;
      message = data?.detail?.error?.message ?? message;
    } catch {
      /* ignore */
    }
    throw new ApiError(message, code, response.status);
  }
  const blob = await response.blob();
  if (typeof URL.createObjectURL !== "function" || typeof document === "undefined") return;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "portfolio_mix_report.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}


// ---- F05: single-symbol analytics snapshot diff ----

export interface AnalyticsSnapshotDiffResponse {
  symbol: string;
  has_diff: boolean;
  from_date: string | null;
  to_date: string | null;
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  delta: Record<string, number | null>;
  notice: string;
}

export function fetchAnalyticsSnapshotDiff(
  symbol: string | number,
): Promise<AnalyticsSnapshotDiffResponse> {
  return getJson<AnalyticsSnapshotDiffResponse>(
    `/api/v1/research/${encodeURIComponent(String(symbol))}/analytics/diff`,
  );
}


// ---- F05: parameter heatmap CSV export ----

export interface HeatmapExportPayload {
  security_id: number;
  strategy: BacktestStrategy;
  x_param: string;
  x_values: number[];
  y_param: string;
  y_values: number[];
  metric?: HeatmapMetric;
}

export async function exportHeatmapCsv(payload: HeatmapExportPayload): Promise<void> {
  await exportPostCsv("/api/v1/backtest/heatmap/export.csv", payload, "heatmap_export.csv");
}

async function exportPostCsv(path: string, payload: unknown, filename: string): Promise<void> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let code = "export_failed";
    let message = `HTTP ${response.status}`;
    try {
      const data = await response.json();
      code = data?.error?.code ?? data?.detail?.error?.code ?? code;
      message = data?.error?.message ?? data?.detail?.error?.message ?? message;
    } catch {
      /* ignore */
    }
    throw new ApiError(message, code, response.status);
  }
  const blob = await response.blob();
  if (typeof URL.createObjectURL !== "function" || typeof document === "undefined") return;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}


// ---- U04: redacted runtime config self-check ----

export interface RuntimeConfig {
  app_version: string;
  auth_required: boolean;
  auto_sync_enabled: boolean;
  auto_sync_quality_audit_enabled: boolean;
  watchlist_digest_telegram_enabled: boolean;
  realtime_quotes_mode: string;
  alert_cooldown_backend: string;
  request_log_slow_ms: number;
  rate_limit_enabled: boolean;
}

export function fetchRuntimeConfig(): Promise<RuntimeConfig> {
  return getJson<RuntimeConfig>("/api/v1/system/diagnostics/config");
}


// ---- F04: read-only alert dry-run preview ----

export interface AlertDryRunItem {
  rule_id: number;
  rule_name: string;
  security_id: number | null;
  code: string | null;
  name: string | null;
  current_price: number | null;
  in_cooldown: boolean;
  message: string;
  business_time: string;
}

export interface AlertDryRunResponse {
  scanned_symbols: number;
  rules_scanned: number;
  would_trigger: number;
  cooling_down: number;
  items: AlertDryRunItem[];
  notice: string;
}

export function runAlertDryRun(payload: {
  symbols?: number[];
  tag?: string;
}): Promise<AlertDryRunResponse> {
  return postJson<AlertDryRunResponse>("/api/v1/research/alerts/dry-run", payload);
}



// ---- F06: leaderboard CSV export + latest 5-strategy signal summary ----

export function exportAnalyticsLeaderboardCsv(params?: {
  sort_by?: string;
  order?: "asc" | "desc";
  tag?: string;
  limit?: number;
}): Promise<void> {
  const query = new URLSearchParams();
  if (params?.sort_by) query.set("sort_by", params.sort_by);
  if (params?.order) query.set("order", params.order);
  if (params?.tag) query.set("tag", params.tag);
  if (params?.limit) query.set("limit", String(params.limit));
  const qs = query.toString();
  return downloadCsv(
    `/api/v1/research/analytics/leaderboard/export.csv${qs ? `?${qs}` : ""}`,
    "analytics_leaderboard.csv",
  );
}

export interface StrategySignalItem {
  strategy: BacktestStrategy;
  label: string;
  status: "long" | "flat" | "insufficient_data";
  target_exposure: number | null;
  description: string;
  required_bars: number;
  available_bars: number;
}

export interface LatestSignalsResponse {
  symbol: string;
  code: string | null;
  name: string | null;
  as_of_date: string | null;
  data_source: string | null;
  items: StrategySignalItem[];
  notice: string;
}

export function fetchLatestSignals(symbol: string | number): Promise<LatestSignalsResponse> {
  return getJson<LatestSignalsResponse>(
    `/api/v1/research/${encodeURIComponent(String(symbol))}/signals/latest`,
  );
}



// ---- U07 / F07: multi-symbol 5-strategy signal matrix ----

export interface SignalMatrixPayload {
  symbols?: number[];
  tag?: string;
  execution_mode?: "stateless" | "stateful_event";
}

export interface SignalMatrixResponse {
  execution_mode: string;
  items: {
    symbol: string;
    code: string | null;
    name: string | null;
    as_of_date: string | null;
    signals: StrategySignalItem[];
    long_count: number;
    flat_count: number;
    insufficient_count: number;
  }[];
  total_symbols: number;
  total_long: number;
  total_flat: number;
  total_insufficient: number;
  notice: string;
}

export function fetchSignalMatrix(payload: SignalMatrixPayload): Promise<SignalMatrixResponse> {
  return postJson<SignalMatrixResponse>("/api/v1/research/signals/matrix", payload);
}

export async function exportSignalMatrixCsv(payload: SignalMatrixPayload): Promise<void> {
  await exportPostCsv("/api/v1/research/signals/matrix/export.csv", payload, "signal_matrix.csv");
}



// ---- U08 / F09: multi-symbol return correlation matrix ----

export interface CorrelationMatrixPayload {
  symbols: number[];
  lookback_days?: 60 | 120 | 250 | number;
}

export interface CorrelationPairSummary {
  a: string;
  b: string;
  correlation: number;
}

export interface CorrelationMatrixResponse {
  symbols: string[];
  security_ids: number[];
  matrix: (number | null)[][];
  summary: {
    avg_pairwise_corr: number | null;
    max_pair: CorrelationPairSummary | null;
    min_pair: CorrelationPairSummary | null;
    overlap_days: number;
  };
  overlap_days: number;
  lookback_days: number;
  notice: string;
}

export function fetchCorrelationMatrix(
  payload: CorrelationMatrixPayload,
): Promise<CorrelationMatrixResponse> {
  return postJson<CorrelationMatrixResponse>("/api/v1/research/correlation/matrix", payload);
}

export async function exportCorrelationMatrixCsv(
  payload: CorrelationMatrixPayload,
): Promise<void> {
  await exportPostCsv(
    "/api/v1/research/correlation/matrix/export.csv",
    payload,
    "correlation_matrix.csv",
  );
}

// ---- U08 / F10: multi-strategy weighted blend ----

export interface BlendStrategiesPayload {
  symbol: number;
  weights: Record<string, number>;
  execution_mode?: "stateless_target_weight" | "stateful_event";
  start_date?: string;
  end_date?: string;
  initial_capital?: number;
  fee_bps?: number;
}

export interface BlendStrategiesResponse {
  symbol: number;
  execution_model: string;
  normalized_weights: Record<string, number>;
  blended_metrics: {
    total_return_pct: number;
    annualized_return_pct: number;
    sharpe_ratio: number;
    max_drawdown_pct: number;
    final_equity: number;
    bar_count: number;
  };
  dates: string[];
  blended_curve: number[];
  strategy_curves: Record<string, number[]>;
  degraded_strategies: string[];
  notice: string;
}

export function runBlendStrategies(
  payload: BlendStrategiesPayload,
): Promise<BlendStrategiesResponse> {
  return postJson<BlendStrategiesResponse>("/api/v1/backtest/blend-strategies", payload);
}



// ---- U09 / F11-F12: Markdown report export & blend risk attribution ----

export interface ReportExportPayload {
  symbol?: number;
  security_id?: number;
  start_date?: string;
  end_date?: string;
  execution_mode?: "stateless_target_weight" | "stateful_event";
  weights?: Record<string, number>;
}

export async function exportBacktestReportMd(payload: ReportExportPayload): Promise<void> {
  const response = await fetch(`${API_BASE}/api/v1/backtest/report/export.md`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    let code = "export_failed";
    let message = `HTTP ${response.status}`;
    try {
      const data = await response.json();
      code = data?.detail?.error?.code ?? code;
      message = data?.detail?.error?.message ?? message;
    } catch {
      /* ignore */
    }
    throw new ApiError(message, code, response.status);
  }
  const blob = await response.blob();
  if (typeof URL.createObjectURL !== "function" || typeof document === "undefined") return;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "backtest_report.md";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export interface BlendAttributionResponse {
  symbol: number;
  execution_model: string;
  dates: string[];
  top_drawdowns: {
    start_date: string;
    trough_date: string;
    recovery_date: string | null;
    depth_pct: number;
    duration_days: number;
    recovery_days: number;
    status: string;
  }[];
  monthly: {
    years: number[];
    months: number[];
    matrix: (number | null)[][];
    items: { year: number; month: number; return_pct: number }[];
  };
  contributions: {
    strategy: string;
    weight: number;
    weight_pct: number;
    strategy_return_pct: number;
    contribution_pct: number;
  }[];
  blended_total_return_pct: number;
  total_contribution_pct: number;
  notice: string;
}

export function fetchBlendAttribution(
  payload: BlendStrategiesPayload,
): Promise<BlendAttributionResponse> {
  return postJson<BlendAttributionResponse>(
    "/api/v1/backtest/blend-strategies/attribution",
    payload,
  );
}




// ---- U11 / F16-F18: portfolio studio ----

export interface PortfolioStudioPayload {
  symbols: number[];
  start_date?: string;
  end_date?: string;
  rebalance_freq?: "daily" | "weekly" | "monthly" | "quarterly" | "buy_and_hold";
  allocation_method?: "equal_weight" | "inverse_vol" | "min_variance" | "custom_weights" | "erc";
  lookback_days?: number;
  max_weight?: number;
  initial_capital?: number;
  fee_bps?: number;
  slippage_bps?: number;
  custom_weights?: Record<string, number>;
  shrinkage?: number;
  train_days?: number;
  test_days?: number;
  weights?: Record<string, number>;
}

export interface PortfolioStudioMetrics {
  total_return_pct: number;
  annualized_return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  annualized_volatility_pct: number;
  final_equity: number;
  bar_count: number;
}

export interface PortfolioStudioBacktestResponse {
  dates: string[];
  symbols: string[];
  portfolio_curve: number[];
  benchmark_equal_weight_curve: number[];
  asset_curves: number[][];
  metrics: PortfolioStudioMetrics;
  benchmark_metrics: PortfolioStudioMetrics;
  excess_return: number;
  drawdowns: { start_date: string; trough_date: string; recovery_date: string | null; depth_pct: number }[];
  total_turnover: number;
  avg_rebalance_turnover: number;
  total_cost_pct: number;
  rebalance_count: number;
  rebalance_events: {
    date: string;
    pre_weights: Record<string, number>;
    target_weights: Record<string, number>;
    turnover: number;
    cost_pct: number;
  }[];
  notice: string;
}

export interface PortfolioStudioWalkForwardResponse {
  has_walk_forward: boolean;
  reason: string | null;
  folds: {
    fold_index: number;
    train_range: { start: string; end: string };
    test_range: { start: string; end: string };
    weights: Record<string, number>;
    oos_return: number;
    benchmark_return: number;
    excess_return: number;
    oos_sharpe: number;
    oos_max_drawdown: number;
    weight_turnover_from_prev: number;
  }[];
  oos_dates: string[];
  oos_curve: number[];
  oos_benchmark_curve: number[];
  oos_metrics: PortfolioStudioMetrics;
  oos_benchmark_metrics: PortfolioStudioMetrics;
  stability: {
    win_rate_vs_benchmark?: number;
    avg_fold_turnover?: number;
    weight_std_by_asset?: Record<string, number>;
  };
  notice?: string;
}

export interface PortfolioStudioStressResponse {
  scenarios: {
    scenario: string;
    label: string;
    estimated_return_pct: number | null;
    var_95_daily_pct: number | null;
    spike_var_95_daily_pct?: number | null;
    annualized_vol_pct?: number;
    spike_annualized_vol_pct?: number;
    vol_change_pct?: number;
    period?: { start: string | null; end: string | null };
  }[];
  weights: Record<string, number>;
  note: string;
}

export function postPortfolioBacktest(payload: PortfolioStudioPayload): Promise<PortfolioStudioBacktestResponse> {
  return postJson<PortfolioStudioBacktestResponse>("/api/v1/portfolio/backtest", payload);
}

export function postPortfolioWalkForward(
  payload: PortfolioStudioPayload,
): Promise<PortfolioStudioWalkForwardResponse> {
  return postJson<PortfolioStudioWalkForwardResponse>("/api/v1/portfolio/walk-forward", payload);
}

export function postPortfolioStressTest(payload: PortfolioStudioPayload): Promise<PortfolioStudioStressResponse> {
  return postJson<PortfolioStudioStressResponse>("/api/v1/portfolio/stress-test", payload);
}

export async function exportPortfolioReportMd(payload: PortfolioStudioPayload): Promise<void> {
  await exportPostCsv("/api/v1/portfolio/report/export.md", payload, "portfolio_report.md");
}

export async function exportPortfolioRebalanceCsv(
  payload: PortfolioStudioPayload,
): Promise<void> {
  await exportPostCsv("/api/v1/portfolio/rebalance/export.csv", payload, "portfolio_rebalance_ledger.csv");
}

// ---- U12 / F19-F20: rebalance trade plan ----

export interface RebalancePositionInput {
  symbol: string;
  shares: number;
}

export interface RebalancePlanPayload extends PortfolioStudioPayload {
  positions: RebalancePositionInput[];
  cash_balance: number;
  drift_threshold?: number;
  min_trade_amount?: number;
  lot_size?: number;
  target_weights?: Record<string, number>;
  include_risk_comparison?: boolean;
}

export interface RebalanceOrder {
  symbol: string;
  side: "BUY" | "SELL" | "HOLD";
  shares: number;
  trade_shares: number;
  price: number;
  current_value: number;
  current_weight: number;
  target_value: number;
  target_weight: number;
  drift_pct: number;
  estimated_amount: number;
  fee: number;
  slippage_cost: number;
  total_cost: number;
  reason: string;
}

export interface RebalancePlanResponse {
  orders: RebalanceOrder[];
  summary: {
    total_buy_amount: number;
    total_sell_amount: number;
    total_estimated_cost: number;
    total_turnover: number;
    cash_before: number;
    projected_cash: number;
    total_equity_before: number;
    total_equity_after: number;
    order_count: number;
  };
  risk_comparison?: {
    annualized_vol_before_pct: number;
    annualized_vol_after_pct: number;
    change_pct: number;
  };
  notice: string;
}

export function postRebalancePlan(payload: RebalancePlanPayload): Promise<RebalancePlanResponse> {
  return postJson<RebalancePlanResponse>("/api/v1/portfolio/rebalance/plan", payload);
}

export async function exportRebalancePlanCsv(payload: RebalancePlanPayload): Promise<void> {
  await exportPostCsv("/api/v1/portfolio/rebalance/plan/export.csv", payload, "rebalance_trade_plan.csv");
}


// ---- U10 / A10-F15: interactive factor lab ----

export const FACTOR_ENGINE_NAMES = [
  "trend_score",
  "sharpe",
  "annualized_volatility",
  "max_drawdown",
  "alpha",
  "signal_confluence",
] as const;

export type FactorEngineName = (typeof FACTOR_ENGINE_NAMES)[number];
export type FactorEngineWeights = Record<FactorEngineName, number>;

export const FACTOR_ENGINE_LABELS: Record<FactorEngineName, string> = {
  trend_score: "趋势评分",
  sharpe: "夏普比率",
  annualized_volatility: "年化波动率(低优)",
  max_drawdown: "最大回撤(低优)",
  alpha: "年化 Alpha",
  signal_confluence: "5策略共振",
};

export interface FactorPayload {
  symbols?: number[];
  tag?: string;
  weights: Partial<FactorEngineWeights>;
  normalization?: "zscore" | "minmax";
  filters?: Record<string, number>;
}

export interface FactorBreakdownItem {
  raw: number | null;
  score: number | null;
  weight: number;
}

export interface FactorScorecardRow {
  symbol: string;
  code: string | null;
  name: string | null;
  rank: number | null;
  total_score: number;
  passed_filters: boolean;
  rsi: number | null;
  factor_breakdown: Record<string, FactorBreakdownItem>;
}

export interface FactorScorecardResponse {
  scored_rows: FactorScorecardRow[];
  filtered_out_count: number;
  factor_coverage: Record<string, number>;
  weights: Record<string, number>;
  normalization: string;
  filters: Record<string, number>;
  notice: string;
}

export interface FactorValidationResponse {
  has_validation: boolean;
  reason: string | null;
  total_symbols: number;
  groups: {
    group: string;
    count: number;
    symbols: string[];
    avg_return_pct: number | null;
    avg_sharpe: number | null;
    avg_drawdown_pct: number | null;
  }[];
  top_vs_bottom_spread_pct: number | null;
  notice: string;
}

export function scoreFactorScorecard(payload: FactorPayload): Promise<FactorScorecardResponse> {
  return postJson<FactorScorecardResponse>("/api/v1/research/factors/score", payload);
}

export function validateFactorScorecard(payload: FactorPayload): Promise<FactorValidationResponse> {
  return postJson<FactorValidationResponse>("/api/v1/research/factors/validate", payload);
}

export async function exportFactorScorecardCsv(payload: FactorPayload): Promise<void> {
  await exportPostCsv("/api/v1/research/factors/export.csv", payload, "factor_scorecard.csv");
}



// ---- U13 / A13-F21: market regime analysis ----

export type MarketRegime =
  | "bull_low_vol"
  | "bull_high_vol"
  | "bear_low_vol"
  | "bear_high_vol";

export interface RegimeSegment {
  regime: MarketRegime;
  start: string;
  end: string;
  days: number;
}

export interface RegimeAttribution {
  days: number;
  share_pct: number;
  cumulative_return_pct: number;
  annualized_return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
}

export interface RegimeAnalyzeResponse {
  has_regime: boolean;
  reason: string | null;
  dates?: string[];
  segments: RegimeSegment[];
  current_regime: MarketRegime | null;
  counts?: Record<string, number>;
  attribution_by_regime?: Record<string, RegimeAttribution>;
  defensive_comparison?: {
    high_vol_cash_ratio: number;
    raw_metrics: { total_return_pct: number; max_drawdown_pct: number; sharpe_ratio: number };
    defensive_metrics: { total_return_pct: number; max_drawdown_pct: number; sharpe_ratio: number };
    max_drawdown_improvement_pct: number;
    return_delta_pct: number;
  };
  notice: string;
}

// ---- U14 / F22: correlation matrix & risk parity ----

export interface CorrelationRiskResponse {
  window: number;
  symbols: string[];
  allocation_method: string;
  correlation_matrix: number[][];
  weights: Record<string, number>;
  risk_contributions: {
    symbol: string;
    weight: number;
    mrc: number;
    rc: number;
    rc_pct: number;
  }[];
  portfolio_volatility: number;
  diversification_ratio: number;
  notice: string;
}

export function postCorrelationRisk(
  payload: PortfolioStudioPayload & { window?: 30 | 60 | 120 | 250 },
): Promise<CorrelationRiskResponse> {
  return postJson<CorrelationRiskResponse>("/api/v1/portfolio/correlation-risk", payload);
}

export function postRegimeAnalyze(
  payload: PortfolioStudioPayload & { trend_window?: number; vol_window?: number; high_vol_cash_ratio?: number },
): Promise<RegimeAnalyzeResponse> {
  return postJson<RegimeAnalyzeResponse>("/api/v1/research/regime/analyze", payload);
}



// ---- U15 / A15-F23: multi-channel notification center ----

export interface NotificationChannelStatus {
  channel: string;
  enabled: boolean;
  configured: boolean;
}

export interface DeliveryResultOut {
  channel: string;
  ok: boolean;
  status_code: number | null;
  error_code: string | null;
  duration_ms: number;
}

export interface NotificationDispatchPayload {
  kind: "digest" | "rebalance" | "custom";
  channels: string[];
  title?: string;
  markdown_body?: string;
  symbols?: number[];
  tag?: string;
  positions?: { symbol: string; shares: number }[];
  cash_balance?: number;
}

export function fetchNotificationChannels(): Promise<{ channels: NotificationChannelStatus[]; notice: string }> {
  return getJson<{ channels: NotificationChannelStatus[]; notice: string }>("/api/v1/notifications/channels");
}

export function postNotificationTest(channels: string[]): Promise<{ results: DeliveryResultOut[]; notice: string }> {
  return postJson<{ results: DeliveryResultOut[]; notice: string }>("/api/v1/notifications/test", { channels });
}

export function postNotificationDispatch(
  payload: NotificationDispatchPayload,
): Promise<{ results: DeliveryResultOut[]; message: { title: string; preview: string }; notice: string }> {
  return postJson<{ results: DeliveryResultOut[]; message: { title: string; preview: string }; notice: string }>(
    "/api/v1/notifications/dispatch",
    payload,
  );
}



// ---- U16 / A16-F24: sentinel alert rules monitor ----

export interface AlertTriggerOut {
  rule_id: string;
  severity: "info" | "warning" | "critical";
  title: string;
  summary: string;
  metric_value: number;
  threshold: number;
  cooldown_key: string;
}

export interface SentinelEvalResponse {
  as_of: string;
  evaluated_count: number;
  triggers: AlertTriggerOut[];
  markdown_summary: string;
  cooldown_status: { cooldown_key: string; cooling_down: boolean }[];
  notice: string;
}

export interface SentinelThresholds {
  drift_threshold: number;
  confluence_min: number;
  drawdown_threshold: number;
  volatility_threshold: number;
}

export function postSentinelEvaluate(
  payload: Partial<SentinelThresholds> & { symbols?: number[]; tag?: string } = {},
): Promise<SentinelEvalResponse> {
  return postJson<SentinelEvalResponse>("/api/v1/alerts/sentinel/evaluate", payload);
}



// ---- U17 / A17-F25: 2D parameter sensitivity plateau ----

export interface SensitivityCell {
  x_value: string | number;
  y_value: string | number;
  total_return: number;
  sharpe: number;
  max_drawdown: number;
  robustness_score: number;
}

export interface SensitivityResponse {
  x_param: string;
  y_param: string;
  x_values: (string | number)[];
  y_values: (string | number)[];
  symbols: string[];
  sharpe_matrix: number[][];
  return_matrix: number[][];
  drawdown_matrix: number[][];
  cells: SensitivityCell[];
  best_cell: SensitivityCell;
  most_robust_cell: SensitivityCell;
  notice: string;
}

export interface SensitivityPayload {
  symbols: number[];
  x_param: "lookback_days" | "max_weight";
  x_values: number[];
  y_param: "rebalance_freq" | "max_weight";
  y_values: (string | number)[];
  allocation_method?: PortfolioStudioPayload["allocation_method"];
}

export function postSensitivity(payload: SensitivityPayload): Promise<SensitivityResponse> {
  return postJson<SensitivityResponse>("/api/v1/portfolio/sensitivity", payload);
}

export async function exportSensitivityCsv(payload: SensitivityPayload): Promise<void> {
  await exportPostCsv("/api/v1/portfolio/sensitivity/export.csv", payload, "portfolio_sensitivity.csv");
}



// ---- U18 / A18-F26: periodic review report card ----

export interface PeriodicReportResponse {
  period: "weekly" | "monthly";
  title: string;
  as_of: string;
  sections: Record<string, string[]>;
  markdown_report: string;
  notice: string;
  symbols: number[];
  components: Record<string, unknown>;
  dispatch_results: DeliveryResultOut[];
}

export function postPeriodicReportPreview(
  payload: { period: "weekly" | "monthly"; symbols?: number[]; tag?: string } = { period: "weekly" },
): Promise<PeriodicReportResponse> {
  return postJson<PeriodicReportResponse>("/api/v1/reports/periodic/preview", payload);
}

export async function exportPeriodicReportMd(
  payload: { period: "weekly" | "monthly"; symbols?: number[]; tag?: string },
): Promise<void> {
  await exportPostCsv("/api/v1/reports/periodic/export.md", payload, `alpha_pilot_${payload.period}_review.md`);
}



// ---- U19 / A19-F27: Black-Litterman view blending ----

export interface BLViewInput {
  kind: "absolute" | "relative";
  symbol?: string;
  outperform?: string;
  underperform?: string;
  expected_return: number;
  confidence: number;
}

export interface BlackLittermanResponse {
  symbols: string[];
  implied_returns: Record<string, number>;
  posterior_returns: Record<string, number>;
  prior_weights: Record<string, number>;
  posterior_weights: Record<string, number>;
  weight_deltas: Record<string, number>;
  expected_return: number;
  expected_volatility: number;
  view_count: number;
  notice: string;
}

export function postBlackLitterman(
  payload: PortfolioStudioPayload & {
    prior_method?: "equal_weight" | "inverse_vol" | "erc";
    risk_aversion?: number;
    tau?: number;
    views?: BLViewInput[];
    max_weight?: number;
  },
): Promise<BlackLittermanResponse> {
  return postJson<BlackLittermanResponse>("/api/v1/portfolio/black-litterman", payload);
}



// ---- U20 / A20-F28: Monte Carlo fan chart and CVaR ----

export interface MonteCarloResponse {
  seed: number;
  mode: "bootstrap" | "normal";
  num_paths: number;
  horizon_days: number;
  p10_curve: number[];
  p25_curve: number[];
  p50_curve: number[];
  p75_curve: number[];
  p90_curve: number[];
  var_95: number;
  cvar_95: number;
  prob_loss: number;
  prob_drawdown_10: number;
  prob_drawdown_20: number;
  median_terminal_return: number;
  sample_paths?: number[][];
  notice: string;
}

export function postPortfolioMonteCarlo(
  payload: PortfolioStudioPayload & {
    horizon_days?: 60 | 120 | 252;
    num_paths?: 200 | 500 | 1000;
    seed?: number;
    mode?: "bootstrap" | "normal";
  },
): Promise<MonteCarloResponse> {
  return postJson<MonteCarloResponse>("/api/v1/portfolio/monte-carlo", payload);
}



// ---- U21 / A21-F29: portfolio arena & factor Rank IC ----

export interface ArenaStrategyInput {
  name: string;
  allocation_method: "equal_weight" | "inverse_vol" | "min_variance" | "erc";
  rebalance_freq?: string;
  lookback_days?: number;
  max_weight?: number;
}

export interface PortfolioCompareResponse {
  dates: string[];
  symbols: string[];
  strategies: {
    name: string;
    config: Record<string, unknown>;
    curve: number[];
    metrics: Record<string, number>;
  }[];
  comparison_table: {
    name: string;
    allocation_method: string;
    rebalance_freq: string;
    total_return_pct: number;
    sharpe_ratio: number;
    max_drawdown_pct: number;
    annualized_vol_pct?: number;
    total_turnover: number;
    total_cost_pct: number;
  }[];
  pairwise_win_rates: { left: string; right: string; win_rate_pct: number }[];
  notice: string;
}

export interface FactorICItem {
  factor: string;
  label: string;
  rank_ic: number | null;
  ic_abs: number | null;
  sample_count: number;
  coverage_pct: number;
  verdict: "effective" | "weak" | "reversed";
}

export interface FactorICResponse {
  has_ic: boolean;
  reason?: string;
  forward_returns_key?: string;
  total_symbols?: number;
  factors: FactorICItem[];
  notice: string;
}

export function postPortfolioCompare(
  payload: PortfolioStudioPayload & { strategies: ArenaStrategyInput[] },
): Promise<PortfolioCompareResponse> {
  return postJson<PortfolioCompareResponse>("/api/v1/portfolio/compare", payload);
}

export function postFactorIC(
  payload: { symbols?: number[]; tag?: string } = {},
): Promise<FactorICResponse> {
  return postJson<FactorICResponse>("/api/v1/research/factors/ic", payload);
}



// ---- Today Cockpit: F13 zero-side-effect digest preview ----

export interface DigestPreviewData {
  as_of: string;
  symbols: string[];
  resonance: { symbol: string; long_count: number; as_of_date?: string }[];
  snapshot_changes: { symbol: string; score: number; from_date?: string; to_date?: string; delta?: Record<string, unknown> }[];
  quality_audit: Record<string, unknown>;
  markdown_summary: string;
  notice: string;
}

export function postDigestPreview(
  payload: { symbols?: number[]; tag?: string } = {},
): Promise<DigestPreviewData> {
  return postJson<DigestPreviewData>("/api/v1/research/digest/preview", payload);
}



// ---- U22 / A22-F30: multi-user encrypted settings center ----

export interface SettingsChannelOut {
  channel: string;
  label: string;
  enabled: boolean;
  configured: boolean;
  masked_hint: string;
  last_tested_at: string | null;
  last_test_ok: boolean | null;
  updated_at: string | null;
}

export interface SettingsApiKeyOut {
  service_key: string;
  provider: string;
  enabled: boolean;
  base_url: string;
  model_name: string;
  configured: boolean;
  masked_hint: string;
  last_tested_at: string | null;
  last_test_ok: boolean | null;
  updated_at: string | null;
}

export interface UserPreferences {
  trading_defaults: {
    initial_capital: number;
    fee_bps: number;
    slippage_bps: number;
    lot_size: number;
    drift_threshold: number;
    max_weight: number;
    allocation_method: string;
    benchmark_symbol: string;
    lookback_days: number;
  };
  alert_rules: {
    portfolio_drift_enabled: boolean;
    drift_threshold: number;
    regime_shift_enabled: boolean;
    confluence_surge_enabled: boolean;
    confluence_min: number;
    drawdown_breach_enabled: boolean;
    drawdown_threshold: number;
    cooldown_minutes: number;
  };
  digest_schedule: {
    digest_enabled: boolean;
    weekly_enabled: boolean;
    monthly_enabled: boolean;
    channels: string[];
  };
  ui_preferences: {
    default_home: string;
    theme: "system" | "light" | "dark";
    decimal_places: number;
    table_density: "comfortable" | "compact";
  };
  factor_presets: {
    weights: Record<string, number>;
    normalization: "zscore" | "minmax";
  };
}

export interface SettingsOverviewOut {
  user_id: number;
  encryption_ready: boolean;
  enabled_channels: number;
  configured_channels: number;
  enabled_api_credentials: number;
  preferences_completed: number;
  preferences_total: number;
  default_home: string;
}

export type PreferenceKey = keyof UserPreferences;

export function getSettingsOverview(): Promise<SettingsOverviewOut> {
  return getJson<SettingsOverviewOut>("/api/v1/settings/overview");
}

export function getSettingsChannels(): Promise<{ channels: SettingsChannelOut[]; encryption_ready: boolean; notice: string }> {
  return getJson("/api/v1/settings/channels");
}

export function putSettingsChannel(
  channel: string,
  payload: { enabled?: boolean; config?: Record<string, string> },
): Promise<SettingsChannelOut> {
  return putJson<SettingsChannelOut>(`/api/v1/settings/channels/${channel}`, payload);
}

export function deleteSettingsChannel(channel: string): Promise<{ deleted: boolean; channel: string }> {
  return deleteJson<{ deleted: boolean; channel: string }>(`/api/v1/settings/channels/${channel}`);
}

export function testSettingsChannel(channel: string): Promise<{ channel: string; results: { ok: boolean; status_code: number | null; error_code: string | null }[]; channel_state: SettingsChannelOut }> {
  return postJson(`/api/v1/settings/channels/${channel}/test`, {});
}

export function getSettingsApiKeys(): Promise<{ credentials: SettingsApiKeyOut[]; encryption_ready: boolean; notice: string }> {
  return getJson("/api/v1/settings/api-keys");
}

export function putSettingsApiKey(
  serviceKey: string,
  payload: { enabled?: boolean; provider?: string; base_url?: string; model_name?: string; secret?: string },
): Promise<SettingsApiKeyOut> {
  return putJson<SettingsApiKeyOut>(`/api/v1/settings/api-keys/${serviceKey}`, payload);
}

export function deleteSettingsApiKey(serviceKey: string): Promise<{ deleted: boolean; service_key: string }> {
  return deleteJson<{ deleted: boolean; service_key: string }>(`/api/v1/settings/api-keys/${serviceKey}`);
}

export function testSettingsApiKey(serviceKey: string): Promise<{ ok: boolean; code?: string; status_code?: number; detail: string }> {
  return postJson(`/api/v1/settings/api-keys/${serviceKey}/test`, {});
}

export function getSettingsPreferences(): Promise<{ preferences: UserPreferences; available_keys: PreferenceKey[] }> {
  return getJson("/api/v1/settings/preferences");
}

export function putSettingsPreference<K extends PreferenceKey>(
  key: K,
  value: Partial<UserPreferences[K]>,
): Promise<{ pref_key: K; value: UserPreferences[K] }> {
  return putJson(`/api/v1/settings/preferences/${key}`, { value });
}

export function exportSettingsPreferences(): Promise<{ version: number; user_id: number; preferences: UserPreferences; notice: string }> {
  return getJson("/api/v1/settings/preferences/export");
}

