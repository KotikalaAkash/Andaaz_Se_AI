"""Offline evaluation metrics for Andaaz Se AI."""

from typing import Dict, List


def ingredient_recall(expected: List[str], actual: List[str]) -> float:
    if not expected:
        return 1.0
    actual_lower = {a.lower() for a in actual}
    hits = sum(1 for e in expected if e.lower() in actual_lower)
    return round(hits / len(expected), 4)


def temporal_ordering_valid(step_timestamps: List[List[float]]) -> bool:
    prev_start = -1.0
    for ts_list in step_timestamps:
        if not ts_list:
            continue
        start = min(ts_list)
        if start < prev_start:
            return False
        prev_start = start
    return True
