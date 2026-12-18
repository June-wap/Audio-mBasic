export type ExecutionMode = "MOCK" | "LIVE" | "LOCAL" | "ACCOUNT";

export type JobStatus =
  | "QUEUED"
  | "RUNNING"
  | "WAITING_RETRY"
  | "PAUSED"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export type ProductionStatus =
  | "CANCELLED"
  | "FAILED"
  | "PAUSED"
  | "WAITING_RETRY"
  | "QUEUED"
  | "WRITING"
  | "NEEDS_QUALITY_CHECK"
  | "QUALITY_CHECKING"
  | "REWRITING"
  | "NEEDS_REVIEW"
  | "WAITING_APPROVAL"
  | "APPROVED"
  | "AUDIO_QUEUED"
  | "AUDIO_RUNNING"
  | "AUDIO_STALE"
  | "COMPLETED";

export interface ApiErrorEnvelope {
  code: string;
  message: string;
  retryable: boolean;
  correlation_id: string;
}

export interface SessionInfo {
  csrf: string;
  simulation: boolean;
}

export interface Job {
  id: string;
  batch_id: string;
  story_id: string;
  title: string;
  status: JobStatus | string;
  stage: string;
  progress: number;
  created_at: number;
  updated_at?: number;
  error: string | null;
  config_snapshot: string;
  attempts?: number;
}

export interface JobStep {
  id: string;
  job_id: string;
  stage: string;
  unit_index: number;
  status: string;
  attempts: number;
  error: string | null;
}

export interface JobDetail extends Job {
  steps: JobStep[];
}

export interface JobEvent {
  id: number;
  job_id?: string;
  status: string;
  stage: string;
  progress: number;
  message: string;
  created_at: number;
}

export interface CatalogItem {
  kind: "genre" | "trope" | string;
  name: string;
  weight: number;
  locked: boolean | number;
}

export interface PromptTemplate {
  id: number;
  task: string;
  version: number;
  template: string;
}

export interface StorySettings {
  catalog: CatalogItem[];
  prompts: PromptTemplate[];
}

export interface StoryRow {
  id: string;
  title: string;
  version: number;
  status: string;
  progress: number;
  stage: string;
  genre: string;
  trope: string;
  duration: number;
  job_id: string;
}

export interface Chapter {
  id: string;
  ordinal: number;
  text: string;
  version: number;
}

export interface QualityIssue {
  id: string;
  chapter_id: number;
  location: string;
  description: string;
  evidence: string;
  required_action: string;
  severity: string;
}

export interface QualityMatch {
  story_id: string;
  title: string;
  version: number;
  sha256: boolean;
  normalized: boolean;
  ngram: number;
  simhash_distance: number;
  plot: string[];
  decision: string;
}

export interface QualityReport {
  version: number;
  total: number;
  threshold: number;
  coverage: string;
  scores: Record<string, number>;
  limits: Record<string, number>;
  issues: QualityIssue[];
  matches: QualityMatch[];
  passed?: boolean;
  mode?: string;
}

export interface QualityHistoryEntry {
  round: number;
  before_version: number;
  after_version: number;
  details: { chapter: number };
}

export interface QualityData {
  stage: string;
  history: QualityHistoryEntry[];
  report: QualityReport | null;
}

export interface StoryDetail extends StoryRow {
  chapters: Chapter[];
  approved: boolean;
  quality: QualityData;
  stale_from: number | null;
  versions: { version: number; created_at?: number }[];
  error: string | null;
  simulation?: boolean;
  cost: {
    input_tokens: number;
    output_tokens: number;
    cost_microusd: number;
    calls: number;
  };
  prompts: Record<string, PromptTemplate>;
  prompt_history: unknown[];
  bible: unknown;
  state: unknown;
  selection: unknown;
  artifacts: Record<string, unknown>;
}

export interface AIModel {
  id: string;
  name: string;
  provider: string;
  input_price: number;
  output_price: number;
}

export interface AIRoute {
  task: string;
  primary_model: string;
  fallback_model: string | null;
}

export interface AIProviderConfig {
  id: string;
  budget: number;
  timeout: number;
  enabled: number;
  rpm: number;
  has_key: number;
  spent: number;
  charged: number;
  held: number;
  overrun: number;
  exposure: number;
  unresolved: number;
  uncertain: number;
}

export interface ProvidersSnapshot {
  providers: AIProviderConfig[];
  models: AIModel[];
  routes: AIRoute[];
}

export interface AIUsageRow {
  id: number;
  attempt_id: string;
  provider: string;
  model: string;
  task: string;
  status: string;
  story_id?: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  cost_microusd: number | null;
  reserved: number;
  initial_hold: number | null;
  budget_excess: number | null;
  reservation_excess: number | null;
  created_at: number;
}

export interface VoiceProfile {
  id: string;
  name: string;
  provider: string;
  model: string;
  voice_id: string;
  language: string;
  speaking_rate: number;
  pitch: number;
  sample_rate: number;
  description?: string;
  simulation: boolean;
  enabled: boolean;
}

export interface AudioChunkSummary {
  ordinal: number;
  chapter_ordinal: number;
  status: string;
  cache_hit: number | boolean;
  attempts: number;
  duration_ms: number | null;
  error: string | null;
}

export interface AudioRunSummary {
  audio_run_id: string;
  script_version: number;
  mode: ExecutionMode;
  simulation: boolean;
  status: string;
  progress: number;
  stale: boolean;
  duration_ms: number | null;
  cost_microusd: number;
  error: string | null;
  created_at?: number;
  voice_profile: {
    id?: string;
    name: string;
    provider: string;
    voice_id: string;
    speaking_rate?: number;
    sample_rate?: number;
  };
  exports: string[];
}

export interface AudioRunDetail extends AudioRunSummary {
  chunks: AudioChunkSummary[];
  manifest?: Record<string, unknown> | null;
  script_binding?: Record<string, unknown>;
}

export interface StoryAudioState {
  story_id: string;
  current_script_version: number;
  approved_script_id: string | null;
  latest_valid_run_id?: string | null;
  audio_stale: boolean;
  production_status: ProductionStatus | string;
  production_stage?: string | null;
  waiting_reason?: string | null;
  next_action?: string | null;
  action_label?: string | null;
  runs: AudioRunSummary[];
}

export interface TTSUsageRow {
  id: number;
  audio_run_id: string;
  story_id: string;
  provider: string;
  model: string;
  voice_id: string;
  characters?: number;
  char_count?: number;
  duration_ms?: number;
  cost_microusd: number;
  saved_microusd?: number;
  cache_hit?: number | boolean;
  mode: ExecutionMode;
  simulation?: boolean;
  status: string;
  created_at: number;
}

export interface TTSUsageResponse {
  committed_live_microusd: number;
  unknown_live_microusd: number;
  mock_cost_microusd: number;
  saved_by_cache_microusd: number;
  records: TTSUsageRow[];
}

export type NavPageId =
  | "dashboard"
  | "studio"
  | "queue"
  | "stories"
  | "quality"
  | "audio"
  | "scheduler"
  | "genres"
  | "prompts"
  | "local-studio"
  | "account-local"
  | "providers"
  | "voices"
  | "costs"
  | "exports"
  | "logs"
  | "settings";
