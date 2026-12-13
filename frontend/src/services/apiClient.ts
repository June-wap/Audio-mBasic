import type { ApiErrorEnvelope, SessionInfo } from "../types/api";

export const API_BASE = "/api/v1";

export class ApiClientError extends Error {
  status: number;
  code: string;
  retryable: boolean;
  correlationId: string;

  constructor(status: number, envelope: Partial<ApiErrorEnvelope>, fallbackMessage: string) {
    const msg = envelope.message || fallbackMessage;
    const cid = envelope.correlation_id ? envelope.correlation_id.slice(0, 8) : "";
    super(cid ? `${msg} · ${cid}` : msg);
    this.name = "ApiClientError";
    this.status = status;
    this.code = envelope.code || `http_${status}`;
    this.retryable = Boolean(envelope.retryable ?? status >= 500);
    this.correlationId = envelope.correlation_id || "";
  }
}

let csrfToken = "";
let sessionSimulation = true;

export function getCsrfToken(): string {
  return csrfToken;
}

export function clearSessionToken(): void {
  csrfToken = "";
}

export function isSessionSimulation(): boolean {
  return sessionSimulation;
}

export async function initSession(signal?: AbortSignal): Promise<SessionInfo> {
  const res = await fetch(`${API_BASE}/session`, {
    method: "GET",
    credentials: "same-origin",
    signal,
  });
  if (!res.ok) {
    let env: Partial<ApiErrorEnvelope> = {};
    try {
      env = (await res.json()) as Partial<ApiErrorEnvelope>;
    } catch {
      // ignore parse failure
    }
    throw new ApiClientError(res.status, env, "Không thể khởi tạo phiên kết nối Backend cục bộ.");
  }
  const data = (await res.json()) as SessionInfo;
  csrfToken = data.csrf;
  sessionSimulation = Boolean(data.simulation);
  return data;
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: object;
  idempotencyKey?: string;
  signal?: AbortSignal;
}

export async function apiRequest<T = unknown>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const method =
    options.method ||
    (options.body !== undefined
      ? path.startsWith("/chapters/")
        ? "PUT"
        : "POST"
      : "GET");

  if (!csrfToken && path !== "/session") {
    await initSession(options.signal);
  }

  const headers: Record<string, string> = {};
  if (method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-CSRF"] = csrfToken;
    headers["Idempotency-Key"] = options.idempotencyKey || crypto.randomUUID();
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      credentials: "same-origin",
      headers,
      body:
        method === "GET" || method === "DELETE"
          ? undefined
          : JSON.stringify(options.body ?? {}),
      signal: options.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiClientError(
      0,
      { code: "network_error", retryable: true },
      "Không thể kết nối tới Backend cục bộ. Hãy kiểm tra dịch vụ đang chạy.",
    );
  }

  if (res.status === 401 && path !== "/session") {
    csrfToken = "";
  }

  let payload: unknown = null;
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      payload = await res.json();
    } catch {
      payload = null;
    }
  }

  if (!res.ok) {
    const env = (payload && typeof payload === "object" ? payload : {}) as Partial<ApiErrorEnvelope>;
    const fallbackByStatus: Record<number, string> = {
      401: "Phiên làm việc đã hết hạn. Vui lòng tải lại trang.",
      403: "Yêu cầu bị từ chối do kiểm tra bảo mật cục bộ (Origin/CSRF).",
      404: "Không tìm thấy tài nguyên yêu cầu.",
      409: "Xung đột trạng thái hoặc phiên bản dữ liệu.",
      422: "Dữ liệu gửi lên không hợp lệ theo đặc tả Backend.",
      429: "Vượt giới hạn tốc độ gọi API. Vui lòng thử lại sau.",
      500: "Lỗi nội bộ từ Backend.",
    };
    throw new ApiClientError(
      res.status,
      env,
      fallbackByStatus[res.status] || `Lỗi HTTP ${res.status}`,
    );
  }

  return payload as T;
}

/**
 * Compatibility adapter matching legacy signature `api(path, data?, key?, method?)`.
 */
export async function legacyApi<T = unknown>(
  path: string,
  data?: object,
  key?: string,
  method?: "GET" | "POST" | "PUT" | "DELETE",
): Promise<T> {
  return apiRequest<T>(path, {
    method,
    body: data,
    idempotencyKey: key,
  });
}
