import { useRef, useState } from "react";
import { AlertTriangle, Volume2, RotateCw } from "lucide-react";

export function AudioPlayer({
  src,
  stale = false,
  title,
}: {
  src: string;
  stale?: boolean;
  title?: string;
}) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [loadError, setLoadError] = useState("");
  const [volume, setVolume] = useState(1);
  const [rate, setRate] = useState(1);

  function reload() {
    setLoadError("");
    if (audioRef.current) {
      audioRef.current.load();
    }
  }

  return (
    <div className="flex flex-col gap-2 p-3 rounded-lg bg-[var(--surface-2)] border border-[var(--border)]">
      {stale && (
        <div className="asf-alert asf-alert-warning flex items-center gap-2 text-xs">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>
            Audio này thuộc phiên bản kịch bản cũ (STALE). Không dùng làm thành phẩm cho phiên bản mới.
          </span>
        </div>
      )}
      {title && <div className="text-xs font-semibold text-[var(--text-muted)]">{title}</div>}
      <audio
        ref={audioRef}
        controls
        preload="none"
        src={src}
        className="w-full"
        onError={() =>
          setLoadError(
            "Không thể tải hoặc phát tệp audio. Kiểm tra kết nối Backend hoặc tính toàn vẹn artifact.",
          )
        }
        onCanPlay={() => setLoadError("")}
      />
      <div className="flex flex-wrap items-center gap-4 text-xs text-[var(--text-muted)]">
        <label className="!flex items-center gap-2 !m-0">
          <Volume2 className="w-3.5 h-3.5" />
          <span>Âm lượng {Math.round(volume * 100)}%</span>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={volume}
            aria-label="Âm lượng phát"
            onChange={(e) => {
              const v = Number(e.target.value);
              setVolume(v);
              if (audioRef.current) audioRef.current.volume = v;
            }}
          />
        </label>
        <label className="!flex items-center gap-2 !m-0">
          <span>Tốc độ</span>
          <select
            aria-label="Tốc độ phát"
            className="!py-1 !px-2 text-xs !w-auto !mt-0"
            value={rate}
            onChange={(e) => {
              const r = Number(e.target.value);
              setRate(r);
              if (audioRef.current) audioRef.current.playbackRate = r;
            }}
          >
            {[0.75, 1, 1.25, 1.5, 2].map((x) => (
              <option key={x} value={x}>
                {x}x
              </option>
            ))}
          </select>
        </label>
      </div>
      {loadError && (
        <div role="alert" className="asf-alert flex items-center justify-between gap-2 text-xs">
          <span>{loadError}</span>
          <button type="button" className="btn btn-outline btn-sm" onClick={reload}>
            <RotateCw className="w-3.5 h-3.5" />
            Tải lại
          </button>
        </div>
      )}
    </div>
  );
}
