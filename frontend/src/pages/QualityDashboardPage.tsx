import { useEffect, useState } from "react";
import { ShieldCheck, AlertTriangle, RefreshCw, CheckCircle2 } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { StoryDetail, StoryRow } from "../types/api";
import { QUALITY_CRITERIA_LABELS } from "../utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  ModeIndicator,
  PageHeader,
  ProgressBar,
  StatusBadge,
} from "../components/ui";

export function QualityReportPanel({
  detail,
  disabled,
  onReview,
  onApprove,
  onEditChapter,
}: {
  detail: StoryDetail;
  disabled: boolean;
  onReview: (rewrite: boolean) => void;
  onApprove: () => void;
  onEditChapter?: (chapterIndex: number) => void;
}) {
  const data = detail.quality;
  const r = data.report;
  const canApprove =
    !disabled &&
    !detail.approved &&
    !detail.stale_from &&
    data.stage === "READY" &&
    r?.version === detail.version;

  return (
    <section
      className="asf-card asf-card-pad flex flex-col gap-4"
      aria-label="Kiểm duyệt chất lượng"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <strong className="text-base">Kiểm duyệt · {detail.simulation === false ? "LIVE" : "MOCK"}</strong>
          <StatusBadge status={data.stage} />
          {detail.approved && <StatusBadge status="APPROVED" label="Đã duyệt" />}
          {detail.stale_from && (
            <StatusBadge status="NEEDS_QUALITY_CHECK" label={`Cần kiểm duyệt lại (từ Ch.${detail.stale_from})`} />
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={disabled}
            onClick={() => onReview(false)}
          >
            Kiểm tra lại
          </button>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={disabled || data.history.length >= 2 || data.stage === "READY"}
            onClick={() => onReview(true)}
          >
            Tự sửa MOCK ({data.history.length}/2)
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={!canApprove}
            title={
              !canApprove
                ? "Chỉ được duyệt khi Backend xác nhận READY, không có lỗi High/Critical và khớp phiên bản kịch bản."
                : "Phê duyệt kịch bản để mở khóa Phòng Audio"
            }
            onClick={onApprove}
          >
            <CheckCircle2 className="w-4 h-4" />
            Duyệt bản MOCK
          </button>
        </div>
      </div>

      <p className="text-xs text-[var(--text-muted)] m-0">
        Điều kiện phê duyệt do Backend quyết định (điểm tổng ≥ ngưỡng chính sách, 0 lỗi High/Critical,
        khớp SHA-256 và không trùng lặp bị chặn). Giao diện không thể bỏ qua Quality Gate.
      </p>

      {r ? (
        <>
          <div className="flex flex-wrap items-baseline justify-between gap-2 p-3 rounded-lg bg-[var(--surface-2)] border border-[var(--border)]">
            <div>
              <div className="text-xl font-bold">
                {r.total}/100 · Ngưỡng {r.threshold} · v{r.version}
              </div>
              <div className="text-xs text-[var(--text-muted)]">{r.coverage}</div>
            </div>
            <ModeIndicator simulation={r.mode !== "LIVE"} />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {Object.entries(r.scores).map(([key, value]) => {
              const limit = r.limits[key] || 10;
              return (
                <div
                  key={key}
                  className="p-3 rounded-lg bg-[var(--surface-2)] border border-[var(--border)]"
                >
                  <div className="flex justify-between text-xs mb-1.5">
                    <span>{QUALITY_CRITERIA_LABELS[key] || key}</span>
                    <strong>
                      {value}/{limit}
                    </strong>
                  </div>
                  <ProgressBar value={value} max={limit} />
                </div>
              );
            })}
          </div>

          <div>
            <h3 className="text-sm font-bold mb-2">
              {r.issues.length} lỗi phát hiện · High và Critical luôn chặn duyệt
            </h3>
            {!r.issues.length ? (
              <div className="asf-alert asf-alert-success text-xs">
                Không phát hiện lỗi nào trên phiên bản kịch bản v{r.version}.
              </div>
            ) : (
              <div className="flex flex-col gap-2">
                {r.issues.map((issue) => {
                  const severe = ["critical", "high"].includes(issue.severity.toLowerCase());
                  return (
                    <div
                      key={issue.id}
                      className={`p-3 rounded-lg border text-sm ${
                        severe
                          ? "bg-[var(--danger-bg)] border-red-400/50 text-[var(--danger-text)]"
                          : "bg-[var(--surface-2)] border-[var(--border)]"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="font-bold flex items-center gap-1.5">
                          {severe && <AlertTriangle className="w-4 h-4 shrink-0" />}
                          <span>
                            {issue.severity.toUpperCase()} · {issue.location}
                          </span>
                        </div>
                        {!!issue.chapter_id && onEditChapter && (
                          <button
                            type="button"
                            className="btn btn-outline btn-sm"
                            disabled={disabled}
                            onClick={() => onEditChapter(issue.chapter_id - 1)}
                          >
                            Sửa chương {issue.chapter_id}
                          </button>
                        )}
                      </div>
                      <p className="my-1.5">{issue.description}</p>
                      {issue.evidence && (
                        <blockquote className="m-0 my-1.5 pl-3 border-l-2 border-current opacity-85 text-xs">
                          {issue.evidence}
                        </blockquote>
                      )}
                      <div className="text-xs font-medium">
                        Đề xuất sửa: {issue.required_action}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <details className="asf-card p-3">
            <summary className="cursor-pointer font-semibold text-sm">
              So trùng trong kho truyện ({r.matches.length})
            </summary>
            <div className="mt-2 flex flex-col gap-2 text-xs">
              {!r.matches.length && (
                <p className="text-[var(--text-muted)] m-0">Chưa có truyện khác để đối chiếu.</p>
              )}
              {r.matches.map((m) => (
                <div
                  key={m.story_id}
                  className="p-2.5 rounded bg-[var(--surface-2)] border border-[var(--border)]"
                >
                  <strong>
                    {m.title} · v{m.version}
                  </strong>{" "}
                  ·{" "}
                  <StatusBadge
                    status={
                      m.decision === "reject"
                        ? "FAILED"
                        : m.decision === "review"
                          ? "NEEDS_REVIEW"
                          : "COMPLETED"
                    }
                    label={
                      m.sha256
                        ? "Trùng SHA-256"
                        : m.normalized
                          ? "Trùng sau chuẩn hóa"
                          : m.decision === "reject"
                            ? "Trùng cao"
                            : m.decision === "review"
                              ? "Cần đối chiếu"
                              : "Khác biệt"
                    }
                  />
                  <div className="text-[var(--text-muted)] mt-1">
                    N-gram: {(100 * m.ngram).toFixed(1)}% · SimHash: {m.simhash_distance}/64 ·{" "}
                    {m.plot.length}/6 phần cốt truyện trùng
                  </div>
                </div>
              ))}
            </div>
          </details>
        </>
      ) : (
        <EmptyState
          title="Chưa có báo cáo kiểm duyệt"
          description="Nhấn “Kiểm tra lại” để chạy Quality Engine cho phiên bản kịch bản hiện tại."
        />
      )}

      <details className="asf-card p-3">
        <summary className="cursor-pointer font-semibold text-sm">
          Lịch sử viết lại ({data.history.length}/2)
        </summary>
        <div className="mt-2 flex flex-col gap-1.5 text-xs">
          {!data.history.length && (
            <p className="text-[var(--text-muted)] m-0">Chưa có vòng viết lại tự động nào.</p>
          )}
          {data.history.map((h) => (
            <div key={h.round}>
              Vòng {h.round} · Chương {h.details.chapter} · v{h.before_version} → v{h.after_version}
            </div>
          ))}
        </div>
      </details>
    </section>
  );
}

export function QualityDashboardPage({
  stories,
  selectedStoryId,
  onSelectStory,
  onEditStory,
  onNotify,
}: {
  stories: StoryRow[];
  selectedStoryId: string;
  onSelectStory: (id: string) => void;
  onEditStory: (storyId: string) => void;
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [storyId, setStoryId] = useState(selectedStoryId || stories[0]?.id || "");
  const [detail, setDetail] = useState<StoryDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (selectedStoryId) setStoryId(selectedStoryId);
    else if (!storyId && stories.length) setStoryId(stories[0].id);
  }, [selectedStoryId, stories]);

  async function loadDetail(sid: string) {
    if (!sid) {
      setDetail(null);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const d = await apiRequest<StoryDetail>(`/stories/${sid}`);
      setDetail(d);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (storyId) void loadDetail(storyId);
  }, [storyId]);

  async function runReview(rewrite: boolean) {
    if (!detail) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/stories/${detail.id}/quality`, {
        method: "POST",
        body: { script_version: detail.version, rewrite },
      });
      await loadDetail(detail.id);
      onNotify("success", rewrite ? "Đã chạy tự sửa MOCK và kiểm tra lại." : "Đã kiểm tra chất lượng MOCK.");
    } catch (err) {
      const msg = String(err);
      setError(msg);
      onNotify("error", msg);
    } finally {
      setBusy(false);
    }
  }

  async function runApprove() {
    if (!detail) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest(`/stories/${detail.id}/approve`, {
        method: "POST",
        body: { script_version: detail.version },
      });
      await loadDetail(detail.id);
      onNotify("success", "Đã duyệt bản MOCK. Truyện đã sẵn sàng cho Phòng Audio.");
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
        eyebrow="E06 · QUALITY GATE"
        title="Kiểm duyệt chất lượng kịch bản"
        description="Đánh giá 8 tiêu chí chấm điểm, đối chiếu chống trùng lặp trong kho truyện, viết lại có giới hạn (tối đa 2 vòng) và phê duyệt theo phiên bản."
        actions={
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={!storyId || loading}
            onClick={() => void loadDetail(storyId)}
          >
            <RefreshCw className="w-4 h-4" />
            Làm mới
          </button>
        }
      />

      <div className="asf-card asf-card-pad mb-4 flex flex-wrap items-end gap-3">
        <label className="flex-1 min-w-[240px]">
          Chọn truyện kiểm duyệt
          <select
            value={storyId}
            onChange={(e) => {
              setStoryId(e.target.value);
              onSelectStory(e.target.value);
            }}
          >
            <option value="">-- Chọn truyện --</option>
            {stories.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title} (v{s.version || 0} · {s.genre})
              </option>
            ))}
          </select>
        </label>
        {detail && (
          <button
            type="button"
            className="btn btn-soft"
            onClick={() => onEditStory(detail.id)}
          >
            <ShieldCheck className="w-4 h-4" />
            Mở trình biên tập truyện
          </button>
        )}
      </div>

      {error && <ErrorState message={error} onRetry={() => void loadDetail(storyId)} />}

      {loading ? (
        <LoadingState rows={6} />
      ) : !detail ? (
        <div className="asf-card">
          <EmptyState
            title="Chưa có truyện được chọn"
            description="Hãy tạo truyện trong Sản xuất mới hoặc chọn một truyện ở danh sách phía trên."
          />
        </div>
      ) : detail.version < 1 ? (
        <div className="asf-card">
          <EmptyState
            title="Truyện chưa xuất phiên bản kịch bản"
            description="Đợi quá trình viết hoàn tất (script_version >= 1) để chạy Quality Gate."
          />
        </div>
      ) : (
        <QualityReportPanel
          detail={detail}
          disabled={busy}
          onReview={runReview}
          onApprove={runApprove}
          onEditChapter={() => onEditStory(detail.id)}
        />
      )}
    </div>
  );
}
