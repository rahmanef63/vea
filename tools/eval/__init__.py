"""VEA evaluation harness: synthetic memory adapter, scorer, replay and live runner."""
from __future__ import annotations

from .store import SyntheticMemoryStore, OperationRecorder, AUTHORITY_RANK
from .scorer import (
    evaluate_gate,
    evaluate_assertions,
    grade_trial,
    load_cases,
    summarize_arm,
    verify_case_freeze,
)

__all__ = [
    "AUTHORITY_RANK",
    "OperationRecorder",
    "SyntheticMemoryStore",
    "evaluate_assertions",
    "evaluate_gate",
    "grade_trial",
    "load_cases",
    "summarize_arm",
    "verify_case_freeze",
]
