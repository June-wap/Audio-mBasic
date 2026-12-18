"""Persistent script scheduler queue, worker lease ownership, and disk usage checks."""
import shutil
from pathlib import Path
from threading import Event, Thread
from time import time

from .ai.contracts import Fault
from .ai.hybrid import WAIT
from .db import DATA, transaction

LEASE_SECONDS = 30.0
STRATEGIES = ("manual", "semi", "auto")
STATES = (
    *WAIT, "WAITING_REVIEW", "IDLE",
    "QUEUED",
    "RUNNING",
    "PAUSED",
    "WAITING_RETRY",
    "WAITING_APPROVAL",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
)
ACTIONS = {
    "pause": ({"QUEUED", "RUNNING", "WAITING_RETRY"}, "PAUSED"),
    "resume": ({"PAUSED"}, "QUEUED"),
    "retry": ({"FAILED", "CANCELLED", "WAITING_RETRY"}, "QUEUED"),
    "cancel": (
        {"QUEUED", "RUNNING", "PAUSED", "WAITING_RETRY", "WAITING_APPROVAL", "FAILED"},
        "CANCELLED",
    ),
}
ACTIONS["cancel"][0].update(WAIT | {"WAITING_REVIEW", "IDLE"})
ACTIVE_STATES = WAIT | {"WAITING_REVIEW", "QUEUED", "RUNNING", "PAUSED", "WAITING_RETRY", "WAITING_APPROVAL"}


def ensure_table(q):
    q(
        """CREATE TABLE IF NOT EXISTS script_queue(
            story_id TEXT PRIMARY KEY,
            strategy TEXT NOT NULL DEFAULT 'manual'
                CHECK(strategy IN ('manual', 'semi', 'auto')),
            state TEXT NOT NULL DEFAULT 'QUEUED'
                CHECK(state IN ('IDLE', 'WAITING_QUOTA', 'WAITING_GEMINI_REWRITE', 'WAITING_REVIEW', 'QUEUED', 'RUNNING', 'PAUSED', 'WAITING_RETRY',
                                'WAITING_APPROVAL', 'COMPLETED', 'FAILED', 'CANCELLED')),
            run_at REAL NOT NULL DEFAULT 0,
            owner TEXT,
            lease_until REAL,
            error TEXT,
            updated REAL NOT NULL
        )"""
    )
    q(
        "CREATE INDEX IF NOT EXISTS idx_script_queue_state_run_at "
        "ON script_queue(state, run_at)"
    )


def check_owner(q, sid, owner=None):
    """Verify worker lease ownership (or ensure no active worker holds sid when owner is None)."""
    ensure_table(q)
    row = q(
        "SELECT story_id, state, owner, lease_until FROM script_queue WHERE story_id=?",
        sid,
    ).first()
    now = time()
    if owner is None:
        if (
            row
            and row["state"] == "RUNNING"
            and row["owner"]
            and (row["lease_until"] or 0) > now
        ):
            raise Fault(
                "ownership",
                f"Kịch bản đang được worker '{row['owner']}' xử lý.",
                409,
            )
        return True
    if (
        not row
        or row["state"] != "RUNNING"
        or row["owner"] != owner
        or (row["lease_until"] or 0) <= now
    ):
        raise Fault(
            "ownership",
            "Worker không giữ quyền sở hữu hợp lệ hoặc lease đã hết hạn.",
            409,
        )
    return True


def _enqueue_in_tx(q, story_id, strategy="semi", run_at=None, deduplicate=True, now=None):
    ensure_table(q)
    if strategy not in STRATEGIES:
        raise Fault("validation", f"Chiến lược không hợp lệ: {strategy}", 400)
    ts = time() if now is None else float(now)
    due = ts if run_at is None else float(run_at)
    old = q("SELECT * FROM script_queue WHERE story_id=?", story_id).first()
    if old:
        if deduplicate and (old["state"] in ACTIVE_STATES or old["state"] == "COMPLETED"):
            item = dict(old)
            item["deduplicated"] = True
            return item
        q(
            """UPDATE script_queue
               SET strategy=?, state='QUEUED', run_at=?, owner=NULL,
                   lease_until=NULL, error=NULL, updated=?
               WHERE story_id=?""",
            strategy,
            due,
            ts,
            story_id,
        )
    else:
        q(
            """INSERT INTO script_queue(
                   story_id, strategy, state, run_at, owner, lease_until, error, updated
               ) VALUES(?, ?, 'QUEUED', ?, NULL, NULL, NULL, ?)""",
            story_id,
            strategy,
            due,
            ts,
        )
    row = q("SELECT * FROM script_queue WHERE story_id=?", story_id).first()
    item = dict(row)
    item["deduplicated"] = False
    return item


def enqueue(story_id, strategy="semi", run_at=None, *, q=None, deduplicate=True, now=None):
    if q is not None:
        return _enqueue_in_tx(q, story_id, strategy, run_at, deduplicate, now)
    with transaction(True) as tx:
        return _enqueue_in_tx(tx, story_id, strategy, run_at, deduplicate, now)


def enqueue_batch(story_ids, strategy="semi", stagger_seconds=0.0, start_at=None):
    base = time() if start_at is None else float(start_at)
    items = []
    with transaction(True) as q:
        for idx, sid in enumerate(story_ids):
            due = base + idx * max(0.0, float(stagger_seconds))
            items.append(_enqueue_in_tx(q, sid, strategy, due, deduplicate=True, now=base))
    return items


def claim(owner, now=None, lease_ttl=LEASE_SECONDS, *, studio_only=False):
    if not owner or not str(owner).strip():
        raise Fault("validation", "Thiếu mã worker owner.", 400)
    ts = time() if now is None else float(now)
    with transaction(True) as q:
        ensure_table(q)
        row = q(
            """SELECT s.* FROM script_queue s LEFT JOIN jobs j ON j.story_id=s.story_id
               WHERE ((s.state IN ('QUEUED','WAITING_RETRY','WAITING_QUOTA','WAITING_GEMINI_REWRITE')
                        AND s.run_at <= ?) OR (s.state='RUNNING' AND COALESCE(s.lease_until,0) <= ?))
                 AND (?=0 OR (s.strategy IN ('semi','auto') AND
                       json_extract(j.config_snapshot,'$.engine')='story_local' AND
                       json_extract(j.config_snapshot,'$.studio') IS NOT NULL))
               ORDER BY CASE WHEN s.state='RUNNING' OR
                                  (j.progress>0 AND s.state='QUEUED') THEN 0
                             WHEN s.state='WAITING_GEMINI_REWRITE' THEN 1
                             WHEN s.state='WAITING_QUOTA' THEN 2 ELSE 3 END,
                        s.run_at ASC, s.updated ASC LIMIT 1""",
            ts, ts, int(studio_only),
        ).first()
        if not row:
            return None
        recovered = row["state"] == "RUNNING"
        q(
            """UPDATE script_queue
               SET state='RUNNING', owner=?, lease_until=?, updated=?
               WHERE story_id=?""",
            owner,
            ts + float(lease_ttl),
            ts,
            row["story_id"],
        )
        claimed = dict(q("SELECT * FROM script_queue WHERE story_id=?", row["story_id"]).first())
        claimed["recovered"] = recovered
        return claimed


def heartbeat(story_id, owner, now=None, lease_ttl=LEASE_SECONDS):
    ts = time() if now is None else float(now)
    with transaction(True) as q:
        ensure_table(q)
        row = q(
            """SELECT 1 FROM script_queue
               WHERE story_id=? AND state='RUNNING' AND owner=? AND COALESCE(lease_until, 0) > ?""",
            story_id,
            owner,
            ts,
        ).first()
        if not row:
            return False
        q(
            "UPDATE script_queue SET lease_until=?, updated=? WHERE story_id=?",
            ts + float(lease_ttl),
            ts,
            story_id,
        )
        return True


def release(story_id, owner, next_state="QUEUED", error=None, run_at=None, now=None):
    if next_state not in STATES:
        raise Fault("validation", f"Trạng thái không hợp lệ: {next_state}", 400)
    ts = time() if now is None else float(now)
    due = ts if run_at is None else float(run_at)
    with transaction(True) as q:
        ensure_table(q)
        row = q("SELECT * FROM script_queue WHERE story_id=?", story_id).first()
        if not row or row["state"] != "RUNNING" or row["owner"] != owner:
            raise Fault(
                "ownership",
                "Không thể giải phóng: worker không sở hữu nhiệm vụ này.",
                409,
            )
        q(
            """UPDATE script_queue
               SET state=?, owner=NULL, lease_until=NULL, error=?, run_at=?, updated=?
               WHERE story_id=?""",
            next_state,
            error,
            due,
            ts,
            story_id,
        )
        return dict(q("SELECT * FROM script_queue WHERE story_id=?", story_id).first())


def control(story_id, action, now=None):
    if action not in ACTIONS:
        raise Fault("validation", f"Thao tác không hợp lệ: {action}", 400)
    allowed, target = ACTIONS[action]
    ts = time() if now is None else float(now)
    with transaction(True) as q:
        ensure_table(q)
        row = q("SELECT * FROM script_queue WHERE story_id=?", story_id).first()
        if not row:
            raise Fault("not_found", "Không tìm thấy kịch bản trong hàng đợi.", 404)
        if row["state"] not in allowed:
            raise Fault(
                "conflict",
                f"Không thể '{action}' khi trạng thái đang là '{row['state']}'.",
                409,
            )
        if action == "retry" and row["strategy"] == "manual" and q(
            "SELECT 1 FROM jobs WHERE story_id=? AND json_extract(config_snapshot,'$.studio') IS NOT NULL", story_id
        ).first():
            target = "IDLE"
        clear_error = action in ("resume", "retry")
        next_run_at = ts if action in ("resume", "retry") else row["run_at"]
        q(
            """UPDATE script_queue
               SET state=?, owner=NULL, lease_until=NULL,
                   error=CASE WHEN ? THEN NULL ELSE error END,
                   run_at=?, updated=?
               WHERE story_id=?""",
            target,
            1 if clear_error else 0,
            next_run_at,
            ts,
            story_id,
        )
        return dict(q("SELECT * FROM script_queue WHERE story_id=?", story_id).first())


def recover_stale(now=None):
    ts = time() if now is None else float(now)
    with transaction(True) as q:
        ensure_table(q)
        stale = [
            r["story_id"]
            for r in q(
                "SELECT story_id FROM script_queue WHERE state='RUNNING' AND COALESCE(lease_until, 0) <= ?",
                ts,
            )
        ]
        if not stale:
            return 0
        q(
            """UPDATE script_queue
               SET state='WAITING_RETRY', owner=NULL, lease_until=NULL,
                   error='Worker mất kết nối (đã khôi phục lease)', updated=?
               WHERE state='RUNNING' AND COALESCE(lease_until, 0) <= ?""",
            ts,
            ts,
        )
        return len(stale)


def get_item(story_id):
    with transaction() as q:
        ensure_table(q)
        row = q("SELECT * FROM script_queue WHERE story_id=?", story_id).first()
        return dict(row) if row else None


def list_queue(state=None, limit=100):
    with transaction() as q:
        ensure_table(q)
        if state:
            rows = q(
                "SELECT * FROM script_queue WHERE state=? ORDER BY run_at ASC, updated DESC LIMIT ?",
                state,
                limit,
            )
        else:
            rows = q(
                "SELECT * FROM script_queue ORDER BY updated DESC, run_at ASC LIMIT ?",
                limit,
            )
        return [dict(r) for r in rows]


def disk_usage(path=None, warn_gb=2.0, critical_gb=0.5):
    target = Path(path or DATA).resolve()
    probe = target if target.exists() else target.parent
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    usage = shutil.disk_usage(probe)
    data_bytes = 0
    if target.exists():
        for entry in target.rglob("*"):
            if entry.is_file():
                try:
                    data_bytes += entry.stat().st_size
                except OSError:
                    pass
    free_gb = round(usage.free / (1024**3), 2)
    data_mb = round(data_bytes / (1024**2), 2)
    if free_gb <= critical_gb:
        level = "critical"
        warning = (
            f"Cảnh báo nghiêm trọng: Dung lượng trống chỉ còn {free_gb:.2f} GB "
            f"(dữ liệu dự án {data_mb:.1f} MB). Hãy giải phóng ổ đĩa ngay."
        )
    elif free_gb <= warn_gb:
        level = "warning"
        warning = (
            f"Cảnh báo dung lượng: Ổ đĩa chỉ còn {free_gb:.2f} GB trống "
            f"(dữ liệu dự án {data_mb:.1f} MB)."
        )
    else:
        level = "ok"
        warning = None
    return dict(
        path=str(target),
        total_bytes=usage.total,
        used_bytes=usage.used,
        free_bytes=usage.free,
        free_gb=free_gb,
        data_bytes=data_bytes,
        data_mb=data_mb,
        level=level,
        warning=warning,
    )


def run_once(owner):
    """Advance one explicitly scheduled offline checkpoint, never approve a story."""
    from .story import local
    if shutil.disk_usage(DATA).free < 512 * 1024**2:
        return None
    item = claim(owner, studio_only=True)
    if item is None:
        return None
    sid = item["story_id"]
    stop = Event()

    def pulse():
        while not stop.wait(LEASE_SECONDS / 3):
            if not heartbeat(sid, owner):
                return

    thread = Thread(target=pulse, daemon=True)
    thread.start()
    try:
        with transaction() as q:
            current = local.status(q, sid)
        if current["stage"] not in ("BLOCKED", "WAITING_APPROVAL", "COMPLETED"):
            current = local.advance(sid, current["cursor"], owner=owner)
            if current["queue_state"] in WAIT | {"WAITING_REVIEW"}:
                return get_item(sid)
        stage = current["stage"]
        state = {"BLOCKED": "WAITING_REVIEW", "WAITING_APPROVAL": "WAITING_APPROVAL",
                 "COMPLETED": "COMPLETED"}.get(stage, "QUEUED")
        return release(sid, owner, state)
    except Exception as exc:
        # Never persist untrusted exception text or overwrite a cancelled lease.
        try:
            return release(sid, owner, "FAILED", error=exc.code if isinstance(exc, Fault) else "checkpoint_failed")
        except Fault as lost:
            if lost.code != "ownership":
                raise lost from exc
            return get_item(sid)
    finally:
        stop.set()
        thread.join()
