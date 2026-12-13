import { useEffect, useState, type FormEvent } from "react";
import {
  ShieldCheck,
  Route as Signpost,
  Boxes,
  History,
  Play,
} from "lucide-react";
import "./providers.css";

type Api = (path: string, data?: object) => Promise<any>;
type Model = {
  id: string;
  name: string;
  provider: string;
  input_price: number;
  output_price: number;
};
type Route = {
  task: string;
  primary_model: string;
  fallback_model: string | null;
};
type Config = {
  charged: number;
  held: number;
  overrun: number;
  exposure: number;
  unresolved: number;
  uncertain: number;
  id: string;
  budget: number;
  timeout: number;
  enabled: number;
  rpm: number;
  has_key: number;
  spent: number;
};
type Usage = {
  reservation_excess: number | null;
  budget_excess: number | null;
  initial_hold: number | null;
  attempt_id: string;
  id: number;
  provider: string;
  model: string;
  task: string;
  status: string;
  input_tokens: number | null;
  output_tokens: number | null;
  cost_microusd: number | null;
  reserved: number;
  created_at: number;
};
const names: Record<string, string> = {
  mock: "MOCK nội bộ",
  openai: "OpenAI",
  gemini: "Google Gemini",
};
const money = (n: number) => (n / 1e6).toFixed(6);
const label = (m: Model) => names[m.provider] + " / " + m.name;
function fields(e: FormEvent<HTMLFormElement>) {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as Record<
    string,
    string
  >;
}

export default function Providers({ api }: { api: Api }) {
  const [kind, choose] = useState("mock");
  const [settings, load] = useState<{
    providers: Config[];
    models: Model[];
    routes: Route[];
  }>({ providers: [], models: [], routes: [] });
  const [history, logs] = useState<Usage[]>([]);
  const [choices, list] = useState<string[]>([]);
  const [modelName, pick] = useState("");
  const [task, edit] = useState("");
  const [runTask, select] = useState("");
  const [primary, setPrimary] = useState("");
  const [fallback, setFallback] = useState("");
  const [message, notice] = useState("");
  const [error, warn] = useState("");
  const [result, output] = useState("");
  const [sample, setSample] = useState("");
  const [busy, lock] = useState(false);
  const { models, routes, providers } = settings;
  const cfg = providers.find((p) => p.id === kind);
  const mock = kind === "mock";
  const available = models.filter((m) => m.provider === kind);
  const current = available.find((m) => m.name === modelName);
  const route = routes.find((r) => r.task === runTask);
  const selected = [route?.primary_model, route?.fallback_model]
    .map((id) => models.find((m) => m.id === id))
    .filter((m): m is Model => !!m);
  const live = selected.some((m) => m.provider !== "mock");
  const main = models.find((m) => m.id === primary);
  async function refresh() {
    const [state, rows] = await Promise.all([api("/providers"), api("/usage")]);
    load(state);
    logs(rows);
  }
  useEffect(() => {
    refresh().catch((e) => warn(String(e)));
  }, []);
  async function perform(fn: () => Promise<string>, reload = true) {
    lock(true);
    warn("");
    notice("");
    try {
      notice(await fn());
    } catch (e) {
      warn(String(e));
    } finally {
      if (reload)
        try {
          await refresh();
        } catch (e) {
          warn(String(e));
        }
      lock(false);
    }
  }
  function save(e: FormEvent<HTMLFormElement>) {
    const data = fields(e);
    if (!mock)
      (
        e.currentTarget.elements.namedItem("api_key") as HTMLInputElement
      ).value = "";
    if (
      data.api_key &&
      cfg?.has_key &&
      !confirm(
        "Thay khóa đã lưu cho " +
          names[kind] +
          "? Khóa cũ trên máy sẽ bị ghi đè.",
      )
    )
      return;
    perform(async () => {
      await api("/providers", {
        kind,
        api_key: data.api_key || null,
        enabled: !!data.enabled,
        timeout: Number(data.timeout),
        rpm: Number(data.rpm),
        budget: data.budget || 0,
      });
      list([]);
      return "Đã lưu cấu hình " + names[kind];
    });
  }
  function removeKey() {
    if (
      !confirm(
        "Tắt " +
          names[kind] +
          " và xóa khóa khỏi Windows Credential Manager? Bạn cần nhập lại khóa để bật LIVE. Thao tác này không thu hồi khóa tại nhà cung cấp.",
      )
    )
      return;
    perform(async () => {
      await api("/providers/delete-key", { provider: kind, approved: true });
      list([]);
      return "Đã tắt nhà cung cấp và xóa khóa trên máy.";
    });
  }
  function test() {
    if (
      !mock &&
      !confirm(
        "Cho phép gửi khóa đến " +
          names[kind] +
          " để lấy danh sách model? Không gửi nội dung truyện.",
      )
    )
      return;
    perform(async () => {
      const res = await api("/providers/test", {
        provider: kind,
        approved: !mock,
      });
      list(res.models);
      return mock
        ? "MOCK sẵn sàng trên máy."
        : "Đã kết nối. Tìm thấy " +
            res.models.length +
            " model. Hãy kiểm tra khả năng sinh văn bản và đơn giá trước khi dùng.";
    });
  }
  function saveModel(e: FormEvent<HTMLFormElement>) {
    const data = fields(e);
    perform(async () => {
      const res = await api("/models", {
        provider: kind,
        name: modelName,
        input_price: data.input_price || 0,
        output_price: data.output_price || 0,
      });
      setPrimary(res.id);
      setFallback("");
      return "Đã lưu model. Chọn tác vụ để thiết lập tuyến.";
    });
  }
  function saveRoute(e: FormEvent<HTMLFormElement>) {
    const data = fields(e);
    perform(async () => {
      await api("/routes", {
        task,
        primary_model: primary,
        fallback_model: fallback || null,
        allow_fallback: !!data.consent,
      });
      select(task);
      return "Đã lưu tuyến " + task;
    });
  }
  function run(e: FormEvent<HTMLFormElement>) {
    const data = fields(e);
    const smoke = live && !!sample;
    const targets = smoke ? selected.slice(0, 1) : selected;
    if (
      live &&
      !confirm(
        "LIVE có thể tính phí. Cho phép gửi nội dung tới " +
          targets.map(label).join(", ") +
          " theo tuyến " +
          runTask +
          (smoke
            ? "? Chỉ gửi một lần, tối đa 64 token đầu ra, không dự phòng."
            : "? Có thể thử lại tối đa 3 lần mỗi model."),
      )
    )
      return;
    output("");
    perform(async () => {
      const res = await api("/generate", {
        task: runTask,
        prompt: data.prompt,
        max_tokens: Number(data.limit),
        approved_models: live ? targets.map((m) => m.id) : [],
        single_attempt: smoke || !live,
        mock_scenario: live ? "success" : data.scenario || "success",
        output_schema: data.json ? JSON.parse(data.json) : null,
      });
      output(JSON.stringify(res, null, 2));
      return "Đã nhận kết quả " + (res.simulation ? "MOCK" : "LIVE");
    });
  }
  return (
    <main className="wrap gateway">
      <section className="hero">
        <small>PHASE 2　/　AI GATEWAY</small>
        <h1>Nhà cung cấp AI</h1>
        <p>
          Hàng đợi sản xuất luôn chạy MOCK. Chỉ gửi dữ liệu LIVE sau khi bạn xác
          nhận tại đây.
        </p>
      </section>
      <div className="feedback" aria-live="polite">
        {error ? <p role="alert">{error}</p> : message}
      </div>
      {providers
        .filter((p) => p.exposure || p.unresolved)
        .map((p) => (
          <div role="alert" key={p.id} className="p-3 mb-3">
            <strong>{names[p.id]}</strong>
            {p.overrun > 0 ? (
              <p>
                Đã vượt ngân sách {money(p.overrun)} USD. Đã chặn lượt gửi mới.
              </p>
            ) : p.exposure > 0 ? (
              <p>
                Tổng chi phí và tiền giữ vượt hạn mức {money(p.exposure)} USD.
                Đã chặn lượt gửi mới.
              </p>
            ) : null}
            {p.unresolved > 0 && (
              <p>
                {p.unresolved} lượt chưa đối soát, đang giữ {money(p.uncertain)}{" "}
                USD. Kiểm tra hóa đơn trước khi giải phóng.
              </p>
            )}
          </div>
        ))}
      <fieldset disabled={busy} className="panels">
        <article>
          <h2>
            <ShieldCheck />
            Kết nối & ngân sách
          </h2>
          <div className="tabs">
            {Object.entries(names).map(([id, name]) => (
              <button
                key={id}
                aria-pressed={id === kind}
                onClick={() => {
                  choose(id);
                  pick("");
                  list([]);
                  warn("");
                  notice("");
                }}
              >
                {name}
              </button>
            ))}
          </div>
          <p>
            <b className={mock ? "safe" : "live"}>{mock ? "MOCK" : "LIVE"}</b>{" "}
            {cfg?.enabled ? "Đang bật" : cfg ? "Đã tắt" : "Chưa cấu hình"}
          </p>
          <form
            key={kind + JSON.stringify(cfg)}
            onSubmit={save}
            autoComplete="off"
          >
            {!mock && (
              <>
                <label>
                  API Key ·{" "}
                  {cfg?.has_key ? "đã lưu, bỏ trống để giữ" : "chưa lưu"}
                  <input
                    name="api_key"
                    type="password"
                    autoComplete="new-password"
                    minLength={8}
                    maxLength={1000}
                  />
                </label>
                <small>
                  Khóa được chuyển đến backend cục bộ để lưu trong Windows
                  Credential Manager.
                </small>
                <label>
                  Ngân sách tích lũy (USD)
                  <input
                    required
                    type="number"
                    name="budget"
                    min="0"
                    step="0.000001"
                    defaultValue={money(cfg?.budget || 0)}
                  />
                </label>
                <small>
                  Đã ghi nhận {money(cfg?.charged || 0)} USD · Đang giữ{" "}
                  {money(cfg?.held || 0)} USD. Đặt 0 để chặn sinh nội dung. Dự
                  trù cục bộ không bảo đảm trần hóa đơn.
                </small>
              </>
            )}
            <div className="pair">
              <label>
                Timeout (giây)
                <input
                  name="timeout"
                  type="number"
                  min="1"
                  max="180"
                  defaultValue={cfg?.timeout || 30}
                  required
                />
              </label>
              <label>
                Lượt sinh / phút
                <input
                  name="rpm"
                  type="number"
                  min="1"
                  max="10000"
                  defaultValue={cfg?.rpm || 20}
                  required
                />
              </label>
            </div>
            <label>
              <input
                name="enabled"
                type="checkbox"
                defaultChecked={!!cfg?.enabled}
              />{" "}
              {mock
                ? "Bật mô phỏng"
                : "Cho phép sử dụng " + names[kind] + " ở chế độ LIVE"}
            </label>
            <div className="actions">
              <button className="primary">Lưu cấu hình</button>
              {!!cfg?.has_key && (
                <button
                  className="outlineBtn"
                  type="button"
                  onClick={removeKey}
                >
                  Xóa khóa
                </button>
              )}
              <button
                className="outlineBtn"
                type="button"
                disabled={!cfg?.enabled}
                onClick={test}
              >
                Kiểm tra kết nối
              </button>
            </div>
          </form>
        </article>
        <article>
          <h2>
            <Boxes />
            Model · {names[kind]}
          </h2>
          <p>
            {mock
              ? "Đặt tên tùy chọn cho model mô phỏng. Chi phí luôn bằng 0."
              : "Chọn từ kết quả kiểm tra kết nối hoặc nhập ID chính xác. Đơn giá do bạn cung cấp, dùng để ước tính chi phí."}
          </p>
          <form onSubmit={saveModel}>
            <label>
              ID model
              <input
                required
                list="available"
                value={modelName}
                onChange={(e) => pick(e.target.value)}
                pattern="[a-zA-Z0-9][a-zA-Z0-9_.\-]{0,119}"
              />
            </label>
            <datalist id="available">
              {Array.from(
                new Set([...choices, ...available.map((m) => m.name)]),
              ).map((n) => (
                <option key={n}>{n}</option>
              ))}
            </datalist>
            {!mock && (
              <div className="pair" key={kind + current?.id}>
                {(["input_price", "output_price"] as const).map((field, i) => (
                  <label key={field}>
                    {i ? "Đầu ra" : "Đầu vào"} (USD / 1M token)
                    <input
                      type="number"
                      min="0.000001"
                      step="0.000001"
                      required
                      name={field}
                      defaultValue={current ? money(current[field]) : ""}
                    />
                  </label>
                ))}
              </div>
            )}
            <button disabled={!cfg} className="primary">
              Lưu model
            </button>
          </form>
          <div className="tabs">
            {available.map((m) => (
              <button key={m.id} onClick={() => pick(m.name)}>
                {m.name}
              </button>
            ))}
          </div>
          {!cfg && <small>Lưu cấu hình trước khi thêm model.</small>}
        </article>
        <article>
          <h2>
            <Signpost />
            Định tuyến theo tác vụ
          </h2>
          <div className="tabs">
            {routes.map((r) => (
              <button
                key={r.task}
                onClick={() => {
                  edit(r.task);
                  setPrimary(r.primary_model);
                  setFallback(r.fallback_model || "");
                  select(r.task);
                }}
              >
                {r.task}
              </button>
            ))}
          </div>
          <form onSubmit={saveRoute}>
            <label>
              Mã tác vụ
              <input
                required
                value={task}
                onChange={(e) => edit(e.target.value)}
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
                    {label(m)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Model dự phòng
              <select
                value={fallback}
                disabled={!main || main.provider === "mock"}
                onChange={(e) => setFallback(e.target.value)}
              >
                <option value="">Không chuyển</option>
                {models
                  .filter((m) => m.id !== primary && m.provider !== "mock")
                  .map((m) => (
                    <option key={m.id} value={m.id}>
                      {label(m)}
                    </option>
                  ))}
              </select>
            </label>
            {fallback && (
              <label key={task + primary + fallback}>
                <input required name="consent" type="checkbox" /> Cho phép gửi
                cùng nội dung đến model dự phòng sau lỗi 429 hoặc 5xx.
              </label>
            )}
            <button className="primary">Lưu tuyến</button>
          </form>
        </article>
        <article>
          <h2>
            <Play />
            Chạy thử thủ công
          </h2>
          <form onSubmit={run} key={runTask + sample + String(live)}>
            <label>
              Tuyến đã lưu
              <select
                value={runTask}
                required
                onChange={(e) => {
                  select(e.target.value);
                  setSample("");
                  output("");
                }}
              >
                <option value="">Chọn tác vụ</option>
                {routes.map((r) => (
                  <option key={r.task}>{r.task}</option>
                ))}
              </select>
            </label>
            {route && (
              <p>
                <b className={live ? "live" : "safe"}>
                  {live ? "LIVE · Có thể tính phí" : "MOCK"}
                </b>{" "}
                {selected.map(label).join(", ")}
              </p>
            )}
            {live ? (
              <label>
                Mẫu thử LIVE
                <select
                  value={sample}
                  onChange={(e) => {
                    setSample(e.target.value);
                    output("");
                  }}
                >
                  <option value="">Tùy chỉnh theo tuyến</option>
                  <option value="text">Văn bản ngắn · một lượt</option>
                  <option value="json">JSON ngắn · một lượt</option>
                </select>
                {sample && (
                  <small>
                    Chỉ dùng {label(selected[0])}. Không thử lại hay chuyển dự
                    phòng. Cần xác nhận trước khi gửi.
                  </small>
                )}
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
                readOnly={live && !!sample}
                defaultValue={
                  live && sample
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
                min="16"
                max="32768"
                readOnly={live && !!sample}
                defaultValue={live && sample ? 64 : 512}
                required
              />
            </label>
            <label>
              JSON Schema nội tuyến (tùy chọn)
              <textarea
                name="json"
                readOnly={live && !!sample}
                defaultValue={
                  live && sample === "json"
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
            <button className="primary" disabled={!route}>
              {live ? "Xác nhận gửi LIVE" : "Chạy MOCK"}
            </button>
          </form>
          {result && <pre>{result}</pre>}
        </article>
      </fieldset>
      <article className="ledger">
        <h2>
          <History />
          Lịch sử sử dụng
          <button
            className="outlineBtn ml-auto"
            disabled={busy}
            onClick={() => perform(async () => "Đã cập nhật")}
          >
            Làm mới
          </button>
        </h2>
        <p>
          Chi phí ước tính theo token báo về. Lượt chưa rõ kết quả giữ ngân sách
          để đối soát. MOCK dùng số từ mô phỏng.
        </p>
        <div className="overflow-auto">
          <table>
            <thead>
              <tr>
                {[
                  "Thời điểm",
                  "Tác vụ",
                  "Nhà cung cấp / Model",
                  "Trạng thái",
                  "Vào / Ra",
                  "Chi phí USD",
                  "Dự trù ban đầu USD",
                  "Đang giữ USD",
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {history.map((u) => (
                <tr key={u.id}>
                  <td>
                    {new Date(u.created_at * 1000).toLocaleString("vi-VN")}
                  </td>
                  <td>{u.task}</td>
                  <td>
                    {u.provider} / {u.model}
                  </td>
                  <td>
                    {u.status}
                    {!!u.reservation_excess && (
                      <small>
                        Vượt dự trù {money(u.reservation_excess)} USD
                      </small>
                    )}
                    {!!u.budget_excess && (
                      <small>Vượt ngân sách {money(u.budget_excess)} USD</small>
                    )}
                  </td>
                  <td>
                    {u.input_tokens ?? "–"} / {u.output_tokens ?? "–"}
                  </td>
                  <td>
                    {u.cost_microusd === null ? "–" : money(u.cost_microusd)}
                  </td>
                  <td>
                    {u.initial_hold === null ? "–" : money(u.initial_hold)}
                  </td>
                  <td>
                    {money(u.reserved)}
                    {u.status.startsWith("unknown") && (
                      <button
                        type="button"
                        className="outlineBtn"
                        disabled={busy}
                        onClick={() => {
                          const value = window.prompt(
                            "Sau khi kiểm tra hóa đơn " +
                              u.provider +
                              ", nhập chi phí thực tế bằng USD cho lượt " +
                              u.attempt_id +
                              " (tối đa 6 chữ số thập phân).",
                          );
                          if (!value?.trim()) return;
                          if (!/^\d+(\.\d{1,6})?$/.test(value)) {
                            warn(
                              "Chi phí phải là số USD không âm, dùng dấu chấm thập phân.",
                            );
                            return;
                          }
                          if (
                            confirm(
                              "Ghi nhận " +
                                value +
                                " USD và giải phóng khoản đang giữ?",
                            )
                          )
                            perform(async () => {
                              await api("/usage/reconcile", {
                                attempt_id: u.attempt_id,
                                cost_usd: value,
                              });
                              return "Đã đối soát";
                            });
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
        {!history.length && <p>Chưa có lượt sử dụng.</p>}
        {history.length > 0 && history.length % 100 === 0 && (
          <button
            className="outlineBtn"
            disabled={busy}
            onClick={() =>
              perform(async () => {
                const more = await api("/usage?before=" + history.at(-1)?.id);
                logs([...history, ...more]);
                return more.length ? "Đã tải thêm" : "Đã hết lịch sử";
              }, false)
            }
          >
            Xem thêm
          </button>
        )}
      </article>
    </main>
  );
}
