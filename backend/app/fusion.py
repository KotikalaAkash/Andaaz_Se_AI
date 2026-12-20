"""Cross-modal cooking evidence fusion."""

import re
from typing import List, Tuple

from app.schemas import EvidenceReference, TranscriptSegment, VisualObservation

COOKING_ACTIONS = {
    "add", "boil", "chop", "cook", "fry", "heat", "mix", "pour", "roast",
    "saute", "simmer", "slice", "stir", "temper", "toast", "whisk", "grind",
    "bhuno", "tadka", "daal", "paka",
}


def _extract_keywords(text: str) -> set[str]:
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    return {w for w in words if len(w) > 2}


def fuse_evidence(
    transcript_segments: List[TranscriptSegment],
    visual_observations: List[VisualObservation],
    time_window_seconds: float = 12.0,
) -> List[EvidenceReference]:
    """Align timestamped speech segments with nearby visual observations."""
    evidence_list: List[EvidenceReference] = []

    for idx, seg in enumerate(transcript_segments, start=1):
        seg_mid = (seg.start + seg.end) / 2.0
        seg_words = _extract_keywords(seg.text)

        matched_obs: List[Tuple[VisualObservation, float]] = []
        for obs in visual_observations:
            dist = min(
                abs(obs.timestamp - seg.start),
                abs(obs.timestamp - seg.end),
                abs(obs.timestamp - seg_mid),
            )
            if dist <= time_window_seconds:
                matched_obs.append((obs, dist))

        matched_obs.sort(key=lambda pair: pair[1])

        if matched_obs:
            best_obs, best_dist = matched_obs[0]
            obs_text = " ".join(
                [best_obs.description]
                + best_obs.visible_ingredients
                + best_obs.visible_actions
            )
            obs_words = _extract_keywords(obs_text)
            overlap = seg_words.intersection(obs_words)

            if overlap or best_dist <= 4.0:
                confidence = "high"
                ambiguity = best_obs.uncertainty
            else:
                confidence = "medium"
                ambiguity = (
                    best_obs.uncertainty
                    or "Visual frame is temporally close but lacks direct lexical overlap with speech."
                )

            evidence_list.append(
                EvidenceReference(
                    step_index=idx,
                    audio_evidence=seg.text,
                    visual_evidence=best_obs.description,
                    timestamps=sorted({seg.start, seg.end, best_obs.timestamp}),
                    confidence=confidence,
                    unresolved_ambiguity=ambiguity,
                )
            )
        else:
            has_action = bool(seg_words.intersection(COOKING_ACTIONS))
            evidence_list.append(
                EvidenceReference(
                    step_index=idx,
                    audio_evidence=seg.text,
                    visual_evidence=None,
                    timestamps=[seg.start, seg.end],
                    confidence="medium" if has_action else "low",
                    unresolved_ambiguity=(
                        "Audio-only evidence; no matching visual frame within time window."
                        if visual_observations
                        else "Audio-only recording; no visual verification available."
                    ),
                )
            )

    return evidence_list
