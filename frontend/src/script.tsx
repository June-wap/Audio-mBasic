import {Catalog, Evidence, Gemini, GeminiForm, GeminiStatus, ManualPlan, parseJson, Preset, Quality, Routing, Rules} from "./Hybrid";
import { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Cpu,
  Database,
  Download,
  Edit3,
  Feather,
  FolderKanban,
  HardDrive,
  Layers,
  LogIn,
  LogOut,
  Pause,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldCheck,
  Sliders,
  XCircle,
} from "lucide-react";
import "./script.css";
import { diagnoseError } from "./scriptErrors";
import {
  AccountStatus,
  BatchSize,
  DURATION_CHAPTERS,
  DURATION_UNITS,
  DiskUsage,
  Duration,
  ExecutionMode,
  MODE_LABELS,
  P_STAGES,
  QueueItem,
  STRATEGY_LABELS,
  Story,
  StoryRow,
  StorySubTab,
  Strategy,
  TabId,
} from "./scriptTypes";

let csrf = "";

class ApiError extends Error {
  status: number;
  code: string;
  constructor(message: string, status: number, code = "error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function api<T = any>(
  path: string,
  options?: { method?: string; body?: object; key?: string }
): Promise<T> {
  const method = options?.method ?? (options?.body ? "POST" : "GET");
  const headers: Record<string, string> = {};
  if (method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-CSRF"] = csrf;
  }
  if (options?.key) {
    headers["Idempotency-Key"] = options.key;
  }
  const res = await fetch("/api/v1/" + path, {
    method,
    headers,
    body: options?.body ? JSON.stringify(options.body) : undefined,
  });
  let data: any = {};
  try {
    data = await res.json();
  } catch {
    data = {};
  }
  if (!res.ok) {
    throw new ApiError(
      data.message || `Lỗi máy chủ (${res.status}).`,
      res.status,
      data.code || "http_error"
    );
  }
  return data as T;
}

function stageIndex(stage: string): number {
  const base = stage.split("-")[0];
  if (base === "WAITING_APPROVAL") return P_STAGES.findIndex((s) => s.code === "P12");
  if (base === "COMPLETED") return P_STAGES.length - 1;
  const idx = P_STAGES.findIndex((s) => s.code === base);
  return idx >= 0 ? idx : 0;
}

function formatTime(epoch: number | null | undefined): string {
  if (!epoch) return "—";
  return new Date(epoch * 1000).toLocaleString("vi-VN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    day: "2-digit",
    month: "2-digit",
  });
}

function countWords(text: string): number {
  const trimmed = text.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

function Studio() {
  const [tab, setTab] = useState<TabId>("dashboard");
  const [storyTab, setStoryTab] = useState<StorySubTab>("pipeline");

  // System & Mode state
  const [genres, setGenres] = useState<string[]>([]);
  const [mode, setMode] = useState<ExecutionMode>("LOCAL");
  const [localOnly, setLocalOnly] = useState(true);
  const [modelName, setModelName] = useState("gemma3:4b");
  const [account, setAccount] = useState<AccountStatus>({
    provider: "openai_account",
    auth_mode: "OAUTH_SIWC",
    status: "DISCONNECTED",
    account_id: null,
    email: null,
    quota_reset_at: null,
    local_only: true,
    model: "gemma3:4b",
  });
  const [disk, setDisk] = useState<DiskUsage | null>(null);
  const [preset,setPreset] = useState<Preset>("GPT_GEMINI_FREE");
  const [production,setProduction] = useState("SMART_HYBRID");
  const [gemini,setGemini] = useState<Gemini>();
  const [catalog,setCatalog] = useState<Catalog>();
  const [plan,setPlan] = useState("");
  const [useQwenReview, setUseQwenReview] = useState(false);
  const [choices,setChoices] = useState<{genres:string[];tropes:string[];disabled:string[]}>({genres:[],tropes:[],disabled:[]});
  const routing = {preset,production,setPreset,setProduction};
  const canUseGemini = ["FREE_TIER_VERIFIED","READY","WAITING_QUOTA"].includes(gemini?.status || "");

  // Single & Batch creation state
  const [createKind, setCreateKind] = useState<"single" | "batch">("single");
  const [genre, setGenre] = useState("Tự động");
  const [duration, setDuration] = useState<Duration>(30);
  const [strategy, setStrategy] = useState<Strategy>("semi");
  const [batchSize, setBatchSize] = useState<BatchSize>(5);
  const [staggerSeconds, setStaggerSeconds] = useState(15);

  // Library, Story & Queue state
  const [rows, setRows] = useState<StoryRow[]>([]);
  const [libraryFilter, setLibraryFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [story, setStory] = useState<Story>();
  const [queueItems, setQueueItems] = useState<QueueItem[]>([]);

  // Editor state
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");
  const [editorDirty, setEditorDirty] = useState(false);

  // Execution & Feedback state
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const stopRef = useRef(false);

  const guidance = useMemo(() => (error ? diagnoseError(error) : null), [error]);

  async function refreshAll() {
    const scripts = await api<StoryRow[]>("scripts");
    setRows(scripts);
    setGemini(await api<Gemini>("system/gemini").catch(()=>undefined));
    if (!catalog) setCatalog(await api<Catalog>("system/rules").catch(()=>undefined));

    try {
      const qData = await api<{ items?: QueueItem[]; disk?: DiskUsage } | QueueItem[]>(
        "scripts/queue"
      );
      if (Array.isArray(qData)) {
        setQueueItems(qData);
      } else {
        setQueueItems(qData.items || []);
        if (qData.disk) setDisk(qData.disk);
      }
    } catch (e) {
      if (!(e instanceof ApiError && (e.status === 404 || e.status === 405))) {
        // Non-fatal if queue endpoint not wired yet
      }
    }

    try {
      const acc = await api<AccountStatus>("system/account-status");
      setAccount(acc);
      if (typeof acc.local_only === "boolean") setLocalOnly(acc.local_only);
      if (acc.model) setModelName(acc.model);
    } catch {
      // Optional endpoint
    }
  }

  useEffect(() => {
    api<{
      csrf: string;
      genres: string[];
      mode?: ExecutionMode;
      local_only?: boolean;
      model?: string;
      account?: AccountStatus;
      disk?: DiskUsage;
    }>("session")
      .then((s) => {
        csrf = s.csrf;
        setGenres(s.genres || []);
        if (s.mode) setMode(s.mode);
        if (typeof s.local_only === "boolean") setLocalOnly(s.local_only);
        if (s.model) setModelName(s.model);
        if (s.account) setAccount(s.account);
        if (s.disk) setDisk(s.disk);
        return refreshAll();
      })
      .catch((e) => setError((e as Error).message));
  }, []);

  useEffect(() => {
    if (!story) return;
    setEditTitle(story.title || "");
    setEditContent(story.preview || "");
    setEditorDirty(false);
  }, [story?.story_id, story?.version, story?.preview]);

  // Refresh local checkpoint state only. Never probe a provider for quota.
  useEffect(() => {
    if (busy || !story?.preset || !["RUNNING","QUEUED","WAITING_QUOTA","WAITING_GEMINI_REWRITE"].includes(story.queue_state || "")) return;
    let active = true;
    const sid = story.story_id;
    const id = window.setInterval(async () => {
      try {
        const next = await api<Story>("scripts/" + sid);
        if (active) setStory(next);
      } catch {
        if (active) setError("Chưa cập nhật được tiến độ. Kiểm tra kết nối máy cục bộ.");
      }
    }, 5000);
    return () => { active = false; window.clearInterval(id); };
  }, [busy, story?.story_id, story?.preset, story?.queue_state]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    stopRef.current = false;
    try {
      await action();
      await refreshAll();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function openStory(sid: string) {
    await run(async () => {
      const loaded = await api<Story>("scripts/" + sid);
      setStory(loaded);
      setTab("library");
    });
  }

  async function handleCreateSingle(local: boolean) {
    await run(async () => {
      const created = await api<Story>("scripts", {
        body: {
          genre: choices.genres[0] || genre,
          duration,
          strategy,
          mode: local ? "LOCAL" : "HYBRID",
          ...(choices.genres.length || !local ? choices : {}),
          ...(local && preset==="LOCAL" && plan ? {manual_plan:parseJson(plan),
            ...(useQwenReview ? {local_review_model:"qwen2.5:7b-instruct-q4_K_M"} : {})} : {}),
          ...(!local && {preset,production_mode:production,approved_profile_expiry:gemini?.expires_at,manual_plan:preset==="GPT_MANUAL_GEMINI_FREE"?parseJson(plan):null}),
        },
        key: crypto.randomUUID(),
      });
      setStory(created);
      setPlan("");
      setTab("library");
      setStoryTab("pipeline");
      setNotice(`Đã tạo kịch bản ${duration} phút (${DURATION_CHAPTERS[duration]} chương).`);
    });
  }

  async function handleCreateBatch() {
    await run(async () => {
      try {
        const res = await api<{ count?: number; items?: QueueItem[]; message?: string }>(
          "scripts/batch",
          {
            body: {
              quantity: batchSize,
              duration,
              genre,
              strategy,
              mode,
              stagger_seconds: staggerSeconds,
            },
            key: crypto.randomUUID(),
          }
        );
        setNotice(
          res.message ||
            `Đã đưa ${res.count ?? batchSize} kịch bản (${duration} phút) vào hàng đợi ${STRATEGY_LABELS[strategy]}.`
        );
        setTab("queue");
      } catch (e) {
        if (e instanceof ApiError && (e.status === 404 || e.status === 405)) {
          throw new Error(
            "Endpoint tạo hàng loạt (/api/v1/scripts/batch) chưa được kích hoạt trên backend."
          );
        }
        throw e;
      }
    });
  }

  async function advancePipeline() {
    if (!story) return;
    let current = story;
    const path = "scripts/" + current.story_id;
    try {
      for (let n = 0; n < 64 && !stopRef.current; n++) {
        if (["BLOCKED", "COMPLETED", "WAITING_APPROVAL"].includes(current.stage)) break;
        if (["WAITING_REVIEW","RUNNING","PAUSED","CANCELLED"].includes(current.queue_state || "")) break;
        if (["WAITING_QUOTA","WAITING_GEMINI_REWRITE"].includes(current.queue_state || "") &&
            (current.strategy !== "manual" || (current.run_at || 0) * 1000 > Date.now())) break;
        if (current.stage==="P09" && current.preset==="GPT_MANUAL_GEMINI_FREE") break;
        current = await api<Story>(path + "/advance", {
          body: { cursor: current.cursor },
        });
        setStory(current);
      }
    } catch (e) {
      try {
        setStory(await api<Story>(path));
      } catch {
        // ignore secondary fetch error
      }
      throw e;
    }
  }

  async function handleQueueControl(
    sid: string,
    action: "pause" | "resume" | "cancel" | "retry"
  ) {
    await run(async () => {
      await api(`scripts/${sid}/queue/${action}`, { body: {} });
      const labels = {
        pause: "Đã tạm dừng",
        resume: "Đã tiếp tục",
        cancel: "Đã hủy",
        retry: "Đã xếp hàng thử lại",
      };
      setNotice(`${labels[action]} kịch bản ${sid.slice(0, 8)}.`);
    });
  }

  async function handleSaveEditor() {
    if (!story) return;
    await run(async () => {
      try {
        const updated = await api<Story>("scripts/" + story.story_id, {
          method: "PATCH",
          body: { title: editTitle, content: editContent },
        });
        setStory(updated);
        setEditorDirty(false);
        setNotice("Đã lưu thay đổi bản thảo.");
      } catch (e) {
        if (e instanceof ApiError && (e.status === 404 || e.status === 405)) {
          setEditorDirty(false);
          setNotice(
            "Đã lưu tạm trên giao diện (endpoint PATCH /scripts/{id} đang chờ backend nối)."
          );
          return;
        }
        throw e;
      }
    });
  }

  async function handleAccountAuth(action: "start" | "logout") {
    await run(async () => {
      try {
        const res = await api<AccountStatus>(`auth/openai/${action}`, { body: {} });
        if (res && res.status) setAccount(res);
        setNotice(
          action === "start"
            ? "Đã khởi tạo phiên đăng nhập OAuth."
            : "Đã đăng xuất tài khoản OAuth."
        );
      } catch (e) {
        if (e instanceof ApiError && (e.status === 404 || e.status === 405)) {
          throw new Error(
            "Cổng OAuth Account (/api/v1/auth/openai/*) chưa được kích hoạt trong phiên bản SCRIPT ONLY này."
          );
        }
        throw e;
      }
    });
  }

  const filteredRows = useMemo(() => {
    return rows.filter((r) => {
      const matchFilter = libraryFilter === "ALL" || r.status === libraryFilter;
      const matchSearch =
        !searchQuery.trim() ||
        r.title.toLowerCase().includes(searchQuery.trim().toLowerCase()) ||
        r.id.toLowerCase().includes(searchQuery.trim().toLowerCase());
      return matchFilter && matchSearch;
    });
  }, [rows, libraryFilter, searchQuery]);

  const stats = useMemo(() => {
    const completed = rows.filter((r) => r.status === "COMPLETED").length;
    const waiting = rows.filter((r) => r.status === "WAITING_APPROVAL").length;
    const running = queueItems.filter((q) => q.state === "RUNNING").length;
    const queued = queueItems.filter((q) => q.state === "QUEUED").length;
    return { total: rows.length, completed, waiting, running, queued };
  }, [rows, queueItems]);

  const targetChapters = story?.duration ? DURATION_CHAPTERS[story.duration] : 7;
  const targetUnits = story?.duration ? DURATION_UNITS[story.duration] : 6900;
  const editorWords = countWords(editContent);
  const done = story?.stage === "COMPLETED";

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <Feather size={24} />
          <div>
            <strong>AI Story Factory · V1.2 SCRIPT ONLY</strong>
            <span className="subtitle">Xưởng kịch bản chữ thuần túy · Chế độ văn bản</span>
          </div>
        </div>

        <div className="status-pills">
          <span className={`pill ${localOnly ? "pill-ok" : "pill-warn"}`}>
            <ShieldCheck size={14} />
            {story?.preset || (gemini?.project ? "Gemini · "+gemini.status : localOnly ? "Local Only · $0" : mode)}
          </span>
          <span className="pill">
            <Cpu size={14} />
            {modelName}
          </span>
          <span
            className={`pill ${
              account.status === "CONNECTED"
                ? "pill-ok"
                : account.status === "QUOTA_EXHAUSTED"
                ? "pill-danger"
                : "pill-muted"
            }`}
          >
            OAuth: {account.status}
            {account.email ? ` (${account.email})` : ""}
            {account.status === "QUOTA_EXHAUSTED" && account.quota_reset_at
              ? ` · Reset ${formatTime(account.quota_reset_at)}`
              : ""}
          </span>
          {disk && (
            <span
              className={`pill ${
                disk.level === "critical"
                  ? "pill-danger"
                  : disk.level === "warning"
                  ? "pill-warn"
                  : "pill-muted"
              }`}
            >
              <HardDrive size={14} />
              Trống {disk.free_gb} GB
            </span>
          )}
        </div>
      </header>

      {disk && disk.warning && (
        <div className={`banner ${disk.level === "critical" ? "banner-danger" : "banner-warn"}`}>
          <AlertTriangle size={18} />
          <span>{disk.warning}</span>
        </div>
      )}

      {notice && (
        <div className="banner banner-info">
          <CheckCircle2 size={18} />
          <span>{notice}</span>
        </div>
      )}

      {guidance && (
        <div className="error-panel" role="alert">
          <div className="error-head">
            <AlertTriangle size={18} />
            <strong>{guidance.title}</strong>
          </div>
          <p className="error-detail">{guidance.detail}</p>
          <ul className="error-steps">
            {guidance.steps.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ul>
        </div>
      )}

      <nav className="nav-tabs" aria-label="Điều hướng chính">
        <button
          className={tab === "dashboard" ? "tab active" : "tab"}
          onClick={() => setTab("dashboard")}
        >
          <Activity size={16} /> Tổng quan
        </button>
        <button
          className={tab === "create" ? "tab active" : "tab"}
          onClick={() => setTab("create")}
        >
          <Plus size={16} /> Tạo kịch bản & Lô
        </button>
        <button
          className={tab === "library" ? "tab active" : "tab"}
          onClick={() => setTab("library")}
        >
          <BookOpen size={16} /> Thư viện & Biên tập ({rows.length})
        </button>
        <button
          className={tab === "queue" ? "tab active" : "tab"}
          onClick={() => setTab("queue")}
        >
          <FolderKanban size={16} /> Hàng đợi ({queueItems.length})
        </button>
        <button
          className={tab === "config" ? "tab active" : "tab"}
          onClick={() => setTab("config")}
        >
          <Sliders size={16} /> Chế độ & Tài khoản
        </button>
        <button
          className="btn-ghost ml-auto"
          disabled={busy}
          onClick={() => run(async()=>{if(story)setStory(await api<Story>("scripts/"+story.story_id))})}
          title="Làm mới dữ liệu"
        >
          <RefreshCw size={15} /> Làm mới
        </button>
      </nav>

      {tab === "dashboard" && (
        <section className="panel-grid">
          <div className="stat-cards">
            <div className="card">
              <span className="card-label">Tổng số kịch bản</span>
              <strong className="card-val">{stats.total}</strong>
            </div>
            <div className="card">
              <span className="card-label">Đã hoàn tất (ZIP)</span>
              <strong className="card-val">{stats.completed}</strong>
            </div>
            <div className="card">
              <span className="card-label">Chờ duyệt xuất</span>
              <strong className="card-val">{stats.waiting}</strong>
            </div>
            <div className="card">
              <span className="card-label">Hàng đợi (Chạy / Chờ)</span>
              <strong className="card-val">
                {stats.running} / {stats.queued}
              </strong>
            </div>
          </div>

          <div className="card">
            <h3>Trạng thái vận hành Script Only</h3>
            <GeminiStatus info={gemini}/>
            <div className="hy-routes">
              <div>Đạt QC<strong>{rows.filter(r=>r.qc_passed).length}</strong></div>
              <div>Đã duyệt<strong>{rows.filter(r=>r.approved).length}</strong></div>
              <div>Chờ quota<strong>{rows.filter(r=>r.queue_state==="WAITING_QUOTA").length}</strong></div>
              <div>Chương chờ sửa<strong>{rows.reduce((n,r)=>n+(r.pending_rewrites || 0),0)}</strong></div>
            </div>
            <ul className="kv-list">
              <li>
                <span>Tuyến dự kiến</span>
                <strong>{preset}</strong>
              </li>
              <li>
                <span>Local Only (Không gọi ngoài)</span>
                <strong>{gemini?.project ? "Có ủy quyền Gemini" : localOnly ? "Đang bật" : "Tắt"}</strong>
              </li>
              <li>
                <span>Model cục bộ</span>
                <strong>{modelName}</strong>
              </li>
              <li>
                <span>Phiên Account OAuth</span>
                <strong>{account.status}</strong>
              </li>
              <li>
                <span>Dung lượng dự án</span>
                <strong>
                  {disk ? `${disk.data_mb} MB (Còn trống ${disk.free_gb} GB)` : "Chưa đo"}
                </strong>
              </li>
            </ul>
            <div className="row-actions">
              <button onClick={() => setTab("create")}>
                <Plus size={16} /> Tạo truyện mới
              </button>
              <button className="btn-secondary" onClick={() => setTab("queue")}>
                <FolderKanban size={16} /> Mở hàng đợi
              </button>
            </div>
          </div>
        </section>
      )}

      {tab === "create" && (
        <section className="card create-panel">
          <div className="segmented">
            <button
              className={createKind === "single" ? "seg active" : "seg"}
              onClick={() => setCreateKind("single")}
            >
              Tạo từng truyện (30 / 45 / 60 phút)
            </button>
            <button
              className={createKind === "batch" ? "seg active" : "seg"}
              onClick={() => setCreateKind("batch")}
            >
              <Layers size={15} /> Tạo hàng loạt (5 / 10 / 20 truyện)
            </button>
          </div>

          <div className="form-grid">
            <div>
              <label htmlFor="genre">Thể loại</label>
              <select id="genre" value={createKind==="single" ? choices.genres[0] || "Tự động" : genre} onChange={(e) => {
                if(createKind==="single") setChoices({genres:e.target.value==="Tự động"?[]:[e.target.value],tropes:[],disabled:[]});
                else setGenre(e.target.value);
              }}>
                {["Tự động", ...(createKind==="single"?catalog?.genres || genres:genres)].map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="duration">Thời lượng mục tiêu (230 từ/phút)</label>
              <select
                id="duration"
                value={duration}
                onChange={(e) => {setDuration(Number(e.target.value) as Duration);setChoices({...choices,disabled:[]})}}
              >
                <option value={30}>30 phút · 7 chương (~6.900 từ)</option>
                <option value={45}>45 phút · 10 chương (~10.350 từ)</option>
                <option value={60}>60 phút · 13 chương (~13.800 từ)</option>
              </select>
            </div>

            <div>
              <label htmlFor="strategy">Chiến lược thực thi</label>
              <select
                id="strategy"
                value={strategy}
                onChange={(e) => setStrategy(e.target.value as Strategy)}
              >
                <option value="manual">{STRATEGY_LABELS.manual}</option>
                <option value="semi">{STRATEGY_LABELS.semi}</option>
                <option value="auto">{STRATEGY_LABELS.auto}</option>
              </select>
            </div>

            {createKind === "batch" && (
              <>
                <div>
                  <label htmlFor="batch-size">Số lượng lô (Batch)</label>
                  <select
                    id="batch-size"
                    value={batchSize}
                    onChange={(e) => setBatchSize(Number(e.target.value) as BatchSize)}
                  >
                    <option value={5}>5 kịch bản</option>
                    <option value={10}>10 kịch bản</option>
                    <option value={20}>20 kịch bản</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="stagger">Giãn cách giữa các truyện (giây)</label>
                  <input
                    id="stagger"
                    type="number"
                    min={0}
                    max={3600}
                    value={staggerSeconds}
                    onChange={(e) => setStaggerSeconds(Math.max(0, Number(e.target.value)))}
                  />
                </div>
              </>
            )}
          </div>

          {createKind==="single" ? <>
            <Routing {...routing}/>
            {catalog ? <Rules key={duration} {...{catalog,api,run,busy,choices,duration}} onChange={setChoices}/> : <p>Chưa tải được quy tắc. Hãy làm mới.</p>}
            {preset!=="LOCAL" && <>
              <GeminiStatus info={gemini}/>
              <div className="hy-info" aria-label="Điều kiện duyệt benchmark">
                <p>{preset === "GPT_MANUAL_GEMINI_FREE" ? "SEMI_AUTO · ChatGPT thủ công cho P01–P05 và P09" : preset} · {production}. Một truyện 30 phút.</p>
                <p>Billing {gemini?.billing === "OWNER_ATTESTED_DISABLED" ? "do Owner xác nhận đã tắt" : "chưa xác minh"}.
                  Hạn mức cấu hình {gemini?.limits ? `${gemini.limits.rpm} RPM / ${gemini.limits.tpm} TPM / ${gemini.limits.rpd} RPD` : "UNKNOWN"}.
                  Tổng token dự kiến UNKNOWN.</p>
                <p>Google có thể dùng nội dung Free Tier để cải thiện sản phẩm. Dừng nếu hết số lượt, xác minh hết hạn hoặc quyền và model không còn hợp lệ.</p>
                <p>{production === "QUALITY_FIRST" ? "Chờ quota nếu hết hạn mức." : "Chỉ dùng Gemma Local ở P06–P08 sau lỗi quota."}
                  {" "}Tối đa hai vòng sửa. ZIP dưới data/workspace/&lt;story_id&gt; chỉ sau QC ≥85, hết High/Critical và Owner duyệt bản xuất.</p>
              </div>
              {!choices.genres.length && <p>Chọn ít nhất một thể loại để chốt hợp đồng sáng tác.</p>}
              {duration!==30 && <p>Chỉ mở thử nghiệm 30 phút.</p>}
              {preset==="GPT_GEMINI_FREE" && !account.live_enabled && <p className="banner banner-warn">BLOCKED_ACCOUNT_AUTHORIZATION · Chưa xác minh quyền GPT. Có thể nhập hồ sơ ChatGPT thủ công.</p>}
              {preset==="GPT_MANUAL_GEMINI_FREE" && <ManualPlan {...{api,run,busy}} raw={plan} update={setPlan}/>}
              {!canUseGemini && <button className="btn-secondary" onClick={()=>setTab("config")}>Xác minh Gemini</button>}
            </>}
            {preset==="LOCAL" && <>
              <ManualPlan {...{api,run,busy}} raw={plan} update={setPlan}/>
              {!!plan && <label><input type="checkbox" checked={useQwenReview}
                onChange={e=>setUseQwenReview(e.target.checked)}/> Dùng Qwen 2.5 7B đã cài cho P08 và P10</label>}
            </>}
            <div className="row-actions">
              {preset!=="LOCAL" && <button disabled={busy || !catalog || !canUseGemini || !gemini?.expires_at || !choices.genres.length || duration!==30 ||
                (preset==="GPT_GEMINI_FREE" && !account.live_enabled) || (preset==="GPT_MANUAL_GEMINI_FREE" && !plan)}
                onClick={()=>handleCreateSingle(false)}>Duyệt quota và tạo một truyện</button>}
              <button className={preset==="LOCAL"?"":"btn-secondary"} disabled={busy || (!choices.genres.length && (choices.tropes.length>0 || choices.disabled.length>0)) || !genres.length || (preset==="GPT_MANUAL_GEMINI_FREE" && !!plan)}
                onClick={()=>handleCreateSingle(true)}><Plus size={16}/> Tạo bản nháp kịch bản · Local Offline</button>
            </div>
          </> : <div className="row-actions">
            <button disabled={busy || !genres.length} onClick={handleCreateBatch}>
              <Layers size={16} /> Đưa lô {batchSize} truyện Local Offline vào hàng đợi
            </button>
          </div>}
          <p className="hint">
            QC tối thiểu 85/100 · Phí API cho phép $0 · Không tự động chuyển sang dịch vụ trả phí.
          </p>
        </section>
      )}

      {tab === "library" && (
        <section className="workspace">
          <aside className="card sidebar">
            <div className="sidebar-head">
              <h3>Thư viện kịch bản</h3>
              <button className="btn-sm" disabled={busy} onClick={() => setTab("create")}>
                <Plus size={14} /> Mới
              </button>
            </div>
            <input
              type="search"
              placeholder="Tìm theo tên hoặc ID..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <select
              aria-label="Lọc trạng thái"
              value={libraryFilter}
              onChange={(e) => setLibraryFilter(e.target.value)}
            >
              <option value="ALL">Tất cả trạng thái</option>
              <option value="WAITING_APPROVAL">Chờ duyệt / Đang viết</option>
              <option value="COMPLETED">Đã hoàn tất</option>
              <option value="BLOCKED">Chưa đạt QC</option>
              <option value="FAILED">Lỗi</option>
            </select>

            <div className="story-list">
              {filteredRows.length === 0 && <p className="hint">Không có kịch bản phù hợp.</p>}
              {filteredRows.map((row) => (
                <button
                  key={row.id}
                  disabled={busy}
                  className={
                    story?.story_id === row.id ? "story-row active" : "story-row"
                  }
                  onClick={() => openStory(row.id)}
                >
                  <BookOpen size={16} />
                  <div className="story-row-meta">
                    <span className="story-row-title">{row.title}</span>
                    <small className="badge">{row.status}</small>
                  </div>
                </button>
              ))}
            </div>
          </aside>

          <article className="card detail-pane">
            {!story ? (
              <div className="empty-state">
                <Feather size={36} />
                <h2>Chọn một kịch bản từ thư viện hoặc tạo mới</h2>
                <p>
                  Theo dõi tiến trình P01–P13, biên tập nội dung, kiểm tra điểm QC và xuất gói
                  <code> script.zip</code>.
                </p>
              </div>
            ) : (
              <>
                <div className="detail-header">
                  <div>
                    <span className="eyebrow">
                      {story.duration || 30} PHÚT · {targetChapters} CHƯƠNG · {story.mode} ·{" "}
                      {story.model || modelName}
                    </span>
                    <h1>{story.title}</h1>
                  </div>
                  <span className={`badge-lg ${done ? "ok" : ""}`}>
                    {done
                      ? "Đã xuất kịch bản"
                      : story.stage === "BLOCKED"
                      ? "Chưa đạt kiểm duyệt"
                      : `Giai đoạn: ${story.stage}`}
                  </span>
                </div>

                <div className="subtabs">
                  <button
                    className={storyTab === "pipeline" ? "subtab active" : "subtab"}
                    onClick={() => setStoryTab("pipeline")}
                  >
                    Tiến độ P01–P13
                  </button>
                  <button
                    className={storyTab === "editor" ? "subtab active" : "subtab"}
                    onClick={() => setStoryTab("editor")}
                  >
                    <Edit3 size={14} /> Trình biên tập
                  </button>
                  <button
                    className={storyTab === "quality" ? "subtab active" : "subtab"}
                    onClick={() => setStoryTab("quality")}
                  >
                    <ShieldCheck size={14} /> Chất lượng (QC {story.score ?? "—"}/100)
                  </button>
                </div>

                {storyTab === "pipeline" && (
                  <div className="subpanel">
                    <Evidence story={story}/>
                    <div className="progress-summary">
                      <progress max={targetChapters} value={story.chapters} />
                      <span>
                        {story.chapters}/{targetChapters} chương · QC {story.score ?? "—"}/100 ·{" "}
                        {story.cost.input_tokens} in / {story.cost.output_tokens} out tokens
                      </span>
                    </div>

                    <div className="p-grid">
                      {P_STAGES.map((s, idx) => {
                        const curIdx = stageIndex(story.stage);
                        const stateCls =
                          done || idx < curIdx
                            ? "p-step done"
                            : idx === curIdx
                            ? "p-step current"
                            : "p-step";
                        return (
                          <div key={s.code} className={stateCls} title={s.desc}>
                            <strong>{s.label}</strong>
                            <span>{s.desc}</span>
                          </div>
                        );
                      })}
                    </div>

                    <div className="row-actions">
                      {done ? (
                        <a
                          className="btn-link"
                          href={`/api/v1/scripts/${story.story_id}/export`}
                        >
                          <Download size={16} /> Tải kịch bản ZIP (full_script + metadata)
                        </a>
                      ) : busy ? (
                        <button onClick={() => (stopRef.current = true)}>
                          <Pause size={16} /> Dừng sau bước này
                        </button>
                      ) : story.stage === "WAITING_APPROVAL" ? (
                        <>
                          <button
                            onClick={() =>
                              run(async () =>
                                setStory(
                                  await api<Story>(
                                    `scripts/${story.story_id}/approve`,
                                    { body: { cursor: story.cursor } }
                                  )
                                )
                              )
                            }
                          >
                            <CheckCircle2 size={16} /> Duyệt bản {story.version} để xuất
                          </button>
                          <button
                            className="btn-secondary"
                            onClick={() => setStoryTab("editor")}
                          >
                            <Edit3 size={16} /> Đọc thử & Sửa
                          </button>
                        </>
                      ) : (
                        story.stage==="P09" && story.preset==="GPT_MANUAL_GEMINI_FREE" ?
                        <button onClick={()=>setStoryTab("quality")}>Nhập đánh giá P09</button> :
                        story.preset && (["RUNNING","QUEUED","WAITING_REVIEW","PAUSED","CANCELLED"].includes(story.queue_state || "") ||
                          (["WAITING_QUOTA","WAITING_GEMINI_REWRITE"].includes(story.queue_state || "") &&
                          (story.strategy !== "manual" || (story.run_at || 0)*1000 > Date.now()))) ?
                        <button onClick={()=>setTab("queue")}>Xem hàng đợi</button> :
                        story.stage !== "BLOCKED" && (
                          <button onClick={() => run(advancePipeline)}>
                            <Play size={16} />{" "}
                            {story.stage === "SELECTION"
                              ? "Bắt đầu viết"
                              : story.stage === "P13"
                              ? "Xuất kịch bản"
                              : "Tiếp tục chạy"}
                          </button>
                        )
                      )}
                    </div>
                  </div>
                )}

                {storyTab === "editor" && (
                  <div className="subpanel">
                    <label htmlFor="edit-title">Tiêu đề kịch bản</label>
                    <input
                      id="edit-title"
                      type="text"
                      value={editTitle}
                      onChange={(e) => {
                        setEditTitle(e.target.value);
                        setEditorDirty(true);
                      }}
                    />
                    <div className="editor-meta">
                      <span>
                        Số từ hiện tại: <strong>{editorWords}</strong> / mục tiêu ~{targetUnits} từ
                        (230 từ/phút)
                      </span>
                      <span>Phiên bản: v{story.version}</span>
                    </div>
                    <textarea
                      className="editor-area"
                      rows={16}
                      placeholder="Bản chuẩn hóa sẽ hiển thị tại đây sau bước P12 để bạn đọc thử và biên tập..."
                      value={editContent}
                      onChange={(e) => {
                        setEditContent(e.target.value);
                        setEditorDirty(true);
                      }}
                    />
                    <div className="row-actions">
                      <button disabled={busy || !editorDirty} onClick={handleSaveEditor}>
                        <Save size={16} /> Lưu chỉnh sửa
                      </button>
                      {story.stage === "WAITING_APPROVAL" && (
                        <button
                          className="btn-secondary"
                          disabled={busy}
                          onClick={() =>
                            run(async () =>
                              setStory(
                                await api<Story>(`scripts/${story.story_id}/approve`, {
                                  body: { cursor: story.cursor },
                                })
                              )
                            )
                          }
                        >
                          <CheckCircle2 size={16} /> Duyệt bản {story.version}
                        </button>
                      )}
                    </div>
                  </div>
                )}

                {storyTab === "quality" && (
                  <div className="subpanel">
                    <div className="stat-cards">
                      <div className="card-mini">
                        <span>Điểm QC tổng</span>
                        <strong>{story.score ?? "—"} / 100</strong>
                        <small>Ngưỡng đạt: 85/100</small>
                      </div>
                      <div className="card-mini">
                        <span>Trạng thái cổng QC</span>
                        <strong>{story.quality}</strong>
                        <small>Phiên bản v{story.version}</small>
                      </div>
                      <div className="card-mini">
                        <span>Số chương</span>
                        <strong>
                          {story.chapters} / {targetChapters}
                        </strong>
                        <small>Thời lượng {story.duration || 30} phút</small>
                      </div>
                      <div className="card-mini">
                        <span>Token & Chi phí</span>
                        <strong>${story.cost.cost_microusd/1000000}</strong>
                        <small>
                          {story.cost.input_tokens} in · {story.cost.output_tokens} out
                        </small>
                      </div>
                    </div>
                    <Quality key={story.cursor} {...{story,api,run,busy}} update={setStory}/>
                    {done && (
                      <div className="export-box">
                        <Database size={18} />
                        <div>
                          <strong>Gói xuất script.zip sẵn sàng</strong>
                          <p>Bao gồm: full_script.txt, full_script.json, metadata.json</p>
                        </div>
                        <a
                          className="btn-link"
                          href={`/api/v1/scripts/${story.story_id}/export`}
                        >
                          <Download size={16} /> Tải ZIP
                        </a>
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </article>
        </section>
      )}

      {tab === "queue" && (
        <section className="card">
          <div className="sidebar-head">
            <h3>Hàng đợi & Bộ lập lịch (Scheduler)</h3>
            <span className="hint">Hỗ trợ Pause / Resume / Cancel / Retry & Lease Ownership</span>
          </div>

          {queueItems.length === 0 ? (
            <p className="hint">
              Chưa có mục nào trong hàng đợi. Hãy tạo lô 5/10/20 truyện ở tab Tạo kịch bản.
            </p>
          ) : (
            <div className="table-wrap">
              <table className="queue-table">
                <thead>
                  <tr>
                    <th>Story ID</th>
                    <th>Chiến lược</th>
                    <th>Trạng thái</th>
                    <th>Worker / Lease</th>
                    <th>Lịch chạy</th>
                    <th>Lỗi</th>
                    <th>Điều khiển</th>
                  </tr>
                </thead>
                <tbody>
                  {queueItems.map((item) => (
                    <tr key={item.story_id}>
                      <td>
                        <button
                          className="link-btn"
                          onClick={() => openStory(item.story_id)}
                        >
                          {item.story_id.slice(0, 10)}
                        </button>
                      </td>
                      <td>{item.strategy}</td>
                      <td>
                        <span className={`badge state-${item.state.toLowerCase()}`}>
                          {item.state}
                        </span>
                      </td>
                      <td>{item.owner || "—"}</td>
                      <td>{formatTime(item.run_at)}</td>
                      <td className="err-cell">{item.error || "—"}</td>
                      <td className="ctrl-cell">
                        {["QUEUED", "RUNNING", "WAITING_RETRY"].includes(item.state) && (
                          <button
                            className="btn-xs"
                            disabled={busy}
                            onClick={() => handleQueueControl(item.story_id, "pause")}
                            title="Tạm dừng"
                          >
                            <Pause size={13} /> Pause
                          </button>
                        )}
                        {item.state === "PAUSED" && (
                          <button
                            className="btn-xs"
                            disabled={busy}
                            onClick={() => handleQueueControl(item.story_id, "resume")}
                            title="Tiếp tục"
                          >
                            <Play size={13} /> Resume
                          </button>
                        )}
                        {["FAILED", "CANCELLED", "WAITING_RETRY"].includes(item.state) && (
                          <button
                            className="btn-xs"
                            disabled={busy}
                            onClick={() => handleQueueControl(item.story_id, "retry")}
                            title="Thử lại"
                          >
                            <RotateCcw size={13} /> Retry
                          </button>
                        )}
                        {!["COMPLETED", "CANCELLED"].includes(item.state) && (
                          <button
                            className="btn-xs btn-danger"
                            disabled={busy}
                            onClick={() => handleQueueControl(item.story_id, "cancel")}
                            title="Hủy"
                          >
                            <XCircle size={13} /> Cancel
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "config" && (
        <section className="panel-grid">
          <div className="card">
            <h3>Tuyến cho truyện mới trong phiên này</h3>
            <Routing {...routing}/>
            <p className="hint">Không tự chuyển sang API trả phí. Hợp đồng các truyện đang viết được giữ nguyên.</p>
          </div>
          <GeminiForm {...{api,run,busy}} info={gemini} update={setGemini}/>

          <div className="card">
            <h3>Trạng thái Đăng nhập & Hạn mức (Account OAuth)</h3>
            <ul className="kv-list">
              <li>
                <span>Trạng thái OAuth</span>
                <strong>{account.status}</strong>
              </li>
              <li>
                <span>Tài khoản</span>
                <strong>{account.email || account.account_id || "Chưa đăng nhập"}</strong>
              </li>
              <li>
                <span>Hạn mức / Reset</span>
                <strong>
                  {account.quota_reset_at ? formatTime(account.quota_reset_at) : "UNKNOWN"}
                </strong>
              </li>
              <li>
                <span>Local Only</span>
                <strong>{account.live_enabled ? "Tắt" : "GPT LIVE bị khóa"}</strong>
              </li>
            </ul>
            <div className="row-actions">
              <button disabled={busy || !account.live_enabled} onClick={() => handleAccountAuth("start")}>
                <LogIn size={16} /> Đăng nhập OAuth
              </button>
              <button
                className="btn-secondary"
                disabled={busy || account.status === "DISCONNECTED"}
                onClick={() => handleAccountAuth("logout")}
              >
                <LogOut size={16} /> Đăng xuất
              </button>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Studio />);
