import {useEffect, useState} from "react";
import type {Story} from "./scriptTypes";

type Api = <T>(path: string, options?: {method?: string; body?: object}) => Promise<T>;
type Run = (action: () => Promise<void>) => Promise<void>;
type Helpers = {api: Api; run: Run; busy: boolean};
export type Gemini = {
  status: string; model?: string; project?: string; evidence?: string; expires_at?: number; request_cap?: number;
  billing?: string; limits?: {rpm:number; tpm:number; rpd:number};
  quota: {actual: string; remaining_rpm?: number; remaining_tpm?: number; remaining_rpd?: number; cooldown_until?: number; day_retry_at?: number};
};
export type Catalog = {genres: string[]; tropes: string[]; rules: Rule[]};
type Rule = {genre?:string;trope?:string;duration?:number;id: string; name: string; description: string; mandatory: boolean; version: string};
type Choices = {genres: string[]; tropes: string[]; disabled: string[]};
const time = (epoch?: number) => epoch ? new Date(epoch*1000).toLocaleString("vi-VN") : "—";
const json = (value: unknown) => JSON.stringify(value,null,2);
const toggle = (values:string[], item:string) => values.includes(item) ? values.filter(x => x !== item) : [...values,item];
export function parseJson(raw: string) {
  try {
    const value = JSON.parse(raw);
    if (value && typeof value === "object" && !Array.isArray(value)) return value;
  } catch { /* Never echo the submitted content in a parse error. */ }
  throw new Error("Hãy nhập một đối tượng JSON hợp lệ.");
}

export function GeminiStatus({info}: {info?: Gemini}) {
  const q = info?.quota;
  return <div className="hy-info">
    <strong>Gemini Free · {info?.status ?? "UNKNOWN"}</strong>
    {info?.project && <p>{info.project} · {info.model} · {info.evidence} · Xác nhận đến {time(info.expires_at)}</p>}
    <p>Quota thực tế {q?.actual ?? "UNKNOWN"} · Còn lại ước tính {q?.remaining_rpm ?? "—"} RPM / {q?.remaining_tpm ?? "—"} TPM / {q?.remaining_rpd ?? "—"} RPD</p>
    {info?.request_cap && <p>Giới hạn {info.request_cap} request Gemini, gồm kiểm tra model và lần thử lại · Chờ đến {time(Math.max(q?.cooldown_until || 0, q?.remaining_rpd === 0 ? q.day_retry_at || 0 : 0))}</p>}
  </div>;
}

export function GeminiForm({api,run,busy,info,update}: Helpers & {info?: Gemini; update: (v:Gemini) => void}) {
  return <section className="card">
    <h3>Xác minh Gemini Free Tier</h3>
    <GeminiStatus info={info}/>
    <p>Google có thể sử dụng dữ liệu Free Tier để cải thiện sản phẩm. Chỉ dùng nội dung được phép chia sẻ. Kiểm tra khóa thuộc đúng dự án đã tắt thanh toán và giá đầu vào, đầu ra đều miễn phí.</p>
    <form autoComplete="off" onSubmit={e => {
      e.preventDefault();
      const form = e.currentTarget;
      const data = new FormData(form);
      const input = form.elements.namedItem("api_key") as HTMLInputElement;
      input.value = "";
      void run(async () => {
        const body = {project:data.get("project"),model:data.get("model"),evidence:data.get("evidence"),
          billing_disabled:data.has("billing_disabled"),free_confirmed:data.has("free_confirmed"),owner_approved:data.has("owner_approved"),
          rpm:Number(data.get("rpm")),tpm:Number(data.get("tpm")),rpd:Number(data.get("rpd")),request_cap:Number(data.get("request_cap")),
          api_key:data.get("api_key") || undefined};
        const pending = api<Gemini>("system/gemini",{body});
        data.delete("api_key");
        body.api_key = undefined;
        update(await pending);
        form.reset();
      });
    }}>
      <div className="form-grid">
        <label>Khóa Gemini · Windows Credential Manager
          <input name="api_key" type="password" autoComplete="off" maxLength={512} required={info?.status==="NOT_CONFIGURED"} placeholder="Để trống khi xác nhận lại"/>
        </label>
        <label>Project ID<input type="text" name="project" required minLength={3} maxLength={63} defaultValue={info?.project}/></label>
        <label>Model ID đã kiểm tra<input type="text" name="model" required defaultValue={info?.model}/></label>
        <label>Nguồn xác minh<select name="evidence"><option value="AI_STUDIO">Google AI Studio</option><option value="CLOUD_CONSOLE">Google Cloud Console</option></select></label>
        {["rpm","tpm","rpd","request_cap"].map(n=><label key={n}>{n==="request_cap"?"Lượt sinh tối đa cho một truyện":n.toUpperCase()+" tối đa"}
          <input name={n} type="number" min={1} max={n==="request_cap"?500:undefined} required/>
        </label>)}
      </div>
      <label><input type="checkbox" name="billing_disabled" required/> Dự án của khóa này đã tắt thanh toán.</label>
      <label><input type="checkbox" name="free_confirmed" required/> Tôi đã đối chiếu model và Free Tier của dự án với bảng giá hiện hành.</label>
      <label><input type="checkbox" name="owner_approved" required/> Cho phép gửi nội dung và dùng quota cho một truyện 30 phút trong giới hạn trên.</label>
      <div className="row-actions">
        <button disabled={busy}>Lưu xác minh và hạn mức</button>
        {info?.status !== "NOT_CONFIGURED" && <button type="button" className="btn-secondary" disabled={busy} onClick={()=>{
          if (window.confirm("Thu hồi quyền dùng Gemini và xóa khóa đã lưu trên máy?")) void run(async()=>update(await api<Gemini>("system/gemini",{method:"DELETE"})));
        }}>Thu hồi khóa</button>}
      </div>
    </form>
  </section>;
}

export const presets = {
  GPT_GEMINI_FREE:"GPT + Gemini Free",
  GPT_MANUAL_GEMINI_FREE:"GPT thủ công + Gemini Free",
  GEMINI_FREE_ONLY:"Gemini Free Only",
  LOCAL:"Local Offline",
};
export type Preset = keyof typeof presets;
export function Routing({preset,production,setPreset,setProduction}: {
  preset:Preset; production:string; setPreset:(v:Preset)=>void; setProduction:(v:string)=>void;
}) {
  const planning = {GPT_GEMINI_FREE:"GPT Account",GPT_MANUAL_GEMINI_FREE:"ChatGPT · nhập JSON",GEMINI_FREE_ONLY:"Gemini Free",LOCAL:"Gemma 3 4B"}[preset];
  return <>
    <div className="form-grid">
      <label>Tuyến sản xuất<select value={preset} onChange={e=>setPreset(e.target.value as Preset)}>
        {Object.entries(presets).map(([id,name])=><option value={id} key={id}>{name}</option>)}
      </select></label>
      {preset!=="LOCAL" && <label>Khi hết quota<select value={production} onChange={e=>setProduction(e.target.value)}>
        <option value="QUALITY_FIRST">Quality First · chờ quota</option>
        <option value="SMART_HYBRID">Smart Hybrid · viết nháp Local</option>
        <option value="CONTINUOUS_PRODUCTION">Continuous Production · tiếp tục việc độc lập</option>
      </select></label>}
    </div>
    <div className="hy-routes">
      <div>P01–P05 · Ý tưởng và dàn ý<strong>{planning}</strong></div>
      <div>P06–P08 · Viết và kiểm chương<strong>{preset==="LOCAL"?planning:"Gemini Free"}</strong></div>
      <div>P09 · Kiểm toàn truyện<strong>{planning}</strong></div>
      <div>P10 · Sửa chương<strong>{preset==="LOCAL"?planning:"Gemini Free"}</strong></div>
      <div>P11–P13 · So trùng và xuất<strong>Thuật toán cục bộ</strong></div>
    </div>
  </>;
}

export function Rules({api,run,busy,catalog,choices,onChange,duration}:Helpers & {
  catalog:Catalog; choices:Choices; onChange:(v:Choices)=>void; duration:number;
}) {
  const [preview,setPreview] = useState<{rules:Rule[];versions:unknown}>();
  const [filter,setFilter] = useState("");
  useEffect(()=>setPreview(undefined),[choices]);
  function applies(r:Rule, c:Choices) {
    return (!r.genre || c.genres.includes(r.genre)) && (!r.trope || c.tropes.includes(r.trope)) && (!r.duration || duration===r.duration);
  }
  function change(field:keyof Choices,item:string) {
    setPreview(undefined);
    const next = {...choices,[field]:toggle(choices[field],item)};
    next.disabled = next.disabled.filter(id=>catalog.rules.some(r=>r.id===id && applies(r,next)));
    onChange(next);
  }
  return <details className="hy-details">
    <summary>Quy tắc sáng tác · {choices.genres.join(" + ") || "Chọn thể loại"} · {choices.tropes.length} mô típ</summary>
    {(["genres","tropes"] as const).map(field=><div key={field}>
      <h4>{field==="genres"?"Thể loại kết hợp":"Mô típ tùy chọn"}</h4>
      <div className="hy-checks">{catalog[field].map(item=><label key={item}><input type="checkbox" checked={choices[field].includes(item)} onChange={()=>change(field,item)}/> {item}</label>)}</div>
    </div>)}
    <button className="btn-secondary" disabled={busy || !choices.genres.length} onClick={()=>run(async()=>{
      setPreview(await api("system/contract",{body:{...choices,duration}}));
    })}>Kiểm tra tổ hợp và xem hợp đồng</button>
    {preview && <details><summary>Hợp đồng · {json(preview.versions)}</summary><pre>{json(preview)}</pre></details>}
    <input type="search" placeholder="Tìm quy tắc theo tên hoặc mã…" value={filter} onChange={e=>setFilter(e.target.value)}/>
    <div className="hy-scroll">{catalog.rules.filter(r=>applies(r,choices) && (r.id+" "+r.name+" "+r.description).toLowerCase().includes(filter.toLowerCase())).map(r=>
      <label key={r.id}><input type="checkbox" disabled={r.mandatory} checked={!choices.disabled.includes(r.id)} onChange={()=>change("disabled",r.id)}/>
        {r.id} · {r.genre || r.trope || "Chung"} · {r.name} · {r.mandatory?"Bắt buộc":"Gợi ý"} · v{r.version}<span>{r.description}</span>
      </label>)}</div>
  </details>;
}

export function ManualPlan({api,run,busy,raw,update}:Helpers & {raw:string;update:(v:string)=>void}) {
  const [schema,setSchema] = useState<unknown>();
  const [ok,setOk] = useState(false);
  return <div className="hy-details">
    <label>Hồ sơ ChatGPT · JSON P01–P05
      <textarea rows={6} value={raw} onChange={e=>{setOk(false);update(e.target.value)}} placeholder="Ý tưởng, đánh giá, Story Bible, dàn ý và mở đầu"/>
    </label>
    <div className="row-actions">
      <button className="btn-secondary" disabled={busy} onClick={()=>run(async()=>setSchema(await api("system/plan-schema")))}>Xem cấu trúc JSON</button>
      <button disabled={busy || !raw} onClick={()=>run(async()=>{
        await api("system/plan",{body:{duration:30,plan:parseJson(raw)}});setOk(true);
      })}>Kiểm tra hồ sơ</button>
      {ok && <strong>Hồ sơ hợp lệ</strong>}
    </div>
    {!!schema && <pre>{json(schema)}</pre>}
  </div>;
}

export function Evidence({story}: {story:Story}) {
  return <div className="hy-info">
    <strong>{story.simulation?"MOCK · ":""}{story.provider || story.mode} · {story.model || "—"} · {story.queue_state}</strong>
    <p>{story.production_mode} · {story.cost.calls ?? "—"} lượt · Phí API ghi nhận ${story.cost.cost_microusd/1000000} · {story.pending_rewrites?.length ?? 0} chương chờ sửa</p>
    {story.switch_reason && <p>Đổi model do {story.switch_reason}</p>}
    {story.queue_state?.startsWith("WAITING_") && <p>Thời điểm thử lại {time(story.run_at)}</p>}
    {!!story.provenance?.length && <details><summary>Nguồn và mức sử dụng theo chương</summary><div className="table-wrap">
      <table className="queue-table"><thead><tr><th>Bước</th><th>Nguồn</th><th>Model</th><th>Token vào / ra</th><th>Trạng thái</th><th>Thời gian</th></tr></thead>
      <tbody>{story.provenance.map((p,i)=><tr key={i}><td>{p.stage}</td><td>{p.provider}</td><td>{p.model}</td><td>{p.input_tokens} / {p.output_tokens}</td><td>{p.status} {p.switch_reason}</td><td>{time(p.timestamp)}</td></tr>)}</tbody></table>
    </div></details>}
  </div>;
}

type Report = {metrics:unknown;rewrites:unknown;bible:unknown;contract:unknown;reports:unknown;chapters:unknown;review_schema:unknown};
export function Quality({story,api,run,busy,update}:Helpers & {story:Story;update:(v:Story)=>void}) {
  const [report,setReport] = useState<Report>();
  const [review,setReview] = useState("");
  const [failed,setFailed] = useState(false);
  const path = "scripts/"+story.story_id;
  useEffect(()=>{
    let active = true;
    api<Report>(path+"/report").then(r=>{if(active)setReport(r)}).catch(()=>{if(active)setFailed(true)});
    return ()=>{active=false};
  },[path,api,story.cursor]);
  return <div className="hy-details">
    <h3>Vi phạm theo chương</h3>
    {story.issues?.map((issue,i)=><details key={i}><summary>Chương {issue.chapter_id} · {issue.severity} · {issue.rule_id || issue.type} · {issue.description}</summary>
      <p>{issue.evidence}</p><strong>{issue.required_action}</strong></details>)}
    {failed && <p role="alert">Không tải được báo cáo.</p>}
    {report && ([
      ["Thống kê theo bước và model",report.metrics],["Hợp đồng đã chốt",report.contract],["Hồ sơ truyện",report.bible],["Lịch sử sửa chương",report.rewrites],["Báo cáo trước và sau khi sửa",report.reports],["Nội dung từng chương",report.chapters],["Cấu trúc đánh giá P09",report.review_schema]
    ] as const).map(([title,value])=><details key={title}><summary>{title}</summary><pre>{json(value)}</pre></details>)}
    {story.stage==="P09" && story.preset==="GPT_MANUAL_GEMINI_FREE" && <>
      <label>Nhập đánh giá ChatGPT P09<textarea rows={5} value={review} onChange={e=>setReview(e.target.value)}/></label>
      <button disabled={busy || !review} onClick={()=>run(async()=>update(await api<Story>(path+"/review",{body:{cursor:story.cursor,review:parseJson(review)}})))}>Kiểm tra đánh giá</button>
    </>}
  </div>;
}
