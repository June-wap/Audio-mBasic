import { useEffect, useState, type FormEvent } from "react";
import { Mic, Plus, Trash2, Edit3, Volume2 } from "lucide-react";
import { API_BASE, apiRequest, getCsrfToken } from "../services/apiClient";
import type { VoiceProfile } from "../types/api";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingState,
  ModeIndicator,
  PageHeader,
} from "../components/ui";

const PROVIDERS = [
  { id: "mock_tts", label: "MockTTSProvider (MOCK cục bộ · 0 USD)", defaultModel: "mock-vi-v1" },
  { id: "local_piper", label: "Piper TTS (Local CPU ONNX · 0 USD · 0 VRAM)", defaultModel: "vi_VN-vais1000-medium.onnx" },
  { id: "local_f5tts", label: "F5-TTS Vietnamese (Local CUDA GPU · 0 USD)", defaultModel: "f5-tts-vi-vivoice" },
  { id: "openai", label: "OpenAI TTS (LIVE · cần khóa)", defaultModel: "gpt-4o-mini-tts" },
  { id: "google_cloud", label: "Google Cloud TTS (LIVE · cần khóa)", defaultModel: "vi-VN-Neural2" },
];

function isLocalTTSProvider(provider: string): boolean {
  return provider === "local_piper" || provider === "local_f5tts" || provider === "local";
}

export function VoicesPage({
  onNotify,
}: {
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [editing, setEditing] = useState<VoiceProfile | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<VoiceProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [previewSampleText, setPreviewSampleText] = useState(
    "Xin chào, đây là giọng đọc mẫu AI Story Factory.",
  );
  const [previewUrl, setPreviewUrl] = useState("");
  const [previewLabel, setPreviewLabel] = useState("");

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  async function reload() {
    setLoading(true);
    setError("");
    try {
      setVoices(await apiRequest<VoiceProfile[]>("/voices"));
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  async function saveVoice(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formEl = e.currentTarget;
    const f = new FormData(formEl);
    const provider = String(f.get("provider"));
    const body = {
      name: String(f.get("name")),
      provider,
      model: String(f.get("model") || "mock-vi-v1"),
      voice_id: String(f.get("voice_id")),
      language: String(f.get("language") || "vi-VN"),
      speaking_rate: Number(f.get("speaking_rate") || 1.0),
      pitch: Number(f.get("pitch") || 0.0),
      sample_rate: Number(f.get("sample_rate") || 24000),
      description: String(f.get("description") || ""),
      enabled: true,
    };

    setBusy(true);
    setError("");
    try {
      if (editing) {
        await apiRequest(`/voices/${editing.id}`, { method: "PUT", body });
        onNotify("success", `Đã cập nhật hồ sơ giọng “${body.name}”.`);
        setEditing(null);
      } else {
        await apiRequest("/voices", { method: "POST", body });
        formEl.reset();
        onNotify("success", `Đã tạo hồ sơ giọng “${body.name}”.`);
      }
      await reload();
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/voices/${deleteTarget.id}`, { method: "DELETE" });
      onNotify("success", `Đã xóa hồ sơ giọng “${deleteTarget.name}”.`);
      setDeleteTarget(null);
      await reload();
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="E12 · TTS PROVIDER & VOICE MANAGER"
        title="Giọng đọc & TTS"
        description="Quản lý Voice Profile cố định cho từng truyện. Hỗ trợ Local TTS tiếng Việt không phí API (Piper CPU ONNX, F5-TTS GPU), MockTTSProvider (0 USD), OpenAI TTS và Google Cloud TTS."
      />

      <div className="asf-card asf-card-pad mb-4 flex flex-wrap items-end gap-3">
        <label className="flex-1 min-w-[240px]">
          Câu thoại nghe thử giọng đọc (áp dụng cho MOCK &amp; Local Piper/F5-TTS · 0 USD)
          <input
            value={previewSampleText}
            maxLength={300}
            onChange={(e) => setPreviewSampleText(e.target.value)}
            placeholder="Nhập câu tiếng Việt để nghe thử..."
          />
        </label>
        {previewUrl && (
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs font-semibold text-[var(--text-muted)]">{previewLabel}</span>
            <audio controls src={previewUrl} aria-label="Trình phát nghe thử giọng đọc" className="h-9" />
          </div>
        )}
      </div>

      {error && <ErrorState message={error} onRetry={() => void reload()} />}

      {loading ? (
        <LoadingState rows={5} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
          <div className="asf-card asf-card-pad lg:col-span-2 flex flex-col gap-3">
            <h2 className="text-base font-bold m-0 flex items-center gap-2">
              <Mic className="w-4 h-4 text-[var(--accent)]" />
              Danh sách Voice Profile ({voices.length})
            </h2>

            {!voices.length ? (
              <EmptyState
                title="Chưa có hồ sơ giọng đọc"
                description="Tạo hồ sơ giọng đọc mới ở biểu mẫu bên cạnh."
              />
            ) : (
              <div className="flex flex-col gap-2.5">
                {voices.map((v) => (
                  <div
                    key={v.id}
                    className="p-3.5 rounded-lg border border-[var(--border)] bg-[var(--surface-2)] flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <strong>{v.name}</strong>
                        <ModeIndicator
                          simulation={v.simulation}
                          mode={
                            v.simulation
                              ? "MOCK"
                              : isLocalTTSProvider(v.provider)
                                ? "LOCAL"
                                : "LIVE"
                          }
                        />
                      </div>
                      <div className="text-xs text-[var(--text-muted)] mt-1">
                        {v.provider} · {v.model} · <code>{v.voice_id}</code> · {v.language} · x
                        {v.speaking_rate} · pitch {v.pitch} · {v.sample_rate}Hz
                      </div>
                      {v.description && (
                        <div className="text-xs text-[var(--text-muted)] mt-0.5">{v.description}</div>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        className="btn btn-outline btn-sm"
                        disabled={(!v.simulation && !isLocalTTSProvider(v.provider)) || busy}
                        title={
                          v.simulation
                            ? "Nghe thử giọng MOCK miễn phí (0 USD)"
                            : isLocalTTSProvider(v.provider)
                              ? "Nghe thử giọng Local TTS miễn phí (0 USD)"
                              : "Nghe thử LIVE yêu cầu xác nhận chi phí riêng, chưa kích hoạt tự động"
                        }
                        onClick={async () => {
                          try {
                            const res = await fetch(`${API_BASE}/voices/${v.id}/preview`, {
                              method: "POST",
                              credentials: "same-origin",
                              headers: {
                                "Content-Type": "application/json",
                                "X-CSRF": getCsrfToken(),
                              },
                              body: JSON.stringify({
                                text:
                                  previewSampleText.trim() ||
                                  "Xin chào, đây là giọng đọc mẫu AI Story Factory.",
                              }),
                            });
                            if (!res.ok) throw new Error(`HTTP ${res.status}`);
                            const blob = await res.blob();
                            if (previewUrl) URL.revokeObjectURL(previewUrl);
                            const url = URL.createObjectURL(blob);
                            setPreviewUrl(url);
                            setPreviewLabel(`Đang phát: ${v.name}`);
                          } catch (err) {
                            setError(String(err));
                          }
                        }}
                      >
                        <Volume2 className="w-3.5 h-3.5" />
                        {v.simulation
                          ? "Nghe thử (MOCK)"
                          : isLocalTTSProvider(v.provider)
                            ? "Nghe thử (Local · 0 USD)"
                            : "Nghe thử (LIVE bị khóa)"}
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline btn-sm"
                        aria-label={`Sửa ${v.name}`}
                        onClick={() => setEditing(v)}
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        aria-label={`Xóa ${v.name}`}
                        disabled={busy}
                        onClick={() => setDeleteTarget(v)}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="asf-card asf-card-pad">
            <h2 className="text-base font-bold m-0 mb-3 flex items-center gap-2">
              <Plus className="w-4 h-4 text-[var(--accent)]" />
              {editing ? `Sửa: ${editing.name}` : "Thêm Voice Profile"}
            </h2>
            <form key={editing?.id || "new"} onSubmit={saveVoice} className="flex flex-col gap-3">
              <label>
                Tên hiển thị
                <input
                  name="name"
                  required
                  maxLength={120}
                  defaultValue={editing?.name || ""}
                  placeholder="VD: Giọng kể chuyện nam trầm"
                />
              </label>
              <label>
                TTS Provider
                <select name="provider" defaultValue={editing?.provider || "mock_tts"}>
                  {PROVIDERS.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Model TTS
                <input
                  name="model"
                  required
                  maxLength={120}
                  defaultValue={editing?.model || "mock-vi-v1"}
                />
              </label>
              <label>
                Mã giọng (voice_id)
                <input
                  name="voice_id"
                  required
                  maxLength={120}
                  defaultValue={editing?.voice_id || ""}
                  placeholder="VD: vi-VN-mock-01"
                />
              </label>
              <div className="grid grid-cols-2 gap-2">
                <label>
                  Ngôn ngữ
                  <input
                    name="language"
                    pattern="^[a-z]{2}(-[A-Z]{2})?$"
                    defaultValue={editing?.language || "vi-VN"}
                  />
                </label>
                <label>
                  Sample rate (Hz)
                  <input
                    name="sample_rate"
                    type="number"
                    defaultValue={editing?.sample_rate || 24000}
                  />
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label>
                  Tốc độ (0.5–2.0)
                  <input
                    name="speaking_rate"
                    type="number"
                    step="0.05"
                    min={0.5}
                    max={2.0}
                    defaultValue={editing?.speaking_rate ?? 1.0}
                  />
                </label>
                <label>
                  Cao độ (-12..12)
                  <input
                    name="pitch"
                    type="number"
                    step="0.5"
                    min={-12}
                    max={12}
                    defaultValue={editing?.pitch ?? 0.0}
                  />
                </label>
              </div>
              <label>
                Mô tả (tùy chọn)
                <input
                  name="description"
                  maxLength={400}
                  defaultValue={editing?.description || ""}
                />
              </label>
              <div className="flex gap-2">
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  {editing ? "Cập nhật hồ sơ" : "Lưu hồ sơ giọng"}
                </button>
                {editing && (
                  <button
                    type="button"
                    className="btn btn-outline"
                    onClick={() => setEditing(null)}
                  >
                    Hủy sửa
                  </button>
                )}
              </div>
            </form>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Xóa hồ sơ giọng đọc?"
        message={`Xác nhận xóa Voice Profile “${deleteTarget?.name}”? Backend sẽ chặn xóa (409) nếu đang có Audio Run sử dụng hồ sơ này.`}
        confirmLabel="Xóa hồ sơ"
        danger
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => void confirmDelete()}
      />
    </div>
  );
}
