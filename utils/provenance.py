"""Provenance helpers.

Provenance is the audit trail: for every value we keep, we record where it came
from (source) and how we got it (method). The merger relies on these entries to
resolve conflicts and assign confidence, and the final output exposes them so a
human can see why a value was chosen.

A provenance entry is a plain dict:
    {"field": <canonical field path>, "source": <source id>, "method": <method>,
     "value": <the raw-ish contributed value>}
"""

from __future__ import annotations

from typing import Any, Dict, List

from utils.constants import ALL_METHODS, ALL_SOURCES


def make_provenance(field: str, source: str, method: str, value: Any) -> Dict[str, Any]:
    """Build one provenance entry, validating source/method against constants.

    We validate loudly here (rather than silently) because a typo'd source name
    would quietly break confidence scoring downstream.
    """
    if source not in ALL_SOURCES:
        raise ValueError(f"Unknown provenance source: {source!r}")
    if method not in ALL_METHODS:
        raise ValueError(f"Unknown provenance method: {method!r}")
    return {"field": field, "source": source, "method": method, "value": value}


def add_provenance(
    record: Dict[str, Any],
    field: str,
    source: str,
    method: str,
    value: Any,
) -> None:
    """Append a provenance entry onto a (partial) canonical record in place."""
    record.setdefault("provenance", []).append(
        make_provenance(field, source, method, value)
    )


def provenance_for_field(record: Dict[str, Any], field: str) -> List[Dict[str, Any]]:
    """Return all provenance entries whose ``field`` matches (exact path)."""
    return [p for p in record.get("provenance", []) if p.get("field") == field]
