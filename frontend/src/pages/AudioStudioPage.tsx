import { useEffect, useRef, useState } from "react";
import {
  Download,
  Headphones,
  Pause,
  Play,
  RotateCw,
  X,
  AlertTriangle,
  FileJson,
  RefreshCw,
} from "lucide-react";
import { API_BASE, apiRequest } from "../services/apiClient";
import type {
  AudioRunDetail,
  ExecutionMode,
  StoryAudioState,
  StoryRow,
  VoiceProfile,
} from "../types/api";
import { formatDurationMs, formatUsdMicro } from "../utils/format";
import {
  CostConfirmationDialog,
  EmptyState,
  ErrorState,
  ModeIndicator,
  PageHeader,
  ProgressBar,
  StatusBadge,
} from "../components/ui";
import { AudioPlayer } from "../components/AudioPlayer";

const ACTIVE_AUDIO_STATUSES = [
  "QUEUED",
  "NORMALIZING",
  "SYNTHESIZING",
  "MERGING",
  "ALIGNING",
  "WAITING_RETRY",
];

function getAlignmentLabel(manifest: Record<string, unknown> | null | undefined): {
  label: string;
  exact: boolean;
} {
  const subs = manifest?.subtitles as { alignment_source?: string } | undefined;
  const src = subs?.alignment_source || "";
  if (src === "tts_timing" || src === "forced_alignment" || src === "EXACT_ALIGNMENT") {
    return { label: "EXACT_ALIGNMENT (theo timing TTS)", exact: true };
  }
  return { label: "ESTIMATED_ALIGNMENT (ước lượng)", exact: false };
}

export function AudioStudioPage({
  stories,
  initialStoryId,
  onNotify,
}: {
  stories: StoryRow[];
  initialStoryId?: string;
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [storyId, setStoryId] = useState(initialStoryId || stories[0]?.id || "");
  const [voiceId, setVoiceId] = useState("");
  const [mode, setMode] = useState<ExecutionMode>("MOCK");
  const [format, setFormat] = useState<"mp3" | "wav">("mp3");
  const [audioState, setAudioState] = useState<StoryAudioState | null>(null);
  const [detailsByRun, setDetailsByRun] = useState<Record<string, AudioRunDetail>>({});
  const [expandedRun, setExpandedRun] = useState("");
  const [manifestRunId, setManifestRunId] = useState("");
  const [liveConfirmOpen, setLiveConfirmOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const idempotencyKey = useRef(crypto.randomUUID());

  useEffect(() => {
    if (initialStoryId) setStoryId(initialStoryId);
    else if (!storyId && stories.length) setStoryId(stories[0].id);
  }, [initialStoryId, stories]);

  useEffect(() => {
    apiRequest<VoiceProfile[]>("/voices")
      .then((list) => {
        setVoices(list);
        if (!voiceId && list.length) setVoiceId(list[0].id);
      })
      .catch((err) => setError(String(err)));
  }, []);

  async function loadStoryAudio(sid: string) {
    if (!sid) {
      setAudioState(null);
      return;
    }
    try {
      const state = await apiRequest<StoryAudioState>(`/stories/${sid}/audio`);
      setAudioState(state);
      const targetRun = expandedRun || state.runs[0]?.audio_run_id || "";
      if (targetRun && state.runs.some((r) => r.audio_run_id === targetRun)) {
        const detail = await apiRequest<AudioRunDetail>(`/audio/${targetRun}`);
        setDetailsByRun((prev) => ({ ...prev, [targetRun]: detail }));
      }
    } catch (err) {
      setError(String(err));
    }
  }

  useEffect(() => {
    if (!storyId) return;
    void loadStoryAudio(storyId);
    const timer = window.setInterval(() => {
      void loadStoryAudio(storyId);
    }, 2500);
    return () => window.clearInterval(timer);
  }, [storyId, expandedRun]);

  const selectedVoice = voices.find((v) => v.id === voiceId);

  async function executeStartAudio(liveApproved: boolean) {
    if (!storyId || !voiceId || !audioState) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/stories/${storyId}/audio`, {
        method: "POST",
        idempotencyKey: idempotencyKey.current,
        body: {
          script_version: audioState.current_script_version,
          voice_profile_id: voiceId,
          mode,
          format,
          subtitles: ["srt", "ass"],
          live_approved: liveApproved,
        },
      });
      idempotencyKey.current = crypto.randomUUID();
      await loadStoryAudio(storyId);
      onNotify("success", `Đã đưa tác vụ tạo Audio (${mode}) vào hàng đợi.`);
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  function handleStartClick() {
    if (mode === "LIVE") {
      setLiveConfirmOpen(true);
      return;
    }
    void executeStartAudio(false);
  }

  async function controlRun(runId: string, action: "pause" | "resume" | "retry" | "cancel") {
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/audio/${runId}/${action}`, { method: "POST", body: {} });
      await loadStoryAudio(storyId);
      onNotify("info", `Đã gửi lệnh ${action} cho Audio Run ${runId.slice(0, 8)}.`);
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function toggleRunDetail(runId: string) {
    const next = expandedRun === runId ? "" : runId;
    setExpandedRun(next);
    if (next) {
      try {
        const detail = await apiRequest<AudioRunDetail>(`/audio/${next}`);
        setDetailsByRun((prev) => ({ ...prev, [next]: detail }));
      } catch (err) {
        setError(String(err));
      }
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="E07 · AUDIO STUDIO (PHASE 5 V1.1)"
        title="Phòng sản xuất Audio & Phụ đề"
        description="Tổng hợp giọng đọc từ kịch bản đã vượt qua Quality Gate, theo dõi từng segment TTS và bộ nhớ đệm CACHE, phát kiểm tra và tải xuất MP3/WAV/SRT/ASS."
        actions={
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={!storyId}
            onClick={() => void loadStoryAudio(storyId)}
          >
            <RefreshCw className="w-4 h-4" />
            Làm mới
          </button>
        }
      />

      {error && <ErrorState message={error} />}

      <div className="asf-card asf-card-pad mb-5">
        <h2 className="text-base font-bold m-0 mb-3 flex items-center gap-2">
          <Headphones className="w-4 h-4 text-[var(--accent)]" />
          Tạo Audio từ Kịch bản đã duyệt
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
          <label className="lg:col-span-2">
            Truyện
            <select
              value={storyId}
              onChange={(e) => {
                setStoryId(e.target.value);
                idempotencyKey.current = crypto.randomUUID();
              }}
            >
              <option value="">-- Chọn truyện --</option>
              {stories.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title} (v{s.version || 0})
                </option>
              ))}
            </select>
          </label>

          <label>
            Hồ sơ giọng đọc
            <select
              value={voiceId}
              onChange={(e) => {
                setVoiceId(e.target.value);
                idempotencyKey.current = crypto.randomUUID();
              }}
            >
              {voices.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} [{v.simulation ? "MOCK" : "LIVE"}]
                </option>
              ))}
            </select>
          </label>

          <label>
            Định dạng &amp; Chế độ
            <div className="flex gap-2 mt-[5px]">
              <select
                aria-label="Định dạng audio"
                value={format}
                onChange={(e) => setFormat(e.target.value as "mp3" | "wav")}
                className="w-24"
              >
                <option value="mp3">MP3</option>
                <option value="wav">WAV</option>
              </select>
              <select
                aria-label="Chế độ tạo audio"
                value={mode}
                onChange={(e) => setMode(e.target.value as ExecutionMode)}
                className="flex-1"
              >
                <option value="MOCK">MOCK (0 USD)</option>
                <option value="LIVE">LIVE (Có phí)</option>
              </select>
            </div>
          </label>

          <button
            type="button"
            className="btn btn-primary h-[38px]"
            disabled={busy || !storyId || !voiceId || !audioState?.approved_script_id}
            title={
              !audioState?.approved_script_id
                ? "Truyện phải được phê duyệt Quality Gate trước khi tạo Audio."
                : "Khởi tạo Audio Run"
            }
            onClick={handleStartClick}
          >
            <Play />
            Tạo Audio
          </button>
        </div>

        {selectedVoice && (
          <div className="mt-3 text-xs text-[var(--text-muted)] flex flex-wrap gap-3">
            <span>
              Provider: <strong>{selectedVoice.provider}</strong>
            </span>
            <span>
              Model: <strong>{selectedVoice.model}</strong>
            </span>
            <span>
              Tốc độ: <strong>x{selectedVoice.speaking_rate}</strong> · Cao độ:{" "}
              <strong>{selectedVoice.pitch}</strong> · Sample rate:{" "}
              <strong>{selectedVoice.sample_rate}Hz</strong>
            </span>
          </div>
        )}

        {audioState && (
          <div className="mt-3 pt-3 border-t border-[var(--border)] flex flex-wrap items-center gap-2 text-xs">
            <span>Trạng thái sản xuất:</span>
            <StatusBadge status={audioState.production_status} />
            {audioState.production_stage && (
              <span>· Bước: <strong>{audioState.production_stage}</strong></span>
            )}
            <span>· Kịch bản hiện hành: v{audioState.current_script_version}</span>
            <span>·</span>
            <StatusBadge
              status={audioState.approved_script_id ? "APPROVED" : "WAITING_APPROVAL"}
              label={
                audioState.approved_script_id
                  ? "Đã duyệt Quality Gate"
                  : audioState.action_label || "Chưa duyệt Quality Gate"
              }
            />
            {audioState.audio_stale && (
              <StatusBadge status="AUDIO_STALE" label="AUDIO CŨ (STALE)" />
            )}
          </div>
        )}

        {audioState?.audio_stale && (
          <div className="asf-alert asf-alert-warning mt-3 text-xs flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>
              Kịch bản đã thay đổi sau lần tạo Audio trước. Các bản Audio cũ được giữ làm dấu vết
              kiểm toán nhưng được gắn nhãn STALE và không phải thành phẩm của phiên bản hiện tại.
            </span>
          </div>
        )}
      </div>

      <div className="flex flex-col gap-4">
        {!audioState?.runs.length ? (
          <div className="asf-card">
            <EmptyState
              title="Chưa có phiên tạo Audio nào cho truyện này"
              description="Chọn một truyện đã duyệt Quality Gate và nhấn “Tạo Audio” để bắt đầu."
            />
          </div>
        ) : (
          audioState.runs.map((r) => {
            const detail = detailsByRun[r.audio_run_id];
            const chunks = detail?.chunks || [];
            const isExpanded =
              expandedRun === r.audio_run_id ||
              (!expandedRun && audioState.runs[0]?.audio_run_id === r.audio_run_id);
            const alignment = getAlignmentLabel(detail?.manifest);
            const cacheHits = chunks.filter((c) => Boolean(c.cache_hit)).length;

            return (
              <article key={r.audio_run_id} className="asf-card asf-card-pad flex flex-col gap-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <strong className="mono text-sm">
                      Run {r.audio_run_id.slice(0, 8)} (v{r.script_version})
                    </strong>
                    <ModeIndicator simulation={r.simulation} mode={r.mode} />
                    <StatusBadge status={r.status} />
                    {r.stale && <StatusBadge status="AUDIO_STALE" label="STALE" />}
                  </div>
                  <div className="text-xs text-[var(--text-muted)] flex flex-wrap gap-3">
                    <span>
                      Thời lượng: <strong>{formatDurationMs(r.duration_ms)}</strong>
                    </span>
                    <span>
                      Chi phí:{" "}
                      <strong>
                        {r.simulation ? "0 USD (MOCK)" : formatUsdMicro(r.cost_microusd)}
                      </strong>
                    </span>
                  </div>
                </div>

                <div>
                  <div className="flex justify-between text-xs text-[var(--text-muted)] mb-1">
                    <span>
                      Giọng: {r.voice_profile.name} ({r.voice_profile.provider})
                      {chunks.length > 0 && ` · CACHE hit: ${cacheHits}/${chunks.length}`}
                    </span>
                    <span>{r.progress}%</span>
                  </div>
                  <ProgressBar value={r.progress} />
                </div>

                {r.error && <ErrorState message={r.error} />}

                <div className="flex flex-wrap gap-2">
                  {ACTIVE_AUDIO_STATUSES.includes(r.status) && (
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      disabled={busy}
                      onClick={() => void controlRun(r.audio_run_id, "pause")}
                    >
                      <Pause />
                      Tạm dừng
                    </button>
                  )}
                  {r.status === "PAUSED" && (
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      disabled={busy}
                      onClick={() => void controlRun(r.audio_run_id, "resume")}
                    >
                      <Play />
                      Tiếp tục
                    </button>
                  )}
                  {r.status === "FAILED" && (
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      disabled={busy}
                      onClick={() => void controlRun(r.audio_run_id, "retry")}
                    >
                      <RotateCw />
                      Thử lại
                    </button>
                  )}
                  {!["COMPLETED", "CANCELLED"].includes(r.status) && (
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
                      disabled={busy}
                      onClick={() => void controlRun(r.audio_run_id, "cancel")}
                    >
                      <X />
                      Hủy
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => void toggleRunDetail(r.audio_run_id)}
                  >
                    {isExpanded ? "Ẩn từng segment" : "Xem tiến độ từng segment"}
                  </button>
                  {detail?.manifest && (
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      onClick={() =>
                        setManifestRunId((prev) => (prev === r.audio_run_id ? "" : r.audio_run_id))
                      }
                    >
                      <FileJson className="w-3.5 h-3.5" />
                      {manifestRunId === r.audio_run_id ? "Ẩn Manifest" : "Xem Audio Manifest"}
                    </button>
                  )}
                </div>

                {isExpanded && chunks.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-2 border-t border-[var(--border)] max-h-56 overflow-y-auto pr-1">
                    {chunks.map((ch) => (
                      <span
                        key={ch.ordinal}
                        title={ch.error || undefined}
                        className={`badge ${ch.status}`}
                      >
                        #{ch.ordinal} (Ch.{ch.chapter_ordinal}): {ch.status}
                        {ch.cache_hit ? " · CACHE HIT" : " · MISS"}
                        {ch.duration_ms ? ` · ${(ch.duration_ms / 1000).toFixed(1)}s` : ""}
                      </span>
                    ))}
                  </div>
                )}

                {r.status === "COMPLETED" && (
                  <div className="flex flex-col gap-3 pt-2 border-t border-[var(--border)]">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span>Trạng thái phụ đề:</span>
                      <span className={`badge ${alignment.exact ? "badge-success" : "badge-warning"}`}>
                        {alignment.label}
                      </span>
                    </div>

                    <AudioPlayer
                      src={`${API_BASE}/audio/${r.audio_run_id}/export/${
                        r.exports.includes("master.mp3") ? "master.mp3" : "master.wav"
                      }`}
                      stale={r.stale}
                      title={`Phát kiểm tra · Run ${r.audio_run_id.slice(0, 8)}`}
                    />

                    <div className="flex flex-wrap gap-2">
                      {(
                        [
                          "master.mp3",
                          "master.wav",
                          "subtitles.srt",
                          "subtitles.ass",
                          "audio_manifest.json",
                          "normalized_script.json",
                        ] as const
                      ).map(
                        (fname) =>
                          r.exports.includes(fname) && (
                            <a
                              key={fname}
                              download={fname}
                              className="btn btn-outline btn-sm"
                              href={`${API_BASE}/audio/${r.audio_run_id}/export/${fname}`}
                            >
                              <Download className="w-3.5 h-3.5" />
                              {fname}
                            </a>
                          ),
                      )}
                    </div>
                  </div>
                )}

                {manifestRunId === r.audio_run_id && detail?.manifest && (
                  <pre className="asf-pre">{JSON.stringify(detail.manifest, null, 2)}</pre>
                )}
              </article>
            );
          })
        )}
      </div>

      <CostConfirmationDialog
        open={liveConfirmOpen}
        title="Xác nhận tạo Audio ở chế độ LIVE"
        providerLabel={selectedVoice ? `${selectedVoice.provider} / ${selectedVoice.voice_id}` : "TTS LIVE"}
        details="Thao tác này sẽ gửi yêu cầu tổng hợp giọng đọc LIVE tới nhà cung cấp TTS có tính phí. Backend sẽ kiểm tra lại Approval Gate, ngân sách và từ chối nếu kịch bản chỉ là MOCK (mode_mismatch)."
        onCancel={() => setLiveConfirmOpen(false)}
        onConfirm={() => {
          setLiveConfirmOpen(false);
          void executeStartAudio(true);
        }}
      />
    </div>
  );
}
