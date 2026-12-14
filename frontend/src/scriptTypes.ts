export type ExecutionMode = "LOCAL" | "ACCOUNT" | "HYBRID";
export type Strategy = "manual" | "semi" | "auto";
export type Duration = 30 | 45 | 60;
export type BatchSize = 5 | 10 | 20;
export type TabId = "dashboard" | "create" | "library" | "queue" | "config";
export type StorySubTab = "pipeline" | "editor" | "quality";

export interface StoryCost {
  input_tokens: number;
  output_tokens: number;
  cost_microusd: number;
  calls?: number;
}

export interface Story {
  strategy?: Strategy;
  queue_state?:string;
  preset?:string;
  production_mode?:string;
  provider?:string;
  run_at?:number;
  switch_reason?:string;
  pending_rewrites?:number[];
  provenance?:{stage:string;provider:string;model:string;input_tokens:number;output_tokens:number;timestamp:number;status:string;switch_reason?:string}[];
  issues?:{chapter_id:number;severity:string;rule_id?:string;type:string;description:string;evidence:string;required_action:string}[];
  story_id: string;
  title: string;
  mode: string;
  simulation: boolean;
  stage: string;
  cursor: string;
  preview: string | null;
  version: number;
  cost: StoryCost;
  quality: string;
  score: number | null;
  chapters: number;
  model?: string;
  duration?: Duration;
  genre?: string;
}

export interface StoryRow {
  approved?:boolean;
  qc_passed?:boolean;
  pending_rewrites?:number;
  queue_state?:string;
  id: string;
  title: string;
  status: string;
  mode?: string;
  stage?: string;
  score?: number | null;
  duration?: number;
}

export interface QueueItem {
  story_id: string;
  strategy: Strategy;
  state:
    | "QUEUED"
    | "RUNNING"
    | "PAUSED"
    | "WAITING_QUOTA"
    | "WAITING_GEMINI_REWRITE"
    | "WAITING_REVIEW"
    | "IDLE"
    | "WAITING_RETRY"
    | "WAITING_APPROVAL"
    | "COMPLETED"
    | "FAILED"
    | "CANCELLED";
  run_at: number;
  owner: string | null;
  lease_until: number | null;
  error: string | null;
  updated: number;
}

export interface DiskUsage {
  path: string;
  total_bytes: number;
  used_bytes: number;
  free_bytes: number;
  free_gb: number;
  data_bytes: number;
  data_mb: number;
  level: "ok" | "warning" | "critical";
  warning: string | null;
}

export interface AccountStatus {
  live_enabled?:boolean;
  provider: string;
  auth_mode: string;
  status: "DISCONNECTED" | "CONNECTED" | "QUOTA_EXHAUSTED" | "REVOKED" | "ERROR";
  account_id: string | null;
  email: string | null;
  quota_reset_at: number | null;
  local_only: boolean;
  model: string;
}

export interface StageMeta {
  code: string;
  label: string;
  desc: string;
}

export const DURATION_CHAPTERS: Record<Duration, number> = {
  30: 7,
  45: 10,
  60: 13,
};

export const DURATION_UNITS: Record<Duration, number> = {
  30: 6900,
  45: 10350,
  60: 13800,
};

export const P_STAGES: StageMeta[] = [
  { code: "SELECTION", label: "Chọn khung", desc: "Khởi tạo thể loại & seed" },
  { code: "P01", label: "P01 · Ý tưởng", desc: "Đề xuất 3 hướng truyện" },
  { code: "P02", label: "P02 · Chốt ý", desc: "Chọn ý tưởng tối ưu" },
  { code: "P03", label: "P03 · Thế giới", desc: "Xây dựng nhân vật & bối cảnh" },
  { code: "P04", label: "P04 · Đề cương", desc: "Lập cấu trúc tổng thể" },
  { code: "P05", label: "P05 · Mở đầu", desc: "Viết lời dẫn" },
  { code: "P06", label: "P06 · Viết nháp", desc: "Sinh nội dung chi tiết" },
  { code: "P07", label: "P07 · Ghi nhớ", desc: "Cập nhật diễn biến" },
  { code: "P08", label: "P08 · Kiểm chương", desc: "QC từng chương" },
  { code: "P09", label: "P09 · Kiểm toàn truyện", desc: "Chấm điểm tổng thể (>=85)" },
  { code: "P10", label: "P10 · Sửa lỗi", desc: "Khắc phục điểm yếu QC" },
  { code: "P11", label: "P11 · So trùng", desc: "Kiểm tra trùng lặp nội bộ" },
  { code: "P12", label: "P12 · Chuẩn hóa", desc: "Chuẩn NFC & tạo bản đọc thử" },
  { code: "P13", label: "P13 · Đóng gói", desc: "Xuất script.zip hoàn chỉnh" },
];

export const STRATEGY_LABELS: Record<Strategy, string> = {
  manual: "Thủ công (Manual)",
  semi: "Bán tự động (Semi-Auto)",
  auto: "Tự động hoàn toàn (Full-Auto)",
};

export const MODE_LABELS: Record<ExecutionMode, string> = {
  LOCAL: "Local Only (Ollama)",
  ACCOUNT: "Account (ChatGPT OAuth)",
  HYBRID: "Hybrid (Local + Account)",
};
