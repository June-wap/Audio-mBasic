"""Antigravity Story Quality Extension Package (V1.2 SCRIPT ONLY).

Zero-conflict extension namespace over Codex's ``backend.app.story`` core.
Provides modular, pure-function, schema-validated extensions for:
- Q0: Story Writing Contract & shared immutable snapshot adapters
- Q1: Genre & Trope Rule Library extensions + compatibility matrix
- Q2: Creative Idea Selection, Character DNA, Plot Causality & pre-writing validators
- Q3: Structured Story Memory, Knowledge State, Foreshadowing Ledger & Context Builder
- Q4: Vietnamese Writing Style Profiles, Emotion/Engagement Plans & Prose/Dialogue validators
- Q5: Quality Calibration, Finding Aggregation, Targeted Rewrite & Golden Dataset infrastructure
"""

from .contracts import (
    CONTRACT_SCHEMA_VERSION,
    OFFICIAL_RUBRIC_WEIGHTS,
    OFFICIAL_QUALITY_THRESHOLD,
    MAX_REWRITE_ROUNDS,
    StoryWritingContractExt,
    ExtendedFinding,
    VerificationStatus,
    RuleExecutionKind,
    build_story_writing_contract,
)

__all__ = [
    "CONTRACT_SCHEMA_VERSION",
    "OFFICIAL_RUBRIC_WEIGHTS",
    "OFFICIAL_QUALITY_THRESHOLD",
    "MAX_REWRITE_ROUNDS",
    "StoryWritingContractExt",
    "ExtendedFinding",
    "VerificationStatus",
    "RuleExecutionKind",
    "build_story_writing_contract",
]
