"""Read-only P08 diagnostic. Source checkpoints are never advanced or copied to Git."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from time import monotonic


def read_checkpoint(source, sid, chapter):
    source = source.resolve()
    database = (source / "database/asf.sqlite").resolve()
    if not database.is_relative_to(source):
        raise ValueError("Đường dẫn DB nằm ngoài nguồn.")
    wal = database.with_name(database.name + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ValueError("Checkpoint nguồn còn WAL. Dừng phiên nguồn trước khi đọc.")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.row_factory = sqlite3.Row
        job = db.execute("SELECT id,config_snapshot FROM jobs WHERE story_id=?", (sid,)).fetchone()
        if job is None:
            raise ValueError("Không tìm thấy checkpoint nguồn.")
        config = json.loads(job["config_snapshot"])
        rows = db.execute("""
            SELECT a.kind,a.path,a.sha256 FROM steps s JOIN artifacts a ON a.id=s.output_artifact_id
            WHERE s.job_id=? AND a.story_id=? ORDER BY s.unit_index""", (job["id"], sid)).fetchall()
        template = db.execute("""
            SELECT p.template FROM prompts p JOIN story_prompts s ON s.prompt_id=p.id
            WHERE s.story_id=? AND p.task='P08'""", (sid,)).fetchone()
    records, hashes = {}, {}
    for row in rows:
        path = (source / row["path"]).resolve()
        if not path.is_relative_to(source):
            raise ValueError("Đường dẫn checkpoint nằm ngoài nguồn.")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Checksum checkpoint không khớp.")
        record = json.loads(raw)
        if record.get("mode") != "LOCAL" or record.get("simulation") is not False or record.get("stage") != row["kind"]:
            raise ValueError("Checkpoint nguồn phải là LOCAL thật.")
        records[row["kind"]] = record
        hashes[row["kind"]] = row["sha256"]
        if row["kind"] == f"P06-{chapter:02}":
            break
    from .pipeline import stages
    order = stages(config["duration"])
    expected = f"P06-{chapter:02}"
    if template is None or expected not in order or list(records) != order[:order.index(expected) + 1]:
        raise ValueError("Thiếu checkpoint theo đúng thứ tự hoặc prompt P08 đã ghim.")
    return config, records, hashes, template["template"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="ASF_DATA of the existing run")
    parser.add_argument("story_id")
    parser.add_argument("--chapter", type=int, default=1)
    parser.add_argument("--local-live", action="store_true", required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    target = Path(os.environ["ASF_DATA"]).resolve()
    if source == target or source.is_relative_to(target) or target.is_relative_to(source):
        parser.error("Replay cần ASF_DATA tách biệt khỏi nguồn.")
    endpoint = os.environ["ASF_SCRIPT_OLLAMA_URL"]
    from urllib.parse import urlsplit
    address = urlsplit(endpoint)
    if address.scheme != "http" or address.hostname != "127.0.0.1" or address.port in (None, 11434):
        parser.error("Chọn tiến trình Ollama loopback riêng, không dùng cổng mặc định.")
    from ..ai.contracts import Fault
    from ..ai.local_llm import LOCAL_DIGESTS, LocalOpenAIProvider, TruncatedOutput
    from ..core.gpu_coordinator import get_gpu_coordinator
    from . import catalog, gates, pipeline, route
    from .schemas import ChapterCheck

    config, records, hashes, template = read_checkpoint(source, args.story_id, args.chapter)
    qwen = "qwen2.5:7b-instruct-q4_K_M"
    if (config.get("engine"), config.get("local_review_model"), config.get("local_review_digest")) != (
        "story_local", qwen, LOCAL_DIGESTS[qwen]
    ):
        parser.error("Replay giữ nguyên model và digest Qwen đã ghim.")
    data = pipeline.unpack(records)
    number = f"{args.chapter:02}"
    chapter = data["P06-" + number]
    plan = data["P04"].chapters[args.chapter - 1]
    book = data["P03"]
    prior = data["CONTEXT-" + number].story_state
    prompt = catalog.render(template, dict(chapter=chapter.model_dump(), outline=plan.model_dump(),
                            fixed_bible=book.fixed.model_dump(), previous_state=prior.model_dump()))
    target.mkdir(parents=True, exist_ok=True)
    raw_path = target / "p08-raw.json"
    result_path = target / "p08-replay.json"
    if raw_path.exists() or result_path.exists():
        parser.error("Đã có kết quả trong runtime này. Giữ một lượt replay.")
    requests = 0

    class ReplayProvider(LocalOpenAIProvider):
        def generate(self, name, request):
            nonlocal requests
            if requests or name != qwen or request.task != "P08":
                raise Fault("replay_budget", "Đã hết một lượt suy luận P08.", 409)
            with raw_path.open("x", encoding="utf8") as raw:
                requests += 1
                try:
                    reply = super().generate(name, request)
                except TruncatedOutput as exc:
                    raw.write(exc.partial)
                    raise
                raw.write(reply.text)
                return reply

    def provider(*, num_ctx):
        return ReplayProvider(base_url=endpoint + "/v1", ollama_root_url=endpoint,
                              num_ctx=num_ctx, timeout=300, gpu_coordinator=get_gpu_coordinator())

    executor = route.ScriptExecution(args.story_id, config, provider)
    started = monotonic()
    result = dict(mode="LOCAL", simulation=False, source_sha256=hashes,
                  model=qwen, digest=LOCAL_DIGESTS[qwen], draft_units=len(chapter.text.split()))
    try:
        review, _ = executor.run("P08", prompt, ChapterCheck, (chapter, plan, book))
        result["schema_valid"] = True
        result["findings"], result["blocked"] = gates.chapter(data, number, review.model_dump(),
                                                            config.get("writing_contract"))
    except Fault as exc:
        result.update(schema_valid=False if exc.code == "schema" else None, error=exc.code, blocked=True)
    finally:
        result.update(requests=requests, usage=executor.attempts, seconds=round(monotonic() - started, 2))
        with result_path.open("x", encoding="utf8") as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
    print({key: result[key] for key in ("schema_valid", "requests", "blocked", "seconds")})


if __name__ == "__main__":
    main()
