import { API_BASE, ApiClientError, apiRequest, getCsrfToken, initSession } from "./apiClient";
import type {
  AccountAuthStatus,
  EndpointResult,
  LocalLLMConfigPayload,
  LocalLLMStatus,
  LocalTTSConfigPayload,
  LocalTTSStatus,
  ModelDownloadProgress,
  OAuthLogoutResponse,
  OAuthStartResponse,
  StageRouteConfig,
  StageRoutingSnapshot,
  SystemResourcesSnapshot,
} from "../types/v12";

export const DEFAULT_STAGE_DEFINITIONS: StageRouteConfig[] = [
  {
    stage: "P01",
    label: "P01 · Ý tưởng cốt truyện",
    category: "story",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P02",
    label: "P02 · Xếp hạng & chọn ý tưởng",
    category: "story",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P03",
    label: "P03 · Story Bible & Nhân vật",
    category: "story",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P04",
    label: "P04 · Dàn ý chương",
    category: "story",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P05",
    label: "P05 · Hook mở đầu",
    category: "story",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P06",
    label: "P06 · Viết chương chi tiết",
    category: "story",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P07",
    label: "P07 · Cập nhật Memory & State",
    category: "story",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P08",
    label: "P08 · Kiểm tra từng chương",
    category: "quality",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P09",
    label: "P09 · Kiểm duyệt toàn truyện",
    category: "quality",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P10",
    label: "P10 · Chấm điểm & Gợi ý sửa",
    category: "quality",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P11",
    label: "P11 · Sửa chương có giới hạn",
    category: "quality",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P12",
    label: "P12 · Chuẩn hóa lời thoại TTS",
    category: "metadata",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "P13",
    label: "P13 · Siêu dữ liệu xuất Audio-Only",
    category: "metadata",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock",
    model_hint: "mock-default",
    allow_paid_fallback: false,
  },
  {
    stage: "TTS",
    label: "TTS · Tổng hợp giọng đọc tiếng Việt",
    category: "tts",
    execution_mode: "MOCK_MODE",
    provider_hint: "mock_tts",
    model_hint: "mock-vi-v1",
    allow_paid_fallback: false,
  },
];

export function isLoopbackHttpUrl(raw: string): boolean {
  try {
    const u = new URL(raw.trim());
    return u.protocol === "http:" && (u.hostname === "127.0.0.1" || u.hostname === "localhost");
  } catch {
    return false;
  }
}

export function isOfficialOpenAIAuthUrl(raw: string): boolean {
  try {
    const u = new URL(raw);
    return u.protocol === "https:" && u.host === "auth.openai.com" && !u.username && !u.password && u.pathname === "/api/accounts/authorize";
  } catch {
    return false;
  }
}

async function safeGet<T>(path: string, fallbackUnavailableMsg: string): Promise<EndpointResult<T>> {
  try {
    const data = await apiRequest<T>(path);
    return { ok: true, data };
  } catch (err) {
    if (err instanceof ApiClientError) {
      const unavailable = err.status === 404 || err.status === 501;
      return {
        ok: false,
        unavailable,
        status: err.status,
        message: unavailable ? fallbackUnavailableMsg : err.message,
      };
    }
    return {
      ok: false,
      unavailable: false,
      status: 0,
      message: String(err),
    };
  }
}

export async function fetchOpenAIAuthStatus(): Promise<EndpointResult<AccountAuthStatus>> {
  return safeGet<AccountAuthStatus>(
    "/auth/openai/status",
    "Endpoint OAuth ChatGPT (/api/v1/auth/openai/status) chưa được kích hoạt trên Backend.",
  );
}

export async function startOpenAIOAuth(): Promise<OAuthStartResponse> {
  return apiRequest<OAuthStartResponse>("/auth/openai/start", {
    method: "POST",
    body: { redirect_origin: window.location.origin },
  });
}

export async function logoutOpenAIOAuth(): Promise<OAuthLogoutResponse> {
  return apiRequest<OAuthLogoutResponse>("/auth/openai/logout", {
    method: "POST",
    body: { revoke: true },
  });
}

export async function fetchLocalLLMStatus(): Promise<EndpointResult<LocalLLMStatus>> {
  return safeGet<LocalLLMStatus>(
    "/local-ai/status",
    "Endpoint Local LLM (/api/v1/local-ai/status) chưa được kích hoạt trên Backend.",
  );
}

export async function saveLocalLLMConfig(payload: LocalLLMConfigPayload): Promise<LocalLLMStatus> {
  return apiRequest<LocalLLMStatus>("/local-ai/config", {
    method: "POST",
    body: payload,
  });
}

export async function testLocalLLMConnection(
  payload: Pick<LocalLLMConfigPayload, "engine" | "base_url">,
): Promise<{ reachable: boolean; models: string[]; latency_ms?: number; error?: string }> {
  return apiRequest("/local-ai/test", {
    method: "POST",
    body: payload,
  });
}

export async function unloadLocalLLMModel(model: string): Promise<{ unloaded: boolean; model: string }> {
  return apiRequest("/local-ai/unload", {
    method: "POST",
    body: { model },
  });
}

export async function pullLocalLLMModel(
  model: string,
): Promise<{ job_id: string; model: string; status: string }> {
  return apiRequest("/local-ai/models/pull", {
    method: "POST",
    body: { model },
  });
}

export async function fetchLocalTTSStatus(): Promise<EndpointResult<LocalTTSStatus>> {
  return safeGet<LocalTTSStatus>(
    "/local-tts/status",
    "Endpoint Local TTS (/api/v1/local-tts/status) chưa được kích hoạt trên Backend.",
  );
}

export async function saveLocalTTSConfig(payload: LocalTTSConfigPayload): Promise<LocalTTSStatus> {
  return apiRequest<LocalTTSStatus>("/local-tts/config", {
    method: "POST",
    body: payload,
  });
}

export async function installLocalTTSModel(
  engine: "piper" | "f5tts",
  modelId: string,
): Promise<{ job_id: string; engine: string; model_id: string; status: string }> {
  return apiRequest("/local-tts/models/install", {
    method: "POST",
    body: { engine, model_id: modelId },
  });
}

export async function previewLocalTTSVoice(payload: {
  engine: "piper" | "f5tts";
  voice_id: string;
  text: string;
  speaking_rate?: number;
}): Promise<Blob> {
  if (!getCsrfToken()) {
    await initSession();
  }
  const res = await fetch(`${API_BASE}/local-tts/preview`, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF": getCsrfToken(),
      "Idempotency-Key": crypto.randomUUID(),
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let msg = `Không thể nghe thử giọng Local TTS (HTTP ${res.status}).`;
    try {
      const env = (await res.json()) as { message?: string };
      if (env.message) msg = env.message;
    } catch {
      // ignore non-json error body
    }
    throw new Error(msg);
  }
  return res.blob();
}

export async function fetchModelDownloads(): Promise<EndpointResult<{ items: ModelDownloadProgress[] }>> {
  return safeGet<{ items: ModelDownloadProgress[] }>(
    "/local-models/downloads",
    "Endpoint tiến độ tải model (/api/v1/local-models/downloads) chưa được kích hoạt trên Backend.",
  );
}

export async function fetchStageRouting(): Promise<EndpointResult<StageRoutingSnapshot>> {
  return safeGet<StageRoutingSnapshot>(
    "/routes/stages",
    "Endpoint định tuyến theo công đoạn V1.2 (/api/v1/routes/stages) chưa được kích hoạt trên Backend.",
  );
}

export async function saveStageRouting(payload: StageRoutingSnapshot): Promise<StageRoutingSnapshot> {
  return apiRequest<StageRoutingSnapshot>("/routes/stages", {
    method: "PUT",
    body: payload,
  });
}

export async function fetchSystemResources(): Promise<EndpointResult<SystemResourcesSnapshot>> {
  return safeGet<SystemResourcesSnapshot>(
    "/system/resources",
    "Endpoint giám sát CPU/RAM/VRAM (/api/v1/system/resources) chưa được kích hoạt trên Backend.",
  );
}
