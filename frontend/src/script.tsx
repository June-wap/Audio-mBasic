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
  const [hybridOutlineMode, setHybridOutlineMode] = useState<"LOCAL" | "ACCOUNT">("ACCOUNT");
  const [hybridDraftMode, setHybridDraftMode] = useState<"LOCAL" | "ACCOUNT">("LOCAL");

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

  async function handleCreateSingle() {
    await run(async () => {
      const created = await api<Story>("scripts", {
        body: {
          genre,
          duration,
          strategy,
          mode,
        },
        key: crypto.randomUUID(),
      });
      setStory(created);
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

  async function handleModeSave(nextMode: ExecutionMode) {
    await run(async () => {
      const nextLocalOnly = nextMode === "LOCAL";
      setMode(nextMode);
      setLocalOnly(nextLocalOnly);
      try {
        await api("system/mode", {
          body: {
            mode: nextMode,
            local_only: nextLocalOnly,
            model: modelName,
            strategy,
            hybrid_routes: {
              outline: hybridOutlineMode,
              draft: hybridDraftMode,
            },
            allow_paid_fallback: false,
          },
        });
        setNotice(`Đã cập nhật chế độ ${MODE_LABELS[nextMode]}.`);
      } catch (e) {
        if (e instanceof ApiError && (e.status === 404 || e.status === 405)) {
          setNotice(`Đã chọn chế độ ${MODE_LABELS[nextMode]} trên giao diện.`);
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
            <span className="subtitle">Xưởng kịch bản chữ thuần túy · Không Audio/Video</span>
          </div>
        </div>

        <div className="status-pills">
          <span className={`pill ${localOnly ? "pill-ok" : "pill-warn"}`}>
            <ShieldCheck size={14} />
            {localOnly ? "Local Only · $0" : `Mode: ${mode} · Zero-Paid`}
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
          onClick={() => run(refreshAll)}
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
            <ul className="kv-list">
              <li>
                <span>Chế độ thực thi</span>
                <strong>{MODE_LABELS[mode]}</strong>
              </li>
              <li>
                <span>Local Only (Không gọi ngoài)</span>
                <strong>{localOnly ? "Đang bật" : "Tắt"}</strong>
              </li>
              <li>
                <span>Model mặc định</span>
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
              <select id="genre" value={genre} onChange={(e) => setGenre(e.target.value)}>
                {["Tự động", ...genres].map((g) => (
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
                onChange={(e) => setDuration(Number(e.target.value) as Duration)}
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

            <div>
              <label htmlFor="exec-mode">Chế độ kết nối</label>
              <select
                id="exec-mode"
                value={mode}
                onChange={(e) => setMode(e.target.value as ExecutionMode)}
              >
                <option value="LOCAL">{MODE_LABELS.LOCAL}</option>
                <option value="ACCOUNT">{MODE_LABELS.ACCOUNT}</option>
                <option value="HYBRID">{MODE_LABELS.HYBRID}</option>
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

          <div className="row-actions">
            {createKind === "single" ? (
              <button disabled={busy || !genres.length} onClick={handleCreateSingle}>
                <Plus size={16} /> Tạo bản nháp kịch bản
              </button>
            ) : (
              <button disabled={busy || !genres.length} onClick={handleCreateBatch}>
                <Layers size={16} /> Đưa lô {batchSize} truyện vào hàng đợi
              </button>
            )}
          </div>
          <p className="hint">
            QC tối thiểu 85/100 · Phí API $0 · Không tự động chuyển sang dịch vụ trả phí.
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
                        <strong>$0.00</strong>
                        <small>
                          {story.cost.input_tokens} in · {story.cost.output_tokens} out
                        </small>
                      </div>
                    </div>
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
            <h3>Cấu hình Chế độ Thực thi (Zero-Surprise-Billing)</h3>
            <label htmlFor="cfg-mode">Chế độ mặc định</label>
            <select
              id="cfg-mode"
              value={mode}
              onChange={(e) => handleModeSave(e.target.value as ExecutionMode)}
            >
              <option value="LOCAL">{MODE_LABELS.LOCAL}</option>
              <option value="ACCOUNT">{MODE_LABELS.ACCOUNT}</option>
              <option value="HYBRID">{MODE_LABELS.HYBRID}</option>
            </select>

            <label htmlFor="cfg-model">Model Local (Ollama 127.0.0.1:11434)</label>
            <input
              id="cfg-model"
              type="text"
              value={modelName}
              onChange={(e) => setModelName(e.target.value)}
            />

            {mode === "HYBRID" && (
              <div className="hybrid-box">
                <h4>Định tuyến Hybrid P01–P13</h4>
                <div className="form-grid">
                  <div>
                    <label htmlFor="hyb-outline">P01–P05 & P08–P11 (Lập dàn ý & QC)</label>
                    <select
                      id="hyb-outline"
                      value={hybridOutlineMode}
                      onChange={(e) =>
                        setHybridOutlineMode(e.target.value as "LOCAL" | "ACCOUNT")
                      }
                    >
                      <option value="ACCOUNT">ACCOUNT (OAuth)</option>
                      <option value="LOCAL">LOCAL (Ollama)</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="hyb-draft">P06–P07 (Viết & Biên tập chương)</label>
                    <select
                      id="hyb-draft"
                      value={hybridDraftMode}
                      onChange={(e) =>
                        setHybridDraftMode(e.target.value as "LOCAL" | "ACCOUNT")
                      }
                    >
                      <option value="LOCAL">LOCAL (Ollama)</option>
                      <option value="ACCOUNT">ACCOUNT (OAuth)</option>
                    </select>
                  </div>
                </div>
              </div>
            )}

            <div className="row-actions">
              <button disabled={busy} onClick={() => handleModeSave(mode)}>
                <Save size={16} /> Lưu cấu hình chế độ
              </button>
            </div>
            <p className="hint">
              Quy tắc bất biến: <code>allow_paid_fallback = false</code>. Không tự chuyển sang
              API trả phí khi hết quota hoặc lỗi kết nối.
            </p>
          </div>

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
                  {account.quota_reset_at ? formatTime(account.quota_reset_at) : "Bình thường"}
                </strong>
              </li>
              <li>
                <span>Local Only</span>
                <strong>{localOnly ? "Bật (An toàn tuyệt đối)" : "Tắt"}</strong>
              </li>
            </ul>
            <div className="row-actions">
              <button disabled={busy} onClick={() => handleAccountAuth("start")}>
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
