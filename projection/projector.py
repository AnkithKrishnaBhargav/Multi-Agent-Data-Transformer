"""Output projection.

The canonical record is the rich internal shape. Downstream consumers often want
a *narrower* view of it, chosen at runtime via ``config/output_config.json``.
A config names:

- ``fields``                 — which top-level fields to emit (and in what order)
- ``include_provenance``     — whether to attach the provenance audit trail
- ``min_skill_confidence``   — drop skills weaker than this
- ``min_overall_confidence`` — suppress the whole profile if it's too weak

Projection is purely subtractive — it never invents or rewrites values, it only
selects/filters what the merger already produced. When provenance is kept, it is
trimmed to the fields that survived projection so it never references data that
was dropped.
"""

from __future__ import annotations

import copy
import json
from typing import Any, Dict, List, Optional

from models.canonical_schema import CANONICAL_FIELDS


def load_output_config(path: str) -> Dict[str, Any]:
    """Load the output-config file. Raises on a missing/garbage file so the CLI
    can report a clear configuration error (config is operator input, not source
    data, so failing loudly here is correct)."""
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def get_config(full_config: Dict[str, Any], name: Optional[str] = None) -> Dict[str, Any]:
    """Return one named config block, defaulting to the file's ``active`` entry.

    Raises ``ValueError`` with a helpful message if the name doesn't exist.
    """
    configs = full_config.get("configs", {})
    chosen = name or full_config.get("active") or "default"
    if chosen not in configs:
        available = ", ".join(sorted(configs)) or "(none)"
        raise ValueError(f"Unknown output config {chosen!r}. Available: {available}")
    return configs[chosen]


def _provenance_root(field: str) -> str:
    """Map a provenance field path to its top-level field (``location.city`` ->
    ``location``)."""
    return field.split(".", 1)[0]


def project(record: Dict[str, Any], config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Project a canonical record through one output config.

    Returns the projected dict, or ``None`` when the record's
    ``overall_confidence`` is below the config's ``min_overall_confidence``
    (the profile is suppressed rather than emitted weak).
    """
    min_overall = config.get("min_overall_confidence", 0.0)
    if record.get("overall_confidence", 0.0) < min_overall:
        return None

    fields: List[str] = config.get("fields") or CANONICAL_FIELDS
    include_provenance = config.get("include_provenance", True)
    min_skill = config.get("min_skill_confidence", 0.0)

    out: Dict[str, Any] = {}
    for field in fields:
        if field == "provenance":
            continue  # handled after, so it can be trimmed to surviving fields
        if field not in record:
            continue
        if field == "skills":
            out["skills"] = [
                copy.deepcopy(s)
                for s in record.get("skills", [])
                if s.get("confidence", 0.0) >= min_skill
            ]
        else:
            out[field] = copy.deepcopy(record[field])

    if include_provenance and "provenance" in fields:
        kept = set(out.keys())
        out["provenance"] = [
            copy.deepcopy(entry)
            for entry in record.get("provenance", [])
            if _provenance_root(entry.get("field", "")) in kept
        ]

    return out
