import { useEffect, useRef, useState } from "react";
import {
  Pause,
  Play,
  RotateCw,
  X,
  Download,
  Clock3,
  Plus,
  Layers,
  Radio,
  CircleCheck,
  OctagonAlert,
  ChevronRight,
} from "lucide-react";
import { API_BASE, apiRequest } from "../services/apiClient";
import type { Job, JobEvent } from "../types/api";
import {
  formatDateTime,
  JOB_STATUS_LABELS,
  safeJsonParse,
  STAGE_LABELS,
} from "../utils/format";
import {
  EmptyState,
  ErrorState,
  MetricCard,
  PageHeader,
  ProgressBar,
  SearchInput,
  StatusBadge,
} from "../components/ui";

const ACTIVE_STATUSES = ["QUEUED", "WAITING_RETRY", "RUNNING"];

export function QueuePage({
  jobs,
  selectedJobId,
  onSelectJob,
  onRefresh,
  onOpenMockBatch,
  onOpenStory,
  backendReady,
}: {
  jobs: Job[];
  selectedJobId: string;
  onSelectJob: (id: string) => void;
  onRefresh: () => Promise<void>;
  onOpenMockBatch: () => void;
  onOpenStory: (storyId: string) => void;
  backendReady: boolean;
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("");
  const [events, setEvents] = useState<JobEvent[]>([]);
  const [sseState, setSseState] = useState<"idle" | "connected" | "reconnecting">("idle");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const reconnectRef = useRef<number | null>(null);

  const selectedJob = jobs.find((j) => j.id === selectedJobId);

  useEffect(() => {
    setEvents([]);
    setSseState("idle");
    if (!selectedJobId) return;

    let cancelled = false;
    let stream: EventSource | null = null;
    let retryDelay = 1200;

    async function loadHistoryFallback() {
      try {
        const rows = await apiRequest<JobEvent[]>(`/jobs/${selectedJobId}/history`);
        if (!cancelled) {
          setEvents(rows.slice().reverse());
        }
      } catch {
        // ignore transient fallback errors
      }
    }

    function connect() {
      if (cancelled) return;
      stream = new EventSource(`${API_BASE}/jobs/${selectedJobId}/events`);
      stream.onopen = () => {
        if (!cancelled) {
          setSseState("connected");
          retryDelay = 1200;
        }
      };
      stream.onmessage = (ev) => {
        if (cancelled) return;
        try {
          const row = JSON.parse(ev.data) as JobEvent;
          setEvents((prev) => [row, ...prev.filter((x) => x.id !== row.id)]);
          if (row.status === "COMPLETED" || row.status === "CANCELLED") {
            stream?.close();
            setSseState("idle");
          }
          void onRefresh();
        } catch {
          // ignore malformed event
        }
      };
      stream.onerror = () => {
        stream?.close();
        if (cancelled) return;
        setSseState("reconnecting");
        void loadHistoryFallback();
        reconnectRef.current = window.setTimeout(() => {
          retryDelay = Math.min(10000, Math.round(retryDelay * 1.6));
          connect();
        }, retryDelay);
      };
    }

    void loadHistoryFallback();
    connect();

    return () => {
      cancelled = true;
      stream?.close();
      if (reconnectRef.current !== null) {
        window.clearTimeout(reconnectRef.current);
        reconnectRef.current = null;
      }
    };
  }, [selectedJobId]);

  async function runAction(action: "pause" | "resume" | "retry" | "cancel") {
    if (!selectedJobId) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/jobs/${selectedJobId}/${action}`, { method: "POST", body: {} });
      await onRefresh();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  const matchesFilter = (j: Job, f: string) =>
    !f || (f === "active" ? ACTIVE_STATUSES.includes(j.status) : j.status === f);

  const filteredRows = jobs.filter(
    (j) =>
      matchesFilter(j, filter) &&
      `${j.title} ${j.id} ${j.batch_id} ${j.story_id}`
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );

  const parsedConfig = selectedJob
    ? safeJsonParse<{ genre?: string; duration?: number; outputs?: string[] }>(
        selectedJob.config_snapshot,
        {},
      )
    : {};

  return (
    <div>
      <PageHeader
        eyebrow="E03 · PRODUCTION QUEUE"
        title="Hàng đợi sản xuất"
        description="Theo dõi tiến độ thời gian thực qua SSE, tạm dừng, tiếp tục, thử lại hoặc hủy các tác vụ trong dây chuyền Audio-Only."
        actions={
          <button
            type="button"
            className="btn btn-primary"
            disabled={!backendReady}
            onClick={onOpenMockBatch}
          >
            <Plus />
            Tạo lô thử
          </button>
        }
      />

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <MetricCard
          label="Tổng nhiệm vụ"
          value={jobs.length}
          icon={<Layers className="w-4 h-4" />}
          active={filter === ""}
          onClick={() => setFilter("")}
        />
        <MetricCard
          label="Đang xử lý"
          value={jobs.filter((j) => matchesFilter(j, "active")).length}
          icon={<Radio className="w-4 h-4" />}
          tone="info"
          active={filter === "active"}
          onClick={() => setFilter("active")}
        />
        <MetricCard
          label="Đã hoàn tất"
          value={jobs.filter((j) => j.status === "COMPLETED").length}
          icon={<CircleCheck className="w-4 h-4" />}
          tone="success"
          active={filter === "COMPLETED"}
          onClick={() => setFilter("COMPLETED")}
        />
        <MetricCard
          label="Cần kiểm tra"
          value={jobs.filter((j) => j.status === "FAILED").length}
          icon={<OctagonAlert className="w-4 h-4" />}
          tone="danger"
          active={filter === "FAILED"}
          onClick={() => setFilter("FAILED")}
        />
      </div>

      {error && <ErrorState message={error} />}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start">
        <div className="asf-card xl:col-span-2 overflow-hidden">
          <div className="p-4 flex flex-wrap items-center gap-3 border-b border-[var(--border)]">
            <SearchInput
              value={query}
              onChange={setQuery}
              placeholder="Tìm tên truyện, Job ID hoặc Batch ID..."
              ariaLabel="Tìm kiếm hàng đợi"
            />
            <select
              aria-label="Lọc trạng thái"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              <option value="">Tất cả trạng thái</option>
              <option value="active">Đang xử lý</option>
              {["QUEUED", "RUNNING", "WAITING_RETRY", "PAUSED", "COMPLETED", "FAILED", "CANCELLED"].map(
                (st) => (
                  <option key={st} value={st}>
                    {JOB_STATUS_LABELS[st] || st}
                  </option>
                ),
              )}
            </select>
          </div>

          <div className="table-scroll">
            <table className="asf-table">
              <thead>
                <tr>
                  <th>Truyện / Batch</th>
                  <th>Thể loại &amp; Thời lượng</th>
                  <th>Trạng thái</th>
                  <th>Tiến độ</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filteredRows.map((j) => {
                  const cfg = safeJsonParse<{ genre?: string; duration?: number }>(
                    j.config_snapshot,
                    {},
                  );
                  return (
                    <tr
                      key={j.id}
                      className={`cursor-pointer ${j.id === selectedJobId ? "selected" : ""}`}
                      onClick={() => onSelectJob(j.id)}
                    >
                      <td>
                        <div className="font-semibold">{j.title}</div>
                        <div className="text-xs text-[var(--text-muted)] mono">
                          Batch {j.batch_id.slice(0, 8)} · {formatDateTime(j.created_at)}
                        </div>
                      </td>
                      <td className="text-xs text-[var(--text-muted)]">
                        {cfg.genre || "Tự động"} · {cfg.duration || 45} phút
                      </td>
                      <td>
                        <StatusBadge status={j.status} />
                      </td>
                      <td className="min-w-[140px]">
                        <div className="text-xs mb-1">
                          {STAGE_LABELS[j.stage] || j.stage} · {j.progress}%
                        </div>
                        <ProgressBar value={j.progress} />
                      </td>
                      <td>
                        <ChevronRight className="w-4 h-4 text-[var(--text-muted)]" />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {!filteredRows.length && (
            <EmptyState
              title={!backendReady ? "Đang kết nối hàng đợi..." : "Không có nhiệm vụ phù hợp"}
              description={
                jobs.length
                  ? "Thử thay đổi bộ lọc hoặc từ khóa tìm kiếm."
                  : "Nhấn “Tạo lô thử” để bắt đầu kiểm thử hàng đợi cục bộ."
              }
            />
          )}
        </div>

        <aside className="asf-card asf-card-pad">
          {!selectedJob ? (
            <EmptyState
              title="Chọn một tác vụ"
              description="Nhấp vào một dòng trong hàng đợi để xem chi tiết, điều khiển hoặc theo dõi nhật ký SSE."
            />
          ) : (
            <div className="flex flex-col gap-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h2 className="text-base font-bold m-0 break-words">{selectedJob.title}</h2>
                  <div className="text-xs text-[var(--text-muted)] mono mt-0.5 break-all">
                    Job: {selectedJob.id}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-icon"
                  aria-label="Đóng chi tiết"
                  onClick={() => onSelectJob("")}
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-2 text-xs">
                <StatusBadge status={selectedJob.status} />
                <span className="badge">
                  {parsedConfig.genre || "Tự động"} · {parsedConfig.duration || 45} phút
                </span>
                <span className="badge">
                  SSE:{" "}
                  {sseState === "connected"
                    ? "Trực tiếp"
                    : sseState === "reconnecting"
                      ? "Đang kết nối lại"
                      : "Tĩnh"}
                </span>
              </div>

              {selectedJob.error && <ErrorState message={selectedJob.error} />}

              <div className="flex flex-wrap gap-2">
                {ACTIVE_STATUSES.includes(selectedJob.status) && (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    disabled={busy}
                    onClick={() => runAction("pause")}
                  >
                    <Pause />
                    Tạm dừng
                  </button>
                )}
                {selectedJob.status === "PAUSED" && (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    disabled={busy}
                    onClick={() => runAction("resume")}
                  >
                    <Play />
                    Tiếp tục
                  </button>
                )}
                {selectedJob.status === "FAILED" && (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    disabled={busy}
                    onClick={() => runAction("retry")}
                  >
                    <RotateCw />
                    Thử lại
                  </button>
                )}
                {!["COMPLETED", "CANCELLED"].includes(selectedJob.status) && (
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    disabled={busy}
                    onClick={() => runAction("cancel")}
                  >
                    <X />
                    Hủy
                  </button>
                )}
                {selectedJob.status === "COMPLETED" && (
                  <a
                    download="manifest.json"
                    className="btn btn-outline btn-sm"
                    href={`${API_BASE}/jobs/${selectedJob.id}/manifest`}
                  >
                    <Download />
                    Tải JSON mô phỏng
                  </a>
                )}
                {selectedJob.story_id && (
                  <button
                    type="button"
                    className="btn btn-soft btn-sm"
                    onClick={() => onOpenStory(selectedJob.story_id)}
                  >
                    Mở truyện
                  </button>
                )}
              </div>

              <div className="pt-3 border-t border-[var(--border)]">
                <h3 className="text-xs font-bold uppercase tracking-wider text-[var(--text-muted)] flex items-center gap-1.5 m-0 mb-2">
                  <Clock3 className="w-3.5 h-3.5" />
                  Nhật ký sự kiện ({events.length})
                </h3>
                <div className="flex flex-col gap-2 max-h-80 overflow-y-auto pr-1">
                  {events.map((ev) => (
                    <div
                      key={ev.id}
                      className="p-2.5 rounded-lg bg-[var(--surface-2)] border border-[var(--border)] text-xs"
                    >
                      <div className="font-medium">{ev.message}</div>
                      <div className="text-[var(--text-muted)] mt-0.5">
                        {formatDateTime(ev.created_at)} · {STAGE_LABELS[ev.stage] || ev.stage} ·{" "}
                        {ev.progress}%
                      </div>
                    </div>
                  ))}
                  {!events.length && (
                    <div className="text-xs text-[var(--text-muted)]">Chưa có sự kiện nào.</div>
                  )}
                </div>
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
