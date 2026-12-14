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
    MAX_REWRITE_ROUNDS,
    OFFICIAL_QUALITY_THRESHOLD,
    OFFICIAL_RUBRIC_WEIGHTS,
    ExtendedFinding,
    RuleExecutionKind,
    StoryWritingContractExt,
    VerificationStatus,
    build_story_writing_contract,
)
from .creative_design import (
    CharacterDNA,
    PlotCausalityGraph,
    analyze_plot_causality,
    select_best_idea,
    validate_character_decision,
    validate_prewriting_package,
)
from .genre_rules_ext import (
    ExtendedRuleRegistry,
    RuleSnapshot,
    get_extended_registry,
)
from .golden_dataset import GoldenDatasetStore, GoldenSpecimen
from .quality_calibration import (
    HumanFeedbackRecord,
    RewriteStateTracker,
    aggregate_findings,
    build_batched_review_prompt,
    build_targeted_rewrite_plan,
    diagnose_score_divergence,
    get_genre_rubric_subcriteria,
    merge_ai_and_human_assessment,
)
from .structured_memory import (
    DynamicStoryStateExt,
    ForeshadowingLedger,
    ImmutableBibleView,
    PendingStateDelta,
    build_chapter_context,
    commit_delta,
    detect_knowledge_leakage,
    find_affected_chapters,
    validate_state_transition,
)
from .writing_style import (
    ChapterEmotionPlan,
    EngagementPlan,
    SceneSpec,
    WritingStyleProfile,
    build_writing_style_fragment,
    evaluate_engagement_plan,
    get_style_profile,
    validate_dialogue,
    validate_emotion_plan,
    validate_scene_quality,
    validate_vietnamese_prose,
)

__all__ = [
    # Q0
    "CONTRACT_SCHEMA_VERSION",
    "OFFICIAL_RUBRIC_WEIGHTS",
    "OFFICIAL_QUALITY_THRESHOLD",
    "MAX_REWRITE_ROUNDS",
    "StoryWritingContractExt",
    "ExtendedFinding",
    "VerificationStatus",
    "RuleExecutionKind",
    "build_story_writing_contract",
    # Q1
    "ExtendedRuleRegistry",
    "RuleSnapshot",
    "get_extended_registry",
    # Q2
    "CharacterDNA",
    "PlotCausalityGraph",
    "select_best_idea",
    "validate_character_decision",
    "analyze_plot_causality",
    "validate_prewriting_package",
    # Q3
    "ImmutableBibleView",
    "DynamicStoryStateExt",
    "PendingStateDelta",
    "ForeshadowingLedger",
    "commit_delta",
    "find_affected_chapters",
    "detect_knowledge_leakage",
    "validate_state_transition",
    "build_chapter_context",
    # Q4
    "WritingStyleProfile",
    "ChapterEmotionPlan",
    "EngagementPlan",
    "SceneSpec",
    "get_style_profile",
    "validate_emotion_plan",
    "evaluate_engagement_plan",
    "validate_vietnamese_prose",
    "validate_dialogue",
    "validate_scene_quality",
    "build_writing_style_fragment",
    # Q5
    "get_genre_rubric_subcriteria",
    "aggregate_findings",
    "diagnose_score_divergence",
    "build_batched_review_prompt",
    "RewriteStateTracker",
    "build_targeted_rewrite_plan",
    "HumanFeedbackRecord",
    "merge_ai_and_human_assessment",
    "GoldenSpecimen",
    "GoldenDatasetStore",
]
