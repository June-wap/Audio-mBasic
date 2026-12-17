export type V12ExecutionMode = "MOCK_MODE" | "LOCAL_MODE" | "ACCOUNT_MODE" | "API_MODE";

export type ChatGPTAuthState =
  | "disconnected"
  | "connected"
  | "expired"
  | "quota_exhausted"
  | "unavailable";

export interface AccountAuthStatus {
  state: ChatGPTAuthState;
  connected: boolean;
  mode: "ACCOUNT_MODE";
  inference_enabled?: boolean;
  account_id: string | null;
  email: string | null;
  scope?: string;
  expires_at?: number | null;
  quota_reset_at?: number | null;
  retry_after_seconds?: number | null;
  weekly_cap_pct?: number | null;
  message?: string | null;
}

export interface OAuthStartResponse {
  auth_url: string;
  state: string;
  redirect_uri?: string;
}

export interface OAuthLogoutResponse {
  logged_out: boolean;
  revoked_remote: boolean;
}

export type LocalInstallState = "installed" | "downloading" | "not_installed" | "error";

export interface LocalModelItem {
  id: string;
  name: string;
  engine: "ollama" | "llamacpp" | "piper" | "f5tts";
  size_bytes?: number | null;
  vram_estimate_mb?: number | null;
  install_status: LocalInstallState;
  progress_pct?: number | null;
  downloaded_bytes?: number | null;
  total_bytes?: number | null;
  error?: string | null;
}

export interface LocalLLMStatus {
  engine: "ollama" | "llamacpp";
  base_url: string;
  ollama_root_url: string;
  installed: boolean;
  reachable: boolean;
  active_model: string | null;
  loaded_in_vram?: boolean;
  timeout: number;
  auto_unload_vram: boolean;
  models: LocalModelItem[];
  error?: string | null;
}

export interface LocalLLMConfigPayload {
  engine: "ollama" | "llamacpp";
  base_url: string;
  ollama_root_url: string;
  active_model: string;
  timeout: number;
  auto_unload_vram: boolean;
}

export interface LocalTTSVoiceModel {
  id: string;
  name: string;
  language: string;
  engine: "piper" | "f5tts";
  install_status: LocalInstallState;
  progress_pct?: number | null;
  size_bytes?: number | null;
  error?: string | null;
}

export interface PiperConfigState {
  installed: boolean;
  binary_path: string;
  models_dir: string;
  default_voice: string;
  speaking_rate: number;
  uses_gpu: false;
  available_voices: LocalTTSVoiceModel[];
  error?: string | null;
}

export interface F5TTSConfigState {
  installed: boolean;
  endpoint_url: string;
  checkpoint_dir: string;
  device: string;
  vram_required_mb: number;
  default_voice: string;
  reference_audio_path: string;
  uses_gpu: true;
  gpu_handoff_enabled: boolean;
  available_voices: LocalTTSVoiceModel[];
  error?: string | null;
}

export interface LocalTTSStatus {
  piper: PiperConfigState;
  f5tts: F5TTSConfigState;
}

export interface LocalTTSConfigPayload {
  piper: {
    binary_path: string;
    models_dir: string;
    default_voice: string;
    speaking_rate: number;
  };
  f5tts: {
    endpoint_url: string;
    checkpoint_dir: string;
    default_voice: string;
    reference_audio_path: string;
    gpu_handoff_enabled: boolean;
  };
}

export interface ModelDownloadProgress {
  id: string;
  name: string;
  engine: "ollama" | "llamacpp" | "piper" | "f5tts";
  status: LocalInstallState;
  progress_pct: number;
  downloaded_bytes: number;
  total_bytes: number;
  message?: string | null;
}

export interface StageRouteConfig {
  stage: string;
  label: string;
  category: "story" | "quality" | "metadata" | "tts";
  execution_mode: V12ExecutionMode;
  provider_hint: string;
  model_hint: string;
  allow_paid_fallback: boolean;
}

export interface StageRoutingSnapshot {
  zero_api_cost_mode: boolean;
  allow_paid_fallback: boolean;
  stages: StageRouteConfig[];
}

export interface SystemResourcesSnapshot {
  cpu_percent: number | null;
  cpu_cores: number;
  cpu_name?: string | null;
  ram_used_mb: number | null;
  ram_total_mb: number | null;
  ram_percent: number | null;
  gpu_available: boolean;
  gpu_name?: string | null;
  vram_used_mb: number | null;
  vram_total_mb: number | null;
  vram_percent: number | null;
  gpu_slot: "idle" | "llm_local" | "tts_f5" | string;
  updated_at: number;
}

export type EndpointResult<T> =
  | { ok: true; data: T }
  | { ok: false; unavailable: boolean; status: number; message: string };
