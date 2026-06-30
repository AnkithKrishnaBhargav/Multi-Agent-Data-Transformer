"""Confidence scoring.

Confidence answers "how much should a downstream product trust this value?".
The assignment's guiding rule is *wrong-but-confident is worse than honestly
empty*, so the model is deliberately conservative and corroboration-aware.

Three layers:
1. **Per-contribution** — one (source, method) pair produces a base score
   ``SOURCE_TRUST[source] * METHOD_TRUST[method]`` in ``[0, 1]``. A direct ATS
   field scores high; a skill scraped from free-text notes scores low.
2. **Combination** — when several sources independently agree on the *same*
   value we combine with a noisy-OR (``1 - prod(1 - c_i)``). Agreement raises
   confidence (two weak sources corroborate) but never to 1 unless a source is
   already certain.
3. **Overall** — a weighted average of the per-field confidences using
   ``FIELD_WEIGHTS`` (identity fields matter most), computed only over fields
   that are actually populated so "honestly empty" fields don't drag the score.

Disagreement is penalized by the resolver (it owns the conflicting values); this
module only provides the scoring primitives.
"""

from __future__ import annotations

from typing import Dict, Iterable

from utils.constants import (
    DEFAULT_METHOD_TRUST,
    DEFAULT_SOURCE_TRUST,
    FIELD_WEIGHTS,
    METHOD_TRUST,
    SOURCE_TRUST,
)

# Applied to the winning value's confidence when at least one *other* value
# competed for the same scalar field. A genuine conflict means we're less sure,
# even about the winner.
DISAGREEMENT_PENALTY = 0.85

DEFAULT_FIELD_WEIGHT = 0.5


def contribution_confidence(source: str, method: str) -> float:
    """Base confidence for a single (source, method) contribution, in [0, 1]."""
    source_trust = SOURCE_TRUST.get(source, DEFAULT_SOURCE_TRUST)
    method_trust = METHOD_TRUST.get(method, DEFAULT_METHOD_TRUST)
    return round(source_trust * method_trust, 4)


def combine(confidences: Iterable[float]) -> float:
    """Noisy-OR combination of independent confidences supporting one value.

    ``combine([0.9])      -> 0.9``
    ``combine([0.9, 0.35]) -> 0.935``  (corroboration nudges it up)
    Empty input -> 0.0.
    """
    product = 1.0
    saw_any = False
    for conf in confidences:
        saw_any = True
        clamped = max(0.0, min(1.0, conf))
        product *= (1.0 - clamped)
    if not saw_any:
        return 0.0
    return round(1.0 - product, 4)


def overall_confidence(field_confidences: Dict[str, float]) -> float:
    """Weighted average of populated per-field confidences using FIELD_WEIGHTS.

    Only fields present in ``field_confidences`` contribute, so empty fields are
    neither rewarded nor penalized — they simply don't vote.
    """
    numerator = 0.0
    denominator = 0.0
    for field, conf in field_confidences.items():
        weight = FIELD_WEIGHTS.get(field, DEFAULT_FIELD_WEIGHT)
        numerator += weight * conf
        denominator += weight
    if denominator == 0.0:
        return 0.0
    return round(numerator / denominator, 4)
