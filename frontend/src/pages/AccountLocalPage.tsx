import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Download,
  ExternalLink,
  HardDrive,
  Laptop,
  Lock,
  LogIn,
  LogOut,
  Mic,
  RefreshCw,
  Route,
  ShieldCheck,
  Volume2,
  ZapOff,
} from "lucide-react";
import type { AIProviderConfig } from "../types/api";
import type {
  AccountAuthStatus,
  ChatGPTAuthState,
  LocalInstallState,
  LocalLLMStatus,
  LocalTTSStatus,
  ModelDownloadProgress,
  StageRouteConfig,
  SystemResourcesSnapshot,
  V12ExecutionMode,
} from "../types/v12";
import {
  DEFAULT_STAGE_DEFINITIONS,
  fetchLocalLLMStatus,
  fetchLocalTTSStatus,
  fetchModelDownloads,
  fetchOpenAIAuthStatus,
  fetchStageRouting,
  fetchSystemResources,
  installLocalTTSModel,
  isLoopbackHttpUrl,
  isOfficialOpenAIAuthUrl,
  logoutOpenAIOAuth,
  previewLocalTTSVoice,
  pullLocalLLMModel,
  saveLocalLLMConfig,
  saveLocalTTSConfig,
  saveStageRouting,
  startOpenAIOAuth,
  testLocalLLMConnection,
  unloadLocalLLMModel,
} from "../services/v12Api";
import { formatDateTime } from "../utils/format";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  ModeIndicator,
  PageHeader,
  ProgressBar,
  StatusBadge,
} from "../components/ui";

type AccountLocalTab = "account" | "local-llm" | "local-tts" | "routing" | "resources";

const RECOMMENDED_OLLAMA_MODELS = [
  "qwen2.5:7b-instruct-q4_K_M",
  "gemma3:4b",
];

const RECOMMENDED_PIPER_VOICES = [
  { id: "vi_VN-vais1000-medium", label: "vi_VN-vais1000-medium (Nữ miền Bắc · CPU ONNX)" },
  { id: "vi_VN-25hours_single-low", label: "vi_VN-25hours_single-low (Nhanh · CPU ONNX)" },
];

const RECOMMENDED_F5_VOICES = [
  { id: "f5_vi_vivoice_narrator", label: "F5-TTS ViVoice Narrator (Giọng kể chuyện · CUDA)" },
  { id: "f5_vi_custom_ref", label: "F5-TTS Zero-Shot Reference (Mẫu giọng 5–10s)" },
];

const AUTH_STATE_META: Record<
  ChatGPTAuthState,
  { label: string; badgeStatus: string; description: string }
> = {
  disconnected: {
    label: "Chưa kết nối",
    badgeStatus: "PAUSED",
    description: "Chưa đăng nhập tài khoản ChatGPT. Nhấn nút đăng nhập chính thức để kết nối qua OAuth 2.0 + PKCE.",
  },
  connected: {
    label: "Đã kết nối",
    badgeStatus: "COMPLETED",
    description: "Tài khoản ChatGPT đã xác thực qua OAuth 2.0 + PKCE. Token lưu độc quyền trong Windows Credential Manager.",
  },
  expired: {
    label: "Hết hạn phiên",
    badgeStatus: "WAITING_RETRY",
    description: "Phiên đăng nhập ChatGPT đã hết hạn và không thể tự làm mới. Vui lòng đăng nhập lại.",
  },
  quota_exhausted: {
    label: "Hết quota",
    badgeStatus: "FAILED",
    description: "Đã chạm hạn mức gói ChatGPT (cửa sổ 5 giờ hoặc weekly per-app cap). Hệ thống dừng lịch sự và không tự chuyển sang API trả phí.",
  },
  unavailable: {
    label: "Chưa kết nối (Backend chưa kích hoạt)",
    badgeStatus: "PAUSED",
    description: "Backend hiện tại chưa gắn endpoint OAuth V1.2 (/api/v1/auth/openai/*). Không hiển thị trạng thái kết nối giả.",
  },
};

const INSTALL_LABELS: Record<LocalInstallState, { label: string; status: string }> = {
  installed: { label: "Đã cài đặt", status: "COMPLETED" },
  downloading: { label: "Đang tải", status: "RUNNING" },
  not_installed: { label: "Chưa cài đặt", status: "PAUSED" },
  error: { label: "Lỗi cài đặt", status: "FAILED" },
};

const MODE_OPTIONS: { value: V12ExecutionMode; label: string; short: string; paid: boolean }[] = [
  { value: "MOCK_MODE", label: "MOCK · Mô phỏng cục bộ ($0)", short: "MOCK", paid: false },
  { value: "LOCAL_MODE", label: "LOCAL · Ollama / Piper / F5-TTS ($0)", short: "LOCAL", paid: false },
  { value: "ACCOUNT_MODE", label: "ACCOUNT · Tài khoản ChatGPT ($0 ngoài gói)", short: "ACCOUNT", paid: false },
  { value: "API_MODE", label: "API · Khóa API trả phí (OpenAI / Gemini)", short: "LIVE", paid: true },
];

function fmtMb(mb: number | null | undefined): string {
  if (mb === null || mb === undefined || Number.isNaN(mb)) return "—";
  if (mb >= 1024) return `${(mb / 1024).toFixed(2)} GB`;
  return `${Math.round(mb)} MB`;
}

function fmtBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return `${val.toFixed(1)} ${units[idx]}`;
}

export function AccountLocalPage({
  providers,
  backendReady,
  zeroApiCostMode,
  onZeroApiCostChange,
  onNotify,
}: {
  providers: AIProviderConfig[];
  backendReady: boolean;
  zeroApiCostMode: boolean;
  onZeroApiCostChange: (enabled: boolean) => void;
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [tab, setTab] = useState<AccountLocalTab>("account");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // 1-3: ChatGPT OAuth state (NEVER faked as connected!)
  const [authStatus, setAuthStatus] = useState<AccountAuthStatus>({
    state: "unavailable",
    connected: false,
    mode: "ACCOUNT_MODE",
    account_id: null,
    email: null,
  });
  const [authEndpointNote, setAuthEndpointNote] = useState("");
  const [pendingAuthUrl, setPendingAuthUrl] = useState("");
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false);

  // 4: Ollama / Local LLM state
  const [llmStatus, setLlmStatus] = useState<LocalLLMStatus | null>(null);
  const [llmEndpointNote, setLlmEndpointNote] = useState("");
  const [llmEngine, setLlmEngine] = useState<"ollama" | "llamacpp">("ollama");
  const [llmBaseUrl, setLlmBaseUrl] = useState("http://127.0.0.1:11434/v1");
  const [ollamaRootUrl, setOllamaRootUrl] = useState("http://127.0.0.1:11434");
  const [llmActiveModel, setLlmActiveModel] = useState("gemma3:4b");
  const [llmTimeout, setLlmTimeout] = useState(180);
  const [autoUnloadVram, setAutoUnloadVram] = useState(true);
  const [pullModelName, setPullModelName] = useState("gemma3:4b");
  const [llmTestResult, setLlmTestResult] = useState("");

  // 5-6: Piper & F5-TTS state + Voice Preview
  const [ttsStatus, setTtsStatus] = useState<LocalTTSStatus | null>(null);
  const [ttsEndpointNote, setTtsEndpointNote] = useState("");
  const [piperBin, setPiperBin] = useState("piper");
  const [piperModelsDir, setPiperModelsDir] = useState("data/models/piper");
  const [piperVoice, setPiperVoice] = useState("vi_VN-vais1000-medium");
  const [piperRate, setPiperRate] = useState(1.0);
  const [f5Endpoint, setF5Endpoint] = useState("http://127.0.0.1:8188");
  const [f5CheckpointDir, setF5CheckpointDir] = useState("data/models/f5tts");
  const [f5Voice, setF5Voice] = useState("f5_vi_vivoice_narrator");
  const [f5RefAudio, setF5RefAudio] = useState("");
  const [f5GpuHandoff, setF5GpuHandoff] = useState(true);

  const [previewEngine, setPreviewEngine] = useState<"piper" | "f5tts">("piper");
  const [previewVoiceId, setPreviewVoiceId] = useState("vi_VN-vais1000-medium");
  const [previewText, setPreviewText] = useState(
    "Xin chào, đây là bản nghe thử giọng đọc tiếng Việt cục bộ với chi phí 0 USD trên AI Story Factory.",
  );
  const [previewAudioUrl, setPreviewAudioUrl] = useState("");
  const [previewBusy, setPreviewBusy] = useState(false);

  // 7, 9, 12: Per-stage routing & zero-cost / no-paid-fallback policy
  const [stages, setStages] = useState<StageRouteConfig[]>(DEFAULT_STAGE_DEFINITIONS);
  const [routingEndpointNote, setRoutingEndpointNote] = useState("");
  const [allowPaidFallback, setAllowPaidFallback] = useState(false);
  const [paidFallbackConfirmOpen, setPaidFallbackConfirmOpen] = useState(false);

  // 8 & 10: System resources (CPU, RAM, VRAM) & Model downloads
  const [resources, setResources] = useState<SystemResourcesSnapshot | null>(null);
  const [resourcesEndpointNote, setResourcesEndpointNote] = useState("");
  const [downloads, setDownloads] = useState<ModelDownloadProgress[]>([]);
  const [downloadsEndpointNote, setDownloadsEndpointNote] = useState("");

  useEffect(() => {
    return () => {
      if (previewAudioUrl) URL.revokeObjectURL(previewAudioUrl);
    };
  }, [previewAudioUrl]);

  const refreshAll = useCallback(async () => {
    if (!backendReady) return;
    const [authRes, llmRes, ttsRes, routeRes, resRes, dlRes] = await Promise.all([
      fetchOpenAIAuthStatus(),
      fetchLocalLLMStatus(),
      fetchLocalTTSStatus(),
      fetchStageRouting(),
      fetchSystemResources(),
      fetchModelDownloads(),
    ]);

    if (authRes.ok) {
      setAuthStatus(authRes.data);
      setAuthEndpointNote(authRes.data.message || "");
    } else {
      setAuthStatus({
        state: authRes.unavailable ? "unavailable" : "disconnected",
        connected: false,
        mode: "ACCOUNT_MODE",
        account_id: null,
        email: null,
        message: authRes.message,
      });
      setAuthEndpointNote(authRes.message);
    }

    if (llmRes.ok) {
      setLlmStatus(llmRes.data);
      setLlmEndpointNote(llmRes.data.error || "");
      setLlmEngine(llmRes.data.engine);
      setLlmBaseUrl(llmRes.data.base_url);
      setOllamaRootUrl(llmRes.data.ollama_root_url || "http://127.0.0.1:11434");
      if (llmRes.data.active_model) setLlmActiveModel(llmRes.data.active_model);
      setLlmTimeout(llmRes.data.timeout || 180);
      setAutoUnloadVram(Boolean(llmRes.data.auto_unload_vram));
    } else {
      setLlmStatus(null);
      setLlmEndpointNote(llmRes.message);
    }

    if (ttsRes.ok) {
      setTtsStatus(ttsRes.data);
      setTtsEndpointNote(ttsRes.data.piper.error || "");
      setPiperBin(ttsRes.data.piper.binary_path || "piper");
      setPiperModelsDir(ttsRes.data.piper.models_dir || "data/models/piper");
      if (ttsRes.data.piper.default_voice) {
        setPiperVoice(ttsRes.data.piper.default_voice);
        setPreviewVoiceId(ttsRes.data.piper.default_voice);
      }
      setPiperRate(ttsRes.data.piper.speaking_rate || 1.0);
      setF5Endpoint(ttsRes.data.f5tts.endpoint_url || "http://127.0.0.1:8188");
      setF5CheckpointDir(ttsRes.data.f5tts.checkpoint_dir || "data/models/f5tts");
      if (ttsRes.data.f5tts.default_voice) setF5Voice(ttsRes.data.f5tts.default_voice);
      setF5RefAudio(ttsRes.data.f5tts.reference_audio_path || "");
      setF5GpuHandoff(Boolean(ttsRes.data.f5tts.gpu_handoff_enabled));
    } else {
      setTtsStatus(null);
      setTtsEndpointNote(ttsRes.message);
    }

    if (routeRes.ok) {
      setRoutingEndpointNote("");
      if (Array.isArray(routeRes.data.stages) && routeRes.data.stages.length > 0) {
        setStages(routeRes.data.stages);
      }
      onZeroApiCostChange(Boolean(routeRes.data.zero_api_cost_mode));
      setAllowPaidFallback(Boolean(routeRes.data.allow_paid_fallback) && !routeRes.data.zero_api_cost_mode);
    } else {
      setRoutingEndpointNote(routeRes.message);
    }

    if (resRes.ok) {
      setResources(resRes.data);
      setResourcesEndpointNote("");
    } else {
      setResources(null);
      setResourcesEndpointNote(resRes.message);
    }

    if (dlRes.ok) {
      setDownloads(Array.isArray(dlRes.data.items) ? dlRes.data.items : []);
      setDownloadsEndpointNote("");
    } else {
      setDownloads([]);
      setDownloadsEndpointNote(dlRes.message);
    }
  }, [backendReady, onZeroApiCostChange]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  // Requirement 11: Compute live availability warnings for every configured stage
  const hasEnabledPaidApiProvider = useMemo(
    () => providers.some((p) => p.id !== "mock" && Boolean(p.enabled) && Boolean(p.has_key) && p.budget > 0),
    [providers],
  );

  const stageWarnings = useMemo(() => {
    const warnings: { stage: string; mode: V12ExecutionMode; reason: string }[] = [];
    for (const s of stages) {
      if (s.execution_mode === "ACCOUNT_MODE") {
        if (authStatus.state !== "connected" || authStatus.inference_enabled === false) {
          const reasonMap: Record<ChatGPTAuthState, string> = {
            disconnected: "Tài khoản ChatGPT chưa đăng nhập.",
            expired: "Phiên ChatGPT đã hết hạn — cần đăng nhập lại.",
            quota_exhausted: "Tài khoản ChatGPT đã hết quota (không tự fallback sang API trả phí).",
            unavailable: "Endpoint OAuth ChatGPT chưa sẵn sàng trên Backend.",
            connected: "Chưa bật suy luận LIVE từ tài khoản.",
          };
          warnings.push({ stage: s.stage, mode: s.execution_mode, reason: reasonMap[authStatus.state] });
        }
      } else if (s.execution_mode === "LOCAL_MODE") {
        if (s.category === "tts") {
          const piperReady = Boolean(ttsStatus?.piper.installed);
          const f5Ready = Boolean(ttsStatus?.f5tts.installed);
          if (!piperReady && !f5Ready) {
            warnings.push({
              stage: s.stage,
              mode: s.execution_mode,
              reason: "Piper TTS và F5-TTS cục bộ đều chưa được cài đặt hoặc chưa khả dụng.",
            });
          }
        } else if (!llmStatus?.reachable || llmStatus.error) {
          warnings.push({
            stage: s.stage,
            mode: s.execution_mode,
            reason: llmStatus?.error || "Ollama / Local LLM chưa kết nối được tại loopback 127.0.0.1.",
          });
        }
      } else if (s.execution_mode === "API_MODE") {
        if (zeroApiCostMode) {
          warnings.push({
            stage: s.stage,
            mode: s.execution_mode,
            reason: "Chế độ không phát sinh phí API ($0) đang bật — bị chặn gọi API trả phí.",
          });
        } else if (!hasEnabledPaidApiProvider) {
          warnings.push({
            stage: s.stage,
            mode: s.execution_mode,
            reason: "Chưa có nhà cung cấp API Key trả phí nào được bật và cấp ngân sách.",
          });
        }
      }
    }
    return warnings;
  }, [stages, authStatus.state, authStatus.inference_enabled, llmStatus, ttsStatus, zeroApiCostMode, hasEnabledPaidApiProvider]);

  const warningByStage = useMemo(() => {
    const map = new Map<string, string>();
    for (const w of stageWarnings) map.set(w.stage, w.reason);
    return map;
  }, [stageWarnings]);

  async function handleStartChatGPTLogin() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await startOpenAIOAuth();
      if (!isOfficialOpenAIAuthUrl(res.auth_url)) {
        throw new Error(
          "URL đăng nhập không thuộc tên miền chính thức https://auth.openai.com/api/accounts/authorize. Đã hủy để bảo vệ tài khoản.",
        );
      }
      setPendingAuthUrl(res.auth_url);
      window.open(res.auth_url, "_blank", "noopener,noreferrer");
      const msg =
        "Đã mở trang đăng nhập ChatGPT chính thức (OAuth 2.0 + PKCE). Sau khi xác nhận trên OpenAI, nhấn Làm mới để cập nhật trạng thái.";
      setNotice(msg);
      onNotify("info", msg);
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handleLogoutAndRevoke() {
    setLogoutConfirmOpen(false);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await logoutOpenAIOAuth();
      setPendingAuthUrl("");
      const msg = res.revoked_remote
        ? "Đã đăng xuất, thu hồi quyền tại OpenAI và xóa token khỏi Windows Credential Manager."
        : "Đã đăng xuất và xóa token khỏi Windows Credential Manager (thu hồi từ xa best-effort chưa xác nhận).";
      setNotice(msg);
      onNotify("success", msg);
      await refreshAll();
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveLocalLLM(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setNotice("");
    if (!isLoopbackHttpUrl(llmBaseUrl)) {
      const msg =
        "Địa chỉ Local LLM bắt buộc dùng loopback http://127.0.0.1:<port> hoặc http://localhost:<port>. Đã từ chối URL ngoài máy.";
      setError(msg);
      onNotify("error", msg);
      return;
    }
    if (llmEngine === "ollama" && !isLoopbackHttpUrl(ollamaRootUrl)) {
      const msg = "Ollama Root URL bắt buộc dùng loopback http://127.0.0.1:<port> hoặc http://localhost:<port>.";
      setError(msg);
      onNotify("error", msg);
      return;
    }
    setBusy(true);
    try {
      const updated = await saveLocalLLMConfig({
        engine: llmEngine,
        base_url: llmBaseUrl.trim(),
        ollama_root_url: ollamaRootUrl.trim(),
        active_model: llmActiveModel.trim(),
        timeout: llmTimeout,
        auto_unload_vram: autoUnloadVram,
      });
      setLlmStatus(updated);
      setLlmEndpointNote(updated.error || "");
      setNotice("Đã lưu cấu hình Local LLM (chi phí 0 USD).");
      onNotify("success", "Đã lưu cấu hình Local LLM.");
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handleTestLocalLLM() {
    setError("");
    setLlmTestResult("");
    if (!isLoopbackHttpUrl(llmBaseUrl)) {
      setError("Chỉ cho phép kiểm tra kết nối loopback http://127.0.0.1 hoặc http://localhost.");
      return;
    }
    setBusy(true);
    try {
      const res = await testLocalLLMConnection({ engine: llmEngine, base_url: llmBaseUrl.trim() });
      if (res.reachable) {
        const summary = `Kết nối thành công (${res.models.length} model${
          res.latency_ms ? `, ${res.latency_ms} ms` : ""
        }): ${res.models.join(", ") || "chưa tải model"}.`;
        setLlmTestResult(summary);
        onNotify("success", summary);
      } else {
        const msg = res.error || "Không thể kết nối tới Local LLM tại địa chỉ loopback.";
        setLlmTestResult(msg);
        onNotify("warning", msg);
      }
      await refreshAll();
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handleUnloadVram() {
    setBusy(true);
    setError("");
    try {
      const res = await unloadLocalLLMModel(llmActiveModel);
      const msg = res.unloaded
        ? `Đã giải phóng VRAM cho model ${res.model} (keep_alive: 0).`
        : `Không thể giải phóng model ${res.model} (Ollama có thể chưa nạp model).`;
      setNotice(msg);
      onNotify(res.unloaded ? "success" : "warning", msg);
      await refreshAll();
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handlePullModel() {
    if (!pullModelName.trim()) return;
    setBusy(true);
    setError("");
    try {
      const res = await pullLocalLLMModel(pullModelName.trim());
      const msg = `Đã bắt đầu tải model ${res.model} (trạng thái: ${res.status}).`;
      setNotice(msg);
      onNotify("info", msg);
      await refreshAll();
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveLocalTTS(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setNotice("");
    if (f5Endpoint.trim() && !isLoopbackHttpUrl(f5Endpoint)) {
      const msg = "F5-TTS Endpoint bắt buộc dùng loopback http://127.0.0.1:<port> hoặc http://localhost:<port>.";
      setError(msg);
      onNotify("error", msg);
      return;
    }
    setBusy(true);
    try {
      const updated = await saveLocalTTSConfig({
        piper: {
          binary_path: piperBin.trim(),
          models_dir: piperModelsDir.trim(),
          default_voice: piperVoice.trim(),
          speaking_rate: piperRate,
        },
        f5tts: {
          endpoint_url: f5Endpoint.trim(),
          checkpoint_dir: f5CheckpointDir.trim(),
          default_voice: f5Voice.trim(),
          reference_audio_path: f5RefAudio.trim(),
          gpu_handoff_enabled: f5GpuHandoff,
        },
      });
      setTtsStatus(updated);
      setNotice("Đã lưu cấu hình Piper & F5-TTS cục bộ (0 USD).");
      onNotify("success", "Đã lưu cấu hình Local TTS.");
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handleInstallTTSModel(engine: "piper" | "f5tts", modelId: string) {
    setBusy(true);
    setError("");
    try {
      const res = await installLocalTTSModel(engine, modelId);
      const msg = `Đã gửi yêu cầu cài model ${res.model_id} (${res.engine}): ${res.status}.`;
      setNotice(msg);
      onNotify("info", msg);
      await refreshAll();
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function handlePreviewLocalVoice(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!previewText.trim()) return;
    setPreviewBusy(true);
    setError("");
    try {
      const blob = await previewLocalTTSVoice({
        engine: previewEngine,
        voice_id: previewVoiceId,
        text: previewText.trim(),
        speaking_rate: piperRate,
      });
      if (previewAudioUrl) URL.revokeObjectURL(previewAudioUrl);
      const url = URL.createObjectURL(blob);
      setPreviewAudioUrl(url);
      onNotify("success", `Đã tạo bản nghe thử giọng ${previewVoiceId} (${previewEngine}, 0 USD).`);
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setPreviewBusy(false);
    }
  }

  function applyPreset(preset: "local" | "hybrid" | "mock") {
    setStages((prev) =>
      prev.map((s) => {
        if (preset === "mock") {
          return {
            ...s,
            execution_mode: "MOCK_MODE",
            provider_hint: s.category === "tts" ? "mock_tts" : "mock",
            allow_paid_fallback: false,
          };
        }
        if (preset === "local") {
          return {
            ...s,
            execution_mode: "LOCAL_MODE",
            provider_hint: s.category === "tts" ? "local_piper" : "local_ollama",
            allow_paid_fallback: false,
          };
        }
        const useAccount = ["P01", "P02", "P03", "P04", "P05", "P09"].includes(s.stage);
        return {
          ...s,
          execution_mode: useAccount ? "ACCOUNT_MODE" : "LOCAL_MODE",
          provider_hint:
            s.category === "tts"
              ? "local_piper"
              : useAccount
                ? "openai_account"
                : "local_ollama",
          allow_paid_fallback: false,
        };
      }),
    );
    setAllowPaidFallback(false);
    onNotify(
      "info",
      preset === "local"
        ? "Đã chọn mẫu 100% Local ($0 API). Nhấn Lưu cấu hình định tuyến để áp dụng."
        : preset === "hybrid"
          ? "Đã chọn mẫu Hybrid ChatGPT Plus + Local ($0 API). Nhấn Lưu cấu hình định tuyến để áp dụng."
          : "Đã chọn mẫu Toàn bộ MOCK (Kiểm thử).",
    );
  }

  function updateStageMode(stageCode: string, nextMode: V12ExecutionMode) {
    if (zeroApiCostMode && nextMode === "API_MODE") {
      onNotify(
        "warning",
        "Chế độ không phát sinh phí API ($0) đang bật. Tắt chế độ $0 nếu bạn muốn chọn API trả phí.",
      );
      return;
    }
    setStages((prev) =>
      prev.map((s) =>
        s.stage === stageCode
          ? {
              ...s,
              execution_mode: nextMode,
              allow_paid_fallback: false,
              provider_hint:
                nextMode === "MOCK_MODE"
                  ? s.category === "tts"
                    ? "mock_tts"
                    : "mock"
                  : nextMode === "LOCAL_MODE"
                    ? s.category === "tts"
                      ? "local_piper"
                      : "local_ollama"
                    : nextMode === "ACCOUNT_MODE"
                      ? "openai_account"
                      : "openai",
            }
          : s,
      ),
    );
  }

  async function handleSaveRouting() {
    setBusy(true);
    setError("");
    setNotice("");
    const safeAllowFallback = zeroApiCostMode ? false : allowPaidFallback;
    try {
      const updated = await saveStageRouting({
        zero_api_cost_mode: zeroApiCostMode,
        allow_paid_fallback: safeAllowFallback,
        stages: stages.map((s) => ({
          ...s,
          allow_paid_fallback: safeAllowFallback,
        })),
      });
      setStages(updated.stages);
      onZeroApiCostChange(Boolean(updated.zero_api_cost_mode));
      setAllowPaidFallback(Boolean(updated.allow_paid_fallback) && !updated.zero_api_cost_mode);
      setNotice("Đã lưu cấu hình. Chọn Hồ sơ đã lưu tại Xưởng Local cho tác vụ mới.");
      onNotify("success", "Đã lưu định tuyến AI V1.2.");
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  function toggleZeroApiCost(next: boolean) {
    onZeroApiCostChange(next);
    if (next) {
      setAllowPaidFallback(false);
      setStages((prev) =>
        prev.map((s) =>
          s.execution_mode === "API_MODE"
            ? {
                ...s,
                execution_mode: "LOCAL_MODE",
                provider_hint: s.category === "tts" ? "local_piper" : "local_ollama",
                allow_paid_fallback: false,
              }
            : { ...s, allow_paid_fallback: false },
        ),
      );
      onNotify(
        "success",
        "Đã bật Chế độ không phát sinh phí API ($0). Mọi công đoạn API trả phí và fallback trả phí đã bị khóa.",
      );
    } else {
      onNotify(
        "warning",
        "Đã tắt Chế độ $0 API. Hệ thống vẫn giữ mặc định KHÔNG tự động fallback sang API trả phí.",
      );
    }
  }

  const authMeta = AUTH_STATE_META[authStatus.state];

  return (
    <div>
      <PageHeader
        eyebrow="V1.2 · ACCOUNT & LOCAL AI EDITION"
        title="Tài khoản ChatGPT & Local AI"
        description="Kết nối tài khoản ChatGPT chính thức (OAuth 2.0 + PKCE), cấu hình Ollama/Local LLM, Piper & F5-TTS tiếng Việt, chọn phương thức AI theo từng công đoạn và giám sát CPU/RAM/VRAM với chính sách 0 phát sinh phí API."
        actions={
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={busy || !backendReady}
            onClick={() => void refreshAll()}
          >
            <RefreshCw className="w-4 h-4" />
            Làm mới trạng thái
          </button>
        }
      />

      {/* Requirement 9 & 12: Zero-API-Cost Mode & No-Paid-Fallback Banner */}
      <div className="asf-card asf-card-pad mb-4 flex flex-wrap items-center justify-between gap-3 border-emerald-500/40">
        <div className="flex items-start gap-3 min-w-0">
          <div className="p-2 rounded-lg bg-[var(--success-bg)] text-[var(--success-text)] shrink-0">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <strong className="text-sm">Chế độ không phát sinh phí API ($0 API)</strong>
              <StatusBadge
                status={zeroApiCostMode ? "COMPLETED" : "WAITING_RETRY"}
                label={zeroApiCostMode ? "ĐANG BẬT · $0 PHÍ API" : "ĐANG TẮT"}
              />
              <span className="badge badge-mock">
                <Lock className="w-3 h-3" />
                {allowPaidFallback && !zeroApiCostMode
                  ? "Fallback trả phí: Bật thủ công"
                  : "Không tự fallback sang API trả phí"}
              </span>
            </div>
            <p className="text-xs text-[var(--text-muted)] mt-1 mb-0">
              Xưởng Local dùng cấu hình đã lưu khi cả 14 bước đều chọn LOCAL. Suy luận bằng tài khoản đang khóa. Chỉ cho phép <strong>LOCAL_MODE</strong>, <strong>ACCOUNT_MODE</strong> (trong hạn mức gói ChatGPT, không mua thêm credit) và <strong>MOCK_MODE</strong>. Khi hết quota hoặc lỗi kết nối, hệ thống dừng lịch sự và tuyệt đối không tự chuyển sang API trả phí.
            </p>
          </div>
        </div>
        <label className="!flex items-center gap-2 text-xs font-semibold shrink-0 cursor-pointer">
          <input
            type="checkbox"
            disabled aria-label="Bật chế độ không phát sinh phí API"
            checked={zeroApiCostMode}
            onChange={(e) => toggleZeroApiCost(e.target.checked)}
          />
          <span>Khóa $0 phí API</span>
        </label>
      </div>

      {/* Requirement 11: Prominent Warning when selected stage method is unavailable */}
      {stageWarnings.length > 0 && (
        <div role="alert" className="asf-alert my-3 flex flex-col gap-1.5">
          <div className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>
              Cảnh báo: {stageWarnings.length} công đoạn đang chọn phương thức AI không khả dụng
            </span>
          </div>
          <ul className="m-0 pl-5 text-xs flex flex-col gap-1">
            {stageWarnings.slice(0, 5).map((w) => (
              <li key={w.stage}>
                <strong>{w.stage}</strong> ({w.mode}): {w.reason}
              </li>
            ))}
            {stageWarnings.length > 5 && (
              <li>... và {stageWarnings.length - 5} công đoạn khác (xem tab Định tuyến công đoạn).</li>
            )}
          </ul>
        </div>
      )}

      {error && <ErrorState message={error} onRetry={() => void refreshAll()} />}
      {notice && (
        <div className="asf-alert asf-alert-success my-3" aria-live="polite">
          {notice}
        </div>
      )}

      {/* Quick live status summary cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
        <div className="asf-card asf-card-pad flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-[var(--text-muted)]">CHATGPT ACCOUNT MODE</span>
          <div className="flex items-center gap-2 flex-wrap">
            <StatusBadge status={authMeta.badgeStatus} label={authMeta.label} />
          </div>
          <span className="text-xs text-[var(--text-muted)] truncate">
            {authStatus.email || authStatus.account_id || "Chưa có phiên OAuth"}
          </span>
        </div>

        <div className="asf-card asf-card-pad flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-[var(--text-muted)]">LOCAL LLM (OLLAMA)</span>
          <div className="flex items-center gap-2 flex-wrap">
            <StatusBadge
              status={llmStatus?.reachable ? "COMPLETED" : "PAUSED"}
              label={llmStatus?.reachable ? "Đang kết nối" : "Chưa kết nối"}
            />
          </div>
          <span className="text-xs text-[var(--text-muted)] truncate">
            {llmStatus?.active_model || llmBaseUrl}
          </span>
        </div>

        <div className="asf-card asf-card-pad flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-[var(--text-muted)]">LOCAL TTS (PIPER / F5-TTS)</span>
          <div className="flex items-center gap-2 flex-wrap">
            <StatusBadge
              status={ttsStatus?.piper.installed ? "COMPLETED" : "PAUSED"}
              label={ttsStatus?.piper.installed ? "Piper OK" : "Piper chưa cài"}
            />
            <StatusBadge
              status={ttsStatus?.f5tts.installed ? "COMPLETED" : "PAUSED"}
              label={ttsStatus?.f5tts.installed ? "F5-TTS OK" : "F5-TTS chưa cài"}
            />
          </div>
          <span className="text-xs text-[var(--text-muted)]">0 USD · Offline tiếng Việt</span>
        </div>

        <div className="asf-card asf-card-pad flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-[var(--text-muted)]">CPU · RAM · VRAM</span>
          {resources ? (
            <>
              <div className="text-xs font-semibold">
                CPU {resources.cpu_percent === null ? "—" : Math.round(resources.cpu_percent) + "%"} · RAM {resources.ram_percent === null ? "—" : Math.round(resources.ram_percent) + "%"}
                {resources.gpu_available && resources.vram_percent !== null
                  ? ` · VRAM ${Math.round(resources.vram_percent)}%`
                  : ""}
              </div>
              <span className="text-xs text-[var(--text-muted)] truncate">
                {resources.gpu_name || "Chưa có số liệu GPU"} · Slot: {resources.gpu_slot}
              </span>
            </>
          ) : (
            <span className="text-xs text-[var(--text-muted)]">
              Chưa khả dụng (chờ API tài nguyên)
            </span>
          )}
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="asf-tabs mb-5" role="tablist" aria-label="Cấu hình Tài khoản và Local AI">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "account"}
          aria-pressed={tab === "account"}
          className="asf-tab"
          onClick={() => setTab("account")}
        >
          <LogIn className="w-3.5 h-3.5 inline mr-1" />
          Tài khoản ChatGPT
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "local-llm"}
          aria-pressed={tab === "local-llm"}
          className="asf-tab"
          onClick={() => setTab("local-llm")}
        >
          <Laptop className="w-3.5 h-3.5 inline mr-1" />
          Ollama &amp; Local LLM
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "local-tts"}
          aria-pressed={tab === "local-tts"}
          className="asf-tab"
          onClick={() => setTab("local-tts")}
        >
          <Mic className="w-3.5 h-3.5 inline mr-1" />
          Piper &amp; F5-TTS
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "routing"}
          aria-pressed={tab === "routing"}
          className="asf-tab"
          onClick={() => setTab("routing")}
        >
          <Route className="w-3.5 h-3.5 inline mr-1" />
          Định tuyến công đoạn ({stages.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "resources"}
          aria-pressed={tab === "resources"}
          className="asf-tab"
          onClick={() => setTab("resources")}
        >
          <Cpu className="w-3.5 h-3.5 inline mr-1" />
          CPU/RAM/VRAM &amp; Tải model
        </button>
      </div>

      {/* TAB 1: ChatGPT Official OAuth Account Mode (Requirements 1, 2, 3, 12) */}
      {tab === "account" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <section className="asf-card asf-card-pad flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <h2 className="text-base font-bold m-0 flex items-center gap-2">
                <LogIn className="w-4 h-4 text-[var(--accent)]" />
                Đăng nhập ChatGPT chính thức (OAuth 2.0 + PKCE)
              </h2>
              <StatusBadge status={authMeta.badgeStatus} label={authMeta.label} />
            </div>

            <p className="text-xs text-[var(--text-muted)] m-0">{authMeta.description}</p>

            {authEndpointNote && (
              <div className="asf-alert asf-alert-info text-xs">{authEndpointNote}</div>
            )}

            {authStatus.state === "quota_exhausted" && (
              <div role="alert" className="asf-alert text-xs flex flex-col gap-1">
                <strong>Đã hết quota gói ChatGPT (HTTP 429 / Weekly Cap)</strong>
                <span>
                  {authStatus.retry_after_seconds
                    ? `Thời gian chờ dự kiến: ${authStatus.retry_after_seconds} giây.`
                    : "Worker đã tạm dừng lịch sự."}
                  {authStatus.quota_reset_at
                    ? ` Làm mới lúc: ${formatDateTime(authStatus.quota_reset_at)}.`
                    : ""}
                </span>
                <span>
                  Chính sách ZERO-SURPRISE-BILLING: Hệ thống tuyệt đối không tự chuyển sang API trả phí và không tự mua thêm credit.
                </span>
              </div>
            )}

            <dl className="text-xs flex flex-col gap-2 m-0 p-3 rounded-lg bg-[var(--surface-2)] border border-[var(--border)]">
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Trạng thái kết nối:</dt>
                <dd className="font-semibold m-0">{authMeta.label}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Email tài khoản:</dt>
                <dd className="m-0">{authStatus.email || "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Account ID:</dt>
                <dd className="mono m-0">{authStatus.account_id || "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Scope được cấp:</dt>
                <dd className="mono m-0 text-right">{authStatus.scope || "—"}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-[var(--text-muted)]">Hết hạn token:</dt>
                <dd className="m-0">
                  {authStatus.expires_at ? formatDateTime(authStatus.expires_at) : "—"}
                </dd>
              </div>
            </dl>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy || !backendReady}
                onClick={() => void handleStartChatGPTLogin()}
              >
                <ExternalLink className="w-4 h-4" />
                {authStatus.state === "expired"
                  ? "Đăng nhập lại với ChatGPT"
                  : "Đăng nhập với ChatGPT (OAuth chính thức)"}
              </button>

              {(authStatus.state === "connected" ||
                authStatus.state === "expired" ||
                authStatus.state === "quota_exhausted") && (
                <button
                  type="button"
                  className="btn btn-danger"
                  disabled={busy}
                  onClick={() => setLogoutConfirmOpen(true)}
                >
                  <LogOut className="w-4 h-4" />
                  Đăng xuất &amp; Thu hồi quyền
                </button>
              )}
            </div>

            {pendingAuthUrl && (
              <div className="text-xs p-2.5 rounded-lg bg-[var(--surface-2)] border border-[var(--border)]">
                <div className="font-semibold mb-1">Liên kết OAuth chính thức đã tạo:</div>
                <a
                  href={pendingAuthUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-[var(--accent-text)] underline break-all"
                >
                  Mở lại trang đăng nhập auth.openai.com
                </a>
              </div>
            )}
          </section>

          <section className="asf-card asf-card-pad flex flex-col gap-3">
            <h2 className="text-base font-bold m-0 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-[var(--accent)]" />
              Cam kết bảo mật OAuth &amp; Quyền truy cập
            </h2>
            <ul className="text-xs text-[var(--text-muted)] m-0 pl-5 flex flex-col gap-2">
              <li>
                <strong>Không bao giờ yêu cầu mật khẩu ChatGPT trong LocalWeb:</strong> Quá trình xác thực diễn ra trực tiếp trên tên miền chính thức <code>https://auth.openai.com/api/accounts/authorize</code> với PKCE S256 và loopback callback <code>127.0.0.1</code>.
              </li>
              <li>
                <strong>Không lưu token trong localStorage / sessionStorage:</strong> Toàn bộ OAuth token được lưu độc quyền trong <strong>Windows Credential Manager</strong> (<code>ASF:oauth:openai</code>) và không bao giờ trả về trình duyệt hay ghi vào log.
              </li>
              <li>
                <strong>Không đọc lịch sử chat cá nhân:</strong> Chỉ sử dụng scope <code>chatgpt.tokens.use.direct</code> cho inference theo hạn mức gói Plus/Pro.
              </li>
              <li>
                <strong>Không tự fallback sang API trả phí:</strong> Khi nhận <code>429</code> hoặc chạm giới hạn tuần, hệ thống dừng lịch sự ở trạng thái <strong>Hết quota</strong> và không tự động trừ tiền API Key.
              </li>
              <li>
                <strong>Chính sách nhà cung cấp khác:</strong> Không triển khai Account OAuth cho Claude (vi phạm ToS); Gemini sử dụng API Key Free Tier ($0) hoặc Monthly Cloud Credits trong mục Nhà cung cấp AI.
              </li>
            </ul>
          </section>
        </div>
      )}

      {/* TAB 2: Ollama & Local LLM (Requirements 4, 10) */}
      {tab === "local-llm" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <section className="asf-card asf-card-pad flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <h2 className="text-base font-bold m-0 flex items-center gap-2">
                <Laptop className="w-4 h-4 text-[var(--accent)]" />
                Cấu hình Ollama &amp; Local LLM
              </h2>
              <StatusBadge
                status={llmStatus?.reachable ? "COMPLETED" : "PAUSED"}
                label={llmStatus?.reachable ? "Đã kết nối cục bộ" : "Chưa kết nối"}
              />
            </div>

            {llmEndpointNote && (
              <div className="asf-alert asf-alert-info text-xs">{llmEndpointNote}</div>
            )}

            <form onSubmit={handleSaveLocalLLM} className="flex flex-col gap-3">
              <label>
                Engine Local LLM
                <select
                  aria-label="Engine Local LLM"
                  value={llmEngine}
                  onChange={(e) => {
                    const next = e.target.value as "ollama" | "llamacpp";
                    setLlmEngine(next);
                    setLlmBaseUrl(
                      next === "ollama"
                        ? "http://127.0.0.1:11434/v1"
                        : "http://127.0.0.1:8080/v1",
                    );
                  }}
                >
                  <option value="ollama">Ollama (OpenAI-compatible · 127.0.0.1:11434)</option>
                  <option value="llamacpp" disabled>llama.cpp server (llama-server · 127.0.0.1:8080)</option>
                </select>
              </label>

              <label>
                Base URL (chỉ chấp nhận loopback 127.0.0.1 / localhost)
                <input
                  type="url"
                  required
                  value={llmBaseUrl}
                  onChange={(e) => setLlmBaseUrl(e.target.value)}
                  placeholder="http://127.0.0.1:11434/v1"
                />
              </label>

              {llmEngine === "ollama" && (
                <label>
                  Ollama Root URL (dùng để giải phóng VRAM keep_alive: 0)
                  <input
                    type="url"
                    required
                    value={ollamaRootUrl}
                    onChange={(e) => setOllamaRootUrl(e.target.value)}
                    placeholder="http://127.0.0.1:11434"
                  />
                </label>
              )}

              <label>
                Model đang chọn
                <input
                  list="v12-local-llm-models"
                  required
                  value={llmActiveModel}
                  onChange={(e) => setLlmActiveModel(e.target.value)}
                  placeholder="qwen2.5:7b-instruct-q4_K_M"
                />
              </label>
              <datalist id="v12-local-llm-models">
                {Array.from(
                  new Set([
                    ...RECOMMENDED_OLLAMA_MODELS,
                    ...(llmStatus?.models || []).map((m) => m.name),
                  ]),
                ).map((m) => (
                  <option key={m} value={m} />
                ))}
              </datalist>

              <div className="grid grid-cols-2 gap-3">
                <label>
                  Timeout (giây)
                  <input
                    type="number"
                    min={15}
                    max={600}
                    value={llmTimeout}
                    onChange={(e) => setLlmTimeout(Number(e.target.value))}
                  />
                </label>
                <label className="!flex items-center gap-2 self-end pb-2">
                  <input
                    type="checkbox"
                    checked={autoUnloadVram}
                    onChange={(e) => setAutoUnloadVram(e.target.checked)}
                  />
                  <span className="text-xs">Tự giải phóng VRAM trước khi chạy F5-TTS</span>
                </label>
              </div>

              <div className="flex flex-wrap gap-2">
                <button type="submit" className="btn btn-primary" disabled={busy || !backendReady}>
                  Lưu cấu hình Local LLM
                </button>
                <button
                  type="button"
                  className="btn btn-outline"
                  disabled={busy || !backendReady}
                  onClick={() => void handleTestLocalLLM()}
                >
                  Kiểm tra kết nối Ollama
                </button>
                <button
                  type="button"
                  className="btn btn-soft"
                  disabled={busy || !backendReady}
                  onClick={() => void handleUnloadVram()}
                >
                  <ZapOff className="w-3.5 h-3.5" />
                  Giải phóng VRAM (keep_alive: 0)
                </button>
              </div>
            </form>

            {llmTestResult && (
              <div className="asf-alert asf-alert-info text-xs">{llmTestResult}</div>
            )}
          </section>

          <section className="asf-card asf-card-pad flex flex-col gap-3">
            <h2 className="text-base font-bold m-0 flex items-center gap-2">
              <Download className="w-4 h-4 text-[var(--accent)]" />
              Danh sách model cục bộ &amp; Tải model Ollama
            </h2>
            <p className="text-xs text-[var(--text-muted)] m-0">
              Chỉ dùng model đã xác minh khi Ollama tắt Cloud. Ưu tiên <code>gemma3:4b</code> và duyệt thủ công. Tải từ Internet đang khóa.
            </p>

            <div className="flex gap-2 flex-wrap">
              <input
                aria-label="Tên model cần tải"
                className="flex-1 min-w-[200px]"
                value={pullModelName}
                onChange={(e) => setPullModelName(e.target.value)}
                placeholder="VD: qwen2.5:7b-instruct-q4_K_M"
              />
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled title="Không tải model qua Internet"
                onClick={() => void handlePullModel()}
              >
                <Download className="w-3.5 h-3.5" />
                Tải model
              </button>
            </div>

            {llmStatus?.models && llmStatus.models.length > 0 ? (
              <div className="flex flex-col gap-2">
                {llmStatus.models.map((m) => {
                  const meta = INSTALL_LABELS[m.install_status] || INSTALL_LABELS.not_installed;
                  return (
                    <div
                      key={m.id}
                      className="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] flex flex-col gap-1.5"
                    >
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <strong className="text-xs mono">{m.name}</strong>
                        <div className="flex items-center gap-1.5">
                          <StatusBadge status={meta.status} label={meta.label} />
                          {m.install_status === "installed" && (
                            <button
                              type="button"
                              className="btn btn-outline btn-sm"
                              onClick={() => setLlmActiveModel(m.name)}
                            >
                              Chọn
                            </button>
                          )}
                        </div>
                      </div>
                      <div className="text-[11px] text-[var(--text-muted)]">
                        Kích thước: {fmtBytes(m.size_bytes)}
                        {m.vram_estimate_mb ? ` · Ước tính VRAM: ${fmtMb(m.vram_estimate_mb)}` : ""}
                      </div>
                      {m.install_status === "downloading" && (
                        <ProgressBar
                          value={m.progress_pct || 0}
                          label={`Đang tải (${fmtBytes(m.downloaded_bytes)} / ${fmtBytes(m.total_bytes)})`}
                        />
                      )}
                      {m.error && <div className="text-xs text-[var(--danger-text)]">{m.error}</div>}
                    </div>
                  );
                })}
              </div>
            ) : (
              <EmptyState
                title="Chưa phát hiện model Local LLM nào"
                description="Kiểm tra Ollama, tắt Cloud và dùng model có digest được duyệt."
              />
            )}
          </section>
        </div>
      )}

      {/* TAB 3: Piper & F5-TTS + Voice Preview (Requirements 5, 6, 10) */}
      {tab === "local-tts" && (
        <div className="flex flex-col gap-4">
          {ttsEndpointNote && (
            <div className="asf-alert asf-alert-info text-xs">{ttsEndpointNote}</div>
          )}

          <form onSubmit={handleSaveLocalTTS} className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <section className="asf-card asf-card-pad flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <h2 className="text-base font-bold m-0 flex items-center gap-2">
                  <Mic className="w-4 h-4 text-[var(--accent)]" />
                  Piper TTS (CPU ONNX · 0 VRAM · 0 USD)
                </h2>
                <StatusBadge
                  status={ttsStatus?.piper.installed ? "COMPLETED" : "PAUSED"}
                  label={ttsStatus?.piper.installed ? "Đã cài đặt" : "Chưa cài đặt"}
                />
              </div>
              <p className="text-xs text-[var(--text-muted)] m-0">
                100% offline mã nguồn mở (MIT/GPL). Chạy trực tiếp trên CPU qua <code>shell=False</code>, không ảnh hưởng VRAM GPU. Không dùng <code>edge-tts</code>.
              </p>

              <label>
                Đường dẫn binary Piper
                <input
                  readOnly value={piperBin}
                  onChange={(e) => setPiperBin(e.target.value)}
                  placeholder="piper hoặc C:\Tools\piper\piper.exe"
                />
              </label>

              <label>
                Thư mục model ONNX (models_dir)
                <input
                  readOnly value={piperModelsDir}
                  onChange={(e) => setPiperModelsDir(e.target.value)}
                  placeholder="data/models/piper"
                />
              </label>

              <div className="grid grid-cols-2 gap-3">
                <label>
                  Giọng Piper mặc định
                  <select value={piperVoice} onChange={(e) => setPiperVoice(e.target.value)}>
                    {(ttsStatus?.piper.available_voices.length ? ttsStatus.piper.available_voices.map(v => ({id: v.id, label: v.name})) : RECOMMENDED_PIPER_VOICES).map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Tốc độ đọc (0.5–2.0)
                  <input
                    type="number"
                    min={0.5}
                    max={2.0}
                    step={0.05}
                    value={piperRate}
                    onChange={(e) => setPiperRate(Number(e.target.value))}
                  />
                </label>
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  disabled title="Không tải model qua Internet"
                  onClick={() => void handleInstallTTSModel("piper", piperVoice)}
                >
                  <Download className="w-3.5 h-3.5" />
                  Tải / Kiểm tra giọng Piper
                </button>
              </div>
            </section>

            <section className="asf-card asf-card-pad flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <h2 className="text-base font-bold m-0 flex items-center gap-2">
                  <Mic className="w-4 h-4 text-[var(--accent)]" />
                  F5-TTS Vietnamese (CUDA GPU · 0 USD)
                </h2>
                <StatusBadge
                  status={ttsStatus?.f5tts.installed ? "COMPLETED" : "PAUSED"}
                  label={ttsStatus?.f5tts.installed ? "Đã cài đặt" : "Chưa cài đặt"}
                />
              </div>
              <p className="text-xs text-[var(--text-muted)] m-0">
                F5-TTS chưa khả dụng trong bản offline. Dùng Piper với model đã cài trong dự án.
              </p>

              <label>
                Endpoint F5-TTS cục bộ (loopback 127.0.0.1 / localhost)
                <input
                  type="url"
                  value={f5Endpoint}
                  disabled onChange={(e) => setF5Endpoint(e.target.value)}
                  placeholder="http://127.0.0.1:8188"
                />
              </label>

              <label>
                Thư mục Checkpoint F5-TTS
                <input
                  value={f5CheckpointDir}
                  disabled onChange={(e) => setF5CheckpointDir(e.target.value)}
                  placeholder="data/models/f5tts"
                />
              </label>

              <label>
                Giọng F5-TTS mặc định
                <select value={f5Voice} disabled onChange={(e) => setF5Voice(e.target.value)}>
                  {RECOMMENDED_F5_VOICES.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </label>

              <label>
                File mẫu giọng tham chiếu 5–10s hợp pháp (tùy chọn)
                <input
                  value={f5RefAudio}
                  disabled onChange={(e) => setF5RefAudio(e.target.value)}
                  placeholder="data/voices/narrator_ref.wav"
                />
              </label>

              <label className="!flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={f5GpuHandoff}
                  disabled onChange={(e) => setF5GpuHandoff(e.target.checked)}
                />
                <span>Bật GPUCoordinator (tự động unload Ollama trước khi chạy F5-TTS)</span>
              </label>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  disabled title="Không tải model qua Internet"
                  onClick={() => void handleInstallTTSModel("f5tts", f5Voice)}
                >
                  <Download className="w-3.5 h-3.5" />
                  Tải / Kiểm tra checkpoint F5-TTS
                </button>
              </div>
            </section>

            <div className="lg:col-span-2 flex justify-end">
              <button type="submit" className="btn btn-primary" disabled={busy || !backendReady}>
                Lưu cấu hình Piper &amp; F5-TTS
              </button>
            </div>
          </form>

          {/* Requirement 6: Interactive Voice Preview */}
          <section className="asf-card asf-card-pad flex flex-col gap-3">
            <h2 className="text-base font-bold m-0 flex items-center gap-2">
              <Volume2 className="w-4 h-4 text-[var(--accent)]" />
              Nghe thử giọng đọc Local TTS (0 USD)
            </h2>
            <form onSubmit={handlePreviewLocalVoice} className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <label>
                Engine nghe thử
                <select
                  aria-label="Engine nghe thử"
                  value={previewEngine}
                  onChange={(e) => {
                    const next = e.target.value as "piper" | "f5tts";
                    setPreviewEngine(next);
                    setPreviewVoiceId(next === "piper" ? piperVoice : f5Voice);
                  }}
                >
                  <option value="piper">Piper TTS (CPU · 0 USD)</option>
                  <option value="f5tts" disabled>F5-TTS Vietnamese (GPU · 0 USD)</option>
                </select>
              </label>

              <label className="md:col-span-2">
                Mã giọng đọc (voice_id)
                <input
                  aria-label="Mã giọng nghe thử"
                  required
                  value={previewVoiceId}
                  onChange={(e) => setPreviewVoiceId(e.target.value)}
                />
              </label>

              <label className="md:col-span-3">
                Câu thoại tiếng Việt nghe thử
                <textarea
                  aria-label="Câu thoại nghe thử"
                  rows={2}
                  maxLength={500}
                  required
                  value={previewText}
                  onChange={(e) => setPreviewText(e.target.value)}
                />
              </label>

              <div className="md:col-span-3 flex flex-wrap items-center gap-3">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={previewBusy || !backendReady}
                >
                  <Volume2 className="w-4 h-4" />
                  {previewBusy ? "Đang tổng hợp giọng..." : "Nghe thử giọng đọc"}
                </button>
                {previewAudioUrl && (
                  <audio
                    controls
                    src={previewAudioUrl}
                    aria-label="Trình phát nghe thử giọng đọc"
                    className="h-9 flex-1 min-w-[240px]"
                  />
                )}
              </div>
            </form>
          </section>
        </div>
      )}

      {/* TAB 4: Per-Stage AI Method Selection (Requirements 7, 9, 11, 12) */}
      {tab === "routing" && (
        <section className="asf-card asf-card-pad flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold m-0 flex items-center gap-2">
                <Route className="w-4 h-4 text-[var(--accent)]" />
                Chọn phương thức AI theo từng công đoạn (P01–P13 &amp; TTS)
              </h2>
              <p className="text-xs text-[var(--text-muted)] mt-1 mb-0">
                Mỗi công đoạn chọn độc lập 1 trong 4 chế độ: <code>MOCK_MODE</code>, <code>LOCAL_MODE</code>, <code>ACCOUNT_MODE</code> hoặc <code>API_MODE</code>.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => applyPreset("local")}
              >
                Mẫu 100% Local ($0)
              </button>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => applyPreset("hybrid")}
              >
                Mẫu Hybrid ChatGPT + Local ($0)
              </button>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                onClick={() => applyPreset("mock")}
              >
                Mẫu MOCK
              </button>
            </div>
          </div>

          {routingEndpointNote && (
            <div className="asf-alert asf-alert-info text-xs">{routingEndpointNote}</div>
          )}

          <div className="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex items-center gap-2">
              <Lock className="w-4 h-4 text-[var(--accent)] shrink-0" />
              <span>
                <strong>Chính sách chống fallback trả phí:</strong> Không tự động chuyển sang API Key trả phí khi ChatGPT hết quota (429) hoặc Local LLM/TTS lỗi kết nối.
              </span>
            </div>
            <label className="!flex items-center gap-2 font-semibold cursor-pointer">
              <input
                type="checkbox"
                aria-label="Cho phép fallback sang API trả phí"
                disabled={zeroApiCostMode}
                checked={!zeroApiCostMode && allowPaidFallback}
                onChange={(e) => {
                  if (e.target.checked) {
                    setPaidFallbackConfirmOpen(true);
                  } else {
                    setAllowPaidFallback(false);
                  }
                }}
              />
              <span>
                {zeroApiCostMode
                  ? "Đã khóa bởi chế độ $0 API"
                  : "Cho phép fallback API trả phí (tắt mặc định)"}
              </span>
            </label>
          </div>

          <div className="table-scroll">
            <table className="asf-table">
              <thead>
                <tr>
                  <th>Công đoạn</th>
                  <th>Phương thức thực thi</th>
                  <th>Nhãn chi phí</th>
                  <th>Trạng thái khả dụng</th>
                </tr>
              </thead>
              <tbody>
                {stages.map((s) => {
                  const warn = warningByStage.get(s.stage);
                  const modeShort =
                    s.execution_mode === "MOCK_MODE"
                      ? "MOCK"
                      : s.execution_mode === "LOCAL_MODE"
                        ? "LOCAL"
                        : s.execution_mode === "ACCOUNT_MODE"
                          ? "ACCOUNT"
                          : "LIVE";
                  return (
                    <tr key={s.stage}>
                      <td className="font-medium text-xs">{s.label}</td>
                      <td>
                        <select
                          aria-label={`Phương thức cho ${s.stage}`}
                          value={s.execution_mode}
                          onChange={(e) =>
                            updateStageMode(s.stage, e.target.value as V12ExecutionMode)
                          }
                        >
                          {MODE_OPTIONS.map((opt) => (
                            <option
                              key={opt.value}
                              value={opt.value}
                              disabled={
                                (zeroApiCostMode && opt.paid) ||
                                (s.category === "tts" && opt.value === "ACCOUNT_MODE")
                              }
                            >
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <ModeIndicator mode={modeShort} />
                      </td>
                      <td className="text-xs">
                        {warn ? (
                          <span className="text-[var(--danger-text)] flex items-center gap-1 font-medium">
                            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                            Không khả dụng: {warn}
                          </span>
                        ) : (
                          <span className="text-[var(--success-text)] flex items-center gap-1 font-medium">
                            <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                            Khả dụng
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="flex justify-end">
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy || !backendReady}
              onClick={() => void handleSaveRouting()}
            >
              Lưu cấu hình định tuyến công đoạn
            </button>
          </div>
        </section>
      )}

      {/* TAB 5: CPU, RAM, VRAM & Model Download Progress (Requirements 8, 10) */}
      {tab === "resources" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <section className="asf-card asf-card-pad flex flex-col gap-3">
            <h2 className="text-base font-bold m-0 flex items-center gap-2">
              <Cpu className="w-4 h-4 text-[var(--accent)]" />
              Giám sát tài nguyên máy (CPU · RAM · VRAM)
            </h2>

            {resourcesEndpointNote && (
              <div className="asf-alert asf-alert-info text-xs">{resourcesEndpointNote}</div>
            )}

            {resources ? (
              <div className="flex flex-col gap-3">
                <div className="p-3 rounded-lg bg-[var(--surface-2)] border border-[var(--border)] flex flex-col gap-2">
                  {resources.cpu_percent !== null && (
                  <ProgressBar
                    value={resources.cpu_percent}
                    label={`CPU (${resources.cpu_cores} luồng${resources.cpu_name ? ` · ${resources.cpu_name}` : ""})`}
                  />
                  )}
                  {resources.ram_percent !== null && (
                  <ProgressBar
                    value={resources.ram_percent}
                    label={`RAM (${fmtMb(resources.ram_used_mb)} / ${fmtMb(resources.ram_total_mb)})`}
                  />
                  )}
                  {resources.gpu_available ? (
                    <ProgressBar
                      value={resources.vram_percent || 0}
                      label={`VRAM (${resources.gpu_name || "NVIDIA GPU"} · ${fmtMb(resources.vram_used_mb)} / ${fmtMb(resources.vram_total_mb)})`}
                    />
                  ) : (
                    <div className="text-xs text-[var(--text-muted)]">
                      GPU CUDA: Chưa đọc được VRAM — khuyến nghị dùng Piper TTS (CPU).
                    </div>
                  )}
                </div>

                <div className="flex items-center justify-between text-xs p-3 rounded-lg border border-[var(--border)]">
                  <span className="text-[var(--text-muted)]">Trạng thái GPUCoordinator:</span>
                  <StatusBadge
                    status={resources.gpu_slot === "idle" ? "COMPLETED" : "RUNNING"}
                    label={
                      resources.gpu_slot === "idle"
                        ? "GPU rảnh (idle)"
                        : resources.gpu_slot === "llm_local"
                          ? "Đang giữ cho Local LLM"
                          : resources.gpu_slot === "tts_f5"
                            ? "Đang giữ cho F5-TTS"
                            : resources.gpu_slot
                    }
                  />
                </div>
              </div>
            ) : (
              <EmptyState
                title="Chưa có dữ liệu CPU / RAM / VRAM"
                description="Backend chưa trả về /api/v1/system/resources. Giao diện không hiển thị số liệu phần cứng giả."
              />
            )}
          </section>

          <section className="asf-card asf-card-pad flex flex-col gap-3">
            <h2 className="text-base font-bold m-0 flex items-center gap-2">
              <HardDrive className="w-4 h-4 text-[var(--accent)]" />
              Tiến độ tải model &amp; Trạng thái cài đặt
            </h2>

            {downloadsEndpointNote && (
              <div className="asf-alert asf-alert-info text-xs">{downloadsEndpointNote}</div>
            )}

            {downloads.length > 0 ? (
              <div className="flex flex-col gap-2.5">
                {downloads.map((d) => {
                  const meta = INSTALL_LABELS[d.status] || INSTALL_LABELS.not_installed;
                  return (
                    <div
                      key={d.id}
                      className="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] flex flex-col gap-1.5"
                    >
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <strong className="text-xs mono">
                          {d.name} <span className="text-[var(--text-muted)]">({d.engine})</span>
                        </strong>
                        <StatusBadge status={meta.status} label={meta.label} />
                      </div>
                      <ProgressBar
                        value={d.progress_pct}
                        label={`${fmtBytes(d.downloaded_bytes)} / ${fmtBytes(d.total_bytes)}`}
                      />
                      {d.message && (
                        <div className="text-[11px] text-[var(--text-muted)]">{d.message}</div>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : (
              <EmptyState
                title="Không có tác vụ tải model đang chạy"
                description="Chế độ offline không tải model từ Internet."
              />
            )}
          </section>
        </div>
      )}

      <ConfirmDialog
        open={logoutConfirmOpen}
        title="Đăng xuất & Thu hồi quyền ChatGPT?"
        danger
        confirmLabel="Đăng xuất & Thu hồi"
        cancelLabel="Hủy"
        message="Hệ thống sẽ gửi yêu cầu thu hồi token tại OpenAI (best-effort) và xóa ngay token khỏi Windows Credential Manager. Các công đoạn dùng ACCOUNT_MODE sẽ chuyển sang trạng thái không khả dụng và KHÔNG tự fallback sang API trả phí."
        onCancel={() => setLogoutConfirmOpen(false)}
        onConfirm={() => void handleLogoutAndRevoke()}
      />

      <ConfirmDialog
        open={paidFallbackConfirmOpen}
        title="Cảnh báo bật fallback sang API trả phí"
        danger
        confirmLabel="Xác nhận bật fallback trả phí"
        cancelLabel="Giữ tắt (Khuyến nghị)"
        message="Mặc định AI Story Factory KHÔNG bao giờ tự chuyển sang API Key trả phí khi ChatGPT hết quota hoặc Local AI lỗi. Chỉ bật tùy chọn này nếu bạn đã cấp ngân sách LIVE và chấp nhận phát sinh chi phí API."
        onCancel={() => setPaidFallbackConfirmOpen(false)}
        onConfirm={() => {
          setAllowPaidFallback(true);
          setPaidFallbackConfirmOpen(false);
        }}
      />
    </div>
  );
}
