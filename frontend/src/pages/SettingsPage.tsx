import { useEffect, useState } from "react";
import {
  Settings,
  Database,
  HardDrive,
  ShieldAlert,
  Sun,
  Moon,
  RefreshCw,
  Download,
} from "lucide-react";
import { apiRequest } from "../services/apiClient";
import { formatDateTime } from "../utils/format";
import { ConfirmDialog, ErrorState, PageHeader, StatusBadge } from "../components/ui";

interface SystemDiagnostics {
  app_version: string;
  scope: string;
  database: { status: string; journal_mode: string; schema_revision: string };
  ffmpeg: { available: boolean; ffprobe_available: boolean };
  storage: { free_bytes: number; data_dir_ready: boolean };
  worker: { mode: string; concurrency: number };
}

interface BackupItem {
  filename: string;
  size_bytes: number;
  created_at: number;
  sha256: string;
}

function fmtBytes(bytes: number): string {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let val = bytes;
  while (val >= 1024 && i < units.length - 1) {
    val /= 1024;
    i++;
  }
  return `${val.toFixed(1)} ${units[i]}`;
}

export function SettingsPage({
  backendReady,
  theme,
  onToggleTheme,
  onNotify,
}: {
  backendReady: boolean;
  theme: "light" | "dark";
  onToggleTheme: () => void;
  onNotify?: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [diag, setDiag] = useState<SystemDiagnostics | null>(null);
  const [backups, setBackups] = useState<BackupItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [restoreWarningOpen, setRestoreWarningOpen] = useState(false);

  async function loadSystem() {
    setError("");
    try {
      const [d, b] = await Promise.all([
        apiRequest<SystemDiagnostics>("/system/diagnostics"),
        apiRequest<{ backups: BackupItem[] }>("/system/backups"),
      ]);
      setDiag(d);
      setBackups(b.backups || []);
    } catch (err) {
      setError(String(err));
    }
  }

  useEffect(() => {
    if (backendReady) void loadSystem();
  }, [backendReady]);

  async function createBackup() {
    setBusy(true);
    setError("");
    try {
      const created = await apiRequest<BackupItem>("/system/backup", {
        method: "POST",
        body: {},
      });
      await loadSystem();
      onNotify?.("success", `Đã tạo bản sao lưu ${created.filename}.`);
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
        eyebrow="E16 · SETTINGS & SYSTEM MANAGEMENT"
        title="Cài đặt & Quản trị hệ thống"
        description="Cấu hình giao diện cục bộ, chẩn đoán FFmpeg/SQLite/ổ đĩa trực tiếp từ Backend và tạo bản sao lưu SQLite an toàn."
        actions={
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={!backendReady}
            onClick={() => void loadSystem()}
          >
            <RefreshCw className="w-4 h-4" />
            Làm mới chẩn đoán
          </button>
        }
      />

      {error && <ErrorState message={error} onRetry={() => void loadSystem()} />}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <Settings className="w-4 h-4 text-[var(--accent)]" />
            Cấu hình LocalWeb &amp; Giao diện
          </h2>
          <dl className="text-sm flex flex-col gap-2 m-0">
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Phiên bản ứng dụng:</dt>
              <dd className="font-semibold m-0">
                AI Story Factory v{diag?.app_version || "1.1.0"} (Audio-Only)
              </dd>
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
              <dt className="text-[var(--text-muted)]">SQLite Database:</dt>
              <dd className="m-0">
                {diag ? (
                  <StatusBadge
                    status={diag.database.status === "ok" ? "COMPLETED" : "FAILED"}
                    label={`${diag.database.status.toUpperCase()} · ${diag.database.journal_mode.toUpperCase()} · rev ${diag.database.schema_revision}`}
                  />
                ) : (
                  "—"
                )}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">FFmpeg / FFprobe (Audio-only):</dt>
              <dd className="m-0">
                {diag ? (
                  <StatusBadge
                    status={
                      diag.ffmpeg.available && diag.ffmpeg.ffprobe_available
                        ? "COMPLETED"
                        : "WAITING_RETRY"
                    }
                    label={
                      diag.ffmpeg.available && diag.ffmpeg.ffprobe_available
                        ? "Sẵn sàng"
                        : "Thiếu FFmpeg/FFprobe"
                    }
                  />
                ) : (
                  "—"
                )}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Dung lượng ổ đĩa trống:</dt>
              <dd className="font-semibold m-0">
                {diag ? fmtBytes(diag.storage.free_bytes) : "—"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Worker Concurrency:</dt>
              <dd className="font-semibold m-0">
                {diag ? `${diag.worker.concurrency} (${diag.worker.mode})` : "—"}
              </dd>
            </div>
          </dl>
        </section>

        <section className="asf-card asf-card-pad lg:col-span-2 flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold m-0 flex items-center gap-2">
              <Database className="w-4 h-4 text-[var(--accent)]" />
              Sao lưu &amp; Phục hồi cơ sở dữ liệu (Backup / Restore)
            </h2>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={busy || !backendReady}
                onClick={() => void createBackup()}
              >
                <Download className="w-4 h-4" />
                {busy ? "Đang sao lưu..." : "Tạo bản sao lưu SQLite"}
              </button>
              <button
                type="button"
                className="btn btn-danger btn-sm"
                onClick={() => setRestoreWarningOpen(true)}
              >
                Hướng dẫn Restore an toàn
              </button>
            </div>
          </div>

          <div className="asf-alert asf-alert-info flex items-start gap-2 text-xs">
            <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              Backup sử dụng SQLite Online Backup API an toàn, lưu tại thư mục <code>DATA/backups</code>{" "}
              kèm checksum SHA-256. Thao tác Restore qua HTTP cố tình bị khóa (<code>409</code>) để
              tránh ghi đè DB khi Worker đang chạy.
            </div>
          </div>

          {backups.length > 0 && (
            <div className="table-scroll">
              <table className="asf-table">
                <thead>
                  <tr>
                    <th>Tệp sao lưu</th>
                    <th>Kích thước</th>
                    <th>Thời gian tạo</th>
                    <th>SHA-256</th>
                  </tr>
                </thead>
                <tbody>
                  {backups.map((b) => (
                    <tr key={b.filename}>
                      <td className="mono text-xs font-medium">{b.filename}</td>
                      <td className="text-xs">{fmtBytes(b.size_bytes)}</td>
                      <td className="text-xs">{formatDateTime(b.created_at)}</td>
                      <td className="mono text-xs">{b.sha256.slice(0, 16)}…</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <ConfirmDialog
        open={restoreWarningOpen}
        title="Cảnh báo thao tác Restore dữ liệu"
        danger
        confirmLabel="Đã hiểu"
        cancelLabel="Đóng"
        message="Thao tác Restore cơ sở dữ liệu SQLite bị khóa qua HTTP để tránh phá dữ liệu khi Worker đang chạy. Hãy chạy STOP.bat, kiểm tra checksum SHA-256 của bản sao lưu, rồi khôi phục bằng công cụ CLI offline được phê duyệt."
        onCancel={() => setRestoreWarningOpen(false)}
        onConfirm={() => setRestoreWarningOpen(false)}
      />
    </div>
  );
}
