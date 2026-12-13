import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  BookOpen,
  Download,
  FileText,
  Headphones,
  Library,
  Plus,
  SlidersHorizontal,
  AlertTriangle,
  RefreshCw,
} from "lucide-react";
import { API_BASE, apiRequest } from "../services/apiClient";
import type {
  CatalogItem,
  StoryAudioState,
  StoryDetail,
  StoryRow,
  StorySettings,
} from "../types/api";
import {
  countTextUnits,
  estimateReadingMinutes,
  formatUsdMicro,
} from "../utils/format";
import {
  EmptyState,
  ErrorState,
  ModeIndicator,
  PageHeader,
  Pagination,
  SearchInput,
  StatusBadge,
} from "../components/ui";
import { QualityReportPanel } from "./QualityDashboardPage";

const KINDS: Record<string, string> = { genre: "Thể loại", trope: "Mô típ" };
const EXPORT_FILES = ["full_script.txt", "full_script.json", "manifest.json"] as const;
const PAGE_SIZE = 12;

export function StoryLibraryPage({
  stories,
  selectedStoryId,
  onSelectStory,
  onRefreshStories,
  onQueueNavigate,
  onAudioNavigate,
  onDirtyChange,
  onNotify,
}: {
  stories: StoryRow[];
  selectedStoryId: string;
  onSelectStory: (id: string) => void;
  onRefreshStories: () => Promise<void>;
  onQueueNavigate: (jobId: string) => void;
  onAudioNavigate: (storyId: string) => void;
  onDirtyChange: (dirty: boolean) => void;
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [subTab, setSubTab] = useState<0 | 1 | 2 | 3>(0);
  const [settings, setSettings] = useState<StorySettings>({ catalog: [], prompts: [] });
  const [task, setTask] = useState("P01");
  const [focusedCatalog, setFocusedCatalog] = useState<CatalogItem | undefined>(undefined);

  const [detail, setDetail] = useState<StoryDetail | null>(null);
  const [audioState, setAudioState] = useState<StoryAudioState | null>(null);
  const [chapterIndex, setChapterIndex] = useState(0);
  const [draft, setDraft] = useState("");
  const [exportVersion, setExportVersion] = useState(1);

  const [search, setSearch] = useState("");
  const [genreFilter, setGenreFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [durationFilter, setDurationFilter] = useState("");
  const [sortBy, setSortBy] = useState<"recent" | "title" | "duration">("recent");
  const [page, setPage] = useState(1);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const batchKey = useRef(crypto.randomUUID());

  const chapter = detail?.chapters[chapterIndex];
  const dirty = Boolean(chapter && draft !== chapter.text);
  const selectedRow = stories.find((s) => s.id === selectedStoryId);

  useEffect(() => {
    onDirtyChange(dirty);
    function guard(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    if (dirty) window.addEventListener("beforeunload", guard);
    return () => {
      window.removeEventListener("beforeunload", guard);
      onDirtyChange(false);
    };
  }, [dirty, onDirtyChange]);

  async function loadSettings() {
    try {
      const s = await apiRequest<StorySettings>("/story-settings");
      setSettings(s);
    } catch (err) {
      setError(String(err));
    }
  }

  useEffect(() => {
    void loadSettings();
  }, []);

  function openDetail(d: StoryDetail, idx = 0) {
    setDetail(d);
    const safeIdx = Math.min(idx, Math.max(0, d.chapters.length - 1));
    setChapterIndex(safeIdx);
    setDraft(d.chapters[safeIdx]?.text || "");
    setExportVersion(d.version || 1);
  }

  async function fetchStoryFull(sid: string, keepIdx = 0) {
    if (!sid) {
      setDetail(null);
      setAudioState(null);
      return;
    }
    try {
      const [d, a] = await Promise.all([
        apiRequest<StoryDetail>(`/stories/${sid}`),
        apiRequest<StoryAudioState>(`/stories/${sid}/audio`).catch(() => null),
      ]);
      openDetail(d, keepIdx);
      setAudioState(a);
    } catch (err) {
      setError(String(err));
    }
  }

  useEffect(() => {
    setDetail(null);
    setAudioState(null);
    if (selectedStoryId) {
      void fetchStoryFull(selectedStoryId, 0);
    }
  }, [selectedStoryId, selectedRow?.status === "COMPLETED", selectedRow?.status === "FAILED"]);

  function confirmLeave(): boolean {
    return !dirty || window.confirm("Bỏ bản sửa chương chưa lưu?");
  }

  async function runAct(fn: () => Promise<string>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const msg = await fn();
      setNotice(msg);
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  function submitStoryBatch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void runAct(async () => {
      const res = await apiRequest<{ story_ids: string[] }>("/story-batches", {
        method: "POST",
        idempotencyKey: batchKey.current,
        body: {
          genre: String(f.get("genre")),
          trope: String(f.get("trope")),
          duration: Number(f.get("duration")),
          quantity: Number(f.get("quantity")),
          seed: f.get("seed") ? Number(f.get("seed")) : null,
        },
      });
      batchKey.current = crypto.randomUUID();
      await onRefreshStories();
      setSearch("");
      onSelectStory(res.story_ids[0]);
      setSubTab(0);
      return `Đã tạo ${res.story_ids.length} truyện MOCK.`;
    });
  }

  function saveCatalogEntry(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    void runAct(async () => {
      await apiRequest("/story-catalog", {
        method: "POST",
        body: {
          kind: String(f.get("kind")),
          name: String(f.get("name")),
          weight: Number(f.get("weight")),
          locked: f.has("locked"),
        },
      });
      await loadSettings();
      setFocusedCatalog(undefined);
      return "Đã lưu danh mục.";
    });
  }

  function savePromptTemplate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const prompts = settings.prompts.filter((x) => x.task === task);
    const latest = prompts[0];
    if (!latest) return;
    const f = new FormData(e.currentTarget);
    void runAct(async () => {
      await apiRequest("/story-prompts", {
        method: "POST",
        body: {
          task,
          expected_version: latest.version,
          template: String(f.get("template")),
        },
      });
      await loadSettings();
      return "Đã lưu phiên bản mới cho truyện tạo sau.";
    });
  }

  function saveChapter() {
    if (!chapter || !detail) return;
    void runAct(async () => {
      await apiRequest(`/chapters/${chapter.id}`, {
        method: "PUT",
        body: {
          text: draft,
          expected_version: chapter.version,
        },
      });
      await fetchStoryFull(detail.id, chapterIndex);
      await onRefreshStories();
      return "Đã tạo phiên bản kịch bản mới.";
    });
  }

  const genres = useMemo(
    () => Array.from(new Set(stories.map((s) => s.genre).filter(Boolean))),
    [stories],
  );

  const filteredStories = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = stories.filter((s) => {
      if (q && !`${s.title} ${s.genre} ${s.trope} ${s.id}`.toLowerCase().includes(q)) return false;
      if (genreFilter && s.genre !== genreFilter) return false;
      if (statusFilter && s.status !== statusFilter) return false;
      if (durationFilter && String(s.duration) !== durationFilter) return false;
      return true;
    });
    if (sortBy === "title") return [...list].sort((a, b) => a.title.localeCompare(b.title, "vi"));
    if (sortBy === "duration") return [...list].sort((a, b) => b.duration - a.duration);
    return list;
  }, [stories, search, genreFilter, statusFilter, durationFilter, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filteredStories.length / PAGE_SIZE));
  const pagedStories = filteredStories.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const promptVersions = settings.prompts.filter((x) => x.task === task);
  const latestPrompt = promptVersions[0];

  const draftUnits = countTextUnits(draft);
  const totalStoryUnits = detail
    ? detail.chapters.reduce((acc, c) => acc + countTextUnits(c.text), 0)
    : 0;

  return (
    <div>
      <PageHeader
        eyebrow="E04 & E05 · STORY LIBRARY & EDITOR"
        title="Kho truyện & Biên tập kịch bản"
        description="Tra cứu truyện, chỉnh sửa từng chương có kiểm soát phiên bản, kiểm duyệt Quality Gate và theo dõi tính hiệu lực của Audio."
        actions={<ModeIndicator simulation={detail?.simulation !== false} />}
      />

      <div className="asf-tabs mb-4">
        <button
          type="button"
          className="asf-tab"
          aria-pressed={subTab === 0}
          onClick={() => {
            setSubTab(0);
            setError("");
            setNotice("");
          }}
        >
          <Library className="w-4 h-4" />
          Danh sách truyện ({stories.length})
        </button>
        <button
          type="button"
          className="asf-tab"
          aria-pressed={subTab === 1}
          onClick={() => {
            setSubTab(1);
            setError("");
            setNotice("");
          }}
        >
          <Plus className="w-4 h-4" />
          Tạo lô truyện
        </button>
        <button
          type="button"
          className="asf-tab"
          aria-pressed={subTab === 2}
          onClick={() => {
            setSubTab(2);
            setError("");
            setNotice("");
          }}
        >
          <SlidersHorizontal className="w-4 h-4" />
          Thể loại &amp; mô típ
        </button>
        <button
          type="button"
          className="asf-tab"
          aria-pressed={subTab === 3}
          onClick={() => {
            setSubTab(3);
            setError("");
            setNotice("");
          }}
        >
          <FileText className="w-4 h-4" />
          Mẫu prompt
        </button>
      </div>

      {error && <ErrorState message={error} />}
      {notice && (
        <div className="asf-alert asf-alert-success my-3" role="status">
          {notice}
        </div>
      )}

      {subTab === 1 && (
        <div className="asf-card asf-card-pad max-w-xl">
          <h2 className="text-base font-bold m-0 mb-4 flex items-center gap-2">
            <Plus className="w-4 h-4 text-[var(--accent)]" />
            Lô kịch bản MOCK
          </h2>
          <form
            onSubmit={submitStoryBatch}
            onChange={() => {
              batchKey.current = crypto.randomUUID();
            }}
            className="flex flex-col gap-3"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label>
                Số truyện
                <input
                  required
                  name="quantity"
                  type="number"
                  min={1}
                  max={20}
                  defaultValue={1}
                />
              </label>
              <label>
                Thời lượng mục tiêu (phút)
                <input
                  required
                  name="duration"
                  type="number"
                  min={30}
                  max={60}
                  defaultValue={45}
                />
              </label>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {Object.entries(KINDS).map(([k, title]) => (
                <label key={k}>
                  {title}
                  <select name={k}>
                    <option value="Tự động">Tự động</option>
                    {settings.catalog
                      .filter((x) => x.kind === k && !x.locked && x.weight > 0)
                      .map((x) => (
                        <option key={x.name} value={x.name}>
                          {x.name}
                        </option>
                      ))}
                  </select>
                </label>
              ))}
            </div>
            <label>
              Seed (tùy chọn)
              <input
                name="seed"
                type="number"
                min={0}
                max={2147483647}
                placeholder="Ngẫu nhiên"
              />
            </label>
            <p className="text-xs text-[var(--text-muted)] m-0">
              Tự động chọn theo trọng số và lịch sử. Mục tiêu ~230 đơn vị mỗi phút. Chi phí 0 USD.
            </p>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={busy}
              onClick={(e) => {
                if (!confirmLeave()) e.preventDefault();
              }}
            >
              Tạo truyện MOCK
            </button>
          </form>
        </div>
      )}

      {subTab === 2 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
          <div className="asf-card asf-card-pad flex flex-col gap-4">
            <h2 className="text-base font-bold m-0">Trọng số chọn tự động</h2>
            {Object.entries(KINDS).map(([k, title]) => (
              <section key={k}>
                <h3 className="text-sm font-semibold mb-2">{title}</h3>
                <div className="asf-tabs">
                  {settings.catalog
                    .filter((x) => x.kind === k)
                    .map((x) => (
                      <button
                        key={x.name}
                        type="button"
                        className="asf-tab"
                        onClick={() => setFocusedCatalog(x)}
                      >
                        {x.name} · {x.locked ? "Khóa" : x.weight}
                      </button>
                    ))}
                </div>
              </section>
            ))}
          </div>
          <div className="asf-card asf-card-pad">
            <h2 className="text-base font-bold m-0 mb-3">
              {focusedCatalog ? "Sửa trọng số" : "Thêm mục"}
            </h2>
            <form
              key={JSON.stringify(focusedCatalog)}
              onSubmit={saveCatalogEntry}
              className="flex flex-col gap-3"
            >
              <label>
                Nhóm
                <select name="kind" defaultValue={focusedCatalog?.kind || "genre"}>
                  {Object.entries(KINDS).map(([k, t]) => (
                    <option key={k} value={k}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Tên
                <input
                  required
                  maxLength={80}
                  name="name"
                  defaultValue={focusedCatalog?.name || ""}
                />
              </label>
              <label>
                Trọng số
                <input
                  required
                  name="weight"
                  min={0}
                  max={10000}
                  type="number"
                  defaultValue={focusedCatalog?.weight ?? 10}
                />
              </label>
              <label className="!flex items-center gap-2">
                <input
                  name="locked"
                  type="checkbox"
                  defaultChecked={Boolean(focusedCatalog?.locked)}
                />
                <span>Khóa lựa chọn</span>
              </label>
              <div className="flex gap-2">
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  Lưu danh mục
                </button>
                {focusedCatalog && (
                  <button
                    type="button"
                    className="btn btn-outline"
                    onClick={() => setFocusedCatalog(undefined)}
                  >
                    Thêm mục khác
                  </button>
                )}
              </div>
            </form>
          </div>
        </div>
      )}

      {subTab === 3 && latestPrompt && (
        <div className="asf-card asf-card-pad flex flex-col gap-4">
          <h2 className="text-base font-bold m-0">Phiên bản prompt</h2>
          <div className="asf-tabs">
            {Array.from(new Set(settings.prompts.map((x) => x.task))).map((t) => (
              <button
                key={t}
                type="button"
                className="asf-tab"
                aria-pressed={task === t}
                onClick={() => setTask(t)}
              >
                {t}
              </button>
            ))}
          </div>
          <form key={latestPrompt.id} onSubmit={savePromptTemplate} className="flex flex-col gap-3">
            <label>
              {task} · v{latestPrompt.version}
              <textarea
                name="template"
                required
                maxLength={12000}
                rows={11}
                className="mono text-xs"
                defaultValue={latestPrompt.template}
              />
            </label>
            <small className="text-xs text-[var(--text-muted)]">
              Giữ nguyên các biến trong ngoặc kép dạng {"{{biến}}"}. Truyện đã tạo giữ phiên bản
              ban đầu.
            </small>
            <div>
              <button type="submit" disabled={busy} className="btn btn-primary">
                Lưu phiên bản mới
              </button>
            </div>
          </form>
          {promptVersions.slice(1).map((p) => (
            <details key={p.id} className="asf-card p-3">
              <summary className="cursor-pointer text-sm font-semibold">
                Phiên bản {p.version}
              </summary>
              <pre className="asf-pre mt-2">{p.template}</pre>
            </details>
          ))}
        </div>
      )}

      {subTab === 0 && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          <aside className="asf-card asf-card-pad xl:col-span-4 flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-bold m-0">Danh sách ({filteredStories.length})</h2>
              <button
                type="button"
                className="btn-icon"
                aria-label="Làm mới kho truyện"
                onClick={() => void onRefreshStories()}
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            </div>

            <SearchInput
              value={search}
              onChange={(v) => {
                setSearch(v);
                setPage(1);
              }}
              placeholder="Tìm tiêu đề, thể loại..."
              ariaLabel="Tìm truyện"
            />

            <div className="grid grid-cols-2 gap-2">
              <select
                aria-label="Lọc thể loại"
                value={genreFilter}
                onChange={(e) => {
                  setGenreFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">Mọi thể loại</option>
                {genres.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </select>
              <select
                aria-label="Lọc trạng thái truyện"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">Mọi trạng thái</option>
                <option value="COMPLETED">Hoàn tất</option>
                <option value="RUNNING">Đang viết</option>
                <option value="QUEUED">Đang chờ</option>
                <option value="FAILED">Thất bại</option>
              </select>
              <select
                aria-label="Lọc thời lượng"
                value={durationFilter}
                onChange={(e) => {
                  setDurationFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">Mọi thời lượng</option>
                <option value="30">30 phút</option>
                <option value="45">45 phút</option>
                <option value="60">60 phút</option>
              </select>
              <select
                aria-label="Sắp xếp"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as "recent" | "title" | "duration")}
              >
                <option value="recent">Mới nhất</option>
                <option value="title">Theo tên A–Z</option>
                <option value="duration">Thời lượng giảm dần</option>
              </select>
            </div>

            <div className="flex flex-col gap-2 max-h-[540px] overflow-y-auto pr-1">
              {pagedStories.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  aria-pressed={r.id === selectedStoryId}
                  onClick={() => {
                    if (confirmLeave()) {
                      onSelectStory(r.id);
                      setError("");
                      setNotice("");
                    }
                  }}
                  className={`p-3 rounded-lg border text-left cursor-pointer transition ${
                    r.id === selectedStoryId
                      ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                      : "border-[var(--border)] bg-[var(--surface-2)] hover:bg-[var(--surface-hover)]"
                  }`}
                >
                  <div className="font-semibold text-sm truncate">{r.title}</div>
                  <div className="text-xs text-[var(--text-muted)] mt-1 flex items-center justify-between gap-2">
                    <span>
                      {r.genre} · {r.duration}p
                    </span>
                    <StatusBadge
                      status={r.status}
                      label={r.version ? `v${r.version}` : `${r.stage} ${r.progress}%`}
                    />
                  </div>
                </button>
              ))}
              {!pagedStories.length && (
                <EmptyState
                  title="Không tìm thấy truyện"
                  description="Tạo lô truyện mới hoặc nới lỏng bộ lọc."
                />
              )}
            </div>

            <Pagination page={page} totalPages={totalPages} onPageChange={setPage} />
          </aside>

          <section className="asf-card asf-card-pad xl:col-span-8 flex flex-col gap-4">
            {!detail ? (
              <EmptyState
                title={selectedStoryId ? "Đang tải chi tiết truyện..." : "Chọn một truyện"}
                description="Chọn truyện ở cột bên trái hoặc tạo lô truyện MOCK để biên tập và kiểm duyệt."
              />
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3 pb-3 border-b border-[var(--border)]">
                  <div>
                    <h2 className="text-lg font-bold m-0 flex items-center gap-2">
                      <BookOpen className="w-5 h-5 text-[var(--accent)]" />
                      {detail.title}
                    </h2>
                    <div className="text-xs text-[var(--text-muted)] mt-1 flex flex-wrap gap-2 items-center">
                      <span>
                        {detail.genre || selectedRow?.genre} · {selectedRow?.trope} ·{" "}
                        {detail.duration} phút
                      </span>
                      <span>·</span>
                      <span>
                        Kịch bản <strong>v{detail.version}</strong>
                      </span>
                      <span>·</span>
                      <StatusBadge
                        status={detail.approved ? "APPROVED" : "WAITING_APPROVAL"}
                        label={detail.approved ? "Đã duyệt MOCK" : "Chưa duyệt"}
                      />
                      {audioState && (
                        <>
                          <StatusBadge
                            status={audioState.audio_stale ? "AUDIO_STALE" : audioState.production_status}
                          />
                          {audioState.action_label && (
                            <span className="text-[var(--text-secondary)]">
                              · {audioState.action_label}
                            </span>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      onClick={() => {
                        if (confirmLeave()) onQueueNavigate(detail.job_id);
                      }}
                    >
                      Xem hàng đợi
                    </button>
                    <button
                      type="button"
                      className="btn btn-soft btn-sm"
                      onClick={() => {
                        if (confirmLeave()) onAudioNavigate(detail.id);
                      }}
                    >
                      <Headphones className="w-3.5 h-3.5" />
                      Mở Phòng Audio
                    </button>
                  </div>
                </div>

                {detail.error && <ErrorState message={detail.error} />}

                {audioState?.audio_stale && (
                  <div role="alert" className="asf-alert asf-alert-warning flex items-start gap-2 text-xs">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                    <div>
                      <strong>Audio cũ đã lỗi thời (AUDIO_STALE):</strong> Kịch bản đã được chỉnh
                      sửa sau lần tạo Audio trước. Bạn cần kiểm duyệt lại, phê duyệt phiên bản mới
                      và tạo lại Audio mới.
                    </div>
                  </div>
                )}

                {detail.stale_from && (
                  <div role="alert" className="asf-alert asf-alert-warning text-xs">
                    Bộ nhớ gốc cần rà soát từ chương {detail.stale_from} sau khi sửa. Approval cũ
                    đã tự động mất hiệu lực; bắt buộc kiểm duyệt lại trước khi duyệt.
                  </div>
                )}

                <div className="text-xs text-[var(--text-muted)] flex flex-wrap gap-3">
                  <span>
                    Tổng: <strong>{totalStoryUnits.toLocaleString("vi-VN")}</strong> đơn vị (~
                    {estimateReadingMinutes(totalStoryUnits)} phút đọc)
                  </span>
                  <span>·</span>
                  <span>
                    AI Calls: {detail.cost.calls} ({detail.cost.input_tokens} vào /{" "}
                    {detail.cost.output_tokens} ra · {formatUsdMicro(detail.cost.cost_microusd)})
                  </span>
                </div>

                {detail.version > 0 && chapter && (
                  <div className="flex flex-col gap-3">
                    <div className="flex flex-wrap items-end justify-between gap-3">
                      <label className="min-w-[200px]">
                        Chọn chương
                        <select
                          aria-label="Chọn chương"
                          value={chapterIndex}
                          onChange={(e) => {
                            if (confirmLeave()) {
                              const n = Number(e.target.value);
                              setChapterIndex(n);
                              setDraft(detail.chapters[n]?.text || "");
                            }
                          }}
                        >
                          {detail.chapters.map((c, i) => (
                            <option key={c.id} value={i}>
                              Chương {c.ordinal} / {detail.chapters.length} (v{c.version})
                            </option>
                          ))}
                        </select>
                      </label>
                      <div className="text-xs text-[var(--text-muted)]">
                        {draftUnits.toLocaleString("vi-VN")} đơn vị (~
                        {estimateReadingMinutes(draftUnits)} phút) · Chương v{chapter.version}
                        {dirty && (
                          <span className="ml-2 font-semibold text-amber-600 dark:text-amber-400">
                            · Có thay đổi chưa lưu
                          </span>
                        )}
                      </div>
                    </div>

                    {detail.approved && dirty && (
                      <div className="asf-alert asf-alert-warning text-xs">
                        <strong>Cảnh báo mất hiệu lực phê duyệt:</strong> Lưu thay đổi trên kịch
                        bản đã duyệt sẽ tạo phiên bản mới v{detail.version + 1}, tự động hủy
                        approval hiện tại, yêu cầu kiểm duyệt lại và đánh dấu Audio cũ là lỗi thời
                        (STALE).
                      </div>
                    )}

                    <label>
                      Nội dung chương
                      <textarea
                        className="editor leading-relaxed"
                        aria-label="Nội dung chương"
                        rows={12}
                        maxLength={50000}
                        value={draft}
                        onChange={(e) => setDraft(e.target.value)}
                      />
                    </label>

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={busy || !dirty || !draft.trim()}
                        onClick={saveChapter}
                      >
                        Lưu chương
                      </button>
                      {dirty && (
                        <button
                          type="button"
                          className="btn btn-outline"
                          disabled={busy}
                          onClick={() => setDraft(chapter.text)}
                        >
                          Hoàn tác thay đổi
                        </button>
                      )}
                    </div>

                    <QualityReportPanel
                      detail={detail}
                      disabled={busy || dirty}
                      onEditChapter={(idx) => {
                        if (confirmLeave()) {
                          setChapterIndex(idx);
                          setDraft(detail.chapters[idx]?.text || "");
                          document.querySelector<HTMLTextAreaElement>(".editor")?.focus();
                        }
                      }}
                      onReview={(rewrite) =>
                        void runAct(async () => {
                          await apiRequest(`/stories/${detail.id}/quality`, {
                            method: "POST",
                            body: { script_version: detail.version, rewrite },
                          });
                          await fetchStoryFull(detail.id, chapterIndex);
                          return "Đã kiểm tra chất lượng MOCK.";
                        })
                      }
                      onApprove={() =>
                        void runAct(async () => {
                          await apiRequest(`/stories/${detail.id}/approve`, {
                            method: "POST",
                            body: { script_version: detail.version },
                          });
                          await fetchStoryFull(detail.id, chapterIndex);
                          return "Đã duyệt bản MOCK.";
                        })
                      }
                    />

                    <div className="p-3 rounded-lg bg-[var(--surface-2)] border border-[var(--border)] flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold text-[var(--text-muted)] mr-1">
                        Xuất kịch bản:
                      </span>
                      <select
                        aria-label="Bản xuất"
                        className="!w-auto !py-1.5"
                        value={exportVersion}
                        onChange={(e) => setExportVersion(Number(e.target.value))}
                      >
                        {detail.versions.map((v) => (
                          <option key={v.version} value={v.version}>
                            Bản xuất v{v.version}
                          </option>
                        ))}
                      </select>
                      {EXPORT_FILES.map((f) => (
                        <a
                          key={f}
                          download={f}
                          href={`${API_BASE}/stories/${detail.id}/export/${f}?version=${exportVersion}`}
                          className="btn btn-outline btn-sm"
                        >
                          <Download className="w-3.5 h-3.5" />
                          {f}
                        </a>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex flex-col gap-2 pt-2 border-t border-[var(--border)]">
                  {Object.entries({
                    "Hồ sơ truyện (Story Bible)": detail.bible,
                    "Dàn ý (Outline P04)": detail.artifacts.P04,
                    "Ý tưởng & Xếp hạng (P01–P02)": [detail.artifacts.P01, detail.artifacts.P02],
                    "Bộ nhớ trạng thái (State)": detail.state,
                    "Thiết lập chọn thể loại": detail.selection,
                    "Lịch sử prompt": detail.prompt_history,
                  }).map(([title, val]) => (
                    <details key={title} className="asf-card p-3">
                      <summary className="cursor-pointer font-semibold text-sm">{title}</summary>
                      <pre className="asf-pre mt-2">{JSON.stringify(val, null, 2)}</pre>
                    </details>
                  ))}
                </div>
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
