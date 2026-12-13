import { useMemo, useState } from "react";
import { Wallet, RefreshCw, AlertTriangle } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { AIProviderConfig, AIUsageRow, TTSUsageRow } from "../types/api";
import { formatDateTime, formatUsdCompact, formatUsdMicro } from "../utils/format";
import {
  EmptyState,
  ErrorState,
  MetricCard,
  ModeIndicator,
  PageHeader,
  StatusBadge,
} from "../components/ui";

export function CostBudgetPage({
  providers,
  aiUsage,
  ttsUsage,
  onRefresh,
  onNotify,
}: {
  providers: AIProviderConfig[];
  aiUsage: AIUsageRow[];
  ttsUsage: TTSUsageRow[];
  onRefresh: () => Promise<void>;
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [tab, setTab] = useState<"ai" | "tts">("ai");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const summary = useMemo(() => {
    const totalBudget = providers.reduce((s, p) => s + (p.budget || 0), 0);
    const totalCharged = providers.reduce((s, p) => s + (p.charged || 0), 0);
    const totalHeld = providers.reduce((s, p) => s + (p.held || 0), 0);
    const totalOverrun = providers.reduce((s, p) => s + (p.overrun || 0), 0);
    const totalUncertain = providers.reduce((s, p) => s + (p.uncertain || 0), 0);
    const unresolvedCount = providers.reduce((s, p) => s + (p.unresolved || 0), 0);
    const ttsSettled = ttsUsage.reduce((s, t) => s + (t.cost_microusd || 0), 0);
    const remaining = Math.max(0, totalBudget - totalCharged - totalHeld);
    return {
      totalBudget,
      totalCharged,
      totalHeld,
      totalOverrun,
      totalUncertain,
      unresolvedCount,
      ttsSettled,
      remaining,
    };
  }, [providers, ttsUsage]);

  async function reconcileAttempt(u: AIUsageRow) {
    const value = window.prompt(
      `Nhập chi phí thực tế (USD, tối đa 6 chữ số thập phân) từ hóa đơn ${u.provider} cho lượt ${u.attempt_id}:`,
    );
    if (!value?.trim()) return;
    if (!/^\d+(\.\d{1,6})?$/.test(value)) {
      setError("Chi phí phải là số USD không âm, dùng dấu chấm thập phân.");
      return;
    }
    if (!window.confirm(`Ghi nhận ${value} USD và giải phóng khoản đang giữ?`)) return;
    setBusy(true);
    setError("");
    try {
      await apiRequest("/usage/reconcile", {
        method: "POST",
        body: { attempt_id: u.attempt_id, cost_usd: value },
      });
      await onRefresh();
      onNotify("success", `Đã đối soát lượt ${u.attempt_id.slice(0, 8)}.`);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="E13 · COST & BUDGET LEDGER"
        title="Chi phí & Ngân sách sản xuất"
        description="Hiển thị trực tiếp từ sổ cái Backend (/api/v1/providers, /api/v1/usage, /api/v1/tts-usage). Frontend không tự tính lại ledger và không đổi UNKNOWN thành 0 USD."
        actions={
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={busy}
            onClick={() => void onRefresh()}
          >
            <RefreshCw className="w-4 h-4" />
            Làm mới sổ cái
          </button>
        }
      />

      {error && <ErrorState message={error} />}

      {summary.unresolvedCount > 0 && (
        <div role="alert" className="asf-alert asf-alert-warning flex items-center gap-2 mb-4 text-xs">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>
            Có <strong>{summary.unresolvedCount}</strong> lượt AI ở trạng thái UNKNOWN (chưa xác
            định chi phí), đang giữ <strong>{formatUsdMicro(summary.totalUncertain)}</strong>. Hãy
            đối soát hóa đơn trước khi giải phóng.
          </span>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 mb-5">
        <MetricCard
          label="Ngân sách AI cấp"
          value={formatUsdCompact(summary.totalBudget)}
          icon={<Wallet className="w-4 h-4" />}
        />
        <MetricCard
          label="AI đã xác nhận"
          value={formatUsdCompact(summary.totalCharged)}
          sub="Settled AI cost"
        />
        <MetricCard
          label="Đang giữ chỗ"
          value={formatUsdCompact(summary.totalHeld)}
          sub="Reserved hold"
          tone={summary.totalHeld > 0 ? "warning" : "default"}
        />
        <MetricCard
          label="TTS đã ghi nhận"
          value={formatUsdCompact(summary.ttsSettled)}
          sub={`${ttsUsage.length} lượt TTS`}
        />
        <MetricCard
          label="Ngân sách còn lại"
          value={formatUsdCompact(summary.remaining)}
          tone="success"
        />
        <MetricCard
          label="Vượt ngân sách"
          value={formatUsdCompact(summary.totalOverrun)}
          sub={summary.unresolvedCount ? `${summary.unresolvedCount} UNKNOWN` : "Không có overrun"}
          tone={summary.totalOverrun > 0 ? "danger" : "default"}
        />
      </div>

      <div className="asf-card asf-card-pad mb-5">
        <h2 className="text-sm font-bold m-0 mb-3">Phân bổ ngân sách theo AI Provider</h2>
        {!providers.length ? (
          <EmptyState
            title="Chưa cấu hình nhà cung cấp AI"
            description="Vào mục Nhà cung cấp AI để thiết lập hạn mức ngân sách."
          />
        ) : (
          <div className="table-scroll">
            <table className="asf-table">
              <thead>
                <tr>
                  <th>Provider</th>
                  <th>Trạng thái</th>
                  <th>Ngân sách (USD)</th>
                  <th>Đã xác nhận</th>
                  <th>Đang giữ</th>
                  <th>Overrun</th>
                  <th>Chưa xác định (UNKNOWN)</th>
                </tr>
              </thead>
              <tbody>
                {providers.map((p) => (
                  <tr key={p.id}>
                    <td className="font-semibold uppercase">{p.id}</td>
                    <td>
                      <StatusBadge
                        status={p.enabled ? "COMPLETED" : "PAUSED"}
                        label={p.enabled ? "Đang bật" : "Đã tắt"}
                      />
                    </td>
                    <td>{formatUsdMicro(p.budget)}</td>
                    <td>{formatUsdMicro(p.charged)}</td>
                    <td>{formatUsdMicro(p.held)}</td>
                    <td className={p.overrun > 0 ? "text-[var(--danger-text)] font-bold" : ""}>
                      {formatUsdMicro(p.overrun)}
                    </td>
                    <td>
                      {p.unresolved > 0
                        ? `${p.unresolved} lượt (${formatUsdMicro(p.uncertain)})`
                        : "0"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="asf-card asf-card-pad">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div className="asf-tabs">
            <button
              type="button"
              className="asf-tab"
              aria-pressed={tab === "ai"}
              onClick={() => setTab("ai")}
            >
              Sổ cái AI ({aiUsage.length})
            </button>
            <button
              type="button"
              className="asf-tab"
              aria-pressed={tab === "tts"}
              onClick={() => setTab("tts")}
            >
              Sổ cái TTS ({ttsUsage.length})
            </button>
          </div>
        </div>

        {tab === "ai" ? (
          !aiUsage.length ? (
            <EmptyState title="Chưa có giao dịch AI" />
          ) : (
            <div className="table-scroll">
              <table className="asf-table">
                <thead>
                  <tr>
                    <th>Thời gian</th>
                    <th>Tác vụ</th>
                    <th>Provider / Model</th>
                    <th>Trạng thái</th>
                    <th>Tokens (Vào/Ra)</th>
                    <th>Settled Cost</th>
                    <th>Reserved</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {aiUsage.map((u) => (
                    <tr key={u.id}>
                      <td className="text-xs">{formatDateTime(u.created_at)}</td>
                      <td>{u.task}</td>
                      <td>
                        {u.provider} / {u.model}
                      </td>
                      <td>
                        <StatusBadge status={u.status.startsWith("unknown") ? "WAITING_RETRY" : u.status} label={u.status} />
                      </td>
                      <td className="text-xs">
                        {u.input_tokens ?? "—"} / {u.output_tokens ?? "—"}
                      </td>
                      <td className="mono text-xs">{formatUsdMicro(u.cost_microusd)}</td>
                      <td className="mono text-xs">{formatUsdMicro(u.reserved)}</td>
                      <td>
                        {u.status.startsWith("unknown") && (
                          <button
                            type="button"
                            className="btn btn-outline btn-sm"
                            disabled={busy}
                            onClick={() => void reconcileAttempt(u)}
                          >
                            Đối soát
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : !ttsUsage.length ? (
          <EmptyState title="Chưa có giao dịch TTS" />
        ) : (
          <div className="table-scroll">
            <table className="asf-table">
              <thead>
                <tr>
                  <th>Thời gian</th>
                  <th>Provider / Model</th>
                  <th>Giọng</th>
                  <th>Chế độ</th>
                  <th>Ký tự</th>
                  <th>Chi phí</th>
                  <th>Trạng thái</th>
                </tr>
              </thead>
              <tbody>
                {ttsUsage.map((t) => (
                  <tr key={t.id}>
                    <td className="text-xs">{formatDateTime(t.created_at)}</td>
                    <td>
                      {t.provider} / {t.model}
                    </td>
                    <td className="mono text-xs">{t.voice_id}</td>
                    <td>
                      <ModeIndicator simulation={t.mode === "MOCK" || Boolean(t.simulation)} mode={t.mode} />
                    </td>
                    <td>{(t.characters ?? t.char_count ?? 0).toLocaleString("vi-VN")}</td>
                    <td className="mono text-xs">
                      {t.mode === "MOCK" || t.simulation ? "0 USD (MOCK)" : formatUsdMicro(t.cost_microusd)}
                    </td>
                    <td>
                      <StatusBadge status={t.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
