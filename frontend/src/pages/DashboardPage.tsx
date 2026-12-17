import { useEffect, useMemo, useState } from "react";
import { apiRequest } from "../services/apiClient";
import {
  BookOpen,
  CheckCircle2,
  Clock,
  AlertOctagon,
  Headphones,
  Wallet,
  Radio,
  Plus,
  Sparkles,
  CalendarClock,
  Activity,
  Cpu,
} from "lucide-react";
import { fetchSystemResources } from "../services/v12Api";
import type { SystemResourcesSnapshot } from "../types/v12";
import type {
  AIProviderConfig,
  AIUsageRow,
  Job,
  NavPageId,
  StoryRow,
  TTSUsageRow,
} from "../types/api";
import {
  formatDateTime,
  formatDurationMs,
  formatUsdCompact,
  STAGE_LABELS,
} from "../utils/format";
import { MetricCard, PageHeader, StatusBadge, EmptyState } from "../components/ui";

export function DashboardPage({
  jobs,
  stories,
  providers,
  aiUsage,
  ttsUsage,
  backendReady,
  onNavigate,
  onOpenMockBatch,
  onSelectJob,
}: {
  jobs: Job[];
  stories: StoryRow[];
  providers: AIProviderConfig[];
  aiUsage: AIUsageRow[];
  ttsUsage: TTSUsageRow[];
  backendReady: boolean;
  onNavigate: (page: NavPageId) => void;
  onOpenMockBatch: () => void;
  onSelectJob: (jobId: string) => void;
}) {
  const [diag, setDiag] = useState<{
    database?: { status: string; journal_mode: string };
    ffmpeg?: { available: boolean; ffprobe_available: boolean };
    scheduler?: { running: boolean };
  } | null>(null);
  const [nextSchedule, setNextSchedule] = useState<{
    activeCount: number;
    nextRunAt: number | null;
    nextName: string | null;
  }>({ activeCount: 0, nextRunAt: null, nextName: null });
  const [resources, setResources] = useState<SystemResourcesSnapshot | null>(null);

  useEffect(() => {
    if (!backendReady) return;
    let cancelled = false;
    Promise.all([
      apiRequest<{
        database?: { status: string; journal_mode: string };
        ffmpeg?: { available: boolean; ffprobe_available: boolean };
        scheduler?: { running: boolean };
      }>("/system/diagnostics").catch(() => null),
      apiRequest<{
        schedules: { name: string; status: string; next_run_at: number | null }[];
      }>("/automation/schedules").catch(() => ({ schedules: [] })),
      fetchSystemResources(),
    ]).then(([d, s, resSnap]) => {
      if (cancelled) return;
      if (d) setDiag(d);
      setResources(resSnap.ok ? resSnap.data : null);
      const active = (s?.schedules || []).filter((x) => x.status === "ACTIVE");
      const sorted = active
        .filter((x) => x.next_run_at)
        .sort((a, b) => (a.next_run_at || 0) - (b.next_run_at || 0));
      setNextSchedule({
        activeCount: active.length,
        nextRunAt: sorted[0]?.next_run_at || null,
        nextName: sorted[0]?.name || null,
      });
    });
    return () => {
      cancelled = true;
    };
  }, [backendReady]);

  const startOfToday = useMemo(() => {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    return d.getTime() / 1000;
  }, []);

  const stats = useMemo(() => {
    const running = jobs.filter((j) => j.status === "RUNNING").length;
    const queued = jobs.filter((j) => j.status === "QUEUED" || j.status === "WAITING_RETRY").length;
    const failed = jobs.filter((j) => j.status === "FAILED").length;
    const completedJobs = jobs.filter((j) => j.status === "COMPLETED").length;
    const todayJobs = jobs.filter((j) => j.created_at >= startOfToday).length;
    const completedStories = stories.filter((s) => s.version >= 1).length;
    const completedAudio = ttsUsage.filter((t) => t.status === "COMPLETED").length;
    const totalAudioMs = ttsUsage.reduce((acc, t) => acc + (t.duration_ms || 0), 0);

    const todayAiCost = aiUsage
      .filter((u) => u.created_at >= startOfToday && u.cost_microusd !== null)
      .reduce((acc, u) => acc + (u.cost_microusd || 0), 0);
    const todayTtsCost = ttsUsage
      .filter((u) => u.created_at >= startOfToday)
      .reduce((acc, u) => acc + (u.cost_microusd || 0), 0);

    const totalBudget = providers.reduce((acc, p) => acc + (p.budget || 0), 0);
    const totalSpent = providers.reduce((acc, p) => acc + (p.charged || 0) + (p.held || 0), 0);
    const remainingBudget = Math.max(0, totalBudget - totalSpent);

    return {
      running,
      queued,
      failed,
      completedJobs,
      todayJobs,
      completedStories,
      completedAudio,
      totalAudioMs,
      todayCost: todayAiCost + todayTtsCost,
      remainingBudget,
      totalBudget,
    };
  }, [jobs, stories, providers, aiUsage, ttsUsage, startOfToday]);

  const dailyVolume = useMemo(() => {
    const map = new Map<string, number>();
    for (let i = 6; i >= 0; i--) {
      const d = new Date();
      d.setDate(d.getDate() - i);
      const key = `${d.getDate()}/${d.getMonth() + 1}`;
      map.set(key, 0);
    }
    for (const j of jobs) {
      const d = new Date(j.created_at * 1000);
      const key = `${d.getDate()}/${d.getMonth() + 1}`;
      if (map.has(key)) map.set(key, (map.get(key) || 0) + 1);
    }
    return Array.from(map.entries());
  }, [jobs]);

  const genreDist = useMemo(() => {
    const counts = new Map<string, number>();
    for (const s of stories) {
      const g = s.genre || "Chưa phân loại";
      counts.set(g, (counts.get(g) || 0) + 1);
    }
    return Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, 8);
  }, [stories]);

  const maxDaily = Math.max(1, ...dailyVolume.map(([, v]) => v));
  const maxGenre = Math.max(1, ...genreDist.map(([, v]) => v));

  return (
    <div>
      <section className="asf-hero">
        <small>V1.1 AUDIO-ONLY · PHÒNG SẢN XUẤT TRUYỆN AUDIO CỤC BỘ</small>
        <h1>Phòng sản xuất AI Story Factory</h1>
        <p>
          Điều phối sản xuất hàng loạt 5–20 truyện audio tiếng Việt mỗi ngày (30–60 phút/truyện).
          Phạm vi V1.1 chỉ xuất Audio &amp; Phụ đề (MP3/WAV/SRT/ASS), không dựng video.
        </p>
        <div className="flex flex-wrap gap-2 mt-4">
          <button
            type="button"
            className="btn !bg-[#b5f6e0] !text-[#113537]"
            disabled={!backendReady}
            onClick={onOpenMockBatch}
          >
            <Plus />
            Tạo lô thử
          </button>
          <button
            type="button"
            className="btn !bg-white/15 !text-white !border-white/25 hover:!bg-white/25"
            disabled={!backendReady}
            onClick={() => onNavigate("studio")}
          >
            <Sparkles />
            Sản xuất truyện mới
          </button>
          <button
            type="button"
            className="btn !bg-white/10 !text-white !border-white/20 hover:!bg-white/20"
            disabled={!backendReady}
            onClick={() => onNavigate("queue")}
          >
            Hàng đợi sản xuất ({jobs.length})
          </button>
        </div>
      </section>

      <PageHeader
        eyebrow="E01 · TỔNG QUAN HỆ THỐNG"
        title="Bảng điều khiển vận hành"
        description="Toàn bộ chỉ số được tổng hợp trực tiếp từ API Backend cục bộ. Các mục chưa có API sẽ hiển thị rõ trạng thái chưa khả dụng."
      />

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 mb-5">
        <MetricCard
          label="Tổng truyện đã tạo"
          value={stories.length}
          sub={`${stats.completedStories} có kịch bản xuất`}
          icon={<BookOpen className="w-4 h-4" />}
          onClick={() => onNavigate("stories")}
        />
        <MetricCard
          label="Tác vụ hôm nay"
          value={stats.todayJobs}
          sub={`${stats.completedJobs} hoàn tất tổng cộng`}
          icon={<CheckCircle2 className="w-4 h-4" />}
          tone="success"
        />
        <MetricCard
          label="Đang chạy / Đang chờ"
          value={`${stats.running} / ${stats.queued}`}
          sub="Hàng đợi cục bộ"
          icon={<Radio className="w-4 h-4" />}
          tone="info"
          onClick={() => onNavigate("queue")}
        />
        <MetricCard
          label="Job lỗi"
          value={stats.failed}
          sub={stats.failed > 0 ? "Cần kiểm tra & thử lại" : "Không có lỗi"}
          icon={<AlertOctagon className="w-4 h-4" />}
          tone={stats.failed > 0 ? "danger" : "default"}
          onClick={() => onNavigate("logs")}
        />
        <MetricCard
          label="Audio hoàn thành"
          value={stats.completedAudio}
          sub={`Tổng thời lượng: ${formatDurationMs(stats.totalAudioMs)}`}
          icon={<Headphones className="w-4 h-4" />}
          onClick={() => onNavigate("audio")}
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-5">
        <div className="asf-card asf-card-pad">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-[var(--text-muted)]">
              CHI PHÍ HÔM NAY &amp; NGÂN SÁCH
            </span>
            <Wallet className="w-4 h-4 text-[var(--accent)]" />
          </div>
          <div className="text-2xl font-bold">{formatUsdCompact(stats.todayCost)}</div>
          <div className="text-xs text-[var(--text-muted)] mt-1">
            Ngân sách còn lại (AI Gateway):{" "}
            <strong>
              {stats.totalBudget > 0
                ? formatUsdCompact(stats.remainingBudget)
                : "$0.00 (Chưa cấp hạn mức LIVE)"}
            </strong>
          </div>
          <button
            type="button"
            className="btn btn-soft btn-sm mt-3"
            onClick={() => onNavigate("costs")}
          >
            Xem sổ cái chi phí
          </button>
        </div>

        <div className="asf-card asf-card-pad">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-[var(--text-muted)]">
              TÌNH TRẠNG WORKER &amp; HỆ THỐNG
            </span>
            <Activity className="w-4 h-4 text-[var(--accent)]" />
          </div>
          <div className="flex items-center gap-2 flex-wrap mt-1">
            <StatusBadge
              status={backendReady ? "COMPLETED" : "WAITING_RETRY"}
              label={backendReady ? "API & Worker sẵn sàng" : "Mất kết nối"}
            />
            {diag?.ffmpeg?.available && (
              <StatusBadge status="COMPLETED" label="FFmpeg/FFprobe OK" />
            )}
          </div>
          <p className="text-xs text-[var(--text-muted)] mt-2 mb-0">
            SQLite: <strong>{diag?.database?.status?.toUpperCase() || "—"}</strong> (
            {diag?.database?.journal_mode?.toUpperCase() || "WAL"}) · Scheduler runtime:{" "}
            <strong>{diag?.scheduler?.running ? "Đang chạy" : "Tĩnh"}</strong>.
          </p>
          <div className="mt-2 pt-2 border-t border-[var(--border)] flex items-center justify-between gap-2 text-xs">
            <span className="flex items-center gap-1 text-[var(--text-muted)]">
              <Cpu className="w-3.5 h-3.5 text-[var(--accent)]" />
              {resources && resources.cpu_percent !== null && resources.ram_percent !== null
                ? `CPU ${Math.round(resources.cpu_percent)}% · RAM ${Math.round(resources.ram_percent)}%${
                    resources.gpu_available && resources.vram_percent !== null
                      ? ` · VRAM ${Math.round(resources.vram_percent)}%`
                      : ""
                  }`
                : "Chưa có số liệu CPU / RAM / VRAM"}
            </span>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => onNavigate("account-local")}
            >
              Tài khoản &amp; Local AI
            </button>
          </div>
        </div>

        <div className="asf-card asf-card-pad">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-semibold text-[var(--text-muted)]">
              LỊCH SẢN XUẤT TIẾP THEO
            </span>
            <CalendarClock className="w-4 h-4 text-[var(--accent)]" />
          </div>
          <div className="text-sm font-semibold">
            {nextSchedule.nextRunAt
              ? `${nextSchedule.nextName} · ${formatDateTime(nextSchedule.nextRunAt)}`
              : `${nextSchedule.activeCount} lịch đang hoạt động`}
          </div>
          <p className="text-xs text-[var(--text-muted)] mt-1 mb-0">
            Kết nối trực tiếp <code>/api/v1/automation/schedules</code> (Asia/Ho_Chi_Minh).
          </p>
          <button
            type="button"
            className="btn btn-outline btn-sm mt-3"
            onClick={() => onNavigate("scheduler")}
          >
            Quản lý Lịch tự động
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-5">
        <div className="asf-card asf-card-pad">
          <h2 className="text-sm font-bold m-0 mb-3">Sản lượng tác vụ 7 ngày gần nhất</h2>
          <div className="flex items-end gap-2 h-36 pt-4">
            {dailyVolume.map(([day, count]) => {
              const heightPct = Math.max(6, Math.round((count / maxDaily) * 100));
              return (
                <div key={day} className="flex-1 flex flex-col items-center gap-1 h-full justify-end">
                  <span className="text-[11px] font-semibold text-[var(--text-muted)]">{count}</span>
                  <div
                    className="w-full max-w-[36px] rounded-t-md bg-[var(--accent)]/85"
                    style={{ height: `${heightPct}%` }}
                    title={`${day}: ${count} tác vụ`}
                  />
                  <span className="text-[11px] text-[var(--text-muted)]">{day}</span>
                </div>
              );
            })}
          </div>
        </div>

        <div className="asf-card asf-card-pad">
          <h2 className="text-sm font-bold m-0 mb-3">Phân bố thể loại trong kho truyện</h2>
          {!genreDist.length ? (
            <EmptyState
              title="Chưa có dữ liệu thể loại"
              description="Tạo lô truyện đầu tiên để xem thống kê phân bố thể loại."
            />
          ) : (
            <div className="flex flex-col gap-2.5">
              {genreDist.map(([genre, count]) => (
                <div key={genre}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="font-medium">{genre}</span>
                    <span className="text-[var(--text-muted)]">{count} truyện</span>
                  </div>
                  <div className="asf-progress-track">
                    <div
                      className="asf-progress-fill"
                      style={{ width: `${Math.round((count / maxGenre) * 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="asf-card asf-card-pad">
        <div className="flex items-center justify-between gap-2 mb-3">
          <h2 className="text-sm font-bold m-0 flex items-center gap-2">
            <Clock className="w-4 h-4 text-[var(--accent)]" />
            Hoạt động gần đây
          </h2>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => onNavigate("queue")}
          >
            Xem tất cả
          </button>
        </div>
        {!jobs.length ? (
          <EmptyState
            title="Chưa có hoạt động sản xuất"
            description="Nhấn “Tạo lô thử” hoặc vào “Sản xuất mới” để bắt đầu."
          />
        ) : (
          <div className="table-scroll">
            <table className="asf-table">
              <thead>
                <tr>
                  <th>Tiêu đề</th>
                  <th>Trạng thái</th>
                  <th>Giai đoạn</th>
                  <th>Tiến độ</th>
                  <th>Thời gian tạo</th>
                </tr>
              </thead>
              <tbody>
                {jobs.slice(0, 8).map((j) => (
                  <tr
                    key={j.id}
                    className="cursor-pointer"
                    onClick={() => {
                      onSelectJob(j.id);
                      onNavigate("queue");
                    }}
                  >
                    <td className="font-medium">{j.title}</td>
                    <td>
                      <StatusBadge status={j.status} />
                    </td>
                    <td>{STAGE_LABELS[j.stage] || j.stage}</td>
                    <td>{j.progress}%</td>
                    <td className="text-[var(--text-muted)]">{formatDateTime(j.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
