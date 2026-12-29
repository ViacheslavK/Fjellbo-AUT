export interface ApiErrorPayload {
  code: string;
  message: string;
  fields?: Record<string, string[]>;
  request_id?: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields?: Record<string, string[]>;
  readonly requestId?: string;

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message || `HTTP ${status}`);
    this.status = status;
    this.code = payload.code || `http_${status}`;
    this.fields = payload.fields;
    this.requestId = payload.request_id;
  }
}

function readCookie(name: string): string {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[1]) : "";
}

let csrfPromise: Promise<void> | null = null;

export async function ensureCsrfCookie(): Promise<void> {
  if (readCookie("csrftoken")) {
    return;
  }
  if (!csrfPromise) {
    csrfPromise = fetch("/api/auth/csrf", { credentials: "same-origin" })
      .then(() => undefined)
      .finally(() => {
        csrfPromise = null;
      });
  }
  await csrfPromise;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const isMutation = !["GET", "HEAD", "OPTIONS"].includes(method);
  if (isMutation) {
    await ensureCsrfCookie();
  }

  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (isMutation) {
    const token = readCookie("csrftoken");
    if (token) {
      headers.set("X-CSRFToken", token);
    }
  }

  const response = await fetch(path, {
    ...options,
    method,
    headers,
    credentials: "same-origin",
  });

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { code: `http_${response.status}`, message: text };
    }
  }

  if (!response.ok) {
    const errPayload: ApiErrorPayload =
      parsed && typeof parsed === "object"
        ? (parsed as ApiErrorPayload)
        : { code: `http_${response.status}`, message: `Request failed (HTTP ${response.status})` };
    throw new ApiError(response.status, errPayload);
  }

  return parsed as T;
}

export function formatEur(cents: number): string {
  return new Intl.NumberFormat("en-IE", {
    style: "currency",
    currency: "EUR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(cents / 100);
}
