import {useEffect, useRef, useState} from "react";
import {createRoot} from "react-dom/client";
import {BookOpen, Download, Feather, Pause, Play, Plus} from "lucide-react";
import "./script.css";

type Story = {preview:string|null;version:number;story_id:string; stage:string; title:string; chapters:number; score:number|null; cursor:string;
  cost:{input_tokens:number;output_tokens:number;cost_microusd:number}};
type Row = {id:string;title:string;status:string};
let csrf = "";
async function api(path:string, body?:object, key?:string) {
  const res=await fetch("/api/v1/"+path, body ? {method:"POST",headers:{"Content-Type":"application/json","X-CSRF":csrf,
    ...(key ? {"Idempotency-Key":key}: {})},body:JSON.stringify(body)} : {});
  const data=await res.json();
  if(!res.ok) throw Error(data.message || "Không thể xử lý yêu cầu. Hãy tải lại trang.");
  return data;
}

function Studio(){
  const [genres,setGenres]=useState<string[]>([]);
  const [genre,setGenre]=useState("Tự động");
  const [rows,setRows]=useState<Row[]>([]);
  const [story,setStory]=useState<Story>();
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const stop=useRef(false);
  const refresh=async()=>setRows(await api("scripts"));
  useEffect(()=>{api("session").then(s=>{csrf=s.csrf;setGenres(s.genres);return refresh()}).catch(e=>setError(e.message))},[]);
  async function run(action:()=>Promise<void>){
    setBusy(true); setError(""); stop.current=false;
    try {await action();await refresh()}
    catch(e){setError((e as Error).message)}
    finally {setBusy(false)}
  }
  async function advance(){
    if(!story)return;
    let current=story;
    const path="scripts/"+current.story_id;
    try {
      for(let n=0;n<64 && !stop.current;n++){
        if(["BLOCKED","COMPLETED","WAITING_APPROVAL"].includes(current.stage))break;
        current=await api(path+"/advance",{cursor:current.cursor});
        setStory(current);
      }
    } catch(e){setStory(await api(path));throw e}
  }
  const done=story?.stage==="COMPLETED";
  return <main>
    <header><Feather size={28}/> Xưởng kịch bản <small>LOCAL · gemma3:4b</small></header>
    <section><aside>
      <button disabled={busy} onClick={()=>{setStory(undefined);setError("")}}><Plus/> Truyện mới</button>
      <h3>Thư viện</h3>
      {rows.length===0 && <p>Chưa có kịch bản.</p>}
      {rows.map(row=><button className="row" disabled={busy} key={row.id} onClick={()=>run(async()=>setStory(await api("scripts/"+row.id)))}>
        <BookOpen size={18}/>{row.title}</button>)}
    </aside>
    <article>
      <label>30 PHÚT　 /　 7 CHƯƠNG</label>
      <h1>{story?.title || "Viết một câu chuyện"}</h1>
      {!story ? <>
        <p>Chọn thể loại để tạo đề cương, viết từng chương và kiểm duyệt ngay trên máy.</p>
        <label htmlFor="genre">Thể loại</label>
        <select id="genre" value={genre} onChange={e=>setGenre(e.target.value)}>
          {["Tự động",...genres].map(g=><option key={g}>{g}</option>)}
        </select>
        <button disabled={busy||!genres.length} onClick={()=>run(async()=>setStory(await api("scripts",{genre},crypto.randomUUID())))}>Tạo bản nháp</button>
      </> : <>
        <p role="status">{done?"Đã xuất kịch bản":story.stage==="BLOCKED"?"Chưa đạt kiểm duyệt":"Bước kế tiếp · "+story.stage}</p>
        <progress max={7} value={story.chapters}/>
        <p>{story.chapters}/7 chương　·　QC {story.score??"—"}/100</p>
        <p>{story.cost.input_tokens} token vào　·　{story.cost.output_tokens} token ra</p>
        {done ? <a href={"/api/v1/scripts/"+story.story_id+"/export"}><Download/> Tải kịch bản ZIP</a> :
        busy ? <button onClick={()=>stop.current=true}><Pause/> Dừng sau bước này</button> :
        story.stage==="WAITING_APPROVAL" ? <>
          <h2>Đọc thử · Bản {story.version}</h2>
          <p className="preview">{story.preview}</p>
          <button onClick={()=>run(async()=>setStory(await api("scripts/"+story.story_id+"/approve",{cursor:story.cursor})))}>Duyệt bản {story.version} để xuất</button>
        </> :
        story.stage!=="BLOCKED" && <button onClick={()=>run(advance)}><Play/> {story.stage==="SELECTION"?"Bắt đầu viết":story.stage==="P13"?"Xuất kịch bản":"Tiếp tục"}</button>}
      </>}
      {error && <p role="alert">{error}</p>}
      <footer>QC tối thiểu 85/100 · Phí API $0 · Không chuyển sang dịch vụ trả phí</footer>
    </article></section>
  </main>
}
createRoot(document.getElementById("root")!).render(<Studio/>);
