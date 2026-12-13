import { useEffect, useState, useRef, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  AudioLines,
  Layers,
  CircleCheck,
  Plus,
  Pause,
  Play,
  X,
  RotateCw,
  Radio,
  ListMusic,
  Search,
  Clock3,
  ChevronRight,
  Download,
  OctagonAlert,
  Inbox,
} from "lucide-react";
import "./style.css";
import Providers from "./Providers";
import Stories from "./Stories";
import Audio from "./Audio";

type Job = {
  id: string;
  batch_id: string;
  title: string;
  status: string;
  stage: string;
  progress: number;
  created_at: number;
  error: string | null;
  config_snapshot: string;
};
type Entry = Pick<Job, "status" | "progress" | "stage" | "created_at"> & {
  message: string;
  id: number;
};
const labels: Record<string, string> = {
  QUEUED: "Đang chờ",
  RUNNING: "Đang chạy",
  COMPLETED: "Hoàn tất",
  FAILED: "Thất bại",
  PAUSED: "Tạm dừng",
  CANCELLED: "Đã hủy",
  WAITING_RETRY: "Chờ thử lại",
};
const stages: Record<string, string> = {
  CONFIG: "Cấu hình",
  MOCK: "Lập kế hoạch",
  MANIFEST: "Ghi kết quả",
};
const url = "/api/v1";
const time = (n: number) => new Date(n * 1000).toLocaleString("vi-VN");
let token = "";
async function api(path: string, data?: object, key?: string, method?: string) {
  const m = method || (data ? (path.startsWith("/chapters/") ? "PUT" : "POST") : "GET");
  const res = await fetch(
    url + path,
    m !== "GET"
      ? {
          method: m,
          headers: {
            "Content-Type": "application/json",
            "X-CSRF": token,
            "Idempotency-Key": key || crypto.randomUUID(),
          },
          body: m === "DELETE" ? undefined : JSON.stringify(data || {}),
        }
      : {},
  );
  const value = await res.json();
  if (!res.ok)
    throw Error(value.message + " · " + value.correlation_id.slice(0, 8));
  return value;
}

function App() {
  const [stories, setStories] = useState(false);
  const [audioTab, setAudioTab] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [ai, setAI] = useState(false);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selected, select] = useState("");
  const [events, log] = useState<Entry[]>([]);
  const [query, search] = useState("");
  const [filter, show] = useState("");
  const [error, warn] = useState("");
  const [ready, connect] = useState(false);
  const [busy, lock] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const key = useRef("");
  const job = jobs.find((j) => j.id === selected);
  const path = "/jobs/" + selected;
  async function refresh() {
    try {
      if (!token) token = (await api("/session")).csrf;
      setJobs(await api("/jobs"));
      connect(true);
    } catch {
      token = "";
      connect(false);
    }
  }
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 2500);
    return () => clearInterval(timer);
  }, []);
  useEffect(() => {
    log([]);
    if (!selected) return;
    const stream = new EventSource(url + path + "/events");
    stream.onmessage = (e) => {
      const row: Entry = JSON.parse(e.data);
      log((prev) => [row, ...prev.filter((x) => x.id !== row.id)]);
      if (["COMPLETED", "CANCELLED"].includes(row.status)) stream.close();
      refresh();
    };
    return () => stream.close();
  }, [selected]);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    lock(true);
    warn("");
    try {
      const { batch_id } = await api(
        "/batches",
        {
          duration: Number(form.get("duration")),
          quantity: Number(form.get("quantity")),
          genre: form.get("genre"),
          outputs: ["audio"],
        },
        key.current,
      );
      dialog.current?.close();
      search("");
      show("");
      const rows: Job[] = await api("/jobs");
      setJobs(rows);
      select(rows.find((j) => j.batch_id === batch_id)?.id || "");
    } catch (e) {
      warn(String(e));
    } finally {
      lock(false);
    }
  }
  async function action(name: string) {
    lock(true);
    warn("");
    try {
      await api(path + "/" + name, {});
      await refresh();
    } catch (e) {
      warn(String(e));
    } finally {
      lock(false);
    }
  }
  const active = ["QUEUED", "WAITING_RETRY", "RUNNING"];
  const groups = [
    { label: "Tổng nhiệm vụ", icon: Layers, status: "" },
    { label: "Đang xử lý", icon: Radio, status: "active" },
    { label: "Đã hoàn tất", icon: CircleCheck, status: "COMPLETED" },
    { label: "Cần kiểm tra", icon: OctagonAlert, status: "FAILED" },
  ];
  const match = (j: Job, s: string) =>
    !s || (s === "active" ? active.includes(j.status) : j.status === s);
  const rows = jobs.filter(
    (j) =>
      match(j, filter) &&
      (j.title + " " + j.id).toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <>
      <header>
        <div className="wrap flex items-center justify-between">
          <strong className="flex gap-3 items-center">
            <i>
              <AudioLines />
            </i>
            AI Story Factory
          </strong>
          <button
            className="outlineBtn"
            disabled={!ready}
            onClick={() => {
              if (dirty && !confirm("Bỏ bản sửa chương chưa lưu?")) return;
              setAI(false);
              setAudioTab(false);
              setStories(!stories);
            }}
          >
            {stories ? "Phòng sản xuất" : "Kho truyện"}
          </button>
          <button
            className="outlineBtn"
            disabled={!ready}
            onClick={() => {
              if (dirty && !confirm("Bỏ bản sửa chương chưa lưu?")) return;
              setStories(false);
              setAI(false);
              setAudioTab(!audioTab);
            }}
          >
            {audioTab ? "Phòng sản xuất" : "Phòng Audio"}
          </button>
          <button
            className="outlineBtn"
            disabled={!ready}
            onClick={() => {
              if (dirty && !confirm("Bỏ bản sửa chương chưa lưu?")) return;
              setStories(false);
              setAudioTab(false);
              setAI(!ai);
            }}
          >
            {ai ? "Phòng sản xuất" : "Nhà cung cấp AI"}
          </button>
          <span className="flex gap-2 items-center">
            <b className={ready ? "online" : ""} />
            {ready ? "API cục bộ" : "Đang kết nối API"}
          </span>
        </div>
      </header>
      {ai && <Providers api={api} />}
      {audioTab && <Audio api={api} />}
      {stories && (
        <Stories
          onDirty={setDirty}
          api={api}
          queue={(id) => {
            select(id);
            show("");
            search("");
            setStories(false);
            setAudioTab(false);
            refresh();
          }}
        />
      )}
      <main className="wrap" hidden={ai || stories || audioTab}>
        <section className="hero">
          <div className="wave" aria-hidden>
            {Array.from({ length: 103 }, (_, i) => (
              <em
                key={i}
                style={{
                  height:
                    8 + Math.abs(Math.cos(i * 0.17) * Math.sin(i * 0.81)) * 136,
                }}
              />
            ))}
          </div>
          <div className="relative">
            <small>V1.1 AUDIO-ONLY　/　MÔ PHỎNG</small>
            <h1>Phòng sản xuất</h1>
            <p>
              Kiểm tra hàng đợi truyện audio trên máy. Phạm vi V1.1 không tạo video.
            </p>
            <button
              className="primary"
              disabled={!ready}
              onClick={() => {
                key.current = crypto.randomUUID();
                warn("");
                dialog.current?.showModal();
              }}
            >
              <Plus />
              Tạo lô thử
            </button>
          </div>
        </section>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 my-5">
          {groups.map((g) => (
            <button
              key={g.status}
              className={"stat " + (filter === g.status ? "chosen" : "")}
              onClick={() => show(g.status)}
            >
              <g.icon />
              <span>{g.label}</span>
              <strong>{jobs.filter((j) => match(j, g.status)).length}</strong>
            </button>
          ))}
        </div>
        {error && <p role="alert">{error}</p>}
        <div className="flex flex-wrap gap-4 items-start">
          <article className="grow min-w-0 basis-[600px]">
            <div className="toolbar">
              <h2>
                <ListMusic />
                Hàng đợi
              </h2>
              <label className="flex items-center gap-2">
                <Search />
                <input
                  placeholder="Tìm tên hoặc mã"
                  value={query}
                  onChange={(e) => search(e.target.value)}
                />
              </label>
              <select
                aria-label="Lọc trạng thái"
                value={filter}
                onChange={(e) => show(e.target.value)}
              >
                <option value="">Tất cả trạng thái</option>
                <option value="active">Đang xử lý</option>
                {Object.entries(labels).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
            <div className="overflow-auto">
              <table>
                <thead>
                  <tr>
                    <th>Nhiệm vụ</th>
                    <th>Trạng thái</th>
                    <th>Tiến độ</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((j) => (
                    <tr
                      key={j.id}
                      className={j.id === selected ? "selected" : ""}
                      onClick={() => select(j.id)}
                    >
                      <td>
                        <button>{j.title}</button>
                        <small>{time(j.created_at)}</small>
                      </td>
                      <td>
                        <span className={"badge " + j.status}>
                          {labels[j.status]}
                        </span>
                      </td>
                      <td>
                        {stages[j.stage] ?? j.stage} · {j.progress}%
                        <progress max="100" value={j.progress} />
                      </td>
                      <td>
                        <ChevronRight />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!rows.length && (
              <div className="empty">
                <Inbox />
                {!ready
                  ? "Đang tải hàng đợi…"
                  : jobs.length
                    ? "Không có nhiệm vụ phù hợp"
                    : "Chưa có nhiệm vụ. Chọn “Tạo lô thử” để bắt đầu."}
              </div>
            )}
          </article>
          {job && (
            <article className="p-5 basis-[310px] grow">
              <h2>
                {job.title}
                <button
                  className="ml-auto"
                  aria-label="Đóng chi tiết"
                  onClick={() => select("")}
                >
                  <X />
                </button>
              </h2>
              <small>{job.id}</small>
              <p className="my-3">
                {JSON.parse(job.config_snapshot).genre} ·{" "}
                {JSON.parse(job.config_snapshot).duration} phút ·{" "}
                {JSON.parse(job.config_snapshot).outputs.join(" / ")}
              </p>
              {job.error && <p role="alert">{job.error}</p>}
              <div className="flex gap-2 flex-wrap">
                {active.includes(job.status) && (
                  <button
                    className="outlineBtn"
                    disabled={busy}
                    onClick={() => action("pause")}
                  >
                    <Pause />
                    Tạm dừng
                  </button>
                )}
                {job.status === "PAUSED" && (
                  <button
                    className="outlineBtn"
                    disabled={busy}
                    onClick={() => action("resume")}
                  >
                    <Play />
                    Tiếp tục
                  </button>
                )}
                {job.status === "FAILED" && (
                  <button
                    className="outlineBtn"
                    disabled={busy}
                    onClick={() => action("retry")}
                  >
                    <RotateCw />
                    Thử lại
                  </button>
                )}
                {!["COMPLETED", "CANCELLED"].includes(job.status) && (
                  <button
                    className="outlineBtn"
                    disabled={busy}
                    onClick={() => action("cancel")}
                  >
                    <X />
                    Hủy
                  </button>
                )}
                {job.status === "COMPLETED" && (
                  <a
                    download="manifest.json"
                    className="outlineBtn"
                    href={url + path + "/manifest"}
                  >
                    <Download />
                    Tải JSON mô phỏng
                  </a>
                )}
              </div>
              <h2 className="mt-6">
                <Clock3 />
                Nhật ký
              </h2>
              {events.map((e) => (
                <div className="entry" key={e.id}>
                  <span>{e.message}</span>
                  <small>
                    {time(e.created_at)} · {stages[e.stage] ?? e.stage} ·{" "}
                    {e.progress}%
                  </small>
                </div>
              ))}
            </article>
          )}
        </div>
      </main>
      <dialog ref={dialog}>
        <form
          onSubmit={submit}
          onChange={() => {
            key.current = crypto.randomUUID();
          }}
        >
          <h2>
            Tạo lô thử
            <button
              type="button"
              aria-label="Đóng"
              className="ml-auto"
              onClick={() => dialog.current?.close()}
            >
              <X />
            </button>
          </h2>
          <p>Chỉ mô phỏng quy trình · Chi phí 0 USD</p>
          <label>
            Số nhiệm vụ
            <input
              type="number"
              name="quantity"
              required
              min="1"
              max="20"
              defaultValue="1"
            />
          </label>
          <label>
            Thời lượng mục tiêu (phút)
            <input
              name="duration"
              type="number"
              required
              min="30"
              max="60"
              defaultValue="45"
            />
          </label>
          <label>
            Thể loại
            <input
              name="genre"
              required
              maxLength={80}
              defaultValue="Tự động"
            />
          </label>
          <small>Đầu ra: Audio-only (MP3 / WAV / SRT / ASS)</small>
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy}>
            Đưa vào hàng đợi
          </button>
        </form>
      </dialog>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
