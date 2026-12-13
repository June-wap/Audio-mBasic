"""Unified Production State Machine & Approval Gate verifier (Contract V1.1 §3 & §6)."""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

from backend.app.ai.contracts import Fault
from backend.app.db import DATA

ProductionStatus = Literal[
    "QUEUED",
    "WRITING",
    "PAUSED",
    "WAITING_RETRY",
    "FAILED",
    "CANCELLED",
    "NEEDS_QUALITY_CHECK",
    "QUALITY_CHECKING",
    "REWRITING",
    "NEEDS_REVIEW",
    "WAITING_APPROVAL",
    "APPROVED",
    "AUDIO_QUEUED",
    "AUDIO_RUNNING",
    "AUDIO_STALE",
    "COMPLETED",
]

AUDIO_ACTIVE_STATUSES = frozenset({"NORMALIZING", "SYNTHESIZING", "MERGING", "ALIGNING"})
TERMINAL_STATUSES = frozenset({"CANCELLED"})

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "QUEUED": frozenset({"WRITING", "PAUSED", "CANCELLED", "FAILED"}),
    "WRITING": frozenset(
        {"NEEDS_QUALITY_CHECK", "PAUSED", "WAITING_RETRY", "FAILED", "CANCELLED"}
    ),
    "PAUSED": frozenset({"QUEUED", "AUDIO_QUEUED", "CANCELLED"}),
    "WAITING_RETRY": frozenset({"WRITING", "AUDIO_RUNNING", "FAILED", "PAUSED", "CANCELLED"}),
    "FAILED": frozenset({"QUEUED", "AUDIO_QUEUED", "CANCELLED"}),
    "CANCELLED": frozenset(),
    "NEEDS_QUALITY_CHECK": frozenset({"QUALITY_CHECKING", "CANCELLED"}),
    "QUALITY_CHECKING": frozenset(
        {"WAITING_APPROVAL", "REWRITING", "NEEDS_REVIEW", "FAILED", "CANCELLED"}
    ),
    "REWRITING": frozenset({"QUALITY_CHECKING", "NEEDS_REVIEW", "FAILED", "CANCELLED"}),
    "NEEDS_REVIEW": frozenset({"NEEDS_QUALITY_CHECK", "QUALITY_CHECKING", "CANCELLED"}),
    "WAITING_APPROVAL": frozenset({"APPROVED", "NEEDS_QUALITY_CHECK", "CANCELLED"}),
    "APPROVED": frozenset({"AUDIO_QUEUED", "NEEDS_QUALITY_CHECK", "CANCELLED"}),
    "AUDIO_QUEUED": frozenset(
        {"AUDIO_RUNNING", "PAUSED", "FAILED", "CANCELLED", "NEEDS_QUALITY_CHECK", "AUDIO_STALE"}
    ),
    "AUDIO_RUNNING": frozenset(
        {
            "COMPLETED",
            "WAITING_RETRY",
            "PAUSED",
            "FAILED",
            "CANCELLED",
            "NEEDS_QUALITY_CHECK",
            "AUDIO_STALE",
        }
    ),
    "AUDIO_STALE": frozenset({"NEEDS_QUALITY_CHECK", "QUALITY_CHECKING", "CANCELLED"}),
    "COMPLETED": frozenset({"AUDIO_STALE", "NEEDS_QUALITY_CHECK"}),
}


class StateTransitionError(ValueError):
    """Raised when an invalid production state transition is attempted."""

    def __init__(self, src: str, dst: str, reason: str = ""):
        self.src = src
        self.dst = dst
        msg = f"Invalid production transition {src} -> {dst}"
        if reason:
            msg = f"{msg}: {reason}"
        super().__init__(msg)


class ApprovalGateError(ValueError):
    """Raised when Tier-2 Approve -> Audio Entry Gate rejects an operation."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class ScriptBinding:
    story_id: str
    script_version: int
    approved_script_id: str
    script_sha256: str
    full_script_json_sha256: str

    def to_dict(self) -> dict:
        return {
            "story_id": self.story_id,
            "script_version": self.script_version,
            "approved_script_id": self.approved_script_id,
            "script_sha256": self.script_sha256,
            "full_script_json_sha256": self.full_script_json_sha256,
        }


def resolve_production_status(
    *,
    job_status: str,
    quality_stage: str,
    stale_from: int | None,
    approved_script_id: str | None,
    audio_run: dict | None = None,
) -> ProductionStatus:
    """Canonical Unified Production Status mapper (docs/API_CONTRACT.md §6.2)."""
    if job_status == "CANCELLED":
        return "CANCELLED"
    if job_status == "FAILED":
        return "FAILED"
    if job_status == "PAUSED":
        return "PAUSED"
    if job_status == "WAITING_RETRY":
        return "WAITING_RETRY"
    if job_status == "QUEUED":
        return "QUEUED"
    if job_status == "RUNNING":
        return "WRITING"
    if job_status == "WAITING_APPROVAL":
        return "WAITING_APPROVAL"

    if audio_run:
        bound = (
            approved_script_id is not None
            and stale_from is None
            and audio_run.get("approved_script_id") == approved_script_id
        )
        status = audio_run["status"]
        if bound:
            if status == "COMPLETED":
                return "COMPLETED"
            if status == "FAILED":
                return "FAILED"
            if status == "PAUSED":
                return "PAUSED"
            if status == "WAITING_RETRY":
                return "WAITING_RETRY"
            if status == "QUEUED":
                return "AUDIO_QUEUED"
            if status in AUDIO_ACTIVE_STATUSES:
                return "AUDIO_RUNNING"
        elif status == "COMPLETED":
            return "AUDIO_STALE"

    if stale_from is not None or quality_stage == "UNCHECKED":
        return "NEEDS_QUALITY_CHECK"
    if quality_stage in ("CHECK", "LIVE_CHECK"):
        return "QUALITY_CHECKING"
    if quality_stage == "REWRITE":
        return "REWRITING"
    if quality_stage == "NEEDS_REVIEW":
        return "NEEDS_REVIEW"
    if quality_stage == "READY" and approved_script_id is None:
        return "WAITING_APPROVAL"
    if approved_script_id is not None:
        return "APPROVED"
    return "NEEDS_QUALITY_CHECK"


def validate_transition(src: str, dst: str, *, action: str | None = None) -> None:
    """Enforce Contract V1.1 §6.3 transition invariants."""
    if src == dst:
        return
    if src == "CANCELLED":
        raise StateTransitionError(src, dst, "CANCELLED is a terminal state and cannot resume")
    if src == "FAILED" and dst in ("QUEUED", "AUDIO_QUEUED") and action != "retry":
        raise StateTransitionError(src, dst, "FAILED may only return to QUEUED via explicit retry")
    if dst in ("AUDIO_QUEUED", "AUDIO_RUNNING") and src not in (
        "APPROVED",
        "AUDIO_QUEUED",
        "PAUSED",
        "FAILED",
        "WAITING_RETRY",
    ):
        raise StateTransitionError(src, dst, "Cannot enter audio pipeline without APPROVED state")
    allowed = ALLOWED_TRANSITIONS.get(src)
    if allowed is None or dst not in allowed:
        raise StateTransitionError(src, dst, "Transition not permitted by Contract V1.1")


def is_audio_stale(
    *,
    current_approved_script_id: str | None,
    stale_from: int | None,
    audio_run_approved_script_id: str | None,
) -> bool:
    """Return True if an audio run no longer matches the active approved script."""
    if not audio_run_approved_script_id:
        return True
    if stale_from is not None:
        return True
    if current_approved_script_id is None:
        return True
    return current_approved_script_id != audio_run_approved_script_id


def _try_runtime_approval_gate():
    """Return integrated `backend.app.audio.service.verify_approval_gate` if available (ASF-046)."""
    try:
        mod = importlib.import_module("backend.app.audio.service")
        return getattr(mod, "verify_approval_gate", None)
    except ModuleNotFoundError:
        return None


def verify_audio_entry_gate(
    q,
    story_id: str,
    script_version: int,
    *,
    requested_mode: Literal["MOCK", "LIVE"] = "MOCK",
    expected_binding: ScriptBinding | None = None,
    data_root: Path | None = None,
    checkpoint: Literal["enqueue", "claim", "pre_publish"] = "enqueue",
) -> ScriptBinding:
    """Unified Tier-2 Approve -> Audio Entry Gate (Contract V1.1 §3.2, ASF-046).

    When the integrated Audio Service (`backend.app.audio.service.verify_approval_gate`)
    is installed on the branch, delegates to it as the single source of truth; otherwise
    executes the contract-identical local verifier. Enforced at enqueue, worker claim,
    and pre-publish checkpoints.
    """
    runtime_gate = _try_runtime_approval_gate() if data_root is None else None
    if runtime_gate is not None:
        try:
            res = runtime_gate(
                q,
                story_id,
                script_version,
                requested_mode=requested_mode,
                expected_binding=expected_binding.to_dict() if expected_binding else None,
            )
            binding_dict = res[0] if isinstance(res, tuple) else res
            binding = ScriptBinding(
                story_id=binding_dict["story_id"],
                script_version=int(binding_dict["script_version"]),
                approved_script_id=binding_dict["approved_script_id"],
                script_sha256=binding_dict["script_sha256"],
                full_script_json_sha256=binding_dict["full_script_json_sha256"],
            )
            if expected_binding is not None and binding != expected_binding:
                raise ApprovalGateError(
                    "binding_invalidated",
                    f"Script approval invalidated at checkpoint={checkpoint}.",
                )
            return binding
        except Fault as exc:
            raise ApprovalGateError(exc.code, str(exc)) from None

    root = (data_root or DATA).resolve()
    story = q(
        "SELECT id, script_version, approved_script_id, stale_from FROM stories WHERE id=?",
        story_id,
    ).first()
    if not story:
        raise ApprovalGateError("missing_story", "Không tìm thấy truyện.")
    if not story["approved_script_id"]:
        raise ApprovalGateError("not_approved", "Kịch bản chưa được duyệt.")
    if story["stale_from"] is not None:
        raise ApprovalGateError("stale_script", "Kịch bản đã thay đổi và cần kiểm duyệt lại.")
    if story["script_version"] != script_version:
        raise ApprovalGateError("version_mismatch", "Phiên bản kịch bản không khớp bản hiện hành.")

    run = q("SELECT stage, version FROM quality_runs WHERE story_id=?", story_id).first()
    if not run or run["stage"] != "READY" or run["version"] != script_version:
        raise ApprovalGateError("quality_not_ready", "Kịch bản chưa đạt trạng thái kiểm duyệt READY.")

    approved = q(
        "SELECT id, story_id, kind, version, path, sha256 FROM artifacts WHERE id=?",
        story["approved_script_id"],
    ).first()
    if (
        not approved
        or approved["story_id"] != story_id
        or approved["kind"] != "full_script.json"
        or approved["version"] != script_version
    ):
        raise ApprovalGateError("approved_artifact_mismatch", "Artifact duyệt không khớp.")

    txt = q(
        "SELECT id, path, sha256 FROM artifacts WHERE story_id=? AND kind='full_script.txt' AND version=?",
        story_id,
        script_version,
    ).first()
    if not txt:
        raise ApprovalGateError("missing_script_txt", "Thiếu tệp full_script.txt đã xuất.")

    raw_by_id: dict[str, bytes] = {}
    for art in (approved, txt):
        p = (root / art["path"]).resolve()
        if not p.is_relative_to(root) or not p.is_file():
            raise ApprovalGateError("artifact_missing_on_disk", "Tệp kịch bản không tồn tại trong DATA.")
        raw = p.read_bytes()
        if sha256(raw).hexdigest() != art["sha256"]:
            raise ApprovalGateError("checksum_mismatch", "Checksum SHA-256 của tệp kịch bản bị lệch.")
        raw_by_id[art["id"]] = raw

    script_doc = json.loads(raw_by_id[approved["id"]])
    if requested_mode == "LIVE" and (
        script_doc.get("simulation") is True or script_doc.get("mode") == "MOCK"
    ):
        raise ApprovalGateError(
            "mode_mismatch", "Kịch bản MOCK không được phép kích hoạt Audio LIVE."
        )

    binding = ScriptBinding(
        story_id=story_id,
        script_version=script_version,
        approved_script_id=approved["id"],
        script_sha256=txt["sha256"],
        full_script_json_sha256=approved["sha256"],
    )
    if expected_binding is not None and binding != expected_binding:
        raise ApprovalGateError(
            "binding_invalidated", "Script approval invalidated during synthesis."
        )
    return binding
