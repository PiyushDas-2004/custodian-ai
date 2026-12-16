export const roles = [
  "operator",
  "manager",
  "compliance",
  "auditor",
  "analyst",
  "admin",
] as const;
export type Role = (typeof roles)[number];

export const roleLabels: Record<Role, string> = {
  operator: "Finance Operator",
  manager: "Finance Manager",
  compliance: "Compliance Officer",
  auditor: "Auditor",
  analyst: "Read-only Analyst",
  admin: "System Administrator",
};

export type Session = {
  token: string;
  role: Role;
  tenant: string;
  subject: string;
};
export type Page<T> = { items: T[]; total: number };
export type Evidence = {
  id: string;
  title: string;
  version: string | number;
  clause: string;
  text: string;
};
export type Finding = { code: string; message: string; severity: string };
export type Risk = {
  score: number;
  category: string;
  indicators: string[];
  anomaly_score?: number;
};
export type Detail = Record<string, unknown>;
export type Invoice = {
  id: string;
  filename: string;
  status: string;
  created_at: string;
  updated_at: string;
  submitted_by: string;
  extracted: Detail | null;
  findings: Finding[];
  risk: Risk | null;
  citations: Evidence[];
  route: string | null;
  payment_ref: string | null;
  review?: {
    actions: Decision[];
    history:
      | {
          id: number;
          action: Decision;
          role: Role;
          reason: string;
          created_at: string;
        }[]
      | null;
  };
};
export type Overview = {
  counts: Record<string, number>;
  paid_total: string;
  invoice_count: number;
  audit_count: number;
  notifications_count: number;
  engine: string;
  stopped: boolean;
  mode: string;
  risk_counts?: Record<string, number>;
  recent_activity?: {
    sequence: number;
    kind: string;
    actor: string;
    at: string;
    invoice_id: string | null;
  }[];
  agent_counts?: Record<string, number>;
  average_processing_ms?: number | null;
  model_tokens?: number;
  estimated_model_cost_usd?: string | null;
};
export type Health = { status: string; mode: string; engine: string };
export type Decision = "approve" | "reject" | "request_info" | "escalate";

const root = process.env.NEXT_PUBLIC_API_URL ?? "/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function request(
  path: string,
  token?: string,
  init: RequestInit = {},
): Promise<Response> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", "Bearer " + token);
  if (init.body && !(init.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  const response = await fetch(root + path, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    const message =
      typeof problem.detail === "string"
        ? problem.detail
        : typeof problem.error?.message === "string"
          ? problem.error.message
          : "Request failed (" + response.status + ").";
    throw new ApiError(response.status, message);
  }
  return response;
}

export async function api<T>(
  path: string,
  token?: string,
  init?: RequestInit,
): Promise<T> {
  return (await request(path, token, init)).json() as Promise<T>;
}

export function post(body: object): RequestInit {
  return { method: "POST", body: JSON.stringify(body) };
}

export function tableUrl(
  path: string,
  search: Record<string, string | number | undefined>,
): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(search)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  return path + "?" + params.toString();
}

export function label(value: string | number | null | undefined): string {
  return value == null || value === ""
    ? "—"
    : String(value)
        .replaceAll("_", " ")
        .replace(/^./, (x) => x.toUpperCase());
}

export function date(value: unknown): string {
  if (typeof value !== "string") return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf())
    ? value
    : new Intl.DateTimeFormat("en", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(parsed);
}

export function money(value: unknown, currency = "USD"): string {
  if (typeof value !== "number" && typeof value !== "string") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat("en", {
    style: "currency",
    currency: /^[A-Z]{3}$/.test(currency) ? currency : "USD",
  }).format(amount);
}

export function field(record: Detail | null, ...keys: string[]): string {
  for (const key of keys) {
    const value = record?.[key];
    if (typeof value === "string" || typeof value === "number")
      return String(value);
  }
  return "";
}
