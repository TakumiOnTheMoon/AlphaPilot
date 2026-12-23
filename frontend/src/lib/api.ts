// Typed API client for the backend (centralized error handling).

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

export interface ApiErrorShape {
  error?: { code: string; message: string };
}

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(message: string, code: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function getJson<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  } catch (err) {
    throw new ApiError(
      err instanceof Error ? err.message : "network error",
      "network_error",
      0,
    );
  }
  if (!response.ok) {
    let code = "http_error";
    let message = `HTTP ${response.status}`;
    try {
      const data = (await response.json()) as ApiErrorShape;
      if (data.error) {
        code = data.error.code;
        message = data.error.message;
      }
    } catch {
      // ignore parse error
    }
    throw new ApiError(message, code, response.status);
  }
  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return getJson<HealthResponse>("/health");
}

export function fetchReady(): Promise<ReadyResponse> {
  return getJson<ReadyResponse>("/ready");
}
