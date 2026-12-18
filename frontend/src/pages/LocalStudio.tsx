import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AudioLines,
  CheckCircle2,
  CircleAlert,
  RefreshCw,
  SlidersHorizontal,
} from "lucide-react";
import { apiRequest, API_BASE } from "../services/apiClient";
import { PageHeader } from "../components/ui";

type Health = {
  reviewers: string[];
  genres: string[];
  tropes: string[];
  voices: string[];
  voice: string;
  model: string;
  llm_error: string | null;
  piper_error: string | null;
  db: string;
  disk_mb: number;
  pending: number;
  ffmpeg: boolean;
  whisper: boolean;
  capacity: { verified_local_exports: number };
};
type Job = {
  id: string;
  title: string;
  topic: string;
  stage: string;
  progress: number;
  state: string;
  strategy: string;
  run_at: number;
  error: string | null;
};
type Story = {
  story_id: string;
  title: string;
  stage: string;
  strategy: string;
  cursor: string;
  preview: string | null;
  score: number | null;
  issues: unknown[];
  scores: Record<string, number>;
  drafts: { ordinal: number; text: string }[];
  memory: unknown;
  bible: unknown;
  voice: string;
  model: string;
  queue_state: string;
  audio: {
    id: string;
    status: string;
    progress: number;
    error: string | null;
  } | null;
};
type Audit = {
  start_ms: number;
  end_ms: number;
  peaks: number[];
  db: number;
  flags: string[];
  silence_ms: number;
  text: string;
  heard?: string;
  similarity?: number;
  differences?: { expected: string; heard: string }[];
};
const box = "asf-card asf-card-pad min-w-0 flex flex-col gap-3";
const btn = "btn btn-outline btn-sm";
const status: Record<string, string> = {
  IDLE: "Chờ chạy",
  RUNNING: "Đang viết",
  QUEUED: "Đã lên lịch",
  WAITING_APPROVAL: "Chờ duyệt",
  WAITING_REVIEW: "Cần kiểm tra",
  PAUSED: "Tạm dừng",
  CANCELLED: "Đã hủy",
  COMPLETED: "Hoàn tất",
  FAILED: "Lỗi",
  BLOCKED: "Bị chặn",
};
const base = "/studio/orders";
const err = (e: unknown) => (e instanceof Error ? e.message : String(e));
function Facts({ title, value }: { title: string; value: unknown }) {
  if (!value) return null;
  return (
    <details>
      <summary className="cursor-pointer font-semibold">{title}</summary>
      <pre className="text-xs whitespace-pre-wrap break-words max-h-72 overflow-auto">
        {JSON.stringify(value, null, 2)}
      </pre>
    </details>
  );
}

function Playback({ id, whisper }: { id: string; whisper: boolean }) {
  const player = useRef<HTMLAudioElement>(null);
  const [num, pick] = useState(1);
  const [total, count] = useState(0);
  const [result, show] = useState<Audit>();
  const [error, fail] = useState("");
  const [busy, lock] = useState(false);
  const url = API_BASE + "/audio/" + id + "/export/";
  useEffect(() => {
    apiRequest<{ chunks: unknown[] }>("/audio/" + id)
      .then((x) => count(x.chunks.length))
      .catch((e) => fail(err(e)));
  }, [id]);
  async function inspect(asr: boolean) {
    lock(true);
    fail("");
    show(undefined);
    try {
      const x = await apiRequest<Audit>(
        "/studio/audio/" + id + "/review/" + num + "?transcribe=" + asr,
        { method: "POST", body: {} },
      );
      show(x);
      if (player.current) player.current.currentTime = x.start_ms / 1000;
    } catch (e) {
      fail(err(e));
    } finally {
      lock(false);
    }
  }
  return (
    <section className={box}>
      <strong className="flex gap-2">
        <AudioLines size={18} />
        Nghe và kiểm tra bản xuất
      </strong>
      <audio
        controls
        ref={player}
        className="w-full"
        src={url + "master.mp3"}
      />
      <div className="flex flex-wrap gap-2">
        {[
          "master.mp3",
          "master.wav",
          "subtitles.srt",
          "subtitles.ass",
          "audio_manifest.json",
        ].map((f) => (
          <a key={f} className={btn} href={url + f} download>
            {f}
          </a>
        ))}
      </div>
      <div className="flex flex-wrap gap-2 items-end">
        <label>
          Đoạn / {total}
          <input
            type="number"
            min={1}
            max={total}
            value={num}
            disabled={busy}
            onChange={(e) => {
              pick(+e.target.value);
              show(undefined);
            }}
          />
        </label>
        <button
          className={btn}
          disabled={busy || num < 1 || num > total}
          onClick={() => inspect(false)}
        >
          Kiểm tra âm thanh
        </button>
        <button
          className={btn}
          disabled={busy || !whisper || num < 1 || num > total}
          onClick={() => inspect(true)}
        >
          Đối chiếu Whisper
        </button>
      </div>
      {!whisper && (
        <small>
          Whisper chưa có model hoặc chương trình nhận dạng trong dự án.
        </small>
      )}
      {busy && <p>Đang phân tích đoạn {num}…</p>}
      {error && <div role="alert">{error}</div>}
      {result && (
        <>
          <button
            type="button"
            aria-label="Chọn vị trí phát trên dạng sóng"
            className="flex items-center h-24 w-full cursor-crosshair bg-[var(--accent-soft)] rounded-lg overflow-hidden"
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              if (player.current)
                player.current.currentTime =
                  (result.start_ms +
                    ((e.clientX - r.left) / r.width) *
                      (result.end_ms - result.start_ms)) /
                  1000;
            }}
          >
            {result.peaks.map((v, i) => (
              <span
                key={i}
                className="flex-1 bg-[var(--accent)]"
                style={{ height: Math.max(2, v * 100) + "%" }}
              />
            ))}
          </button>
          <small>
            {result.db} dBFS · Khoảng lặng dài nhất {result.silence_ms} ms ·{" "}
            {result.flags.join(" · ") || "Chưa phát hiện cảnh báo tín hiệu"}
          </small>
          <p>{result.text}</p>
          {result.heard !== undefined && (
            <>
              <strong>
                Độ khớp văn bản {result.similarity}% · Cần nghe xác nhận
              </strong>
              <p>{result.heard}</p>
              {result.differences?.map((v, i) => (
                <div key={i}>
                  {v.expected || "∅"} → {v.heard || "∅"}
                </div>
              ))}
            </>
          )}
        </>
      )}
    </section>
  );
}

export function LocalStudio({ configure }: { configure: () => void }) {
  const [h, setHealth] = useState<Health>();
  const [jobs, list] = useState<Job[]>([]);
  const [selected, select] = useState("");
  const [story, setStory] = useState<Story>();
  const [error, fail] = useState("");
  const [busy, lock] = useState(false);
  const [preset, setPreset] = useState("local");
  const [strategy, setStrategy] = useState("semi");
  const [revision, refresh] = useState(0);
  const [consent, consented] = useState(false);
  const requestKey = useRef(crypto.randomUUID());
  useEffect(() => {
    let active = true;
    apiRequest<Health>("/studio/health")
      .then((x) => {
        if (active) setHealth(x);
      })
      .catch((e) => {
        if (active) fail(err(e));
      });
    return () => {
      active = false;
    };
  }, [revision]);
  useEffect(() => {
    let active = true,
      timer: number;
    async function update() {
      try {
        const rows = await apiRequest<Job[]>(base);
        if (!active) return;
        list(rows);
        if (!selected && rows.length) select(rows[0].id);
        if (selected) {
          const x = await apiRequest<Story>(base + "/" + selected);
          if (active) setStory(x);
        }
      } catch (e) {
        if (active) fail(err(e));
      } finally {
        if (active) timer = window.setTimeout(update, 5000);
      }
    }
    void update();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [selected, revision]);
  useEffect(() => consented(false), [selected, story?.cursor]);
  async function run(fn: () => Promise<unknown>) {
    lock(true);
    fail("");
    try {
      await fn();
      refresh((n) => n + 1);
    } catch (e) {
      fail(err(e));
    } finally {
      lock(false);
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    void run(async () => {
      const rows = await apiRequest<Story[]>(base, {
        method: "POST",
        idempotencyKey: requestKey.current,
        body: {
          topic: form.get("topic"),
          genre: form.get("genre"),
          trope: form.get("trope"),
          duration: Number(form.get("duration")),
          quantity: Number(form.get("quantity")),
          strategy,
          preset,
          voice: form.get("voice"),
          review_model: form.get("review_model") || null,
          run_at: form.get("start")
            ? new Date(String(form.get("start"))).getTime() / 1000
            : 0,
          plan:
            preset === "manual_plan"
              ? JSON.parse(String(form.get("plan")))
              : null,
        },
      });
      requestKey.current = crypto.randomUUID();
      select(rows[0].story_id);
      setStory(rows[0]);
    });
  }
  const row = jobs.find((x) => x.id === selected);
  const act = (action: string) =>
    void run(() =>
      apiRequest(base + "/" + selected + "/" + action, {
        method: "POST",
        body: { cursor: story?.cursor },
      }),
    );
  const details = story?.story_id === selected ? story : undefined;
  const disabled = busy || !!h?.llm_error || !h || h.disk_mb < 512;
  return (
    <div className="flex flex-col gap-4 min-w-0">
      <PageHeader
        eyebrow="LOCAL · 0 USD API"
        title="Xưởng Local"
        description="Viết truyện trên máy, duyệt từng bản và xuất bằng Piper. Không tự chuyển sang API trả phí."
        actions={
          <div className="flex flex-wrap gap-2">
            <button
              className={btn}
              onClick={() => {
                fail("");
                refresh((n) => n + 1);
              }}
            >
              <RefreshCw size={14} />
              Kiểm tra lại
            </button>
            <button className={btn} onClick={configure}>
              <SlidersHorizontal size={14} />
              Cấu hình AI
            </button>
          </div>
        }
      />
      {error && (
        <div role="alert" className="asf-alert break-words">
          {error}
        </div>
      )}
      {!h && !error && (
        <p role="status">Đang kiểm tra dịch vụ và tài nguyên…</p>
      )}
      {h && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
            {[
              [h.model, h.llm_error || "Đã xác minh model", !h.llm_error],
              [
                "Piper",
                h.piper_error || h.voices.length + " giọng đã cài",
                !h.piper_error,
              ],
              [
                "Hệ thống · DB " + h.db,
                Math.round(h.disk_mb / 1024) +
                  " GB trống · FFmpeg " +
                  (h.ffmpeg ? "sẵn sàng" : "chưa có"),
                h.ffmpeg && h.disk_mb >= 512,
              ],
              [
                "24 giờ qua",
                h.capacity.verified_local_exports +
                  " bản đạt kiểm tra tệp · cần nghe duyệt",
                true,
              ],
            ].map(([title, info, ok]) => (
              <div key={String(title)} className={box}>
                <strong className="flex gap-2 items-center break-all">
                  {ok ? <CheckCircle2 size={16} /> : <CircleAlert size={16} />}
                  {title}
                </strong>
                <small>{info}</small>
              </div>
            ))}
          </div>
          <div className="grid grid-cols-1 xl:grid-cols-[minmax(300px,2fr)_minmax(0,3fr)] gap-4 items-start">
            <form
              onSubmit={submit}
              onChange={() => {
                requestKey.current = crypto.randomUUID();
              }}
              className={box}
            >
              <strong>Kịch bản mới</strong>
              <label>
                Chủ đề
                <textarea
                  name="topic"
                  minLength={2}
                  maxLength={500}
                  required
                  rows={3}
                  placeholder="Một lá thư thất lạc sau hai mươi năm…"
                />
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label>
                  Thể loại
                  <select name="genre">
                    {h.genres.map((g) => (
                      <option key={g}>{g}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Mô típ
                  <select name="trope">
                    <option value="">Không chỉ định</option>
                    {h.tropes.map((g) => (
                      <option key={g}>{g}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Thời lượng
                  <select name="duration">
                    {[30, 45, 60].map((n) => (
                      <option key={n} value={n}>
                        {n} phút
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Số truyện
                  <select name="quantity">
                    {(preset === "manual_plan" ? [1] : [1, 5, 10, 20]).map(
                      (n) => (
                        <option key={n}>{n}</option>
                      ),
                    )}
                  </select>
                </label>
              </div>
              <label>
                Quy trình
                <select
                  value={preset}
                  onChange={(e) => setPreset(e.target.value)}
                >
                  <option value="local">Toàn bộ trên máy</option>
                  <option value="saved">Hồ sơ đã lưu · 14 bước LOCAL</option>
                  <option value="manual_plan">
                    Nhập P01–P05 rồi viết trên máy
                  </option>
                </select>
              </label>
              {preset === "manual_plan" && (
                <label>
                  Kế hoạch JSON gồm P01–P05
                  <textarea name="plan" required rows={6} />
                </label>
              )}
              <label>
                Model phụ cho P08 và P10
                <select name="review_model" defaultValue="">
                  <option value="">Dùng model viết</option>
                  {h.reviewers.map((id) => (
                    <option key={id}>{id}</option>
                  ))}
                </select>
              </label>
              <label>
                Giọng Piper
                <select
                  key={h.voices.join(",")}
                  name="voice"
                  defaultValue={h.voice}
                >
                  {(h.voices.length ? h.voices : [h.voice]).map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                Điều phối
                <select
                  value={strategy}
                  onChange={(e) => setStrategy(e.target.value)}
                >
                  <option value="semi">Tự viết đến bước duyệt</option>
                  <option value="manual">Thủ công từng bước</option>
                </select>
              </label>
              {strategy === "semi" && (
                <label>
                  Hẹn giờ trên máy (để trống để chạy ngay)
                  <input type="datetime-local" name="start" />
                </label>
              )}
              <small>
                Máy và ứng dụng cần đang chạy. P11 kiểm tra trùng lặp, P12 chuẩn
                hóa và P13 đóng gói trên máy. Luôn duyệt trước khi tạo audio.
              </small>
              <button className="btn btn-primary" disabled={disabled}>
                {busy ? "Đang xử lý…" : "Tạo tác vụ Local"}
              </button>
              {disabled && !busy && (
                <small>
                  Kiểm tra Ollama, model và dung lượng trước khi tạo tác vụ.
                </small>
              )}
            </form>
            <div className="flex flex-col gap-3 min-w-0">
              <section className={box}>
                <strong>Hàng đợi · {jobs.length}</strong>
                {!jobs.length && (
                  <p>
                    Chưa có kịch bản local. Các tác vụ MOCK nằm trong Hàng đợi
                    sản xuất.
                  </p>
                )}
                <div className="max-h-56 overflow-auto flex flex-col gap-2">
                  {jobs.map((j) => (
                    <button
                      type="button"
                      key={j.id}
                      disabled={busy}
                      aria-pressed={j.id === selected}
                      onClick={() => {
                        select(j.id);
                        fail("");
                      }}
                      className={
                        "p-3 rounded-lg text-left cursor-pointer " +
                        (j.id === selected
                          ? "bg-[var(--accent-soft)]"
                          : "bg-[var(--surface-2)]")
                      }
                    >
                      <strong className="block truncate">{j.topic}</strong>
                      <small>
                        {j.stage} · {status[j.state] || j.state} · {j.progress}%{" "}
                        {j.run_at > Date.now() / 1000
                          ? new Date(j.run_at * 1000).toLocaleString("vi-VN")
                          : ""}
                      </small>
                    </button>
                  ))}
                </div>
              </section>
              {details && row && (
                <section className={box}>
                  <strong>{details.title}</strong>
                  <small>
                    {details.model} · {details.voice} · {details.stage} ·{" "}
                    {status[row.state] || row.state}
                  </small>
                  <progress className="w-full" value={row.progress} max={100} />
                  {row.error && <div className="asf-alert">{row.error}</div>}
                  <div className="flex flex-wrap gap-2">
                    {row.strategy === "manual" &&
                      !["CANCELLED", "PAUSED"].includes(row.state) &&
                      !["COMPLETED", "BLOCKED", "WAITING_APPROVAL"].includes(
                        details.stage,
                      ) && (
                        <button
                          className="btn btn-primary"
                          disabled={busy}
                          onClick={() => act("advance")}
                        >
                          Chạy {details.stage}
                        </button>
                      )}
                    {["RUNNING", "QUEUED"].includes(row.state) && (
                      <button
                        disabled={busy}
                        className={btn}
                        onClick={() => act("control/pause")}
                      >
                        Tạm dừng
                      </button>
                    )}
                    {row.state === "PAUSED" && (
                      <button
                        disabled={busy}
                        className={btn}
                        onClick={() => act("control/resume")}
                      >
                        Tiếp tục
                      </button>
                    )}
                    {row.state === "FAILED" && (
                      <button
                        disabled={busy}
                        className={btn}
                        onClick={() => act("control/retry")}
                      >
                        Thử lại
                      </button>
                    )}
                    {!["COMPLETED", "CANCELLED"].includes(row.state) && (
                      <button
                        disabled={busy}
                        className={btn}
                        onClick={() => act("control/cancel")}
                      >
                        Hủy tác vụ
                      </button>
                    )}
                  </div>
                  {details.score != null && (
                    <strong>Điểm kiểm duyệt {details.score}/100</strong>
                  )}
                  {Object.entries(details.scores || {}).map(([k, v]) => (
                    <div key={k} className="flex justify-between text-xs">
                      <span>{k}</span>
                      <strong>{v}</strong>
                    </div>
                  ))}
                  {details.issues?.length > 0 && (
                    <Facts title="Vấn đề cần kiểm tra" value={details.issues} />
                  )}
                  <Facts title="Nhân vật và bối cảnh" value={details.bible} />
                  <Facts title="Bộ nhớ truyện" value={details.memory} />
                  {details.drafts?.map((c) => (
                    <details key={c.ordinal}>
                      <summary className="cursor-pointer">
                        Chương {c.ordinal}
                      </summary>
                      <p className="whitespace-pre-wrap">{c.text}</p>
                    </details>
                  ))}
                  {details.stage === "WAITING_APPROVAL" &&
                    details.preview &&
                    row.state !== "CANCELLED" && (
                      <>
                        <p className="max-h-96 whitespace-pre-wrap overflow-auto">
                          {details.preview}
                        </p>
                        <label>
                          <input
                            type="checkbox"
                            checked={consent}
                            onChange={(e) => consented(e.target.checked)}
                          />{" "}
                          Tôi đã đọc và đồng ý với phiên bản này
                        </label>
                        <button
                          className="btn btn-primary"
                          disabled={!consent || busy}
                          onClick={() => act("approve")}
                        >
                          Duyệt kịch bản
                        </button>
                      </>
                    )}
                  {details.stage === "COMPLETED" && (
                    <div className="flex flex-wrap gap-2">
                      <a
                        className={btn}
                        download
                        href={API_BASE + "/scripts/" + selected + "/export"}
                      >
                        Tải kịch bản ZIP
                      </a>
                      {!details.audio && (
                        <button
                          className="btn btn-primary"
                          disabled={
                            busy ||
                            !h.ffmpeg ||
                            !h.voices.includes(details.voice)
                          }
                          onClick={() => act("audio")}
                        >
                          Tạo audio Piper · 0 USD
                        </button>
                      )}
                    </div>
                  )}
                  {details.audio && (
                    <p>
                      Audio ·{" "}
                      {status[details.audio.status] || details.audio.status} ·{" "}
                      {details.audio.progress}% {details.audio.error}
                    </p>
                  )}
                </section>
              )}
              {details?.audio?.status === "COMPLETED" && (
                <Playback
                  key={details.audio.id}
                  id={details.audio.id}
                  whisper={h.whisper}
                />
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
