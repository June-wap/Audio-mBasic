export function formatDateTime(ts: number | null | undefined): string {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleString("vi-VN");
}

export function formatShortDate(ts: number | null | undefined): string {
  if (!ts) return "—";
  return new Date(ts * 1000).toLocaleDateString("vi-VN");
}

export function formatUsdMicro(microusd: number | null | undefined): string {
  if (microusd === null || microusd === undefined) return "Chưa xác định (UNKNOWN)";
  return `$${(microusd / 1_000_000).toFixed(6)}`;
}

export function formatUsdCompact(microusd: number | null | undefined): string {
  if (microusd === null || microusd === undefined) return "UNKNOWN";
  const val = microusd / 1_000_000;
  if (val === 0) return "$0.00";
  if (val < 0.01) return `$${val.toFixed(6)}`;
  return `$${val.toFixed(4)}`;
}

export function formatDurationMs(ms: number | null | undefined): string {
  if (!ms || ms <= 0) return "—";
  const totalSec = Math.round(ms / 1000);
  const h = Math.floor(totalSec / 3600);
  const m = Math.floor((totalSec % 3600) / 60);
  const s = totalSec % 60;
  if (h > 0) return `${h}g ${m}p ${s}s`;
  return `${m}p ${s}s`;
}

export function countTextUnits(text: string): number {
  return text.trim().split(/\s+/).filter(Boolean).length;
}

export function estimateReadingMinutes(units: number): number {
  if (units <= 0) return 0;
  return Math.max(1, Math.round(units / 230));
}

export function safeJsonParse<T>(raw: string | null | undefined, fallback: T): T {
  if (!raw) return fallback;
  try {
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

export const JOB_STATUS_LABELS: Record<string, string> = {
  QUEUED: "Đang chờ",
  RUNNING: "Đang chạy",
  COMPLETED: "Hoàn tất",
  FAILED: "Thất bại",
  PAUSED: "Tạm dừng",
  CANCELLED: "Đã hủy",
  WAITING_RETRY: "Chờ thử lại",
  WRITING: "Đang viết",
  NEEDS_QUALITY_CHECK: "Cần kiểm duyệt",
  QUALITY_CHECKING: "Đang kiểm duyệt",
  REWRITING: "Đang viết lại",
  NEEDS_REVIEW: "Cần rà soát",
  WAITING_APPROVAL: "Chờ phê duyệt",
  APPROVED: "Đã phê duyệt",
  AUDIO_QUEUED: "Chờ tạo Audio",
  AUDIO_RUNNING: "Đang tạo Audio",
  AUDIO_STALE: "Audio lỗi thời",
  NORMALIZING: "Chuẩn hóa P12",
  SYNTHESIZING: "Tổng hợp TTS",
  MERGING: "Ghép & chuẩn hóa âm lượng",
  ALIGNING: "Đồng bộ phụ đề",
  READY: "Đủ điều kiện duyệt",
  UNCHECKED: "Chưa kiểm tra",
  CHECK: "Đang kiểm tra",
  REWRITE: "Đang sửa",
};

export const STAGE_LABELS: Record<string, string> = {
  CONFIG: "Cấu hình",
  MOCK: "Lập kế hoạch",
  MANIFEST: "Ghi kết quả",
  P01: "P01 · Ý tưởng",
  P02: "P02 · Xếp hạng",
  P03: "P03 · Story Bible",
  P04: "P04 · Dàn ý",
  P05: "P05 · Khởi tạo trạng thái",
  P06: "P06 · Viết chương",
  P07: "P07 · Cập nhật trạng thái",
  P08: "P08 · Hoàn thiện chương",
  EXPORT: "Xuất kịch bản",
};

export const QUALITY_CRITERIA_LABELS: Record<string, string> = {
  hook: "Mở đầu (Hook)",
  logic: "Logic",
  character: "Nhân vật",
  characters: "Nhân vật",
  pacing: "Nhịp kể",
  originality: "Tính nguyên bản",
  emotion: "Cảm xúc",
  audio_prose: "Văn phong audio",
  audio_style: "Văn phong audio",
  ending: "Kết thúc",
};

export const PROMPT_DESCRIPTIONS: Record<string, string> = {
  P01: "Sinh 3 ý tưởng truyện theo thể loại & trope",
  P02: "Chấm điểm và xếp hạng ý tưởng",
  P03: "Xây dựng Story Bible (cố định & trạng thái đầu)",
  P04: "Lập dàn ý chi tiết các chương",
  P05: "Khởi tạo bộ nhớ trạng thái nhân vật",
  P06: "Viết nội dung từng chương tuần tự",
  P07: "Cập nhật bộ nhớ trạng thái sau chương",
  P08: "Biên tập và đồng bộ giọng văn chương",
  P09: "Kiểm tra logic, nhân vật & nhịp kể",
  P10: "Đánh giá tổng thể 8 tiêu chí Quality Gate",
  P11: "Viết lại có giới hạn theo lỗi phát hiện",
  P12: "Chuẩn hóa văn bản tiếng Việt cho TTS (Audio Engine)",
  P13: "Sinh metadata thành phẩm Audio-Only (Phase 7)",
};

export function sanitizeLogMessage(msg: string): string {
  return msg
    .replace(/Bearer\s+[A-Za-z0-9._-]+/gi, "Bearer [REDACTED]")
    .replace(/sk-[A-Za-z0-9_-]{8,}/g, "[REDACTED_KEY]")
    .replace(/AIza[A-Za-z0-9_-]{12,}/g, "[REDACTED_KEY]")
    .replace(/x-csrf[:=]\s*\S+/gi, "x-csrf=[REDACTED]");
}
