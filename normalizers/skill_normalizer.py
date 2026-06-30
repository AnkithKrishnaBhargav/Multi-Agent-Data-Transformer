"""Skill canonicalization.

The same skill shows up under many spellings: ``JS`` / ``javascript`` ->
``JavaScript``; ``k8s`` -> ``Kubernetes``. We map known aliases to one canonical
display name (see ``utils.constants.SKILL_ALIASES``) so the merger can dedupe
and so downstream consumers see consistent names.

Unknown skills are passed through cleaned but otherwise unchanged — we do **not**
title-case or guess, because mangling a real name (e.g. ``FastAPI`` ->
``Fastapi``) is a wrong-but-confident error. Trimming whitespace is the only
transformation applied to unknowns.
"""

from __future__ import annotations

from typing import List, Optional

from utils.constants import SKILL_ALIASES


def canonicalize_skill(raw: object) -> Optional[str]:
    """Return the canonical name for a single skill, or ``None`` if empty."""
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    return SKILL_ALIASES.get(cleaned.lower(), cleaned)


def canonicalize_skills(raws: Optional[List[object]]) -> List[str]:
    """Canonicalize a list of skills, de-duplicating case-insensitively.

    First occurrence wins for ordering. Dedup is done on the canonical name
    (case-insensitive) so ``"JS"`` and ``"JavaScript"`` collapse to one entry.
    """
    out: List[str] = []
    seen = set()
    for raw in raws or []:
        canonical = canonicalize_skill(raw)
        if not canonical:
            continue
        key = canonical.lower()
        if key not in seen:
            seen.add(key)
            out.append(canonical)
    return out
