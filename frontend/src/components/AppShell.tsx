import { useState, type ReactNode } from "react";
import {
  AudioLines,
  LayoutDashboard,
  Sparkles,
  ListChecks,
  BookOpen,
  ShieldCheck,
  Headphones,
  CalendarClock,
  SlidersHorizontal,
  FileCode2,
  Laptop,
  Cpu,
  Mic,
  Wallet,
  PackageCheck,
  ScrollText,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
  Sun,
  Moon,
  Bell,
} from "lucide-react";
import type { NavPageId } from "../types/api";
import { formatUsdCompact } from "../utils/format";

interface NavItem {
  id: NavPageId;
  label: string;
  icon: typeof LayoutDashboard;
}

const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "Sản xuất",
    items: [
      { id: "dashboard", label: "Tổng quan", icon: LayoutDashboard },
      { id: "local-studio", label: "Xưởng Local", icon: Cpu },
      { id: "studio", label: "Sản xuất mới", icon: Sparkles },
      { id: "queue", label: "Hàng đợi sản xuất", icon: ListChecks },
      { id: "stories", label: "Kho truyện", icon: BookOpen },
      { id: "quality", label: "Kiểm duyệt chất lượng", icon: ShieldCheck },
      { id: "audio", label: "Phòng Audio", icon: Headphones },
      { id: "scheduler", label: "Lịch tự động", icon: CalendarClock },
    ],
  },
  {
    label: "Nội dung & AI",
    items: [
      { id: "genres", label: "Thể loại & Chủ đề", icon: SlidersHorizontal },
      { id: "prompts", label: "Thư viện Prompt", icon: FileCode2 },
      { id: "account-local", label: "Tài khoản & Local AI", icon: Laptop },
      { id: "providers", label: "Nhà cung cấp AI", icon: Cpu },
      { id: "voices", label: "Giọng đọc & TTS", icon: Mic },
    ],
  },
  {
    label: "Vận hành & Hệ thống",
    items: [
      { id: "costs", label: "Chi phí & Ngân sách", icon: Wallet },
      { id: "exports", label: "Thành phẩm", icon: PackageCheck },
      { id: "logs", label: "Nhật ký hệ thống", icon: ScrollText },
      { id: "settings", label: "Cài đặt", icon: Settings },
    ],
  },
];

export const NAV_LABELS: Record<NavPageId, string> = NAV_GROUPS.flatMap((g) => g.items).reduce(
  (acc, item) => {
    acc[item.id] = item.label;
    return acc;
  },
  {} as Record<NavPageId, string>,
);

export function AppShell({
  page,
  onNavigate,
  backendReady,
  simulationMode,
  zeroApiCostMode = true,
  runningJobsCount,
  todayCostMicroUsd,
  alertCount,
  theme,
  onToggleTheme,
  children,
}: {
  page: NavPageId;
  onNavigate: (next: NavPageId) => void;
  backendReady: boolean;
  simulationMode: boolean;
  zeroApiCostMode?: boolean;
  runningJobsCount: number;
  todayCostMicroUsd: number;
  alertCount: number;
  theme: "light" | "dark";
  onToggleTheme: () => void;
  children: ReactNode;
}) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  function go(next: NavPageId) {
    setMobileOpen(false);
    onNavigate(next);
  }

  return (
    <div className="asf-shell">
      {mobileOpen && (
        <div
          className="asf-mobile-backdrop lg:hidden"
          onClick={() => setMobileOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label="Điều hướng chính"
        className={`asf-sidebar ${collapsed ? "collapsed" : ""} ${
          mobileOpen ? "mobile-open" : "max-lg:hidden"
        }`}
      >
        <div className="asf-sidebar-brand">
          <span className="asf-brand-icon" aria-hidden="true">
            <AudioLines className="w-5 h-5" />
          </span>
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <div className="font-bold text-sm truncate">AI Story Factory</div>
              <div className="text-[11px] text-[var(--text-muted)]">V1.1 Audio-Only</div>
            </div>
          )}
          <button
            type="button"
            className="btn-icon asf-mobile-only"
            aria-label="Đóng thanh điều hướng"
            onClick={() => setMobileOpen(false)}
          >
            <X className="w-4 h-4" />
          </button>
          <button
            type="button"
            className="btn-icon hidden lg:inline-flex"
            aria-label={collapsed ? "Mở rộng thanh bên" : "Thu gọn thanh bên"}
            onClick={() => setCollapsed((c) => !c)}
          >
            {collapsed ? (
              <PanelLeftOpen className="w-4 h-4" />
            ) : (
              <PanelLeftClose className="w-4 h-4" />
            )}
          </button>
        </div>

        <nav className="asf-nav-scroll">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              {!collapsed && <div className="asf-nav-group-label">{group.label}</div>}
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = page === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    title={item.label}
                    aria-current={active ? "page" : undefined}
                    className={`asf-nav-item ${active ? "active" : ""}`}
                    onClick={() => go(item.id)}
                  >
                    <Icon />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>

      <div className="asf-main-col">
        <header className="asf-header">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              className="btn-icon asf-mobile-only"
              aria-label="Mở menu"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="flex items-center gap-2 min-w-0">
              <strong className="text-sm font-bold truncate">AI Story Factory V1.1</strong>
              <span className="text-xs text-[var(--text-muted)] hidden sm:inline">
                / {NAV_LABELS[page]}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            {!mobileOpen && (
              <div className="flex lg:hidden items-center gap-1 flex-wrap">
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  disabled={!backendReady}
                  onClick={() => go("stories")}
                >
                  Kho truyện
                </button>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  disabled={!backendReady}
                  onClick={() => go("audio")}
                >
                  Phòng Audio
                </button>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  disabled={!backendReady}
                  onClick={() => go("providers")}
                >
                  Nhà cung cấp AI
                </button>
              </div>
            )}

            <span
              className={`badge ${backendReady ? "badge-success" : "badge-warning"}`}
              title="Trạng thái kết nối Backend cục bộ 127.0.0.1"
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  backendReady ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              {backendReady ? "Backend trực tuyến" : "Đang kết nối"}
            </span>

            <span
              className={`badge ${simulationMode ? "badge-mock" : "badge-live"}`}
              title="Chế độ thực thi hiện tại của phiên"
            >
              {simulationMode ? "MOCK" : "LIVE"}
            </span>

            {zeroApiCostMode && (
              <span
                className="badge badge-success hidden md:inline-flex"
                title="Chế độ không phát sinh phí API đang bật — khóa tự fallback trả phí"
              >
                $0 API
              </span>
            )}

            <span className="badge hidden sm:inline-flex" title="Số tác vụ đang chạy">
              Đang chạy: {runningJobsCount}
            </span>

            <span className="badge hidden xl:inline-flex" title="Tổng chi phí hôm nay (AI + TTS)">
              Hôm nay: {formatUsdCompact(todayCostMicroUsd)}
            </span>

            <button
              type="button"
              className="btn-icon relative"
              aria-label="Xem nhật ký cảnh báo"
              title="Nhật ký hệ thống"
              onClick={() => go("logs")}
            >
              <Bell className="w-4 h-4" />
              {alertCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center">
                  {alertCount > 9 ? "9+" : alertCount}
                </span>
              )}
            </button>

            <button
              type="button"
              className="btn-icon"
              aria-label={theme === "dark" ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
              title={theme === "dark" ? "Chế độ sáng" : "Chế độ tối"}
              onClick={onToggleTheme}
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </header>

        <main className="asf-content">{children}</main>
      </div>
    </div>
  );
}
