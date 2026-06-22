// Typed API client. Same-origin (dev proxy / prod static serve) so the session cookie
// travels automatically; always send credentials.

export interface HealthResponse {
  status: string;
  version: string;
  uptime_seconds: number;
}

export interface Me {
  email: string;
  connected: boolean;
}

export interface Account {
  email: string;
  messages_total: number | null;
  threads_total: number | null;
}

export interface SenderCount {
  address: string;
  count: number;
}

export interface ScanStatus {
  job_id: string;
  status: "queued" | "running" | "done" | "error";
  progress: number;
  done: number;
  total: number;
  error: string | null;
}

export interface ScanResult {
  total: number;
  offset: number;
  senders: SenderCount[];
  preselected_count: number;
}

export interface DeleteListPreview {
  count: number;
  sample: string[];
  invalid: string[];
}

export interface CleanupPreview {
  senders_total: number;
  senders_with_mail: number;
  would_trash: number;
  est_size_human: string;
  older_than_days: number;
  per_sender: { address: string; count: number; est_size_human: string }[];
  skipped_no_unsub: { address: string; count: number }[];
  verify?: boolean;
  duration_seconds?: number;
}

export interface CleanupStatus {
  job_id: string;
  status: "queued" | "running" | "done" | "error";
  progress: number;
  error: string | null;
  result: CleanupPreview | null;
}

export interface LedgerEntry {
  address: string;
  count: number;
  executions: number;
}

class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { credentials: "include", ...init });
  if (!res.ok) {
    let detail = `${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => req<HealthResponse>("/api/health"),
  me: () => req<Me>("/api/me"),
  account: () => req<Account>("/api/account"),
  logout: () => req<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  loginUrl: () => "/api/auth/login",

  startScan: () => req<{ job_id: string }>("/api/scan", { method: "POST" }),
  scanStatus: (id: string) => req<ScanStatus>(`/api/scan/${id}`),
  scanResult: (id: string) => req<ScanResult>(`/api/scan/${id}/result`),
  scanExportUrl: (id: string) => `/api/scan/${id}/export.xlsx`,

  submitDeleteList: (form: FormData) =>
    req<DeleteListPreview>("/api/delete-list", { method: "POST", body: form }),

  cleanupPreview: (verify: boolean | null = null) =>
    req<CleanupPreview>("/api/cleanup/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ verify }),
    }),
  cleanupApply: (acknowledgeLarge: boolean, verify: boolean | null = null) =>
    req<{ job_id: string }>("/api/cleanup/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: true, acknowledge_large: acknowledgeLarge, verify }),
    }),
  cleanupStatus: (id: string) => req<CleanupStatus>(`/api/cleanup/${id}`),
  cleanupReportXlsxUrl: (id: string) => `/api/cleanup/${id}/report.xlsx`,
  cleanupReportPdfUrl: (id: string) => `/api/cleanup/${id}/report.pdf`,

  ledger: () => req<{ totals: LedgerEntry[] }>("/api/ledger"),
};

export { ApiError };
