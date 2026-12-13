import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Lock, Unlock, Plus } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { CatalogItem, StoryRow, StorySettings } from "../types/api";
import { ErrorState, LoadingState, PageHeader } from "../components/ui";

const KINDS: Record<string, string> = {
  genre: "Thể loại",
  trope: "Mô típ",
};

export function GenreManagerPage({
  stories,
  onNotify,
}: {
  stories: StoryRow[];
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
}) {
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [focused, setFocused] = useState<CatalogItem | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function reload() {
    setLoading(true);
    setError("");
    try {
      const s = await apiRequest<StorySettings>("/story-settings");
      setCatalog(s.catalog);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void reload();
  }, []);

  const usageCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const s of stories) {
      if (s.genre) map.set(`genre:${s.genre}`, (map.get(`genre:${s.genre}`) || 0) + 1);
      if (s.trope) map.set(`trope:${s.trope}`, (map.get(`trope:${s.trope}`) || 0) + 1);
    }
    return map;
  }, [stories]);

  async function saveEntry(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await apiRequest("/story-catalog", {
        method: "POST",
        body: {
          kind: String(form.get("kind")),
          name: String(form.get("name")),
          weight: Number(form.get("weight")),
          locked: form.has("locked"),
        },
      });
      await reload();
      setFocused(undefined);
      onNotify("success", "Đã lưu danh mục thể loại / mô típ.");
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
        eyebrow="E09 · GENRE & TROPE MANAGER"
        title="Thể loại & Chủ đề"
        description="Quản lý danh mục thể loại, trope, trọng số chọn tự động và trạng thái khóa. Thuật toán chọn theo trọng số và lịch sử do Backend xử lý."
      />

      {error && <ErrorState message={error} onRetry={() => void reload()} />}

      {loading ? (
        <LoadingState rows={5} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
          <div className="asf-card asf-card-pad lg:col-span-2 flex flex-col gap-5">
            {Object.entries(KINDS).map(([kind, title]) => {
              const items = catalog.filter((x) => x.kind === kind);
              return (
                <section key={kind}>
                  <h2 className="text-base font-bold m-0 mb-3">
                    {title} ({items.length})
                  </h2>
                  <div className="flex flex-wrap gap-2">
                    {items.map((item) => {
                      const locked = Boolean(item.locked);
                      const used = usageCounts.get(`${kind}:${item.name}`) || 0;
                      const active = focused?.kind === item.kind && focused?.name === item.name;
                      return (
                        <button
                          key={item.name}
                          type="button"
                          onClick={() => setFocused(item)}
                          className={`asf-tab ${active ? "active" : ""}`}
                        >
                          {locked ? (
                            <Lock className="w-3.5 h-3.5 text-amber-500" />
                          ) : (
                            <Unlock className="w-3.5 h-3.5 text-emerald-500" />
                          )}
                          <span>
                            {item.name} · {locked ? "Khóa" : item.weight}
                          </span>
                          {used > 0 && (
                            <span className="text-[11px] opacity-70">({used})</span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </section>
              );
            })}
          </div>

          <div className="asf-card asf-card-pad">
            <h2 className="text-base font-bold m-0 mb-3 flex items-center gap-2">
              <Plus className="w-4 h-4 text-[var(--accent)]" />
              {focused ? "Cập nhật mục đã chọn" : "Thêm thể loại / mô típ"}
            </h2>
            <form key={JSON.stringify(focused)} onSubmit={saveEntry} className="flex flex-col gap-3">
              <label>
                Nhóm
                <select name="kind" defaultValue={focused?.kind || "genre"}>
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
                  defaultValue={focused?.name || ""}
                  placeholder="VD: Trọng sinh, Tu tiên..."
                />
              </label>
              <label>
                Trọng số (0–10000)
                <input
                  required
                  name="weight"
                  type="number"
                  min={0}
                  max={10000}
                  defaultValue={focused?.weight ?? 10}
                />
              </label>
              <label className="!flex items-center gap-2">
                <input
                  name="locked"
                  type="checkbox"
                  defaultChecked={Boolean(focused?.locked)}
                />
                <span>Khóa lựa chọn (không chọn tự động)</span>
              </label>
              <p className="text-xs text-[var(--text-muted)] m-0">
                Nhập tên mới để thêm mục mới. Đặt trọng số = 0 hoặc Khóa để loại khỏi vòng chọn tự
                động.
              </p>
              <div className="flex gap-2">
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  Lưu danh mục
                </button>
                {focused && (
                  <button
                    type="button"
                    className="btn btn-outline"
                    onClick={() => setFocused(undefined)}
                  >
                    Thêm mục khác
                  </button>
                )}
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
