const labels: Record<string, string> = {
  hook: "Mở đầu",
  logic: "Logic",
  character: "Nhân vật",
  pacing: "Nhịp kể",
  originality: "Khác biệt",
  emotion: "Cảm xúc",
  audio_prose: "Văn phong audio",
  ending: "Kết thúc",
};
const stages: Record<string, string> = {
  READY: "Đủ điều kiện duyệt",
  NEEDS_REVIEW: "Cần rà soát",
  UNCHECKED: "Chưa kiểm tra",
  CHECK: "Đang kiểm tra",
  REWRITE: "Đang sửa",
};
export type QualityData = {
  stage: string;
  history: {
    round: number;
    before_version: number;
    after_version: number;
    details: { chapter: number };
  }[];
  report: null | {
    version: number;
    total: number;
    threshold: number;
    coverage: string;
    scores: Record<string, number>;
    limits: Record<string, number>;
    issues: {
      id: string;
      chapter_id: number;
      location: string;
      description: string;
      evidence: string;
      required_action: string;
      severity: string;
    }[];
    matches: {
      story_id: string;
      title: string;
      version: number;
      sha256: boolean;
      normalized: boolean;
      ngram: number;
      simhash_distance: number;
      plot: string[];
      decision: string;
    }[];
  };
};
export function Quality({
  data,
  disabled,
  review,
  edit,
}: {
  data: QualityData;
  disabled: boolean;
  review: (rewrite: boolean) => void;
  edit: (i: number) => void;
}) {
  const r = data.report;
  return (
    <section className="quality" aria-label="Kiểm duyệt chất lượng">
      <div className="actions">
        <strong>Kiểm duyệt · MOCK</strong>
        <span>{stages[data.stage] ?? data.stage}</span>
      </div>
      <p>Chỉ kiểm tra kỹ thuật tại máy. LIVE chưa được nghiệm thu.</p>
      <div className="actions">
        <button
          className="outlineBtn"
          disabled={disabled}
          onClick={() => review(false)}
        >
          Kiểm tra lại
        </button>
        <button
          className="outlineBtn"
          disabled={
            disabled || data.history.length >= 2 || data.stage === "READY"
          }
          onClick={() => review(true)}
        >
          Tự sửa MOCK ({data.history.length}/2)
        </button>
      </div>
      {r && (
        <>
          <h3>
            {r.total}/100 · Ngưỡng {r.threshold} · v{r.version}
          </h3>
          <small>{r.coverage}</small>
          <div className="criteria">
            {Object.entries(r.scores).map(([key, value]) => (
              <div key={key}>
                {labels[key]}{" "}
                <b>
                  {value}/{r.limits[key]}
                </b>
                <progress value={value} max={r.limits[key]} />
              </div>
            ))}
          </div>
          <strong>
            {r.issues.length} lỗi · High và Critical luôn chặn duyệt
          </strong>
          {r.issues.map((x) => (
            <div className="finding" key={x.id}>
              <b>
                {x.severity.toUpperCase()} · {x.location}
              </b>{" "}
              — {x.description}
              <blockquote>{x.evidence}</blockquote>
              <p>{x.required_action}</p>
              {!!x.chapter_id && (
                <button
                  className="outlineBtn"
                  disabled={disabled}
                  onClick={() => edit(x.chapter_id - 1)}
                >
                  Sửa chương {x.chapter_id}
                </button>
              )}
            </div>
          ))}
          <details>
            <summary>So trùng trong kho ({r.matches.length})</summary>
            {!r.matches.length && <p>Chưa có truyện khác để so sánh.</p>}
            {r.matches.map((m) => (
              <p key={m.story_id}>
                <b>
                  {m.title} · v{m.version}
                </b>{" "}
                ·{" "}
                {m.sha256
                  ? "Trùng SHA-256"
                  : m.normalized
                    ? "Trùng sau chuẩn hóa"
                    : m.decision === "reject"
                      ? "Trùng cao"
                      : m.decision === "review"
                        ? "Cần đối chiếu"
                        : "Khác biệt"}{" "}
                · N-gram {(100 * m.ngram).toFixed(1)}% · Khoảng cách SimHash{" "}
                {m.simhash_distance}/64 · {m.plot.length}/6 phần cốt truyện
                giống nhau
              </p>
            ))}
          </details>
        </>
      )}
      <details>
        <summary>Lịch sử viết lại ({data.history.length}/2)</summary>
        {data.history.map((h) => (
          <p key={h.round}>
            Vòng {h.round} · Chương {h.details.chapter} · v{h.before_version} →
            v{h.after_version}
          </p>
        ))}
      </details>
    </section>
  );
}
