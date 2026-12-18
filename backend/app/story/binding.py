"""Read-only handoff for the Audio owner. Call inside the caller's transaction."""

import json
from ..db import DATA
from .quality import gate
from ..ai.contracts import Fault


def approved_binding(q, sid, version, *, mode, expected=None):
    row = q(
        """SELECT s.approved_script_id,j.path,j.sha256 json_hash,t.sha256 text_hash
        FROM stories s JOIN artifacts j ON j.id=s.approved_script_id AND j.story_id=s.id
        JOIN artifacts t ON t.story_id=s.id AND t.version=j.version
        WHERE s.id=? AND j.kind='full_script.json' AND t.kind='full_script.txt'
        AND j.version=? AND s.script_version=j.version""",
        sid,
        version,
    ).first()
    try:
        if not row:
            raise ValueError
        gate(q, sid, version)
        path = (DATA / row["path"]).resolve()
        if not path.is_relative_to(DATA):
            raise ValueError
        script = json.loads(path.read_bytes())
        if script["story_id"] != sid or script["version"] != version:
            raise ValueError
    except (Fault, ValueError, KeyError, TypeError, IndexError, OSError):
        raise Fault(
            "approval_gate", "Kịch bản chưa duyệt hoặc đã thay đổi.", 409
        ) from None
    if mode not in ("MOCK", "LIVE") or (
        mode == "LIVE"
        and (script.get("mode") not in ("LIVE", "LOCAL") or script.get("simulation") is not False)
    ):
        raise Fault("mode_mismatch", "Cấm dùng bản MOCK cho LIVE.", 409)
    if script.get("mode") == "LOCAL":
        job = q("SELECT status,config_snapshot FROM jobs WHERE story_id=?", sid).first()
        cfg = json.loads(job["config_snapshot"])
        if (mode != "LIVE" or job["status"] != "COMPLETED" or cfg["engine"] != "story_local"
                or cfg.get("studio", {}).get("stages", {}).get("TTS") != "LOCAL_MODE"):
            raise Fault("mode_mismatch", "Chưa hoàn tất quy trình local.", 409)
    binding = dict(
        story_id=sid,
        script_version=version,
        approved_script_id=row["approved_script_id"],
        script_sha256=row["text_hash"],
        full_script_json_sha256=row["json_hash"],
    )

    if expected is not None and binding != expected:
        raise Fault("approval_gate", "Ràng buộc kịch bản đã thay đổi.", 409)
    return binding
