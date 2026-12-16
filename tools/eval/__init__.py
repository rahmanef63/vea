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
from .runner import rescore_saved_run, run_live_eval

__all__ = [
    "AUTHORITY_RANK",
    "OperationRecorder",
    "SyntheticMemoryStore",
    "evaluate_assertions",
    "evaluate_gate",
    "grade_trial",
    "load_cases",
    "rescore_saved_run",
    "run_live_eval",
    "summarize_arm",
    "verify_case_freeze",
]
