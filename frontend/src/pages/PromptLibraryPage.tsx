import { useEffect, useState, type FormEvent } from "react";
import { FileCode2, History, RotateCcw, Info } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { PromptTemplate, StorySettings } from "../types/api";
import { PROMPT_DESCRIPTIONS } from "../utils/format";
import { ErrorState, LoadingState, PageHeader } from "../components/ui";

export function PromptLibraryPage({
  onNotify,
}: {
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [prompts, setPrompts] = useState<PromptTemplate[]>([]);
  const [task, setTask] = useState("P01");
  const [draftTemplate, setDraftTemplate] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function reload() {
    setLoading(true);
    setError("");
    try {
      const s = await apiRequest<StorySettings>("/story-settings");
      setPrompts(s.prompts);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  const taskList = Array.from(new Set(prompts.map((p) => p.task)));
  const versions = prompts.filter((p) => p.task === task);
  const latest = versions[0];

  useEffect(() => {
    if (latest) setDraftTemplate(latest.template);
  }, [latest?.id]);

  async function saveNewVersion(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!latest) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest("/story-prompts", {
        method: "POST",
        body: {
          task,
          expected_version: latest.version,
          template: draftTemplate,
        },
      });
      await reload();
      onNotify("success", `Đã lưu phiên bản mới cho ${task} (v${latest.version + 1}).`);
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function restoreVersion(oldTemplate: string, oldVersion: number) {
    if (!latest) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest("/story-prompts", {
        method: "POST",
        body: {
          task,
          expected_version: latest.version,
          template: oldTemplate,
        },
      });
      await reload();
      onNotify(
        "success",
        `Đã khôi phục nội dung từ v${oldVersion} thành phiên bản mới v${latest.version + 1}.`,
      );
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="E10 · PROMPT LIBRARY (P01–P13)"
        title="Thư viện Prompt có phiên bản"
        description="Quản lý mẫu prompt theo từng giai đoạn dây chuyền. Truyện đang sản xuất giữ cố định phiên bản prompt tại thời điểm khởi tạo."
      />

      <div className="asf-alert asf-alert-info flex items-start gap-2 text-xs mb-4">
        <Info className="w-4 h-4 shrink-0 mt-0.5" />
        <div>
          <strong>Cố định phiên bản:</strong> Chỉnh sửa prompt chỉ áp dụng cho truyện tạo mới sau
          đó, không làm thay đổi job đang chạy. Lưu ý: Backend <code>/api/v1/story-settings</code>{" "}
          hiện cấp <strong>P01–P11</strong>; <strong>P12</strong> (Audio Normalization) và{" "}
          <strong>P13</strong> (Metadata) chưa expose qua API chỉnh sửa (FE-GAP-005).
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={() => void reload()} />}

      {loading ? (
        <LoadingState rows={6} />
      ) : (
        <div className="asf-card asf-card-pad flex flex-col gap-4">
          <div className="asf-tabs">
            {taskList.map((t) => (
              <button
                key={t}
                type="button"
                aria-pressed={task === t}
                className="asf-tab"
                onClick={() => setTask(t)}
              >
                <FileCode2 className="w-3.5 h-3.5" />
                {t}
              </button>
            ))}
            {(["P12", "P13"] as const).map((gapTask) => (
              <button
                key={gapTask}
                type="button"
                disabled
                title={`${gapTask} chưa có trong /api/v1/story-settings (FE-GAP-005)`}
                className="asf-tab opacity-45 cursor-not-allowed"
              >
                {gapTask} (Chờ API)
              </button>
            ))}
          </div>

          {latest && (
            <>
              <div className="p-3 rounded-lg bg-[var(--surface-2)] border border-[var(--border)] flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-bold">
                    {task} · Phiên bản hiện hành v{latest.version}
                  </div>
                  <div className="text-xs text-[var(--text-muted)]">
                    {PROMPT_DESCRIPTIONS[task] || "Mẫu prompt hệ thống"}
                  </div>
                </div>
                <span className="badge badge-success">Đang áp dụng cho lô mới</span>
              </div>

              <form onSubmit={saveNewVersion} className="flex flex-col gap-3">
                <label>
                  Nội dung mẫu ({task} · v{latest.version})
                  <textarea
                    name="template"
                    required
                    maxLength={12000}
                    rows={12}
                    className="mono text-xs"
                    value={draftTemplate}
                    onChange={(e) => setDraftTemplate(e.target.value)}
                  />
                </label>
                <p className="text-xs text-[var(--text-muted)] m-0">
                  Bắt buộc giữ nguyên chính xác các biến trong ngoặc kép dạng{" "}
                  <code>{"{{biến}}"}</code>. Backend sẽ từ chối nếu thiếu hoặc thêm biến không hợp
                  lệ.
                </p>
                <div className="flex gap-2">
                  <button type="submit" className="btn btn-primary" disabled={busy}>
                    Lưu phiên bản mới (v{latest.version + 1})
                  </button>
                </div>
              </form>

              <div className="pt-3 border-t border-[var(--border)]">
                <h3 className="text-sm font-bold flex items-center gap-1.5 mb-2">
                  <History className="w-4 h-4 text-[var(--accent)]" />
                  Lịch sử phiên bản ({versions.length})
                </h3>
                {versions.length <= 1 ? (
                  <p className="text-xs text-[var(--text-muted)] m-0">
                    Chưa có phiên bản trước đó.
                  </p>
                ) : (
                  <div className="flex flex-col gap-2">
                    {versions.slice(1).map((v) => (
                      <details key={v.id} className="asf-card p-3">
                        <summary className="cursor-pointer font-semibold text-sm flex items-center justify-between">
                          <span>Phiên bản v{v.version}</span>
                        </summary>
                        <pre className="asf-pre mt-2">{v.template}</pre>
                        <button
                          type="button"
                          className="btn btn-outline btn-sm mt-2"
                          disabled={busy}
                          onClick={() => void restoreVersion(v.template, v.version)}
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          Khôi phục thành phiên bản mới
                        </button>
                      </details>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
