import { useEffect, useRef, useState, type FormEvent } from "react";
import { Sparkles, CheckCircle2, Info, ShieldCheck } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { NavPageId, StorySettings, VoiceProfile } from "../types/api";
import { ErrorState, ModeIndicator, PageHeader } from "../components/ui";

type BusinessMode = "manual" | "semi" | "auto";

export function ProductionStudioPage({
  onCreated,
  onNotify,
  onNavigate,
}: {
  onCreated: (storyIds: string[], batchId: string) => void;
  onNotify: (tone: "success" | "error" | "info" | "warning", message: string) => void;
  onNavigate: (page: NavPageId) => void;
}) {
  const [settings, setSettings] = useState<StorySettings>({ catalog: [], prompts: [] });
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [quantity, setQuantity] = useState(1);
  const [duration, setDuration] = useState(45);
  const [genre, setGenre] = useState("Tự động");
  const [trope, setTrope] = useState("Tự động");
  const [voiceProfileId, setVoiceProfileId] = useState("");
  const [budgetUsd, setBudgetUsd] = useState("0");
  const [seed, setSeed] = useState("");
  const [businessMode, setBusinessMode] = useState<BusinessMode>("semi");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const idempotencyKey = useRef(crypto.randomUUID());

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      apiRequest<StorySettings>("/story-settings", { signal: controller.signal }),
      apiRequest<VoiceProfile[]>("/voices", { signal: controller.signal }),
    ])
      .then(([s, v]) => {
        setSettings(s);
        setVoices(v);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(String(err));
      });
    return () => controller.abort();
  }, []);

  function resetKey() {
    idempotencyKey.current = crypto.randomUUID();
  }

  const validQuantity = Number.isInteger(quantity) && quantity >= 1 && quantity <= 20;
  const validDuration = Number.isInteger(duration) && duration >= 30 && duration <= 60;
  const formValid = validQuantity && validDuration && businessMode === "semi";

  const activeGenres = settings.catalog.filter(
    (c) => c.kind === "genre" && !c.locked && c.weight > 0,
  );
  const activeTropes = settings.catalog.filter(
    (c) => c.kind === "trope" && !c.locked && c.weight > 0,
  );
  const selectedVoice = voices.find((v) => v.id === voiceProfileId);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    if (!validQuantity) {
      setError("Số lượng truyện phải nằm trong khoảng 1–20.");
      return;
    }
    if (!validDuration) {
      setError("Thời lượng mục tiêu phải nằm trong khoảng 30–60 phút.");
      return;
    }
    if (businessMode !== "semi") {
      setError("Backend V1.1 hiện chỉ hỗ trợ chế độ Bán tự động (semi).");
      return;
    }

    setBusy(true);
    setError("");
    try {
      const payload: Record<string, unknown> = {
        quantity,
        duration,
        genre,
        trope,
        mode: "semi",
        outputs: ["audio"],
        budget_usd: Number(budgetUsd) || 0,
        seed: seed.trim() ? Number(seed) : null,
      };
      if (voiceProfileId) {
        payload.voice_profile_id = voiceProfileId;
      }

      const res = await apiRequest<{
        batch_id: string;
        story_ids: string[];
        simulation: boolean;
      }>("/story-batches", {
        method: "POST",
        body: payload,
        idempotencyKey: idempotencyKey.current,
      });

      resetKey();
      onNotify(
        "success",
        `Đã đưa lô ${res.story_ids.length} truyện MOCK vào hàng đợi (${res.batch_id.slice(0, 8)}).`,
      );
      onCreated(res.story_ids, res.batch_id);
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
        eyebrow="E02 · PRODUCTION STUDIO (AUDIO-ONLY V1.1)"
        title="Sản xuất truyện Audio mới"
        description="Khởi tạo một truyện hoặc lô hàng loạt 1–20 truyện tiếng Việt (30–60 phút/truyện). Không yêu cầu cấu hình video, không xuất MP4."
        actions={<ModeIndicator simulation={true} />}
      />

      {error && <ErrorState message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
        <form
          onSubmit={handleSubmit}
          noValidate
          className="asf-card asf-card-pad lg:col-span-2 flex flex-col gap-4"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label>
              Số lượng truyện (1–20)
              <input
                type="number"
                name="quantity"
                min={1}
                max={20}
                value={quantity}
                onChange={(e) => {
                  setQuantity(Number(e.target.value));
                  resetKey();
                }}
                required
              />
              {!validQuantity && (
                <span className="text-xs text-[var(--danger-text)] mt-1 block">
                  Chỉ chấp nhận từ 1 đến 20 truyện mỗi lô.
                </span>
              )}
            </label>

            <div>
              <label>
                Thời lượng mục tiêu (30–60 phút)
                <input
                  type="number"
                  name="duration"
                  min={30}
                  max={60}
                  value={duration}
                  onChange={(e) => {
                    setDuration(Number(e.target.value));
                    resetKey();
                  }}
                  required
                />
              </label>
              <div className="flex gap-1.5 mt-2">
                {[30, 45, 60].map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    className={`btn btn-sm ${duration === preset ? "btn-primary" : "btn-outline"}`}
                    onClick={() => {
                      setDuration(preset);
                      resetKey();
                    }}
                  >
                    {preset} phút
                  </button>
                ))}
              </div>
              {!validDuration && (
                <span className="text-xs text-[var(--danger-text)] mt-1 block">
                  Thời lượng bắt buộc nằm trong khoảng 30–60 phút.
                </span>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <label>
              Thể loại
              <select
                name="genre"
                value={genre}
                onChange={(e) => {
                  setGenre(e.target.value);
                  resetKey();
                }}
              >
                <option value="Tự động">Tự động (theo trọng số &amp; lịch sử)</option>
                {activeGenres.map((g) => (
                  <option key={g.name} value={g.name}>
                    {g.name}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Chủ đề / Trope
              <select
                name="trope"
                value={trope}
                onChange={(e) => {
                  setTrope(e.target.value);
                  resetKey();
                }}
              >
                <option value="Tự động">Tự động</option>
                {activeTropes.map((t) => (
                  <option key={t.name} value={t.name}>
                    {t.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <label>
              Voice Profile mặc định (tùy chọn)
              <select
                name="voice_profile_id"
                value={voiceProfileId}
                onChange={(e) => {
                  setVoiceProfileId(e.target.value);
                  resetKey();
                }}
              >
                <option value="">Chọn sau ở Phòng Audio</option>
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} [{v.simulation ? "MOCK" : "LIVE"}]
                  </option>
                ))}
              </select>
            </label>

            <label>
              Ngân sách dự kiến (USD)
              <input
                type="number"
                name="budget_usd"
                min={0}
                step="0.01"
                value={budgetUsd}
                onChange={(e) => {
                  setBudgetUsd(e.target.value);
                  resetKey();
                }}
              />
            </label>

            <label>
              Seed tái lập (tùy chọn)
              <input
                type="number"
                name="seed"
                min={0}
                max={2147483647}
                placeholder="Ngẫu nhiên"
                value={seed}
                onChange={(e) => {
                  setSeed(e.target.value);
                  resetKey();
                }}
              />
            </label>
          </div>

          <div>
            <div className="text-sm font-semibold mb-2">Chế độ nghiệp vụ sản xuất</div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              {(
                [
                  {
                    id: "manual",
                    title: "Thủ công",
                    desc: "Chờ API hỗ trợ (FE-GAP-004)",
                    disabled: true,
                  },
                  {
                    id: "semi",
                    title: "Bán tự động (semi)",
                    desc: "Sinh kịch bản → Kiểm duyệt → Phê duyệt → Audio",
                    disabled: false,
                  },
                  {
                    id: "auto",
                    title: "Tự động hoàn toàn",
                    desc: "Chờ Automation/Scheduler API (FE-GAP-004)",
                    disabled: true,
                  },
                ] as const
              ).map((m) => (
                <button
                  key={m.id}
                  type="button"
                  disabled={m.disabled}
                  onClick={() => setBusinessMode(m.id)}
                  className={`p-3 rounded-lg border text-left transition ${
                    businessMode === m.id
                      ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                      : "border-[var(--border)] bg-[var(--surface-2)]"
                  } ${m.disabled ? "opacity-55 cursor-not-allowed" : "cursor-pointer"}`}
                >
                  <div className="font-semibold text-sm">{m.title}</div>
                  <div className="text-xs text-[var(--text-muted)] mt-0.5">{m.desc}</div>
                </button>
              ))}
            </div>
          </div>

          <div className="asf-alert asf-alert-info flex items-start gap-2 text-xs">
            <Info className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <strong>Phân biệt chế độ:</strong> Chế độ nghiệp vụ là quy trình duyệt (Bán tự động).
              Chế độ thực thi của <code>/api/v1/story-batches</code> hiện luôn là{" "}
              <strong>MOCK (0 USD)</strong> theo chính sách an toàn V1.1 — không tự gọi AI trả phí.
              Chọn model theo từng tác vụ được cấu hình tại{" "}
              <button
                type="button"
                className="underline font-semibold bg-transparent border-0 p-0 cursor-pointer"
                onClick={() => onNavigate("providers")}
              >
                Nhà cung cấp AI
              </button>
              .
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[var(--border)]">
            <span className="text-xs text-[var(--text-muted)] mono">
              Idempotency-Key: {idempotencyKey.current.slice(0, 12)}…
            </span>
            <button type="submit" className="btn btn-primary" disabled={busy || !formValid}>
              <Sparkles />
              {busy ? "Đang gửi lô sản xuất..." : `Tạo lô ${quantity} truyện Audio (MOCK)`}
            </button>
          </div>
        </form>

        <aside className="asf-card asf-card-pad flex flex-col gap-3">
          <h2 className="text-sm font-bold m-0 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[var(--accent)]" />
            Tóm tắt cấu hình lô
          </h2>
          <dl className="text-sm flex flex-col gap-2 m-0">
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Số lượng:</dt>
              <dd className="font-semibold m-0">{quantity} truyện</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Thời lượng / truyện:</dt>
              <dd className="font-semibold m-0">
                {duration} phút (~{(duration * 230).toLocaleString("vi-VN")} đơn vị)
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Thể loại:</dt>
              <dd className="font-semibold m-0">{genre}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Chủ đề / Trope:</dt>
              <dd className="font-semibold m-0">{trope}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Giọng đọc:</dt>
              <dd className="font-semibold m-0">{selectedVoice ? selectedVoice.name : "Chọn sau"}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Đầu ra:</dt>
              <dd className="font-semibold m-0">Audio-Only (MP3/WAV/SRT/ASS)</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[var(--text-muted)]">Chế độ thực thi:</dt>
              <dd className="m-0">
                <ModeIndicator simulation={true} />
              </dd>
            </div>
          </dl>
          <div className="text-xs text-[var(--text-muted)] pt-3 border-t border-[var(--border)] flex items-start gap-2">
            <ShieldCheck className="w-4 h-4 shrink-0 text-emerald-500 mt-0.5" />
            <span>
              Chống gửi trùng bằng khóa Idempotency-Key. Bấm nhiều lần sẽ không tạo trùng lô.
            </span>
          </div>
        </aside>
      </div>
    </div>
  );
}
