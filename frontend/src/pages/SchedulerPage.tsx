import { CalendarClock, ShieldAlert, Lock } from "lucide-react";
import { PageHeader, StatusBadge } from "../components/ui";

export function SchedulerPage() {
  return (
    <div>
      <PageHeader
        eyebrow="E08 · AUTOMATION SCHEDULER"
        title="Lịch sản xuất tự động"
        description="Thiết lập lịch sản xuất định kỳ hằng ngày hoặc theo khoảng thời gian (múi giờ Asia/Ho_Chi_Minh) cho dây chuyền Audio-Only."
        actions={<StatusBadge status="WAITING_RETRY" label="BLOCKED_BY_API" />}
      />

      <div className="asf-alert asf-alert-warning flex items-start gap-3 mb-5">
        <ShieldAlert className="w-5 h-5 shrink-0 mt-0.5" />
        <div className="text-sm">
          <strong>Chức năng đang ở trạng thái BLOCKED_BY_API (FE-GAP-001):</strong> Automation /
          Scheduler Router (Agent D) chưa được mount vào <code>backend/app/api.py</code> trên nhánh{" "}
          <code>integration/audio-only-v1.1</code>.
          <div className="text-xs mt-1 opacity-90">
            Tuân thủ nguyên tắc an toàn V1.1: Frontend không dùng <code>localStorage</code> để giả
            lập Scheduler production và không cho phép bật LIVE Scheduler khi Backend chưa có cơ
            chế phê duyệt và giới hạn chi phí phù hợp.
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="asf-card asf-card-pad flex flex-col gap-3 opacity-75">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold m-0 flex items-center gap-2">
              <CalendarClock className="w-4 h-4 text-[var(--accent)]" />
              Cấu hình lịch dự kiến (Chờ API Backend)
            </h2>
            <Lock className="w-4 h-4 text-[var(--text-muted)]" />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label>
              Múi giờ chuẩn
              <input value="Asia/Ho_Chi_Minh" readOnly disabled />
            </label>
            <label>
              Chu kỳ chạy
              <select disabled defaultValue="daily">
                <option value="daily">Hằng ngày</option>
                <option value="interval">Theo khoảng thời gian</option>
              </select>
            </label>
            <label>
              Giờ bắt đầu
              <input type="time" defaultValue="06:00" disabled />
            </label>
            <label>
              Số truyện / batch (1–20)
              <input type="number" min={1} max={20} defaultValue={5} disabled />
            </label>
          </div>
          <div>
            <button
              type="button"
              className="btn btn-primary"
              disabled
              title="Đang chờ Agent C/D mount Automation Router (FE-GAP-001)"
            >
              Tạo lịch tự động (Chờ Backend API)
            </button>
          </div>
        </section>

        <section className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-base font-bold m-0">Endpoints yêu cầu tích hợp (Agent C &amp; D)</h2>
          <ul className="text-xs text-[var(--text-muted)] flex flex-col gap-2 pl-4 m-0">
            <li>
              <code>GET /api/v1/schedules</code> — Danh sách lịch, trạng thái, thời gian chạy tiếp
              theo.
            </li>
            <li>
              <code>POST /api/v1/schedules</code> — Tạo lịch (daily/interval, timezone{" "}
              <code>Asia/Ho_Chi_Minh</code>, quantity 1–20, duration 30–60, voice, budget).
            </li>
            <li>
              <code>POST /api/v1/schedules/&#123;id&#125;/&#123;pause|resume|cancel&#125;</code> —
              Điều khiển vòng đời lịch.
            </li>
            <li>
              <code>GET /api/v1/schedules/&#123;id&#125;/runs</code> — Lịch sử trigger và kết quả
              từng lần chạy.
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
}
