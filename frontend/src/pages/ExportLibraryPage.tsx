import { useEffect, useState } from "react";
import { Download, PackageCheck, RefreshCw, AlertTriangle } from "lucide-react";
import { API_BASE, apiRequest } from "../services/apiClient";
import type { StoryAudioState, StoryRow } from "../types/api";
import { formatDurationMs, formatUsdMicro } from "../utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  ModeIndicator,
  PageHeader,
  StatusBadge,
} from "../components/ui";

interface ExportEntry {
  story: StoryRow;
  audio: StoryAudioState | null;
}

export function ExportLibraryPage({ stories }: { stories: StoryRow[] }) {
  const [entries, setEntries] = useState<ExportEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadAll() {
    setLoading(true);
    setError("");
    try {
      const completed = stories.filter((s) => s.version >= 1);
      const list = await Promise.all(
        completed.map(async (story) => {
          try {
            const audio = await apiRequest<StoryAudioState>(`/stories/${story.id}/audio`);
            return { story, audio };
          } catch {
            return { story, audio: null };
          }
        }),
      );
      setEntries(list);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, [stories.length]);

  return (
    <div>
      <PageHeader
        eyebrow="E14 · PRODUCTION EXPORT LIBRARY (AUDIO-ONLY)"
        title="Thư viện thành phẩm"
        description="Tải xuống kịch bản, Story Bible/Manifest, file Audio MP3/WAV và phụ đề SRT/ASS qua API kiểm tra SHA-256. Không xuất hoặc tạo MP4."
        actions={
          <button type="button" className="btn btn-outline btn-sm" onClick={() => void loadAll()}>
            <RefreshCw className="w-4 h-4" />
            Làm mới
          </button>
        }
      />

      {error && <ErrorState message={error} onRetry={() => void loadAll()} />}

      {loading ? (
        <LoadingState rows={5} />
      ) : !entries.length ? (
        <div className="asf-card">
          <EmptyState
            title="Chưa có thành phẩm nào"
            description="Hoàn tất kịch bản và tạo Audio trong Phòng Audio để tải thành phẩm tại đây."
          />
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          {entries.map(({ story, audio }) => {
            const latestCompletedRun = audio?.runs.find((r) => r.status === "COMPLETED");
            const isStale = Boolean(audio?.audio_stale || latestCompletedRun?.stale);

            return (
              <article key={story.id} className="asf-card asf-card-pad flex flex-col gap-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="text-base font-bold m-0 flex items-center gap-2">
                      <PackageCheck className="w-4 h-4 text-[var(--accent)]" />
                      {story.title}
                    </h2>
                    <div className="text-xs text-[var(--text-muted)] mt-1 flex flex-wrap gap-2 items-center">
                      <span>
                        {story.genre} · {story.duration} phút · Kịch bản v{story.version}
                      </span>
                      {latestCompletedRun && (
                        <>
                          <span>· Giọng: {latestCompletedRun.voice_profile.name}</span>
                          <span>
                            · Thời lượng thật: {formatDurationMs(latestCompletedRun.duration_ms)}
                          </span>
                          <span>
                            · Chi phí:{" "}
                            {latestCompletedRun.simulation
                              ? "0 USD (MOCK)"
                              : formatUsdMicro(latestCompletedRun.cost_microusd)}
                          </span>
                        </>
                      )}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1.5 items-center">
                    <ModeIndicator
                      simulation={latestCompletedRun ? latestCompletedRun.simulation : true}
                    />
                    {audio && <StatusBadge status={audio.production_status} />}
                  </div>
                </div>

                {isStale && (
                  <div className="asf-alert asf-alert-warning text-xs flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                    <span>
                      Audio cũ thuộc phiên bản kịch bản trước (STALE). Không dùng làm thành phẩm
                      chính thức cho kịch bản v{story.version}.
                    </span>
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  {(["full_script.txt", "full_script.json", "manifest.json"] as const).map((f) => (
                    <a
                      key={f}
                      download={f}
                      className="btn btn-outline btn-sm"
                      href={`${API_BASE}/stories/${story.id}/export/${f}?version=${story.version}`}
                    >
                      <Download className="w-3.5 h-3.5" />
                      {f}
                    </a>
                  ))}
                  <a
                    download="metadata.json"
                    className="btn btn-outline btn-sm"
                    href={`${API_BASE}/stories/${story.id}/export/metadata.json`}
                  >
                    <Download className="w-3.5 h-3.5" />
                    metadata.json (P13)
                  </a>
                  <a
                    download="production_package.json"
                    className="btn btn-soft btn-sm"
                    href={`${API_BASE}/stories/${story.id}/package`}
                  >
                    <Download className="w-3.5 h-3.5" />
                    package.json
                  </a>
                  <a
                    download={`story-${story.id.slice(0, 8)}-v${story.version}.zip`}
                    className="btn btn-primary btn-sm"
                    href={`${API_BASE}/stories/${story.id}/package.zip`}
                  >
                    <Download className="w-3.5 h-3.5" />
                    package.zip
                  </a>

                  {latestCompletedRun &&
                    (
                      [
                        "master.mp3",
                        "master.wav",
                        "subtitles.srt",
                        "subtitles.ass",
                        "audio_manifest.json",
                      ] as const
                    ).map(
                      (f) =>
                        latestCompletedRun.exports.includes(f) && (
                          <a
                            key={f}
                            download={f}
                            className={`btn btn-sm ${isStale ? "btn-outline opacity-75" : "btn-soft"}`}
                            href={`${API_BASE}/audio/${latestCompletedRun.audio_run_id}/export/${f}`}
                          >
                            <Download className="w-3.5 h-3.5" />
                            {f}
                            {isStale ? " (STALE)" : ""}
                          </a>
                        ),
                    )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
