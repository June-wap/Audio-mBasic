import json
from hashlib import sha256
from time import time
from uuid import uuid4

from .db import DATA, transaction
from .mock import STAGES, Batch
from .story import catalog, pipeline, storage

LEASE = 15
ACTIONS = {
    "pause": ({"QUEUED", "RUNNING", "WAITING_RETRY"}, "PAUSED"),
    "resume": ({"PAUSED"}, "QUEUED"),
    "retry": ({"FAILED"}, "QUEUED"),
    "cancel": (
        {
            "QUEUED",
            "RUNNING",
            "PAUSED",
            "WAITING_RETRY",
            "WAITING_APPROVAL",
            "NEEDS_REVIEW",
            "FAILED",
        },
        "CANCELLED",
    ),
}


class Conflict(Exception):
    pass


def record(q, job, message):
    q(
        """INSERT INTO events(job_id,status,stage,progress,message,created_at)
         SELECT id,status,stage,progress,?,? FROM jobs WHERE id=?""",
        message,
        time(),
        job,
    )


def enqueue(q, job, index, digest, stages=STAGES):
    q(
        """INSERT INTO steps(job_id,stage,unit_index,input_hash,status)
         VALUES (?,?,?,?,'QUEUED')""",
        job,
        stages[index],
        index,
        digest,
    )


def submit(batch: Batch, key):
    config = batch.model_dump_json()
    with transaction(True) as q:
        old = q("SELECT * FROM batches WHERE request_key=?", key).first()
        if old:
            if old["config_json"] != config:
                raise Conflict("Mã yêu cầu đã dùng cho cấu hình khác.")
            return old["id"]
        bid = uuid4().hex
        q(
            "INSERT INTO batches VALUES(?,?,?,?,?)",
            bid,
            key,
            config,
            int(batch.budget_usd * 1000000),
            time(),
        )
        writing = isinstance(batch, catalog.StoryBatch)
        stages = pipeline.stages(batch.duration) if writing else STAGES
        common = catalog.settings(q) if writing else None
        for n in range(batch.quantity):
            job, story = uuid4().hex, uuid4().hex
            q(
                "INSERT INTO stories(id,title,genre_json) VALUES(?,?,?)",
                story,
                f"Mô phỏng {n + 1:02} · {bid[:6]}",
                json.dumps(batch.genre),
            )
            snapshot = catalog.pin(q, batch, n, story, common) if writing else config
            q(
                """INSERT INTO jobs(id,batch_id,story_id,status,stage,config_snapshot,created_at,updated_at)
                 VALUES(?,?,?,'QUEUED',?,?,?,?)""",
                job,
                bid,
                story,
                stages[0],
                snapshot,
                time(),
                time(),
            )
            enqueue(q, job, 0, sha256(snapshot.encode()).hexdigest(), stages)
            record(q, job, "Đã tạo nhiệm vụ mô phỏng")
        return bid


def control(job, action):
    allowed, target = ACTIONS[action]
    with transaction(True) as q:
        current = q("SELECT status,stage FROM jobs WHERE id=?", job).first()
        if not current:
            raise KeyError(job)
        if q("SELECT 1 FROM jobs WHERE id=? AND json_extract(config_snapshot, '$.studio') IS NOT NULL", job).first():
            raise Conflict("Dùng Xưởng Local để điều khiển kịch bản này.")
        if current["status"] not in allowed:
            raise Conflict("Trạng thái đã thay đổi hoặc thao tác không hợp lệ.")
        q(
            """UPDATE steps SET status=?,fencing_token=fencing_token+1,lease_until=NULL,
             worker_id=NULL,next_retry_at=0 WHERE job_id=? AND stage=?""",
            target,
            job,
            current["stage"],
        )
        q(
            """UPDATE jobs SET status=?,updated_at=?,error=NULL,retry_count=retry_count+?
             WHERE id=?""",
            target,
            time(),
            int(action == "retry"),
            job,
        )
        record(
            q,
            job,
            {
                "pause": "Đã tạm dừng",
                "resume": "Đã tiếp tục",
                "cancel": "Đã hủy",
                "retry": "Thử lại thủ công",
            }[action],
        )


def claim(worker):
    with transaction(True) as q:
        now = time()
        row = q(
            """SELECT s.*,j.story_id,j.config_snapshot FROM steps s JOIN jobs j ON j.id=s.job_id
                   WHERE (s.status IN ('QUEUED','WAITING_RETRY') AND s.next_retry_at<=?)
                   OR (s.status='RUNNING' AND s.lease_until<=?) ORDER BY s.id LIMIT 1""",
            now,
            now,
        ).first()
        if not row:
            return None
        task = dict(row)
        task["fencing_token"] += 1
        task["attempts"] += 1
        q(
            """UPDATE steps SET worker_id=?,status='RUNNING',lease_until=?,heartbeat=?,
             attempts=attempts+1,fencing_token=fencing_token+1 WHERE id=?""",
            worker,
            now + LEASE,
            now,
            task["id"],
        )
        job = task["job_id"]
        q(
            "UPDATE jobs SET status='RUNNING',error=NULL,updated_at=? WHERE id=?",
            now,
            job,
        )
        record(
            q,
            job,
            "Khôi phục bước bị ngắt" if row["status"] == "RUNNING" else "Bắt đầu bước",
        )
        return task


def owns(q, task):
    return (
        q(
            """SELECT 1 FROM steps WHERE id=? AND fencing_token=?
                AND status='RUNNING' AND lease_until>?""",
            task["id"],
            task["fencing_token"],
            time(),
        ).first()
        is not None
    )


def heartbeat(task):
    with transaction(True) as q:
        if not owns(q, task):
            return False
        q(
            "UPDATE steps SET heartbeat=?,lease_until=? WHERE id=?",
            time(),
            time() + LEASE,
            task["id"],
        )
        return True


def checkpoint(job, all_steps=False):
    with transaction() as q:
        rows = q(
            """SELECT a.* FROM steps s JOIN artifacts a ON a.id=s.output_artifact_id
                    WHERE s.job_id=? ORDER BY unit_index""",
            job,
        ).all()
    previous = None
    records = {}
    parents = []
    for row in rows:
        path = (DATA / row["path"]).resolve()
        if not path.is_relative_to(DATA) or not path.is_file():
            raise ValueError("Thiếu tệp checkpoint")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Checksum checkpoint không khớp")
        previous = json.loads(raw)
        if all_steps:
            records[row["kind"]] = previous
        parents = [row["id"]]
    return records if all_steps else previous, parents


def finish(task, output, parents):
    aid = uuid4().hex
    path = DATA / "workspace" / task["story_id"] / (aid + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(output, ensure_ascii=False, indent=2).encode()
    digest = sha256(raw).hexdigest()
    job, index = task["job_id"], task["unit_index"] + 1
    with transaction(True) as q:
        if not owns(q, task):
            return False
        q.write_new(path, raw)
        q(
            "INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)",
            aid,
            task["story_id"],
            task["stage"],
            1,
            str(path.relative_to(DATA)),
            digest,
            json.dumps(parents),
            time(),
        )
        q(
            """UPDATE steps SET status='COMPLETED',output_artifact_id=?,lease_until=NULL
             WHERE id=?""",
            aid,
            task["id"],
        )
        cfg = json.loads(task["config_snapshot"])
        stages = STAGES
        if cfg.get("engine") == "story_mock":
            stages = pipeline.stages(cfg["duration"])
            storage.save(q, task, output, aid)
        done = index == len(stages)
        if not done:
            enqueue(q, job, index, digest, stages)
        q(
            """UPDATE jobs SET status=?,stage=?,progress=?,updated_at=? WHERE id=?""",
            "COMPLETED" if done else "QUEUED",
            stages[-1] if done else stages[index],
            index * 100 // len(stages),
            time(),
            job,
        )
        record(
            q, job, "Hoàn tất mô phỏng" if done else "Đã lưu kết quả " + task["stage"]
        )
        return True


def fail(task, message, transient=False):
    with transaction(True) as q:
        if not owns(q, task):
            return
        retry = transient and task["attempts"] <= 3
        state = "WAITING_RETRY" if retry else "FAILED"
        delay = 2 ** task["attempts"] if retry else 0
        q(
            "UPDATE steps SET status=?,next_retry_at=?,lease_until=NULL WHERE id=?",
            state,
            time() + delay,
            task["id"],
        )
        q(
            "UPDATE jobs SET status=?,error=?,retry_count=retry_count+?,updated_at=? WHERE id=?",
            state,
            message,
            int(retry),
            time(),
            task["job_id"],
        )
        record(q, task["job_id"], message)
