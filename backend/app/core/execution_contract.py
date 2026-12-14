"""Unified Execution Contract for AI Story Factory V1.2.

Separates two orthogonal axes (V12-004):
1. `ConnectionMode` (how a stage connects/executes):
   - `MOCK`: deterministic offline simulation ($0)
   - `LOCAL`: local loopback Ollama / llama.cpp / Piper / F5-TTS ($0)
   - `ACCOUNT`: official OAuth 2.0 PKCE subscription (e.g. Sign in with ChatGPT, $0 extra API cost)
   - `API`: explicit API key provider (OpenAI / Gemini / Google Cloud, budget-guarded)

2. `DataMode` (whether produced data/artifacts are simulated or real):
   - `MOCK` (`simulation=True`, `is_mock=True`)
   - `LIVE` (`simulation=False`, `is_mock=False`)

Enforces ZERO-SURPRISE-BILLING invariants:
- No silent fallback from `ACCOUNT`/`LOCAL`/`MOCK` to paid `API`.
- No automatic credit purchase or overage billing.
- Paid fallback requires explicit `allow_paid_fallback=True`, explicit approval, and available budget.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

ConnectionMode = Literal["MOCK", "LOCAL", "ACCOUNT", "API"]
AuthMode = Literal["MOCK", "LOCAL_LOOPBACK", "OAUTH_SIWC", "API_KEY"]
DataMode = Literal["MOCK", "LIVE"]

VALID_CONNECTION_MODES: frozenset[str] = frozenset({"MOCK", "LOCAL", "ACCOUNT", "API"})
VALID_AUTH_MODES: frozenset[str] = frozenset({"MOCK", "LOCAL_LOOPBACK", "OAUTH_SIWC", "API_KEY"})
VALID_DATA_MODES: frozenset[str] = frozenset({"MOCK", "LIVE"})

CONNECTION_TO_AUTH_MODE: dict[ConnectionMode, AuthMode] = {
    "MOCK": "MOCK",
    "LOCAL": "LOCAL_LOOPBACK",
    "ACCOUNT": "OAUTH_SIWC",
    "API": "API_KEY",
}

PROVIDER_KIND_TO_CONNECTION_MODE: dict[str, ConnectionMode] = {
    "mock": "MOCK",
    "local": "LOCAL",
    "local_llm": "LOCAL",
    "local_ollama": "LOCAL",
    "local_llamacpp": "LOCAL",
    "local_piper": "LOCAL",
    "local_f5tts": "LOCAL",
    "openai_account": "ACCOUNT",
    "openai": "API",
    "gemini": "API",
    "google_cloud": "API",
    "fpt_ai": "API",
    "viettel_ai": "API",
    "azure": "API",
}


class ExecutionContractError(ValueError):
    """Raised when an execution contract or billing-safety invariant is violated."""

    def __init__(self, code: str, message: str, status: int = 409) -> None:
        self.code = code
        self.status = status
        super().__init__(message)


@dataclass(frozen=True)
class ExecutionDescriptor:
    """Resolved execution contract separating connection method from data simulation state."""

    connection_mode: ConnectionMode
    auth_mode: AuthMode
    data_mode: DataMode
    simulation: bool
    is_mock: bool
    is_paid_api: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "connection_mode": self.connection_mode,
            "auth_mode": self.auth_mode,
            "data_mode": self.data_mode,
            "simulation": self.simulation,
            "is_mock": self.is_mock,
            "is_paid_api": self.is_paid_api,
        }


def infer_connection_mode(provider_kind: str) -> ConnectionMode:
    """Map a provider identifier to its canonical V1.2 ConnectionMode."""
    mode = PROVIDER_KIND_TO_CONNECTION_MODE.get(provider_kind)
    if mode is None:
        raise ExecutionContractError(
            "unknown_provider_mode",
            f"Không xác định được phương thức kết nối cho provider '{provider_kind}'.",
            status=400,
        )
    return mode


def resolve_execution_descriptor(
    connection_mode: ConnectionMode,
    *,
    data_mode: DataMode | None = None,
    unit_price_microusd: int | None = None,
) -> ExecutionDescriptor:
    """Resolve and validate connection_mode vs data_mode orthogonality."""
    if connection_mode not in VALID_CONNECTION_MODES:
        raise ExecutionContractError(
            "invalid_connection_mode",
            f"Chế độ kết nối không hợp lệ: '{connection_mode}'.",
            status=400,
        )
    expected_data_mode: DataMode = "MOCK" if connection_mode == "MOCK" else "LIVE"
    if data_mode is not None:
        if data_mode not in VALID_DATA_MODES:
            raise ExecutionContractError(
                "invalid_data_mode",
                f"Trạng thái dữ liệu không hợp lệ: '{data_mode}'.",
                status=400,
            )
        if connection_mode == "MOCK" and data_mode == "LIVE":
            raise ExecutionContractError(
                "mode_mismatch",
                "Kết nối MOCK không được phép gắn nhãn dữ liệu LIVE.",
                status=409,
            )
        if connection_mode != "MOCK" and data_mode == "MOCK":
            raise ExecutionContractError(
                "mode_mismatch",
                f"Kết nối {connection_mode} không được phép gắn nhãn dữ liệu MOCK.",
                status=409,
            )
    resolved_data = data_mode or expected_data_mode
    is_paid = connection_mode == "API" and (unit_price_microusd is None or unit_price_microusd > 0)
    return ExecutionDescriptor(
        connection_mode=connection_mode,
        auth_mode=CONNECTION_TO_AUTH_MODE[connection_mode],
        data_mode=resolved_data,
        simulation=resolved_data == "MOCK",
        is_mock=resolved_data == "MOCK",
        is_paid_api=is_paid,
    )


def validate_zero_surprise_billing(
    primary_mode: ConnectionMode,
    fallback_mode: ConnectionMode | None,
    *,
    allow_fallback: bool = False,
    allow_paid_fallback: bool = False,
    paid_approved: bool = False,
    auto_purchase_credits: bool = False,
    fallback_unit_price_microusd: int | None = None,
    budget_available_microusd: int | None = None,
    estimated_cost_microusd: int = 0,
) -> None:
    """Enforce ZERO-SURPRISE-BILLING across all V1.2 execution modes.

    Rules:
    1. Auto credit purchase / overage billing is strictly forbidden.
    2. Mixing MOCK with non-MOCK in fallback is forbidden.
    3. Switching from non-paid (`ACCOUNT`/`LOCAL`) to paid `API` requires:
       - `allow_fallback=True`
       - `allow_paid_fallback=True`
       - `paid_approved=True`
       - sufficient approved budget (if budget is checked)
    """
    if auto_purchase_credits:
        raise ExecutionContractError(
            "auto_purchase_forbidden",
            "Cấm tự động mua thêm credit hoặc bật overage billing.",
            status=403,
        )
    if fallback_mode is None:
        return
    if not allow_fallback:
        raise ExecutionContractError(
            "fallback_disabled",
            "Fallback chưa được bật cho tuyến này.",
            status=409,
        )
    if "MOCK" in (primary_mode, fallback_mode):
        raise ExecutionContractError(
            "mock_fallback_forbidden",
            "Không được trộn MOCK với chế độ thực trong cấu hình fallback.",
            status=409,
        )

    fallback_is_paid = fallback_mode == "API" and (
        fallback_unit_price_microusd is None or fallback_unit_price_microusd > 0
    )
    if primary_mode in ("ACCOUNT", "LOCAL") and fallback_is_paid:
        if not allow_paid_fallback:
            raise ExecutionContractError(
                "paid_fallback_blocked",
                f"Chặn fallback tự động từ {primary_mode} sang API trả phí (allow_paid_fallback=False).",
                status=403,
            )
        if not paid_approved:
            raise ExecutionContractError(
                "paid_fallback_unapproved",
                f"Fallback từ {primary_mode} sang API trả phí cần phê duyệt tường minh.",
                status=403,
            )
        if primary_mode == "LOCAL":
            raise ExecutionContractError("paid_fallback_forbidden", "LOCAL không chuyển sang API.", 403)
        if budget_available_microusd is not None and estimated_cost_microusd > budget_available_microusd:
            raise ExecutionContractError(
                "paid_fallback_budget_exceeded",
                "Ngân sách phê duyệt không đủ cho fallback sang API trả phí.",
                status=409,
            )


def execution_contract_snapshot() -> dict[str, Any]:
    """Machine-readable V1.2 Unified Execution Contract for shared API and frontend."""
    return {
        "contract_version": "1.2.0",
        "scope": "script_only",
        "v11_baseline_preserved": True,
        "connection_modes": ["MOCK", "LOCAL", "ACCOUNT", "API"],
        "auth_modes": ["MOCK", "LOCAL_LOOPBACK", "OAUTH_SIWC", "API_KEY"],
        "data_modes": ["MOCK", "LIVE"],
        "mode_matrix": [
            resolve_execution_descriptor("MOCK").to_dict(),
            resolve_execution_descriptor("LOCAL", unit_price_microusd=0).to_dict(),
            resolve_execution_descriptor("ACCOUNT", unit_price_microusd=0).to_dict(),
            resolve_execution_descriptor("API", unit_price_microusd=1).to_dict(),
        ],
        "billing_policy": {
            "zero_surprise_billing": True,
            "default_allow_paid_fallback": False,
            "auto_purchase_credits_allowed": False,
            "undocumented_endpoints_allowed": False,
            "cookie_scraping_allowed": False,
        },
        "parallel_development_policy": {
            "local_tts_depends_on_account_mode": False,
            "integration_requires_poc_gate": True,
        },
        "agent_isolation": {
            "agent_a": {
                "branch": "feature/v1.2-account-provider",
                "worktree": "D:/ASF-Worktrees/v1.2-agent-a-account",
                "port": 8101,
                "data_dir": "D:/ASF-Worktrees/v1.2-agent-a-account/.asf_data",
                "database": "D:/ASF-Worktrees/v1.2-agent-a-account/.asf_data/database/asf.sqlite",
                "output_dir": "D:/ASF-Worktrees/v1.2-agent-a-account/.asf_data/outputs",
            },
            "agent_b": {
                "branch": "feature/v1.2-local-tts",
                "worktree": "D:/ASF-Worktrees/v1.2-agent-b-local-tts",
                "port": 8102,
                "data_dir": "D:/ASF-Worktrees/v1.2-agent-b-local-tts/.asf_data",
                "database": "D:/ASF-Worktrees/v1.2-agent-b-local-tts/.asf_data/database/asf.sqlite",
                "output_dir": "D:/ASF-Worktrees/v1.2-agent-b-local-tts/.asf_data/outputs",
            },
            "agent_c": {
                "branch": "integration/account-local-v1.2",
                "worktree": "D:/ASF-Worktrees/integration-v1.2",
                "port": 8100,
                "data_dir": "D:/ASF-Worktrees/integration-v1.2/.asf_data",
                "database": "D:/ASF-Worktrees/integration-v1.2/.asf_data/database/asf.sqlite",
                "output_dir": "D:/ASF-Worktrees/integration-v1.2/.asf_data/outputs",
            },
            "agent_d": {
                "branch": "feature/v1.2-local-llm-qa",
                "worktree": "D:/ASF-Worktrees/v1.2-agent-d-local-llm",
                "port": 8103,
                "data_dir": "D:/ASF-Worktrees/v1.2-agent-d-local-llm/.asf_data",
                "database": "D:/ASF-Worktrees/v1.2-agent-d-local-llm/.asf_data/database/asf.sqlite",
                "output_dir": "D:/ASF-Worktrees/v1.2-agent-d-local-llm/.asf_data/outputs",
            },
            "agent_e": {
                "branch": "feature/v1.2-frontend",
                "worktree": "D:/ASF-Worktrees/v1.2-agent-e-frontend",
                "port": 8104,
                "vite_port": 5174,
                "data_dir": "D:/ASF-Worktrees/v1.2-agent-e-frontend/.asf_data",
                "database": "D:/ASF-Worktrees/v1.2-agent-e-frontend/.asf_data/database/asf.sqlite",
                "output_dir": "D:/ASF-Worktrees/v1.2-agent-e-frontend/.asf_data/outputs",
            },
        },
    }
