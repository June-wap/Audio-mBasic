import { useEffect, useState, type FormEvent } from "react";
import { ShieldCheck, Route as Signpost, Boxes, History, Play } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { AIModel, AIUsageRow, ProvidersSnapshot } from "../types/api";
import { ErrorState, ModeIndicator, PageHeader } from "../components/ui";

const PROVIDER_NAMES: Record<string, string> = {
  mock: "MOCK nội bộ",
  openai: "OpenAI",
  gemini: "Google Gemini",
};

const money = (n: number) => (n / 1e6).toFixed(6);
const modelLabel = (m: AIModel) => `${PROVIDER_NAMES[m.provider] || m.provider} / ${m.name}`;

function readFields(e: FormEvent<HTMLFormElement>): Record<string, string> {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
}

export function ProvidersPage({
  onNotify,
  zeroApiCostMode = false,
  onOpenAccountLocal,
}: {
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
  zeroApiCostMode?: boolean;
  onOpenAccountLocal?: () => void;
}) {
  const [kind, setKind] = useState("mock");
  const [settings, setSettings] = useState<ProvidersSnapshot>({
    providers: [],
    models: [],
    routes: [],
  });
  const [history, setHistory] = useState<AIUsageRow[]>([]);
  const [choices, setChoices] = useState<string[]>([]);
  const [modelName, setModelName] = useState("");
  const [task, setTask] = useState("");
  const [runTask, setRunTask] = useState("");
  const [primary, setPrimary] = useState("");
  const [fallback, setFallback] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const [sample, setSample] = useState("");
  const [busy, setBusy] = useState(false);

  const { models, routes, providers } = settings;
  const cfg = providers.find((p) => p.id === kind);
  const isMock = kind === "mock";
  const available = models.filter((m) => m.provider === kind);
  const current = available.find((m) => m.name === modelName);
  const route = routes.find((r) => r.task === runTask);
  const selected = [route?.primary_model, route?.fallback_model]
    .map((id) => models.find((m) => m.id === id))
    .filter((m): m is AIModel => Boolean(m));
  const isLiveRoute = selected.some((m) => m.provider !== "mock");
  const mainModel = models.find((m) => m.id === primary);

  async function refresh() {
    const [state, rows] = await Promise.all([
      apiRequest<ProvidersSnapshot>("/providers"),
      apiRequest<AIUsageRow[]>("/usage"),
    ]);
    setSettings(state);
    setHistory(rows);
  }

  useEffect(() => {
    refresh().catch((e) => setError(String(e)));
  }, []);

  async function perform(fn: () => Promise<string>, reload = true) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const msg = await fn();
      setMessage(msg);
    } catch (e) {
      const msg = String(e);
      setError(msg);
      onNotify("error", msg);
    } finally {
      if (reload) {
        try {
          await refresh();
        } catch (e) {
          setError(String(e));
        }
      }
      setBusy(false);
    }
  }

  function saveProvider(e: FormEvent<HTMLFormElement>) {
    const data = readFields(e);
    if (!isMock) {
      const el = e.currentTarget.elements.namedItem("api_key") as HTMLInputElement | null;
      if (el) el.value = "";
    }
    if (
      data.api_key &&
      cfg?.has_key &&
      !window.confirm(
        `Thay khóa đã lưu cho ${PROVIDER_NAMES[kind]}? Khóa cũ trên máy sẽ bị ghi đè.`,
      )
    ) {
      return;
    }
    void perform(async () => {
      await apiRequest("/providers", {
        method: "POST",
        body: {
          kind,
          api_key: data.api_key || null,
          enabled: Boolean(data.enabled),
          timeout: Number(data.timeout),
          rpm: Number(data.rpm),
          budget: data.budget || 0,
        },
      });
      setChoices([]);
      return `Đã lưu cấu hình ${PROVIDER_NAMES[kind]}`;
    });
  }

  function removeKey() {
    if (
      !window.confirm(
        `Tắt ${PROVIDER_NAMES[kind]} và xóa khóa khỏi Windows Credential Manager? Bạn cần nhập lại khóa để bật LIVE. Thao tác này không thu hồi khóa tại nhà cung cấp.`,
      )
    ) {
      return;
    }
    void perform(async () => {
      await apiRequest("/providers/delete-key", {
        method: "POST",
        body: { provider: kind, approved: true },
      });
      setChoices([]);
      return "Đã tắt nhà cung cấp và xóa khóa trên máy.";
    });
  }

  function testConnection() {
    if (
      !isMock &&
      !window.confirm(
        `Cho phép gửi khóa đến ${PROVIDER_NAMES[kind]} để lấy danh sách model? Không gửi nội dung truyện.`,
      )
    ) {
      return;
    }
    void perform(async () => {
      const res = await apiRequest<{ models: string[] }>("/providers/test", {
        method: "POST",
        body: { provider: kind, approved: !isMock },
      });
      setChoices(res.models);
      return isMock
        ? "MOCK sẵn sàng trên máy."
        : `Đã kết nối. Tìm thấy ${res.models.length} model. Hãy kiểm tra khả năng sinh văn bản và đơn giá trước khi dùng.`;
    });
  }

  function saveModel(e: FormEvent<HTMLFormElement>) {
    const data = readFields(e);
    void perform(async () => {
      const res = await apiRequest<{ id: string }>("/models", {
        method: "POST",
        body: {
          provider: kind,
          name: modelName,
          input_price: data.input_price || 0,
          output_price: data.output_price || 0,
        },
      });
      setPrimary(res.id);
      setFallback("");
      return "Đã lưu model. Chọn tác vụ để thiết lập tuyến.";
    });
  }

  function saveRoute(e: FormEvent<HTMLFormElement>) {
    const data = readFields(e);
    void perform(async () => {
      await apiRequest("/routes", {
        method: "POST",
        body: {
          task,
          primary_model: primary,
          fallback_model: fallback || null,
          allow_fallback: Boolean(data.consent),
        },
      });
      setRunTask(task);
      return `Đã lưu tuyến ${task}`;
    });
  }

  function runTest(e: FormEvent<HTMLFormElement>) {
    const data = readFields(e);
    const smoke = isLiveRoute && Boolean(sample);
    const targets = smoke ? selected.slice(0, 1) : selected;
    if (
      isLiveRoute &&
      !window.confirm(
        `LIVE có thể tính phí. Cho phép gửi nội dung tới ${targets
          .map(modelLabel)
          .join(", ")} theo tuyến ${runTask}${
          smoke
            ? "? Chỉ gửi một lần, tối đa 64 token đầu ra, không dự phòng."
            : "? Có thể thử lại tối đa 3 lần mỗi model."
        }`,
      )
    ) {
      return;
    }
    setResult("");
    void perform(async () => {
      const res = await apiRequest<{ simulation?: boolean }>("/generate", {
        method: "POST",
        body: {
          task: runTask,
          prompt: data.prompt,
          max_tokens: Number(data.limit),
          approved_models: isLiveRoute ? targets.map((m) => m.id) : [],
          single_attempt: smoke || !isLiveRoute,
          mock_scenario: isLiveRoute ? "success" : data.scenario || "success",
          output_schema: data.json ? JSON.parse(data.json) : null,
        },
      });
      setResult(JSON.stringify(res, null, 2));
      return `Đã nhận kết quả ${res.simulation ? "MOCK" : "LIVE"}`;
    });
  }

  return (
    <div className="gateway">
      <PageHeader
        eyebrow="E11 · AI PROVIDER MANAGER (PHASE 2 GATEWAY)"
        title="Nhà cung cấp AI"
        description="Cấu hình OpenAI, Google Gemini và MOCK nội bộ. Khóa API được lưu an toàn trong Windows Credential Manager, không hiển thị lại và không lưu ở trình duyệt."
        actions={
          onOpenAccountLocal && (
            <button
              type="button"
              className="btn btn-soft btn-sm"
              onClick={onOpenAccountLocal}
            >
              Mở Tài khoản ChatGPT &amp; Local AI (V1.2)
            </button>
          )
        }
      />

      {zeroApiCostMode && (
        <div className="asf-alert asf-alert-info my-3 text-xs">
          <strong>Chế độ không phát sinh phí API ($0 API) đang bật:</strong> Hệ thống ưu tiên Tài khoản ChatGPT (OAuth) &amp; Local AI (Ollama/Piper/F5-TTS) và <strong>không tự động fallback sang API trả phí</strong>.
        </div>
      )}

      {error && <ErrorState message={error} />}
      {message && (
        <div className="asf-alert asf-alert-success my-3" aria-live="polite">
          {message}
        </div>
      )}

      {providers
        .filter((p) => p.exposure || p.unresolved)
        .map((p) => (
          <div role="alert" key={p.id} className="asf-alert my-3">
            <strong>{PROVIDER_NAMES[p.id] || p.id}</strong>
            {p.overrun > 0 ? (
              <p className="m-0 mt-1">
                Đã vượt ngân sách {money(p.overrun)} USD. Đã chặn lượt gửi mới.
              </p>
            ) : p.exposure > 0 ? (
              <p className="m-0 mt-1">
                Tổng chi phí và tiền giữ vượt hạn mức {money(p.exposure)} USD. Đã chặn lượt gửi
                mới.
              </p>
            ) : null}
            {p.unresolved > 0 && (
              <p className="m-0 mt-1">
                {p.unresolved} lượt chưa đối soát, đang giữ {money(p.uncertain)} USD. Kiểm tra hóa
                đơn trước khi giải phóng.
              </p>
            )}
          </div>
        ))}

      <fieldset disabled={busy} className="border-0 p-0 m-0 grid grid-cols-1 lg:grid-cols-2 gap-4 mb-5">
        <article className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[var(--accent)]" />
            Kết nối &amp; ngân sách
          </h2>
          <div className="asf-tabs">
            {Object.entries(PROVIDER_NAMES).map(([id, name]) => (
              <button
                key={id}
                type="button"
                className="asf-tab"
                aria-pressed={id === kind}
                onClick={() => {
                  setKind(id);
                  setModelName("");
                  setChoices([]);
                  setError("");
                  setMessage("");
                }}
              >
                {name}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2 text-xs">
            <ModeIndicator simulation={isMock} />
            <span>{cfg?.enabled ? "Đang bật" : cfg ? "Đã tắt" : "Chưa cấu hình"}</span>
          </div>
          <form
            key={kind + JSON.stringify(cfg)}
            onSubmit={saveProvider}
            autoComplete="off"
            className="flex flex-col gap-3"
          >
            {!isMock && (
              <>
                <label>
                  API Key · {cfg?.has_key ? "đã lưu, bỏ trống để giữ" : "chưa lưu"}
                  <input
                    name="api_key"
                    type="password"
                    autoComplete="new-password"
                    minLength={8}
                    maxLength={1000}
                  />
                </label>
                <small className="text-xs text-[var(--text-muted)]">
                  Khóa được chuyển đến backend cục bộ để lưu trong Windows Credential Manager.
                </small>
                <label>
                  Ngân sách tích lũy (USD)
                  <input
                    required
                    type="number"
                    name="budget"
                    min={0}
                    step="0.000001"
                    defaultValue={money(cfg?.budget || 0)}
                  />
                </label>
                <small className="text-xs text-[var(--text-muted)]">
                  Đã ghi nhận {money(cfg?.charged || 0)} USD · Đang giữ {money(cfg?.held || 0)}{" "}
                  USD. Đặt 0 để chặn sinh nội dung.
                </small>
              </>
            )}
            <div className="grid grid-cols-2 gap-3">
              <label>
                Timeout (giây)
                <input
                  name="timeout"
                  type="number"
                  min={1}
                  max={180}
                  defaultValue={cfg?.timeout || 30}
                  required
                />
              </label>
              <label>
                Lượt sinh / phút
                <input
                  name="rpm"
                  type="number"
                  min={1}
                  max={10000}
                  defaultValue={cfg?.rpm || 20}
                  required
                />
              </label>
            </div>
            <label className="!flex items-center gap-2">
              <input name="enabled" type="checkbox" defaultChecked={Boolean(cfg?.enabled)} />
              <span>
                {isMock
                  ? "Bật mô phỏng"
                  : `Cho phép sử dụng ${PROVIDER_NAMES[kind]} ở chế độ LIVE`}
              </span>
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="submit" className="btn btn-primary">
                Lưu cấu hình
              </button>
              {Boolean(cfg?.has_key) && (
                <button type="button" className="btn btn-danger" onClick={removeKey}>
                  Xóa khóa
                </button>
              )}
              <button
                type="button"
                className="btn btn-outline"
                disabled={!cfg?.enabled}
                onClick={testConnection}
              >
                Kiểm tra kết nối
              </button>
            </div>
          </form>
        </article>

        <article className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <Boxes className="w-4 h-4 text-[var(--accent)]" />
            Model · {PROVIDER_NAMES[kind]}
          </h2>
          <p className="text-xs text-[var(--text-muted)] m-0">
            {isMock
              ? "Đặt tên tùy chọn cho model mô phỏng. Chi phí luôn bằng 0."
              : "Chọn từ kết quả kiểm tra kết nối hoặc nhập ID chính xác. Đơn giá do bạn cung cấp."}
          </p>
          <form onSubmit={saveModel} className="flex flex-col gap-3">
            <label>
              ID model
              <input
                required
                list="available-models"
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                pattern="[a-zA-Z0-9][a-zA-Z0-9_.\-]{0,119}"
              />
            </label>
            <datalist id="available-models">
              {Array.from(new Set([...choices, ...available.map((m) => m.name)])).map((n) => (
                <option key={n} value={n} />
              ))}
            </datalist>
            {!isMock && (
              <div className="grid grid-cols-2 gap-3" key={kind + (current?.id || "")}>
                <label>
                  Đầu vào (USD / 1M token)
                  <input
                    type="number"
                    min="0.000001"
                    step="0.000001"
                    required
                    name="input_price"
                    defaultValue={current ? money(current.input_price) : ""}
                  />
                </label>
                <label>
                  Đầu ra (USD / 1M token)
                  <input
                    type="number"
                    min="0.000001"
                    step="0.000001"
                    required
                    name="output_price"
                    defaultValue={current ? money(current.output_price) : ""}
                  />
                </label>
              </div>
            )}
            <div>
              <button type="submit" disabled={!cfg} className="btn btn-primary">
                Lưu model
              </button>
            </div>
          </form>
          <div className="asf-tabs">
            {available.map((m) => (
              <button key={m.id} type="button" className="asf-tab" onClick={() => setModelName(m.name)}>
                {m.name}
              </button>
            ))}
          </div>
          {!cfg && (
            <small className="text-xs text-[var(--text-muted)]">
              Lưu cấu hình trước khi thêm model.
            </small>
          )}
        </article>

        <article className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <Signpost className="w-4 h-4 text-[var(--accent)]" />
            Định tuyến theo tác vụ
          </h2>
          <div className="asf-tabs">
            {routes.map((r) => (
              <button
                key={r.task}
                type="button"
                className="asf-tab"
                onClick={() => {
                  setTask(r.task);
                  setPrimary(r.primary_model);
                  setFallback(r.fallback_model || "");
                  setRunTask(r.task);
                }}
              >
                {r.task}
              </button>
            ))}
          </div>
          <form onSubmit={saveRoute} className="flex flex-col gap-3">
            <label>
              Mã tác vụ
              <input
                required
                value={task}
                onChange={(e) => setTask(e.target.value)}
                placeholder="VD: P01"
              />
            </label>
            <label>
              Model chính
              <select
                required
                value={primary}
                onChange={(e) => {
                  setPrimary(e.target.value);
                  setFallback("");
                }}
              >
                <option value="">Chọn model</option>
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {modelLabel(m)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Model dự phòng
              <select
                value={fallback}
                disabled={!mainModel || mainModel.provider === "mock"}
                onChange={(e) => setFallback(e.target.value)}
              >
                <option value="">Không chuyển</option>
                {models
                  .filter((m) => m.id !== primary && m.provider !== "mock")
                  .map((m) => (
                    <option key={m.id} value={m.id}>
                      {modelLabel(m)}
                    </option>
                  ))}
              </select>
            </label>
            {fallback && (
              <label className="!flex items-center gap-2" key={task + primary + fallback}>
                <input required name="consent" type="checkbox" />
                <span>Cho phép gửi cùng nội dung đến model dự phòng sau lỗi 429 hoặc 5xx.</span>
              </label>
            )}
            <div>
              <button type="submit" className="btn btn-primary">
                Lưu tuyến
              </button>
            </div>
          </form>
        </article>

        <article className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <Play className="w-4 h-4 text-[var(--accent)]" />
            Chạy thử thủ công &amp; LIVE Smoke Test
          </h2>
          <form
            onSubmit={runTest}
            key={runTask + sample + String(isLiveRoute)}
            className="flex flex-col gap-3"
          >
            <label>
              Tuyến đã lưu
              <select
                value={runTask}
                required
                onChange={(e) => {
                  setRunTask(e.target.value);
                  setSample("");
                  setResult("");
                }}
              >
                <option value="">Chọn tác vụ</option>
                {routes.map((r) => (
                  <option key={r.task} value={r.task}>
                    {r.task}
                  </option>
                ))}
              </select>
            </label>
            {route && (
              <div className="flex items-center gap-2 text-xs">
                <ModeIndicator simulation={!isLiveRoute} />
                <span>{selected.map(modelLabel).join(", ")}</span>
              </div>
            )}
            {isLiveRoute ? (
              <label>
                Mẫu thử LIVE
                <select
                  value={sample}
                  onChange={(e) => {
                    setSample(e.target.value);
                    setResult("");
                  }}
                >
                  <option value="">Tùy chỉnh theo tuyến</option>
                  <option value="text">Văn bản ngắn · một lượt</option>
                  <option value="json">JSON ngắn · một lượt</option>
                </select>
              </label>
            ) : (
              <label>
                Kịch bản MOCK
                <select name="scenario">
                  <option value="success">Thành công</option>
                  <option value="schema_error">Sai schema</option>
                  <option value="timeout">Quá thời gian chờ</option>
                  <option value="rate_limit">Giới hạn tốc độ</option>
                  <option value="incomplete">Phản hồi chưa hoàn chỉnh</option>
                </select>
              </label>
            )}
            <label>
              Nội dung thử
              <textarea
                required
                name="prompt"
                readOnly={isLiveRoute && Boolean(sample)}
                defaultValue={
                  isLiveRoute && sample
                    ? sample === "text"
                      ? "Chỉ trả lời OK."
                      : "Trả về đối tượng JSON với ok bằng true."
                    : ""
                }
                maxLength={50000}
                placeholder="Không nhập khóa hoặc dữ liệu bí mật"
              />
            </label>
            <label>
              Giới hạn token đầu ra
              <input
                type="number"
                name="limit"
                min={16}
                max={32768}
                readOnly={isLiveRoute && Boolean(sample)}
                defaultValue={isLiveRoute && sample ? 64 : 512}
                required
              />
            </label>
            <label>
              JSON Schema nội tuyến (tùy chọn)
              <textarea
                name="json"
                readOnly={isLiveRoute && Boolean(sample)}
                defaultValue={
                  isLiveRoute && sample === "json"
                    ? JSON.stringify({
                        type: "object",
                        properties: { ok: { type: "boolean" } },
                        required: ["ok"],
                        additionalProperties: false,
                      })
                    : ""
                }
                placeholder='{"type":"object"}'
              />
            </label>
            <div>
              <button type="submit" className="btn btn-primary" disabled={!route}>
                {isLiveRoute ? "Xác nhận gửi LIVE" : "Chạy MOCK"}
              </button>
            </div>
          </form>
          {result && <pre className="asf-pre">{result}</pre>}
        </article>
      </fieldset>

      <article className="asf-card asf-card-pad ledger">
        <div className="flex items-center justify-between gap-2 mb-2">
          <h2 className="text-base font-bold m-0 flex items-center gap-2">
            <History className="w-4 h-4 text-[var(--accent)]" />
            Lịch sử sử dụng AI Gateway
          </h2>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={busy}
            onClick={() => void perform(async () => "Đã cập nhật")}
          >
            Làm mới
          </button>
        </div>
        <div className="table-scroll">
          <table className="asf-table">
            <thead>
              <tr>
                <th>Thời điểm</th>
                <th>Tác vụ</th>
                <th>Nhà cung cấp / Model</th>
                <th>Trạng thái</th>
                <th>Vào / Ra</th>
                <th>Chi phí USD</th>
                <th>Dự trù ban đầu</th>
                <th>Đang giữ</th>
              </tr>
            </thead>
            <tbody>
              {history.map((u) => (
                <tr key={u.id}>
                  <td>{new Date(u.created_at * 1000).toLocaleString("vi-VN")}</td>
                  <td>{u.task}</td>
                  <td>
                    {u.provider} / {u.model}
                  </td>
                  <td>
                    {u.status}
                    {Boolean(u.reservation_excess) && (
                      <div className="text-xs text-[var(--warning-text)]">
                        Vượt dự trù {money(u.reservation_excess || 0)} USD
                      </div>
                    )}
                    {Boolean(u.budget_excess) && (
                      <div className="text-xs text-[var(--danger-text)]">
                        Vượt ngân sách {money(u.budget_excess || 0)} USD
                      </div>
                    )}
                  </td>
                  <td>
                    {u.input_tokens ?? "–"} / {u.output_tokens ?? "–"}
                  </td>
                  <td>{u.cost_microusd === null ? "UNKNOWN" : money(u.cost_microusd)}</td>
                  <td>{u.initial_hold === null ? "–" : money(u.initial_hold)}</td>
                  <td>
                    {money(u.reserved)}
                    {u.status.startsWith("unknown") && (
                      <button
                        type="button"
                        className="btn btn-outline btn-sm ml-2"
                        disabled={busy}
                        onClick={() => {
                          const value = window.prompt(
                            `Sau khi kiểm tra hóa đơn ${u.provider}, nhập chi phí thực tế bằng USD cho lượt ${u.attempt_id} (tối đa 6 chữ số thập phân).`,
                          );
                          if (!value?.trim()) return;
                          if (!/^\d+(\.\d{1,6})?$/.test(value)) {
                            setError("Chi phí phải là số USD không âm, dùng dấu chấm thập phân.");
                            return;
                          }
                          if (
                            window.confirm(
                              `Ghi nhận ${value} USD và giải phóng khoản đang giữ?`,
                            )
                          ) {
                            void perform(async () => {
                              await apiRequest("/usage/reconcile", {
                                method: "POST",
                                body: { attempt_id: u.attempt_id, cost_usd: value },
                              });
                              return "Đã đối soát";
                            });
                          }
                        }}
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
        {!history.length && (
          <p className="text-xs text-[var(--text-muted)] mt-3 mb-0">Chưa có lượt sử dụng.</p>
        )}
      </article>
    </div>
  );
}
