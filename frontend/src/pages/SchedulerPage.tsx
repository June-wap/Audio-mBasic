import { useEffect, useState, type FormEvent } from "react";
import {
  CalendarClock,
  Pause,
  Play,
  X,
  RefreshCw,
  Plus,
  History,
  ShieldCheck,
} from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { VoiceProfile } from "../types/api";
import { formatDateTime } from "../utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  ModeIndicator,
  PageHeader,
  StatusBadge,
} from "../components/ui";

interface ScheduleRow {
  id: string;
  name: string;
  kind: "interval" | "daily";
  interval_seconds: number;
  daily_hhmm: string | null;
  timezone: string;
  quantity: number;
  duration: number;
  genre: string;
  trope: string;
  voice_profile_id: string;
  mode: "MOCK" | "LIVE";
  status: string;
  next_run_at: number | null;
  runs_completed?: number;
  created_at: number;
}

interface TriggerRow {
  id: string;
  schedule_id: string;
  status: string;
  scheduled_for: number;
  batch_id: string | null;
  error: string | null;
  created_at: number;
}

export function SchedulerPage({
  onNotify,
}: {
  onNotify?: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [schedules, setSchedules] = useState<ScheduleRow[]>([]);
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [kind, setKind] = useState<"daily" | "interval">("daily");
  const [selectedId, setSelectedId] = useState("");
  const [triggers, setTriggers] = useState<TriggerRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function loadAll() {
    setLoading(true);
    setError("");
    try {
      const [schedRes, voiceList] = await Promise.all([
        apiRequest<{ schedules: ScheduleRow[] }>("/automation/schedules"),
        apiRequest<VoiceProfile[]>("/voices").catch(() => [] as VoiceProfile[]),
      ]);
      setSchedules(schedRes.schedules || []);
      setVoices(voiceList);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function loadTriggers(sid: string) {
    setSelectedId(sid);
    try {
      const res = await apiRequest<{ triggers: TriggerRow[] }>(
        `/automation/schedules/${sid}/triggers`,
      );
      setTriggers(res.triggers || []);
    } catch (err) {
      setError(String(err));
    }
  }

  async function createSchedule(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formEl = e.currentTarget;
    const f = new FormData(formEl);
    const body: Record<string, unknown> = {
      name: String(f.get("name")),
      kind,
      timezone: String(f.get("timezone") || "Asia/Ho_Chi_Minh"),
      quantity: Number(f.get("quantity") || 1),
      duration: Number(f.get("duration") || 45),
      genre: String(f.get("genre") || "Tự động"),
      trope: String(f.get("trope") || "Tự động"),
      voice_profile_id: String(f.get("voice_profile_id") || voices[0]?.id || "vp-mock-north"),
      mode: "MOCK",
    };
    if (kind === "daily") {
      body.daily_hhmm = String(f.get("daily_hhmm") || "06:00");
    } else {
      body.interval_seconds = Math.max(60, Number(f.get("interval_minutes") || 60) * 60);
    }

    setBusy(true);
    setError("");
    try {
      const created = await apiRequest<ScheduleRow>("/automation/schedules", {
        method: "POST",
        body,
      });
      formEl.reset();
      await loadAll();
      await loadTriggers(created.id);
      onNotify?.("success", `Đã tạo lịch tự động “${created.name}” (MOCK).`);
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify?.("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function controlSchedule(sid: string, action: "pause" | "resume" | "cancel") {
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/automation/schedules/${sid}/${action}`, {
        method: "POST",
        body: {},
      });
      await loadAll();
      onNotify?.("info", `Đã thực hiện ${action} lịch ${sid.slice(0, 8)}.`);
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify?.("error", msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="E08 · AUTOMATION SCHEDULER (PHASE 7 V1.1)"
        title="Lịch sản xuất tự động"
        description="Lập lịch sản xuất hàng loạt định kỳ hằng ngày hoặc theo khoảng thời gian (múi giờ chuẩn Asia/Ho_Chi_Minh). Dữ liệu lưu bền vững tại SQLite cục bộ."
        actions={
          <div className="flex items-center gap-2">
            <ModeIndicator simulation={true} />
            <button
              type="button"
              className="btn btn-outline btn-sm"
              disabled={loading}
              onClick={() => void loadAll()}
            >
              <RefreshCw className="w-4 h-4" />
              Làm mới
            </button>
          </div>
        }
      />

      {error && <ErrorState message={error} onRetry={() => void loadAll()} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
        <form
          onSubmit={createSchedule}
          className="asf-card asf-card-pad flex flex-col gap-3"
        >
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <Plus className="w-4 h-4 text-[var(--accent)]" />
            Tạo lịch sản xuất mới
          </h2>
          <label>
            Tên lịch
            <input name="name" required maxLength={100} placeholder="VD: Lô sáng 5 truyện" />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label>
              Chu kỳ
              <select
                name="kind"
                value={kind}
                onChange={(e) => setKind(e.target.value as "daily" | "interval")}
              >
                <option value="daily">Hằng ngày</option>
                <option value="interval">Theo khoảng thời gian</option>
              </select>
            </label>
            <label>
              Múi giờ
              <input name="timezone" defaultValue="Asia/Ho_Chi_Minh" required />
            </label>
          </div>
          {kind === "daily" ? (
            <label>
              Giờ bắt đầu (HH:MM)
              <input name="daily_hhmm" type="time" defaultValue="06:00" required />
            </label>
          ) : (
            <label>
              Khoảng cách (phút, tối thiểu 1)
              <input name="interval_minutes" type="number" min={1} max={10080} defaultValue={60} required />
            </label>
          )}
          <div className="grid grid-cols-2 gap-2">
            <label>
              Số truyện / batch (1–20)
              <input name="quantity" type="number" min={1} max={20} defaultValue={5} required />
            </label>
            <label>
              Thời lượng (30–60p)
              <input name="duration" type="number" min={30} max={60} defaultValue={45} required />
            </label>
          </div>
          <label>
            Thể loại
            <input name="genre" defaultValue="Tự động" maxLength={80} required />
          </label>
          <label>
            Voice Profile
            <select name="voice_profile_id" defaultValue={voices[0]?.id || "vp-mock-north"}>
              {voices.length ? (
                voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} [{v.simulation ? "MOCK" : "LIVE"}]
                  </option>
                ))
              ) : (
                <option value="vp-mock-north">vp-mock-north (MOCK)</option>
              )}
            </select>
          </label>
          <div className="text-xs text-[var(--text-muted)] flex items-start gap-1.5">
            <ShieldCheck className="w-4 h-4 shrink-0 text-emerald-500 mt-0.5" />
            <span>
              Chế độ lập lịch tự động hiện khóa ở <strong>MOCK (0 USD)</strong>; LIVE Scheduler bị
              chặn ở Backend cho tới khi có phê duyệt chi phí riêng.
            </span>
          </div>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            <CalendarClock className="w-4 h-4" />
            Tạo lịch tự động
          </button>
        </form>

        <div className="lg:col-span-2 flex flex-col gap-4">
          <div className="asf-card asf-card-pad">
            <h2 className="text-base font-bold m-0 mb-3">
              Danh sách lịch đã lưu ({schedules.length})
            </h2>
            {loading ? (
              <LoadingState rows={4} />
            ) : !schedules.length ? (
              <EmptyState
                title="Chưa có lịch tự động nào"
                description="Tạo lịch sản xuất đầu tiên ở biểu mẫu bên trái."
              />
            ) : (
              <div className="flex flex-col gap-2.5">
                {schedules.map((s) => (
                  <div
                    key={s.id}
                    className={`p-3.5 rounded-lg border flex flex-col gap-2 ${
                      selectedId === s.id
                        ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                        : "border-[var(--border)] bg-[var(--surface-2)]"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <strong>{s.name}</strong>
                        <StatusBadge
                          status={s.status === "ACTIVE" ? "COMPLETED" : s.status}
                          label={s.status}
                        />
                        <ModeIndicator simulation={s.mode === "MOCK"} mode={s.mode} />
                      </div>
                      <span className="text-xs text-[var(--text-muted)]">
                        {s.kind === "daily"
                          ? `Hằng ngày ${s.daily_hhmm || "00:00"}`
                          : `Mỗi ${Math.round(s.interval_seconds / 60)} phút`}{" "}
                        · {s.timezone}
                      </span>
                    </div>
                    <div className="text-xs text-[var(--text-muted)] flex flex-wrap gap-3">
                      <span>
                        {s.quantity} truyện × {s.duration}p ({s.genre})
                      </span>
                      <span>
                        Chạy tiếp theo:{" "}
                        <strong>{s.next_run_at ? formatDateTime(s.next_run_at) : "—"}</strong>
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {s.status === "ACTIVE" && (
                        <button
                          type="button"
                          className="btn btn-outline btn-sm"
                          disabled={busy}
                          onClick={() => void controlSchedule(s.id, "pause")}
                        >
                          <Pause />
                          Tạm dừng
                        </button>
                      )}
                      {s.status === "PAUSED" && (
                        <button
                          type="button"
                          className="btn btn-outline btn-sm"
                          disabled={busy}
                          onClick={() => void controlSchedule(s.id, "resume")}
                        >
                          <Play />
                          Tiếp tục
                        </button>
                      )}
                      {s.status !== "CANCELLED" && (
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          disabled={busy}
                          onClick={() => void controlSchedule(s.id, "cancel")}
                        >
                          <X />
                          Hủy lịch
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-soft btn-sm"
                        onClick={() => void loadTriggers(s.id)}
                      >
                        <History className="w-3.5 h-3.5" />
                        Lịch sử trigger
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {selectedId && (
            <div className="asf-card asf-card-pad">
              <h3 className="text-sm font-bold m-0 mb-2">
                Lịch sử trigger ({triggers.length})
              </h3>
              {!triggers.length ? (
                <p className="text-xs text-[var(--text-muted)] m-0">
                  Chưa có lần kích hoạt (trigger) nào cho lịch này.
                </p>
              ) : (
                <div className="table-scroll">
                  <table className="asf-table">
                    <thead>
                      <tr>
                        <th>Thời điểm dự kiến</th>
                        <th>Trạng thái</th>
                        <th>Batch ID</th>
                        <th>Lỗi</th>
                      </tr>
                    </thead>
                    <tbody>
                      {triggers.map((t) => (
                        <tr key={t.id}>
                          <td className="text-xs">{formatDateTime(t.scheduled_for)}</td>
                          <td>
                            <StatusBadge status={t.status} />
                          </td>
                          <td className="mono text-xs">{t.batch_id || "—"}</td>
                          <td className="text-xs text-[var(--danger-text)]">{t.error || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
