import { useEffect, useMemo, useState } from "react";
import { ScrollText, RefreshCw } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { AIUsageRow, Job, JobEvent } from "../types/api";
import { formatDateTime, sanitizeLogMessage } from "../utils/format";
import { EmptyState, PageHeader, SearchInput, StatusBadge } from "../components/ui";

interface UnifiedLogRow {
  id: string;
  timestamp: number;
  severity: "INFO" | "WARNING" | "ERROR";
  module: string;
  storyId: string;
  jobId: string;
  code: string;
  message: string;
  retryCount: number;
  recovery: string;
}

export function SystemLogsPage({
  jobs,
  aiUsage,
}: {
  jobs: Job[];
  aiUsage: AIUsageRow[];
}) {
  const [jobEvents, setJobEvents] = useState<JobEvent[]>([]);
  const [search, setSearch] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [moduleFilter, setModuleFilter] = useState("");
  const [loading, setLoading] = useState(false);

  async function loadRecentJobEvents() {
    setLoading(true);
    try {
      const recentJobs = jobs.slice(0, 10);
      const chunks = await Promise.all(
        recentJobs.map(async (j) => {
          try {
            const rows = await apiRequest<JobEvent[]>(`/jobs/${j.id}/history`);
            return rows.map((r) => ({ ...r, job_id: j.id }));
          } catch {
            return [];
          }
        }),
      );
      setJobEvents(chunks.flat());
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (jobs.length) void loadRecentJobEvents();
  }, [jobs.length]);

  const logs = useMemo<UnifiedLogRow[]>(() => {
    const out: UnifiedLogRow[] = [];

    for (const j of jobs) {
      if (j.error || j.status === "FAILED" || j.status === "WAITING_RETRY") {
        out.push({
          id: `job-${j.id}`,
          timestamp: j.updated_at || j.created_at,
          severity: j.status === "FAILED" ? "ERROR" : "WARNING",
          module: "queue/worker",
          storyId: j.story_id,
          jobId: j.id,
          code: j.status,
          message: sanitizeLogMessage(j.error || `Tác vụ ở trạng thái ${j.status}`),
          retryCount: j.attempts || 0,
          recovery: j.status === "FAILED" ? "Cần thử lại thủ công" : "Tự động chờ thử lại",
        });
      }
    }

    for (const ev of jobEvents) {
      const sev =
        ev.status === "FAILED"
          ? "ERROR"
          : ev.status === "WAITING_RETRY" || ev.status === "PAUSED"
            ? "WARNING"
            : "INFO";
      out.push({
        id: `ev-${ev.job_id}-${ev.id}`,
        timestamp: ev.created_at,
        severity: sev,
        module: `stage/${ev.stage}`,
        storyId: "—",
        jobId: ev.job_id || "—",
        code: ev.status,
        message: sanitizeLogMessage(ev.message),
        retryCount: 0,
        recovery: ev.status === "COMPLETED" ? "Hoàn tất" : "Đang theo dõi",
      });
    }

    for (const u of aiUsage) {
      if (u.status !== "ok" && u.status !== "completed" && u.status !== "mock") {
        out.push({
          id: `ai-${u.id}`,
          timestamp: u.created_at,
          severity: u.status.includes("error") || u.status.includes("failed") ? "ERROR" : "WARNING",
          module: `ai/${u.provider}`,
          storyId: u.story_id || "—",
          jobId: u.attempt_id,
          code: u.status,
          message: sanitizeLogMessage(
            `AI Gateway (${u.provider}/${u.model} · ${u.task}): trạng thái ${u.status}`,
          ),
          retryCount: 0,
          recovery: u.status.startsWith("unknown") ? "Cần đối soát hóa đơn" : "Đã ghi nhận",
        });
      }
    }

    return out.sort((a, b) => b.timestamp - a.timestamp);
  }, [jobs, jobEvents, aiUsage]);

  const filtered = logs.filter((l) => {
    if (severityFilter && l.severity !== severityFilter) return false;
    if (moduleFilter && !l.module.startsWith(moduleFilter)) return false;
    const q = search.trim().toLowerCase();
    if (
      q &&
      !`${l.message} ${l.code} ${l.module} ${l.jobId} ${l.storyId}`.toLowerCase().includes(q)
    ) {
      return false;
    }
    return true;
  });

  return (
    <div>
      <PageHeader
        eyebrow="E15 · SYSTEM LOGS & RECOVERY"
        title="Nhật ký hệ thống & Phục hồi"
        description="Tổng hợp sự kiện từ hàng đợi sản xuất và AI Gateway đã qua bước lọc thông tin nhạy cảm (sanitize). Không hiển thị API key, token hay header xác thực."
        actions={
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={loading}
            onClick={() => void loadRecentJobEvents()}
          >
            <RefreshCw className="w-4 h-4" />
            Làm mới nhật ký
          </button>
        }
      />

      <div className="asf-card asf-card-pad mb-4 flex flex-wrap items-center gap-3">
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Tìm theo mã lỗi, Job ID, thông báo..."
          ariaLabel="Tìm nhật ký"
        />
        <select
          aria-label="Lọc mức độ"
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
        >
          <option value="">Mọi mức độ</option>
          <option value="ERROR">ERROR</option>
          <option value="WARNING">WARNING</option>
          <option value="INFO">INFO</option>
        </select>
        <select
          aria-label="Lọc module"
          value={moduleFilter}
          onChange={(e) => setModuleFilter(e.target.value)}
        >
          <option value="">Mọi module</option>
          <option value="queue">Queue / Worker</option>
          <option value="stage">Pipeline Stage</option>
          <option value="ai">AI Gateway</option>
        </select>
      </div>

      <div className="asf-card overflow-hidden">
        {!filtered.length ? (
          <EmptyState
            title="Không có bản ghi nhật ký phù hợp"
            description="Nhật ký chi tiết toàn hệ thống dạng stream tập trung đang chờ endpoint bổ sung (FE-GAP-008)."
          />
        ) : (
          <div className="table-scroll">
            <table className="asf-table">
              <thead>
                <tr>
                  <th>Thời gian</th>
                  <th>Mức độ</th>
                  <th>Module</th>
                  <th>Job / Story</th>
                  <th>Mã</th>
                  <th>Thông báo (Sanitized)</th>
                  <th>Phục hồi</th>
                </tr>
              </thead>
              <tbody>
                {filtered.slice(0, 100).map((row) => (
                  <tr key={row.id}>
                    <td className="text-xs whitespace-nowrap">{formatDateTime(row.timestamp)}</td>
                    <td>
                      <StatusBadge
                        status={
                          row.severity === "ERROR"
                            ? "FAILED"
                            : row.severity === "WARNING"
                              ? "PAUSED"
                              : "COMPLETED"
                        }
                        label={row.severity}
                      />
                    </td>
                    <td className="mono text-xs">{row.module}</td>
                    <td className="mono text-xs">{row.jobId.slice(0, 10)}</td>
                    <td className="mono text-xs">{row.code}</td>
                    <td className="text-xs max-w-md break-words">{row.message}</td>
                    <td className="text-xs text-[var(--text-muted)]">{row.recovery}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="text-xs text-[var(--text-muted)] mt-3 flex items-center gap-1.5">
        <ScrollText className="w-3.5 h-3.5" />
        <span>
          Hiển thị tối đa 100 sự kiện gần nhất từ dữ liệu thực tế Backend (FE-GAP-008).
        </span>
      </div>
    </div>
  );
}
