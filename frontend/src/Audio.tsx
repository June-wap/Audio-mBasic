import { useEffect, useState, type FormEvent } from "react";
import {
  Download,
  Headphones,
  Pause,
  Play,
  Plus,
  RotateCw,
  Trash2,
  Volume2,
  X,
} from "lucide-react";

type VoiceProfile = {
  id: string;
  name: string;
  provider: string;
  model: string;
  voice_id: string;
  language: string;
  speaking_rate: number;
  pitch: number;
  sample_rate: number;
  simulation: boolean;
  enabled: boolean;
};

type StorySummary = {
  id: string;
  title: string;
  version: number;
  status: string;
  approved?: boolean;
};

type AudioChunkSummary = {
  ordinal: number;
  chapter_ordinal: number;
  status: string;
  cache_hit: number | boolean;
  attempts: number;
  duration_ms: number | null;
  error: string | null;
};

type AudioRunSummary = {
  audio_run_id: string;
  script_version: number;
  mode: "MOCK" | "LIVE";
  simulation: boolean;
  status: string;
  progress: number;
  stale: boolean;
  duration_ms: number | null;
  cost_microusd: number;
  error: string | null;
  voice_profile: { name: string; provider: string; voice_id: string };
  exports: string[];
};

type StoryAudioState = {
  story_id: string;
  current_script_version: number;
  approved_script_id: string | null;
  audio_stale: boolean;
  production_status: string;
  runs: AudioRunSummary[];
};

type Props = {
  api: (path: string, data?: object, key?: string, method?: string) => Promise<any>;
};

const statusLabels: Record<string, string> = {
  QUEUED: "Đang chờ",
  NORMALIZING: "Chuẩn hóa P12",
  SYNTHESIZING: "Đang tổng hợp TTS",
  MERGING: "Ghép & chuẩn hóa âm lượng",
  ALIGNING: "Đồng bộ phụ đề",
  WAITING_RETRY: "Chờ thử lại",
  PAUSED: "Tạm dừng",
  COMPLETED: "Hoàn tất",
  FAILED: "Thất bại",
  CANCELLED: "Đã hủy",
};

const fmtUsd = (microusd: number) => `$${(microusd / 1_000_000).toFixed(6)}`;
const fmtDuration = (ms: number | null) => {
  if (!ms) return "—";
  const s = Math.round(ms / 1000);
  const m = Math.floor(s / 60);
  return `${m}p ${s % 60}s`;
};

export default function Audio({ api }: Props) {
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [stories, setStories] = useState<StorySummary[]>([]);
  const [storyId, setStoryId] = useState("");
  const [voiceId, setVoiceId] = useState("");
  const [mode, setMode] = useState<"MOCK" | "LIVE">("MOCK");
  const [audioState, setAudioState] = useState<StoryAudioState | null>(null);
  const [chunksByRun, setChunksByRun] = useState<Record<string, AudioChunkSummary[]>>({});
  const [expandedRun, setExpandedRun] = useState<string>("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadBase() {
    try {
      const [vList, sList] = await Promise.all([api("/voices"), api("/stories")]);
      setVoices(vList);
      setStories(sList);
      if (!voiceId && vList.length) setVoiceId(vList[0].id);
      if (!storyId && sList.length) setStoryId(sList[0].id);
    } catch (e) {
      setError(String(e));
    }
  }

  async function loadStoryAudio(sid: string) {
    if (!sid) {
      setAudioState(null);
      return;
    }
    try {
      const state: StoryAudioState = await api(`/stories/${sid}/audio`);
      setAudioState(state);
      const targetRun = expandedRun || state.runs[0]?.audio_run_id || "";
      if (targetRun && state.runs.some((r) => r.audio_run_id === targetRun)) {
        const detail = await api(`/audio/${targetRun}`);
        setChunksByRun((prev) => ({ ...prev, [targetRun]: detail.chunks || [] }));
      }
    } catch (e) {
      setError(String(e));
    }
  }

  useEffect(() => {
    loadBase();
  }, []);

  useEffect(() => {
    if (!storyId) return;
    loadStoryAudio(storyId);
    const timer = setInterval(() => loadStoryAudio(storyId), 2000);
    return () => clearInterval(timer);
  }, [storyId]);

  async function createVoice(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api("/voices", {
        name: String(form.get("name")),
        provider: String(form.get("provider")),
        model: String(form.get("model") || "mock-vi-v1"),
        voice_id: String(form.get("voice_id")),
        speaking_rate: Number(form.get("speaking_rate") || 1.0),
        pitch: Number(form.get("pitch") || 0.0),
        sample_rate: 24000,
      });
      e.currentTarget.reset();
      await loadBase();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function removeVoice(id: string) {
    setBusy(true);
    setError("");
    try {
      await api(`/voices/${id}`, {}, undefined, "DELETE");
      await loadBase();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function startAudio() {
    if (!storyId || !voiceId || !audioState) return;
    setBusy(true);
    setError("");
    try {
      await api(
        `/stories/${storyId}/audio`,
        {
          script_version: audioState.current_script_version,
          voice_profile_id: voiceId,
          mode,
          format: "mp3",
          subtitles: ["srt", "ass"],
          live_approved: mode === "LIVE",
        },
        crypto.randomUUID(),
      );
      await loadStoryAudio(storyId);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function controlRun(runId: string, action: "pause" | "resume" | "retry" | "cancel") {
    setBusy(true);
    setError("");
    try {
      await api(`/audio/${runId}/${action}`, {});
      await loadStoryAudio(storyId);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  const activeStatuses = ["QUEUED", "NORMALIZING", "SYNTHESIZING", "MERGING", "ALIGNING", "WAITING_RETRY"];

  return (
    <main className="wrap">
      <section className="hero">
        <div className="relative">
          <small>PHASE 5 · AUDIO ENGINE V1.1 (AUDIO-ONLY)</small>
          <h1>Phòng sản xuất Audio &amp; Phụ đề</h1>
          <p>
            Quản lý hồ sơ giọng đọc, tổng hợp audio từ kịch bản đã qua Quality Gate, xuất MP3/WAV và phụ đề SRT/ASS.
            Chế độ MOCK dùng tín hiệu cục bộ (0 USD), không phải giọng đọc thật.
          </p>
        </div>
      </section>

      {error && (
        <p role="alert" className="my-3">
          {error}
        </p>
      )}

      <div className="flex flex-wrap gap-4 items-start my-5">
        <article className="grow min-w-0 basis-[340px] p-5">
          <h2>
            <Volume2 />
            Hồ sơ giọng đọc (Voice Profiles)
          </h2>
          <div className="my-3 flex flex-col gap-2">
            {voices.map((v) => (
              <div
                key={v.id}
                className="flex items-center justify-between gap-2 p-2 rounded border"
              >
                <div>
                  <strong>{v.name}</strong>{" "}
                  <span className="badge">{v.simulation ? "MOCK" : "LIVE"}</span>
                  <div>
                    <small>
                      {v.provider} · {v.voice_id} · x{v.speaking_rate} · {v.sample_rate}Hz
                    </small>
                  </div>
                </div>
                <button
                  type="button"
                  className="outlineBtn"
                  disabled={busy}
                  aria-label={`Xóa ${v.name}`}
                  onClick={() => removeVoice(v.id)}
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>

          <form onSubmit={createVoice} className="flex flex-col gap-2 mt-4">
            <strong>Thêm Voice Profile</strong>
            <input name="name" placeholder="Tên hiển thị" required />
            <select name="provider" defaultValue="mock_tts">
              <option value="mock_tts">mock_tts (MOCK cục bộ · 0 USD)</option>
              <option value="openai">openai (LIVE · cần khóa)</option>
              <option value="google_cloud">google_cloud (LIVE · cần khóa)</option>
            </select>
            <input name="voice_id" placeholder="Mã giọng (vd: vi-VN-mock-03)" required />
            <input
              name="speaking_rate"
              type="number"
              step="0.05"
              min="0.5"
              max="2.0"
              defaultValue="1.0"
            />
            <button className="primary" type="submit" disabled={busy}>
              <Plus size={14} />
              Lưu hồ sơ giọng
            </button>
          </form>
        </article>

        <article className="grow min-w-0 basis-[560px] p-5">
          <h2>
            <Headphones />
            Tạo Audio từ Kịch bản đã duyệt
          </h2>

          <div className="flex flex-wrap gap-3 my-3 items-end">
            <label className="grow">
              Truyện
              <select value={storyId} onChange={(e) => setStoryId(e.target.value)}>
                <option value="">-- Chọn truyện --</option>
                {stories.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title} (v{s.version})
                  </option>
                ))}
              </select>
            </label>
            <label className="grow">
              Giọng đọc
              <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)}>
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} [{v.simulation ? "MOCK" : "LIVE"}]
                  </option>
                ))}
              </select>
            </label>
            <label>
              Chế độ
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value as "MOCK" | "LIVE")}
              >
                <option value="MOCK">MOCK (0 USD)</option>
                <option value="LIVE">LIVE (Cần phê duyệt)</option>
              </select>
            </label>
            <button
              type="button"
              className="primary"
              disabled={busy || !storyId || !voiceId || !audioState?.approved_script_id}
              onClick={startAudio}
            >
              <Play size={14} />
              Tạo Audio
            </button>
          </div>

          {audioState && (
            <div className="my-3">
              <small>
                Trạng thái sản xuất: <strong>{audioState.production_status}</strong> · Phiên bản
                kịch bản: <strong>v{audioState.current_script_version}</strong> ·{" "}
                {audioState.approved_script_id ? "Đã duyệt Quality Gate" : "Chưa duyệt Quality Gate"}
                {audioState.audio_stale ? " · AUDIO CŨ (STALE)" : ""}
              </small>
            </div>
          )}

          <div className="flex flex-col gap-3 mt-4">
            {audioState?.runs.map((r) => (
              <div key={r.audio_run_id} className="p-4 rounded border">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <strong>
                      Run {r.audio_run_id.slice(0, 8)} (v{r.script_version})
                    </strong>{" "}
                    <span className="badge">{r.simulation ? "MOCK" : "LIVE"}</span>{" "}
                    <span className={"badge " + r.status}>
                      {statusLabels[r.status] ?? r.status}
                    </span>
                    {r.stale && <span className="badge FAILED">STALE</span>}
                  </div>
                  <small>
                    Thời lượng: {fmtDuration(r.duration_ms)} · Chi phí:{" "}
                    <strong>{r.simulation ? "0 USD (MOCK)" : fmtUsd(r.cost_microusd)}</strong>
                  </small>
                </div>

                <div className="my-2">
                  <small>
                    Giọng: {r.voice_profile.name} ({r.voice_profile.provider}) · Tiến độ:{" "}
                    {r.progress}%
                  </small>
                  <progress max="100" value={r.progress} className="w-full" />
                </div>

                <div className="my-2">
                  <button
                    type="button"
                    className="outlineBtn"
                    onClick={async () => {
                      const next = expandedRun === r.audio_run_id ? "" : r.audio_run_id;
                      setExpandedRun(next);
                      if (next) {
                        try {
                          const detail = await api(`/audio/${next}`);
                          setChunksByRun((prev) => ({ ...prev, [next]: detail.chunks || [] }));
                        } catch (err) {
                          setError(String(err));
                        }
                      }
                    }}
                  >
                    {expandedRun === r.audio_run_id ? "Ẩn từng segment" : "Xem tiến độ từng segment"}
                  </button>
                  {(expandedRun === r.audio_run_id || (!expandedRun && audioState?.runs[0]?.audio_run_id === r.audio_run_id)) &&
                    (chunksByRun[r.audio_run_id]?.length ?? 0) > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {chunksByRun[r.audio_run_id].map((ch) => (
                          <span key={ch.ordinal} className={"badge " + ch.status}>
                            #{ch.ordinal} (Ch.{ch.chapter_ordinal}): {ch.status}
                            {ch.cache_hit ? " · CACHE" : ""}
                            {ch.duration_ms ? ` · ${(ch.duration_ms / 1000).toFixed(1)}s` : ""}
                          </span>
                        ))}
                      </div>
                    )}
                </div>

                {r.error && <p role="alert">{r.error}</p>}

                <div className="flex flex-wrap gap-2 my-2">
                  {activeStatuses.includes(r.status) && (
                    <button
                      type="button"
                      className="outlineBtn"
                      disabled={busy}
                      onClick={() => controlRun(r.audio_run_id, "pause")}
                    >
                      <Pause size={14} />
                      Tạm dừng
                    </button>
                  )}
                  {r.status === "PAUSED" && (
                    <button
                      type="button"
                      className="outlineBtn"
                      disabled={busy}
                      onClick={() => controlRun(r.audio_run_id, "resume")}
                    >
                      <Play size={14} />
                      Tiếp tục
                    </button>
                  )}
                  {r.status === "FAILED" && (
                    <button
                      type="button"
                      className="outlineBtn"
                      disabled={busy}
                      onClick={() => controlRun(r.audio_run_id, "retry")}
                    >
                      <RotateCw size={14} />
                      Thử lại
                    </button>
                  )}
                  {!["COMPLETED", "CANCELLED"].includes(r.status) && (
                    <button
                      type="button"
                      className="outlineBtn"
                      disabled={busy}
                      onClick={() => controlRun(r.audio_run_id, "cancel")}
                    >
                      <X size={14} />
                      Hủy
                    </button>
                  )}
                </div>

                {r.status === "COMPLETED" && (
                  <div className="mt-3 flex flex-col gap-2">
                    <audio
                      controls
                      preload="none"
                      src={`/api/v1/audio/${r.audio_run_id}/export/master.mp3`}
                      className="w-full"
                    />
                    <div className="flex flex-wrap gap-2">
                      {(["master.mp3", "master.wav", "subtitles.srt", "subtitles.ass", "audio_manifest.json"] as const).map(
                        (fname) =>
                          r.exports.includes(fname) && (
                            <a
                              key={fname}
                              download={fname}
                              className="outlineBtn"
                              href={`/api/v1/audio/${r.audio_run_id}/export/${fname}`}
                            >
                              <Download size={14} />
                              {fname}
                            </a>
                          ),
                      )}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </article>
      </div>
    </main>
  );
}
