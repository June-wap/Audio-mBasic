import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { X } from "lucide-react";
import {
  apiRequest,
  clearSessionToken,
  initSession,
} from "./services/apiClient";
import type {
  AIProviderConfig,
  AIUsageRow,
  Job,
  NavPageId,
  ProvidersSnapshot,
  StoryRow,
  TTSUsageResponse,
  TTSUsageRow,
} from "./types/api";
import { AppShell } from "./components/AppShell";
import { ErrorState, ToastContainer, type ToastItem } from "./components/ui";
import { DashboardPage } from "./pages/DashboardPage";
import { ProductionStudioPage } from "./pages/ProductionStudioPage";
import { QueuePage } from "./pages/QueuePage";
import { StoryLibraryPage } from "./pages/StoryLibraryPage";
import { QualityDashboardPage } from "./pages/QualityDashboardPage";
import { AudioStudioPage } from "./pages/AudioStudioPage";
import { SchedulerPage } from "./pages/SchedulerPage";
import { GenreManagerPage } from "./pages/GenreManagerPage";
import { PromptLibraryPage } from "./pages/PromptLibraryPage";
import { LocalStudio } from "./pages/LocalStudio";
import { AccountLocalPage } from "./pages/AccountLocalPage";
import { ProvidersPage } from "./pages/ProvidersPage";
import { VoicesPage } from "./pages/VoicesPage";
import { CostBudgetPage } from "./pages/CostBudgetPage";
import { ExportLibraryPage } from "./pages/ExportLibraryPage";
import { SystemLogsPage } from "./pages/SystemLogsPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  const [page, setPage] = useState<NavPageId>("dashboard");
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [backendReady, setBackendReady] = useState(false);
  const [simulationMode, setSimulationMode] = useState(true);
  const [zeroApiCostMode, setZeroApiCostMode] = useState(true);
  const [dirtyEditor, setDirtyEditor] = useState(false);

  const [jobs, setJobs] = useState<Job[]>([]);
  const [stories, setStories] = useState<StoryRow[]>([]);
  const [providers, setProviders] = useState<AIProviderConfig[]>([]);
  const [aiUsage, setAiUsage] = useState<AIUsageRow[]>([]);
  const [ttsUsage, setTtsUsage] = useState<TTSUsageRow[]>([]);

  const [selectedJobId, setSelectedJobId] = useState("");
  const [selectedStoryId, setSelectedStoryId] = useState("");
  const [audioStoryId, setAudioStoryId] = useState("");

  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [batchBusy, setBatchBusy] = useState(false);
  const [batchError, setBatchError] = useState("");
  const mockDialogRef = useRef<HTMLDialogElement>(null);
  const mockBatchKey = useRef(crypto.randomUUID());

  const pushToast = useCallback(
    (tone: ToastItem["tone"], message: string) => {
      const id = crypto.randomUUID();
      setToasts((prev) => [...prev.slice(-3), { id, tone, message }]);
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 4500);
    },
    [],
  );

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const refreshCore = useCallback(async () => {
    try {
      const session = await initSession();
      setSimulationMode(session.simulation);
      const [jobRows, storyRows, provSnap, usageRows, ttsRes] = await Promise.all([
        apiRequest<Job[]>("/jobs"),
        apiRequest<StoryRow[]>("/stories"),
        apiRequest<ProvidersSnapshot>("/providers"),
        apiRequest<AIUsageRow[]>("/usage"),
        apiRequest<TTSUsageResponse | TTSUsageRow[]>("/tts-usage").catch(
          () => ({ records: [] }) as Partial<TTSUsageResponse>,
        ),
      ]);
      const ttsRows = Array.isArray(ttsRes)
        ? ttsRes
        : Array.isArray(ttsRes?.records)
          ? ttsRes.records
          : [];
      setJobs(Array.isArray(jobRows) ? jobRows : []);
      setStories(Array.isArray(storyRows) ? storyRows : []);
      setProviders(Array.isArray(provSnap?.providers) ? provSnap.providers : []);
      setAiUsage(Array.isArray(usageRows) ? usageRows : []);
      setTtsUsage(ttsRows);
      setBackendReady(true);
    } catch {
      clearSessionToken();
      setBackendReady(false);
    }
  }, []);

  useEffect(() => {
    void refreshCore();
    const timer = window.setInterval(() => {
      void refreshCore();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [refreshCore]);

  function navigate(next: NavPageId) {
    if (dirtyEditor && page === "stories" && next !== "stories") {
      if (!window.confirm("Bỏ bản sửa chương chưa lưu?")) return;
    }
    setPage(next);
  }

  function openMockBatchModal() {
    mockBatchKey.current = crypto.randomUUID();
    setBatchError("");
    mockDialogRef.current?.showModal();
  }

  async function submitMockBatch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBatchBusy(true);
    setBatchError("");
    try {
      const { batch_id } = await apiRequest<{ batch_id: string }>("/batches", {
        method: "POST",
        idempotencyKey: mockBatchKey.current,
        body: {
          duration: Number(form.get("duration")),
          quantity: Number(form.get("quantity")),
          genre: String(form.get("genre")),
          outputs: ["audio"],
        },
      });
      mockDialogRef.current?.close();
      const rows = await apiRequest<Job[]>("/jobs");
      setJobs(rows);
      const firstJob = rows.find((j) => j.batch_id === batch_id);
      if (firstJob) setSelectedJobId(firstJob.id);
      setPage("queue");
      pushToast("success", "Đã đưa lô thử vào hàng đợi cục bộ.");
    } catch (err) {
      setBatchError(String(err));
    } finally {
      setBatchBusy(false);
    }
  }

  const runningJobsCount = useMemo(
    () => jobs.filter((j) => ["QUEUED", "RUNNING", "WAITING_RETRY"].includes(j.status)).length,
    [jobs],
  );

  const todayCostMicroUsd = useMemo(() => {
    const start = new Date();
    start.setHours(0, 0, 0, 0);
    const ts = start.getTime() / 1000;
    const ai = aiUsage
      .filter((u) => u.created_at >= ts && u.cost_microusd !== null)
      .reduce((acc, u) => acc + (u.cost_microusd || 0), 0);
    const tts = ttsUsage
      .filter((t) => t.created_at >= ts)
      .reduce((acc, t) => acc + (t.cost_microusd || 0), 0);
    return ai + tts;
  }, [aiUsage, ttsUsage]);

  const alertCount = useMemo(
    () =>
      jobs.filter((j) => j.status === "FAILED").length +
      providers.reduce((acc, p) => acc + (p.unresolved || 0) + (p.overrun > 0 ? 1 : 0), 0),
    [jobs, providers],
  );

  return (
    <>
      <AppShell
        page={page}
        onNavigate={navigate}
        backendReady={backendReady}
        simulationMode={simulationMode}
        zeroApiCostMode={zeroApiCostMode}
        runningJobsCount={runningJobsCount}
        todayCostMicroUsd={todayCostMicroUsd}
        alertCount={alertCount}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
      >
        {page === "dashboard" && (
          <DashboardPage
            jobs={jobs}
            stories={stories}
            providers={providers}
            aiUsage={aiUsage}
            ttsUsage={ttsUsage}
            backendReady={backendReady}
            onNavigate={navigate}
            onOpenMockBatch={openMockBatchModal}
            onSelectJob={(id) => setSelectedJobId(id)}
          />
        )}

        {page === "studio" && (
          <ProductionStudioPage
            onNotify={pushToast}
            onNavigate={navigate}
            onCreated={(storyIds) => {
              void refreshCore();
              if (storyIds[0]) setSelectedStoryId(storyIds[0]);
              setPage("stories");
            }}
          />
        )}

        {page === "queue" && (
          <QueuePage
            jobs={jobs}
            selectedJobId={selectedJobId}
            onSelectJob={setSelectedJobId}
            onRefresh={refreshCore}
            onOpenMockBatch={openMockBatchModal}
            onOpenStory={(sid) => {
              setSelectedStoryId(sid);
              setPage("stories");
            }}
            backendReady={backendReady}
          />
        )}

        {page === "stories" && (
          <StoryLibraryPage
            stories={stories}
            selectedStoryId={selectedStoryId}
            onSelectStory={setSelectedStoryId}
            onRefreshStories={refreshCore}
            onQueueNavigate={(jid) => {
              setSelectedJobId(jid);
              setPage("queue");
            }}
            onAudioNavigate={(sid) => {
              setAudioStoryId(sid);
              setPage("audio");
            }}
            onDirtyChange={setDirtyEditor}
            onNotify={pushToast}
          />
        )}

        {page === "quality" && (
          <QualityDashboardPage
            stories={stories}
            selectedStoryId={selectedStoryId}
            onSelectStory={setSelectedStoryId}
            onEditStory={(sid) => {
              setSelectedStoryId(sid);
              setPage("stories");
            }}
            onNotify={pushToast}
          />
        )}

        {page === "audio" && (
          <AudioStudioPage
            stories={stories}
            initialStoryId={audioStoryId || selectedStoryId}
            onNotify={pushToast}
          />
        )}

        {page === "scheduler" && <SchedulerPage onNotify={pushToast} />}

        {page === "genres" && <GenreManagerPage stories={stories} onNotify={pushToast} />}

        {page === "prompts" && <PromptLibraryPage onNotify={pushToast} />}

        {page === "local-studio" && <LocalStudio configure={() => navigate("account-local")} />}
        {page === "account-local" && (
          <AccountLocalPage
            providers={providers}
            backendReady={backendReady}
            zeroApiCostMode={zeroApiCostMode}
            onZeroApiCostChange={setZeroApiCostMode}
            onNotify={pushToast}
          />
        )}

        {page === "providers" && (
          <ProvidersPage
            onNotify={pushToast}
            zeroApiCostMode={zeroApiCostMode}
            onOpenAccountLocal={() => navigate("account-local")}
          />
        )}

        {page === "voices" && <VoicesPage onNotify={pushToast} />}

        {page === "costs" && (
          <CostBudgetPage
            providers={providers}
            aiUsage={aiUsage}
            ttsUsage={ttsUsage}
            onRefresh={refreshCore}
            onNotify={pushToast}
          />
        )}

        {page === "exports" && <ExportLibraryPage stories={stories} />}

        {page === "logs" && <SystemLogsPage jobs={jobs} aiUsage={aiUsage} />}

        {page === "settings" && (
          <SettingsPage
            backendReady={backendReady}
            theme={theme}
            onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            onNotify={pushToast}
          />
        )}
      </AppShell>

      <dialog ref={mockDialogRef} className="asf-dialog">
        <form
          onSubmit={submitMockBatch}
          onChange={() => {
            mockBatchKey.current = crypto.randomUUID();
          }}
          className="flex flex-col gap-3"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-bold m-0">Tạo lô thử</h2>
            <button
              type="button"
              aria-label="Đóng"
              className="btn-icon"
              onClick={() => mockDialogRef.current?.close()}
            >
              <X className="w-4 h-4" />
            </button>
          </div>
          <p className="text-xs text-[var(--text-muted)] m-0">
            Chỉ mô phỏng quy trình hàng đợi · Chi phí 0 USD · Đầu ra Audio-Only
          </p>
          <label>
            Số nhiệm vụ
            <input type="number" name="quantity" required min={1} max={20} defaultValue={1} />
          </label>
          <label>
            Thời lượng mục tiêu (phút)
            <input name="duration" type="number" required min={30} max={60} defaultValue={45} />
          </label>
          <label>
            Thể loại
            <input name="genre" required maxLength={80} defaultValue="Tự động" />
          </label>
          <small className="text-xs text-[var(--text-muted)]">
            Đầu ra: Audio-only (MP3 / WAV / SRT / ASS). Không tạo video.
          </small>
          {batchError && <ErrorState message={batchError} />}
          <button type="submit" className="btn btn-primary" disabled={batchBusy}>
            Đưa vào hàng đợi
          </button>
        </form>
      </dialog>

      <ToastContainer
        items={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </>
  );
}

export default App;
