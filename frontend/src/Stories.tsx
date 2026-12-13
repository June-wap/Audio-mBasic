import { Quality, type QualityData } from "./Quality";
import { useState, useEffect, useRef, type FormEvent } from "react";
import {
  BookOpen,
  Library,
  SlidersHorizontal,
  FileText,
  Plus,
} from "lucide-react";
import "./stories.css";

type Api = (path: string, data?: object, key?: string) => Promise<any>;
type Row = {
  id: string;
  title: string;
  version: number;
  status: string;
  progress: number;
  stage: string;
  genre: string;
  trope: string;
  duration: number;
  job_id: string;
};
type Item = { kind: string; name: string; weight: number; locked: boolean };
type Prompt = { id: number; task: string; version: number; template: string };
type Chapter = { id: string; ordinal: number; text: string; version: number };
type Detail = Row & {
  chapters: Chapter[];
  approved: boolean;
  quality: QualityData;
  stale_from: number | null;
  versions: { version: number }[];
  error: string | null;
  cost: {
    input_tokens: number;
    output_tokens: number;
    cost_microusd: number;
    calls: number;
  };
  prompts: Record<string, Prompt>;
  prompt_history: unknown[];
  bible: unknown;
  state: unknown;
  selection: unknown;
  artifacts: Record<string, unknown>;
};
const titles = [
  "Kho truyện",
  "Tạo lô truyện",
  "Thể loại & mô típ",
  "Mẫu prompt",
];
const icons = [Library, Plus, SlidersHorizontal, FileText];
const kinds = { genre: "Thể loại", trope: "Mô típ" };
const files = ["full_script.txt", "full_script.json", "manifest.json"];

export default function Stories({
  api,
  queue,
  onDirty,
}: {
  api: Api;
  queue: (id: string) => void;
  onDirty: (dirty: boolean) => void;
}) {
  const [tab, setTab] = useState(0);
  const [rows, list] = useState<Row[]>([]);
  const [settings, load] = useState<{ catalog: Item[]; prompts: Prompt[] }>({
    catalog: [],
    prompts: [],
  });
  const [task, selectTask] = useState("P01");
  const [id, select] = useState("");
  const [detail, display] = useState<Detail>();
  const [index, pick] = useState(0);
  const [draft, write] = useState("");
  const [version, choose] = useState(0);
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  const [notice, tell] = useState("");
  const [filter, search] = useState("");
  const [item, focus] = useState<Item>();
  const key = useRef(crypto.randomUUID());
  const chapter = detail?.chapters[index];
  const dirty = !!chapter && draft !== chapter.text;
  useEffect(() => {
    onDirty(dirty);
    function guard(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    if (dirty) window.addEventListener("beforeunload", guard);
    return () => {
      window.removeEventListener("beforeunload", guard);
      onDirty(false);
    };
  }, [dirty, onDirty]);
  const selected = rows.find((x) => x.id === id);
  const prompts = settings.prompts.filter((x) => x.task === task);
  const latest = prompts[0];
  function leave() {
    return !dirty || confirm("Bỏ bản sửa chương chưa lưu?");
  }
  async function reload() {
    load(await api("/story-settings"));
  }
  useEffect(() => {
    reload().catch((e) => warn(String(e)));
  }, []);
  useEffect(() => {
    let alive = true;
    function refresh() {
      api("/stories")
        .then((r) => {
          if (alive) list(r);
        })
        .catch((e) => {
          if (alive) warn(String(e));
        });
    }
    refresh();
    const timer = setInterval(refresh, 1600);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  function open(data: Detail, i = 0) {
    display(data);
    pick(i);
    write(data.chapters[i]?.text || "");
    choose(data.version);
  }
  useEffect(() => {
    let alive = true;
    display(undefined);
    if (id)
      api("/stories/" + id)
        .then((d) => {
          if (alive) open(d);
        })
        .catch((e) => {
          if (alive) warn(String(e));
        });
    return () => {
      alive = false;
    };
  }, [id, selected?.status === "COMPLETED", selected?.status === "FAILED"]);
  async function act(fn: () => Promise<string>) {
    lock(true);
    warn("");
    tell("");
    try {
      tell(await fn());
    } catch (e) {
      warn(String(e));
    } finally {
      lock(false);
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    act(async () => {
      const result = await api(
        "/story-batches",
        {
          genre: f.get("genre"),
          trope: f.get("trope"),
          duration: Number(f.get("duration")),
          quantity: Number(f.get("quantity")),
          seed: f.get("seed") ? Number(f.get("seed")) : null,
        },
        key.current,
      );
      key.current = crypto.randomUUID();
      list(await api("/stories"));
      search("");
      select(result.story_ids[0]);
      setTab(0);
      return "Đã tạo " + result.story_ids.length + " truyện MOCK.";
    });
  }
  function saveEntry(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    act(async () => {
      await api("/story-catalog", {
        kind: f.get("kind"),
        name: f.get("name"),
        weight: Number(f.get("weight")),
        locked: f.has("locked"),
      });
      await reload();
      focus(undefined);
      return "Đã lưu danh mục.";
    });
  }
  function savePrompt(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    act(async () => {
      await api("/story-prompts", {
        task,
        expected_version: latest.version,
        template: f.get("template"),
      });
      await reload();
      return "Đã lưu phiên bản mới cho truyện tạo sau.";
    });
  }
  function saveChapter() {
    if (!chapter) return;
    act(async () => {
      await api("/chapters/" + chapter.id, {
        text: draft,
        expected_version: chapter.version,
      });
      open(await api("/stories/" + id), index);
      return "Đã tạo phiên bản kịch bản mới.";
    });
  }
  return (
    <main className="wrap gateway studio">
      <section className="hero">
        <small>PHASE 3　/　MOCK NGOẠI TUYẾN</small>
        <h1>Xưởng kịch bản</h1>
        <p>
          Văn bản mẫu để kiểm thử quy trình và độ dài. Không dùng để đánh giá
          chất lượng sáng tác.
        </p>
      </section>
      <div className="tabs">
        {titles.map((title, i) => {
          const Icon = icons[i];
          return (
            <button
              key={i}
              aria-pressed={tab === i}
              onClick={() => {
                setTab(i);
                tell("");
                warn("");
              }}
            >
              <Icon />
              {title}
            </button>
          );
        })}
      </div>
      {error && <p role="alert">{error}</p>}
      {notice && (
        <div className="feedback" role="status">
          {notice}
        </div>
      )}
      {tab === 1 && (
        <article className="narrow">
          <h2>
            <Plus />
            Lô kịch bản MOCK
          </h2>
          <form
            onSubmit={submit}
            onChange={() => (key.current = crypto.randomUUID())}
          >
            <div className="pair">
              <label>
                Số truyện
                <input
                  required
                  name="quantity"
                  type="number"
                  min="1"
                  max="20"
                  defaultValue="1"
                />
              </label>
              <label>
                Thời lượng mục tiêu (phút)
                <input
                  required
                  name="duration"
                  type="number"
                  min="30"
                  max="60"
                  defaultValue="45"
                />
              </label>
            </div>
            <div className="pair">
              {Object.entries(kinds).map(([k, title]) => (
                <label key={k}>
                  {title}
                  <select name={k}>
                    <option>Tự động</option>
                    {settings.catalog
                      .filter((x) => x.kind === k && !x.locked && x.weight > 0)
                      .map((x) => (
                        <option key={x.name}>{x.name}</option>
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
                min="0"
                max="2147483647"
                placeholder="Ngẫu nhiên"
              />
            </label>
            <small>
              Tự động chọn theo trọng số và lịch sử. Mục tiêu 230 đơn vị mỗi
              phút. Chi phí 0 USD.
            </small>
            <button
              className="primary"
              disabled={busy}
              onClick={(e) => {
                if (!leave()) e.preventDefault();
              }}
            >
              Tạo truyện MOCK
            </button>
          </form>
        </article>
      )}
      {tab === 2 && (
        <div className="panels">
          <article>
            <h2>Trọng số chọn tự động</h2>
            {Object.entries(kinds).map(([k, title]) => (
              <section key={k}>
                <h3>{title}</h3>
                <div className="tabs">
                  {settings.catalog
                    .filter((x) => x.kind === k)
                    .map((x) => (
                      <button key={x.name} onClick={() => focus(x)}>
                        {x.name} · {x.locked ? "Khóa" : x.weight}
                      </button>
                    ))}
                </div>
              </section>
            ))}
          </article>
          <article>
            <h2>{item ? "Sửa trọng số" : "Thêm mục"}</h2>
            <form key={JSON.stringify(item)} onSubmit={saveEntry}>
              <label>
                Nhóm
                <select name="kind" defaultValue={item?.kind}>
                  {Object.entries(kinds).map(([k, t]) => (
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
                  defaultValue={item?.name}
                />
              </label>
              <label>
                Trọng số
                <input
                  required
                  name="weight"
                  min="0"
                  max="10000"
                  type="number"
                  defaultValue={item?.weight ?? 10}
                />
              </label>
              <label>
                <input
                  name="locked"
                  type="checkbox"
                  defaultChecked={item?.locked}
                />{" "}
                Khóa lựa chọn
              </label>
              <small>
                Tên mới tạo mục mới. Trọng số 0 loại mục khỏi lựa chọn.
              </small>
              <div className="actions">
                <button className="primary" disabled={busy}>
                  Lưu danh mục
                </button>
                {item && (
                  <button
                    type="button"
                    className="outlineBtn"
                    onClick={() => focus(undefined)}
                  >
                    Thêm mục khác
                  </button>
                )}
              </div>
            </form>
          </article>
        </div>
      )}
      {tab === 3 && latest && (
        <article>
          <h2>Phiên bản prompt</h2>
          <div className="tabs">
            {Array.from(new Set(settings.prompts.map((x) => x.task))).map(
              (t) => (
                <button
                  key={t}
                  aria-pressed={task === t}
                  onClick={() => selectTask(t)}
                >
                  {t}
                </button>
              ),
            )}
          </div>
          <form key={latest.id} onSubmit={savePrompt}>
            <label>
              {task} · v{latest.version}
              <textarea
                name="template"
                required
                maxLength={12000}
                rows={11}
                defaultValue={latest.template}
              />
            </label>
            <small>
              Giữ nguyên các biến trong ngoặc kép dạng {"{{biến}}"}. Truyện đã
              tạo giữ phiên bản ban đầu.
            </small>
            <button disabled={busy} className="primary">
              Lưu phiên bản mới
            </button>
          </form>
          {prompts.slice(1).map((p) => (
            <details key={p.id}>
              <summary>Phiên bản {p.version}</summary>
              <pre>{p.template}</pre>
            </details>
          ))}
        </article>
      )}
      {tab === 0 && (
        <div className="shelves">
          <article>
            <h2>
              <Library />
              Kho truyện · {rows.length}
            </h2>
            <input
              aria-label="Tìm truyện"
              placeholder="Tìm tiêu đề, thể loại…"
              value={filter}
              onChange={(e) => search(e.target.value)}
            />
            <div className="shelf">
              {rows
                .filter((x) =>
                  (x.title + x.genre + x.trope)
                    .toLowerCase()
                    .includes(filter.toLowerCase()),
                )
                .map((r) => (
                  <button
                    key={r.id}
                    aria-pressed={r.id === id}
                    onClick={() => {
                      if (leave()) {
                        select(r.id);
                        tell("");
                        warn("");
                      }
                    }}
                  >
                    {r.title}
                    <small>
                      {r.genre} · {r.duration} phút ·{" "}
                      {r.version
                        ? "v" + r.version
                        : r.stage + " " + r.progress + "%"}
                    </small>
                  </button>
                ))}
            </div>
          </article>
          <article>
            {!detail ? (
              <p>
                {id ? "Đang tải…" : "Chọn một truyện hoặc tạo lô truyện MOCK."}
              </p>
            ) : (
              <>
                <h2>
                  <BookOpen />
                  {detail.title}
                </h2>
                <p>
                  {detail.genre || selected?.genre} · {selected?.trope} ·{" "}
                  {detail.duration} phút
                </p>
                <div className="actions">
                  <button
                    className="outlineBtn"
                    onClick={() => {
                      if (leave()) queue(detail.job_id);
                    }}
                  >
                    Xem hàng đợi
                  </button>
                  {selected && !detail.version && (
                    <span>
                      {selected.status} · {selected.stage} · {selected.progress}
                      %
                    </span>
                  )}
                </div>
                {detail.error && <p role="alert">{detail.error}</p>}
                <small>
                  MOCK · {detail.cost.calls} lượt · {detail.cost.input_tokens}{" "}
                  vào / {detail.cost.output_tokens} ra ·{" "}
                  {(detail.cost.cost_microusd / 1e6).toFixed(6)} USD
                </small>
                {detail.version > 0 && chapter && (
                  <>
                    <div className="actions">
                      <label>
                        Chương
                        <select
                          aria-label="Chọn chương"
                          value={index}
                          onChange={(e) => {
                            if (leave()) {
                              const n = Number(e.target.value);
                              pick(n);
                              write(detail.chapters[n].text);
                            }
                          }}
                        >
                          {detail.chapters.map((c, i) => (
                            <option key={c.id} value={i}>
                              Chương {c.ordinal} / {detail.chapters.length}
                            </option>
                          ))}
                        </select>
                      </label>
                      <span>
                        Kịch bản v{detail.version} ·{" "}
                        {detail.approved ? "Đã duyệt MOCK" : "Chưa duyệt"}
                      </span>
                    </div>
                    {detail.stale_from && (
                      <p role="alert">
                        Bộ nhớ gốc cần rà soát từ chương {detail.stale_from} sau
                        khi sửa.
                      </p>
                    )}
                    <textarea
                      className="editor"
                      aria-label="Nội dung chương"
                      rows={12}
                      maxLength={50000}
                      value={draft}
                      onChange={(e) => write(e.target.value)}
                    />
                    <small>
                      {draft.trim().split(/\s+/).filter(Boolean).length} đơn vị
                      · Chương v{chapter.version}
                    </small>
                    <div className="actions">
                      <button
                        className="primary"
                        disabled={busy || !dirty || !draft.trim()}
                        onClick={saveChapter}
                      >
                        Lưu chương
                      </button>
                      <button
                        className="outlineBtn"
                        disabled={
                          busy ||
                          dirty ||
                          detail.approved ||
                          !!detail.stale_from ||
                          detail.quality.stage !== "READY" ||
                          detail.quality.report?.version !== detail.version
                        }
                        onClick={() =>
                          act(async () => {
                            await api("/stories/" + id + "/approve", {
                              script_version: detail.version,
                            });
                            open(await api("/stories/" + id), index);
                            return "Đã duyệt bản MOCK.";
                          })
                        }
                      >
                        Duyệt bản MOCK
                      </button>
                    </div>
                    <Quality
                      data={detail.quality}
                      disabled={busy || dirty}
                      edit={(i) => {
                        open(detail, i);
                        document
                          .querySelector<HTMLTextAreaElement>(".editor")
                          ?.focus();
                      }}
                      review={(rewrite) =>
                        act(async () => {
                          await api("/stories/" + id + "/quality", {
                            script_version: detail.version,
                            rewrite,
                          });
                          open(await api("/stories/" + id), index);
                          return "Đã kiểm tra chất lượng MOCK.";
                        })
                      }
                    />
                    <div className="actions">
                      <select
                        aria-label="Bản xuất"
                        value={version}
                        onChange={(e) => choose(Number(e.target.value))}
                      >
                        {detail.versions.map((v) => (
                          <option key={v.version} value={v.version}>
                            Bản xuất v{v.version}
                          </option>
                        ))}
                      </select>
                      {files.map((f) => (
                        <a
                          key={f}
                          download={f}
                          href={
                            "/api/v1/stories/" +
                            id +
                            "/export/" +
                            f +
                            "?version=" +
                            version
                          }
                          className="outlineBtn"
                        >
                          {f}
                        </a>
                      ))}
                    </div>
                  </>
                )}
                {Object.entries({
                  "Thiết lập": detail.selection,
                  "Ý tưởng và thứ hạng": [
                    detail.artifacts.P01,
                    detail.artifacts.P02,
                  ],
                  "Hồ sơ truyện": detail.bible,
                  "Dàn ý": detail.artifacts.P04,
                  "Bộ nhớ gốc": detail.state,
                  "Lịch sử prompt": detail.prompt_history,
                  "Mẫu đã dùng": detail.prompts,
                }).map(([title, value]) => (
                  <details key={title}>
                    <summary>{title}</summary>
                    <pre>{JSON.stringify(value, null, 2)}</pre>
                  </details>
                ))}
              </>
            )}
          </article>
        </div>
      )}
    </main>
  );
}
