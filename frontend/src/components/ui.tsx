import type { ReactNode } from "react";
import {
  AlertTriangle,
  Inbox,
  Search,
  ShieldAlert,
  X,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { JOB_STATUS_LABELS } from "../utils/format";

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return (
    <span className={`badge ${status}`}>
      {label || JOB_STATUS_LABELS[status] || status}
    </span>
  );
}

export function ModeIndicator({
  simulation,
  mode,
}: {
  simulation?: boolean;
  mode?: "MOCK" | "LIVE" | "LOCAL" | "ACCOUNT" | string;
}) {
  if (mode === "LOCAL") {
    return <span className="badge badge-mock">LOCAL · 0 USD</span>;
  }
  if (mode === "ACCOUNT") {
    return <span className="badge badge-info">ACCOUNT · CHATGPT</span>;
  }
  const isMock = mode ? mode === "MOCK" : simulation !== false;
  return (
    <span className={`badge ${isMock ? "badge-mock" : "badge-live"}`}>
      {isMock ? "MOCK · 0 USD" : "LIVE · CÓ PHÍ"}
    </span>
  );
}

export function MetricCard({
  label,
  value,
  sub,
  icon,
  tone,
  onClick,
  active,
}: {
  label: string;
  value: string | number;
  sub?: string;
  icon?: ReactNode;
  tone?: "default" | "success" | "warning" | "danger" | "info";
  onClick?: () => void;
  active?: boolean;
}) {
  const toneBorder =
    tone === "danger"
      ? "border-red-400/50"
      : tone === "warning"
        ? "border-amber-400/50"
        : tone === "success"
          ? "border-emerald-400/50"
          : "";
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      type={onClick ? "button" : undefined}
      onClick={onClick}
      className={`asf-card asf-card-pad text-left w-full flex flex-col gap-1 ${toneBorder} ${
        active ? "ring-2 ring-[var(--accent)]" : ""
      } ${onClick ? "cursor-pointer hover:bg-[var(--surface-hover)]" : ""}`}
    >
      <div className="flex items-center justify-between gap-2 text-xs font-medium text-[var(--text-muted)]">
        <span>{label}</span>
        {icon && <span className="text-[var(--accent)]">{icon}</span>}
      </div>
      <div className="text-2xl font-bold tracking-tight">{value}</div>
      {sub && <div className="text-xs text-[var(--text-muted)]">{sub}</div>}
    </Tag>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
      <div className="min-w-0">
        {eyebrow && (
          <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--accent-text)] mb-1">
            {eyebrow}
          </div>
        )}
        <h1 className="text-2xl font-bold tracking-tight m-0">{title}</h1>
        {description && (
          <p className="text-sm text-[var(--text-muted)] mt-1 mb-0 max-w-3xl">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function ProgressBar({
  value,
  max = 100,
  label,
}: {
  value: number;
  max?: number;
  label?: string;
}) {
  const pct = max > 0 ? Math.min(100, Math.max(0, Math.round((value / max) * 100))) : 0;
  return (
    <div className="w-full">
      {label && (
        <div className="flex justify-between text-xs text-[var(--text-muted)] mb-1">
          <span>{label}</span>
          <span>{pct}%</span>
        </div>
      )}
      <div
        className="asf-progress-track"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="asf-progress-fill" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="py-12 px-6 text-center flex flex-col items-center gap-2 text-[var(--text-muted)]">
      <Inbox className="w-9 h-9 opacity-60" />
      <div className="font-semibold text-[var(--text)]">{title}</div>
      {description && <p className="text-sm max-w-md m-0">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function LoadingState({ rows = 4 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-3 p-4" aria-busy="true" aria-label="Đang tải dữ liệu">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="asf-skeleton h-8 w-full" />
      ))}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div role="alert" className="asf-alert flex flex-wrap items-center justify-between gap-3 my-3">
      <div className="flex items-center gap-2 min-w-0">
        <AlertTriangle className="w-4 h-4 shrink-0" />
        <span className="break-words">{message}</span>
      </div>
      {onRetry && (
        <button type="button" className="btn btn-outline btn-sm" onClick={onRetry}>
          Thử lại
        </button>
      )}
    </div>
  );
}

export function SearchInput({
  value,
  onChange,
  placeholder = "Tìm kiếm...",
  ariaLabel = "Tìm kiếm",
}: {
  value: string;
  onChange: (next: string) => void;
  placeholder?: string;
  ariaLabel?: string;
}) {
  return (
    <div className="relative flex-1 min-w-[180px] max-w-sm">
      <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)] pointer-events-none" />
      <input
        type="search"
        aria-label={ariaLabel}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full !pl-9"
      />
    </div>
  );
}

export function Pagination({
  page,
  totalPages,
  onPageChange,
}: {
  page: number;
  totalPages: number;
  onPageChange: (next: number) => void;
}) {
  if (totalPages <= 1) return null;
  return (
    <div className="flex items-center justify-end gap-2 mt-4">
      <button
        type="button"
        className="btn btn-outline btn-sm"
        disabled={page <= 1}
        onClick={() => onPageChange(page - 1)}
      >
        <ChevronLeft className="w-4 h-4" />
        Trước
      </button>
      <span className="text-xs text-[var(--text-muted)]">
        Trang {page} / {totalPages}
      </span>
      <button
        type="button"
        className="btn btn-outline btn-sm"
        disabled={page >= totalPages}
        onClick={() => onPageChange(page + 1)}
      >
        Sau
        <ChevronRight className="w-4 h-4" />
      </button>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Xác nhận",
  cancelLabel = "Hủy",
  danger = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  message: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="asf-card p-5 w-full max-w-md flex flex-col gap-4">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-base font-bold m-0">{title}</h3>
          <button type="button" className="btn-icon" aria-label="Đóng" onClick={onCancel}>
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="text-sm text-[var(--text-muted)]">{message}</div>
        <div className="flex justify-end gap-2">
          <button type="button" className="btn btn-outline" onClick={onCancel}>
            {cancelLabel}
          </button>
          <button
            type="button"
            className={`btn ${danger ? "btn-danger" : "btn-primary"}`}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export function CostConfirmationDialog({
  open,
  title,
  providerLabel,
  details,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  providerLabel: string;
  details: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div className="asf-card p-5 w-full max-w-lg flex flex-col gap-4 border-amber-500/60">
        <div className="flex items-start gap-3">
          <div className="p-2 rounded-lg bg-[var(--live-bg)] text-[var(--live-text)]">
            <ShieldAlert className="w-5 h-5" />
          </div>
          <div className="flex-1 min-w-0">
            <h3 className="text-base font-bold m-0">{title}</h3>
            <p className="text-xs text-[var(--live-text)] font-semibold mt-1 mb-0">
              CẢNH BÁO CHI PHÍ LIVE · {providerLabel}
            </p>
          </div>
        </div>
        <div className="text-sm text-[var(--text-muted)] bg-[var(--surface-2)] p-3 rounded-lg border border-[var(--border)]">
          {details}
        </div>
        <div className="text-xs text-[var(--text-muted)]">
          Backend là nguồn quyết định cuối cùng về ngân sách, approval và chống trộn MOCK/LIVE.
          Bấm Hủy để không gửi bất kỳ yêu cầu trả phí nào.
        </div>
        <div className="flex justify-end gap-2">
          <button type="button" className="btn btn-outline" onClick={onCancel}>
            Hủy, không gửi LIVE
          </button>
          <button type="button" className="btn btn-primary" onClick={onConfirm}>
            Xác nhận thực thi LIVE
          </button>
        </div>
      </div>
    </div>
  );
}

export interface ToastItem {
  id: string;
  tone: "info" | "success" | "warning" | "error";
  message: string;
}

export function ToastContainer({
  items,
  onDismiss,
}: {
  items: ToastItem[];
  onDismiss: (id: string) => void;
}) {
  if (!items.length) return null;
  return (
    <div className="asf-toast-stack" aria-live="polite">
      {items.map((t) => (
        <div key={t.id} className={`asf-toast ${t.tone}`}>
          <span>{t.message}</span>
          <button
            type="button"
            className="btn-icon !p-1 !border-0"
            aria-label="Đóng thông báo"
            onClick={() => onDismiss(t.id)}
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      ))}
    </div>
  );
}
