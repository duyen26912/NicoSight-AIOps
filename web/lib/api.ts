const BASE = "/api/v1";

export type IncidentStatus =
  | "new" | "diagnosing" | "uncertain" | "awaiting_approval"
  | "executing" | "resolved" | "rejected" | "expired" | "failed";

export interface IncidentSummary {
  id: string;
  status: IncidentStatus;
  severity: string;
  started_at: string;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    credentials: "include", // backend dùng cookie session httpOnly
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(body?.error?.message ?? `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}