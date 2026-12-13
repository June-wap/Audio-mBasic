import { useState } from "react";
import { Settings, Database, HardDrive, ShieldAlert, Sun, Moon } from "lucide-react";
import { ConfirmDialog, PageHeader, StatusBadge } from "../components/ui";

export function SettingsPage({
  backendReady,
  theme,
  onToggleTheme,
}: {
  backendReady: boolean;
  theme: "light" | "dark";
  onToggleTheme: () => void;
}) {
  const [restoreWarningOpen, setRestoreWarningOpen] = useState(false);

  return (
    <div>
      <PageHeader
        eyebrow="E16 · SETTINGS & SYSTEM MANAGEMENT"
        title="Cài đặt & Quản trị hệ thống"
        description="Cấu hình giao diện cục bộ, kiểm tra tình trạng kết nối LocalWeb và theo dõi trạng thái các endpoint chẩn đoán / sao lưu Backend."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <Settings className="w-4 h-4 text-[var(--accent)]" />
            Cấu hình LocalWeb &amp; Giao diện
          </h2>
          <dl className="text-sm flex flex-col gap-2 m-0">
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Phiên bản ứng dụng:</dt>
              <dd className="font-semibold m-0">AI Story Factory V1.1 (Audio-Only)</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Origin hiện tại:</dt>
              <dd className="mono text-xs m-0">{window.location.origin}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Kết nối API:</dt>
              <dd className="m-0">
                <StatusBadge
                  status={backendReady ? "COMPLETED" : "FAILED"}
                  label={backendReady ? "Same-Origin trực tuyến" : "Mất kết nối"}
                />
              </dd>
            </div>
            <div className="flex justify-between gap-2 items-center pt-2 border-t border-[var(--border)]">
              <dt className="text-[var(--text-muted)]">Chế độ màu giao diện:</dt>
              <dd className="m-0">
                <button type="button" className="btn btn-outline btn-sm" onClick={onToggleTheme}>
                  {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
                  {theme === "dark" ? "Đang dùng Dark Mode" : "Đang dùng Light Mode"}
                </button>
              </dd>
            </div>
          </dl>
        </section>

        <section className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <HardDrive className="w-4 h-4 text-[var(--accent)]" />
            Chẩn đoán hệ thống (System Diagnostics)
          </h2>
          <dl className="text-sm flex flex-col gap-2 m-0">
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">SQLite Database Status:</dt>
              <dd className="text-xs text-[var(--text-muted)] m-0">Chờ API (FE-GAP-002)</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">FFmpeg / FFprobe (Audio-only):</dt>
              <dd className="text-xs text-[var(--text-muted)] m-0">Chờ API (FE-GAP-002)</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Thư mục dữ liệu / Dung lượng ổ đĩa:</dt>
              <dd className="text-xs text-[var(--text-muted)] m-0">Chờ API (FE-GAP-002)</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Worker Concurrency:</dt>
              <dd className="text-xs text-[var(--text-muted)] m-0">Chờ API (FE-GAP-002)</dd>
            </div>
          </dl>
        </section>

        <section className="asf-card asf-card-pad lg:col-span-2 flex flex-col gap-3">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <Database className="w-4 h-4 text-[var(--accent)]" />
            Sao lưu &amp; Phục hồi cơ sở dữ liệu (Backup / Restore)
          </h2>
          <div className="asf-alert asf-alert-info flex items-start gap-2 text-xs">
            <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              Endpoint HTTP <code>/api/v1/system/backup</code> và{" "}
              <code>/api/v1/system/restore</code> chưa được expose trên Backend hiện tại
              (FE-GAP-003). Giao diện tuyệt đối không tự thực hiện thao tác phá hủy dữ liệu hoặc
              truy cập filesystem trực tiếp.
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn btn-outline"
              disabled
              title="Chờ Backend cung cấp POST /api/v1/system/backup (FE-GAP-003)"
            >
              Tạo bản sao lưu SQLite (Chờ API)
            </button>
            <button
              type="button"
              className="btn btn-danger"
              onClick={() => setRestoreWarningOpen(true)}
            >
              Hướng dẫn Restore an toàn
            </button>
          </div>
        </section>
      </div>

      <ConfirmDialog
        open={restoreWarningOpen}
        title="Cảnh báo thao tác Restore dữ liệu"
        danger
        confirmLabel="Đã hiểu"
        cancelLabel="Đóng"
        message="Thao tác Restore cơ sở dữ liệu SQLite sẽ thay thế trạng thái hiện tại. Hãy dừng Worker trước (STOP.bat), sao lưu bản hiện hành, rồi dùng công cụ CLI chính thức được phê duyệt bởi Backend. Khi API Restore (FE-GAP-003) được kích hoạt, mọi thao tác sẽ yêu cầu xác nhận hai bước."
        onCancel={() => setRestoreWarningOpen(false)}
        onConfirm={() => setRestoreWarningOpen(false)}
      />
    </div>
  );
}
