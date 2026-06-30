"""Candidate id generation.

A candidate may show up across several sources with no shared id, so we derive
a stable id from the strongest available identifier. Determinism matters: the
same person, run twice, must produce the same id so downstream systems can join
on it.

Priority of identity signals (most -> least reliable):
    1. a primary email          (globally unique in practice)
    2. full name + a phone      (good enough when no email exists)
    3. full name alone          (weak; last resort)
    4. random uuid              (nothing identifying at all)
"""

from __future__ import annotations

import hashlib
import re
import uuid
from typing import List, Optional

_ID_PREFIX = "cand_"


def _slug(value: str) -> str:
    """Lowercase, strip non-alphanumerics -> stable comparison key."""
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _hash(seed: str) -> str:
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()
    return f"{_ID_PREFIX}{digest[:16]}"


def generate_candidate_id(
    full_name: Optional[str] = None,
    emails: Optional[List[str]] = None,
    phones: Optional[List[str]] = None,
) -> str:
    """Return a deterministic candidate id from the best available signal.

    Falls back to a random uuid-backed id when there is nothing identifying,
    so the field is never empty.
    """
    emails = [e for e in (emails or []) if e and e.strip()]
    phones = [p for p in (phones or []) if p and p.strip()]
    name = (full_name or "").strip()

    if emails:
        return _hash("email:" + _slug(sorted(emails)[0]))
    if name and phones:
        return _hash("namephone:" + _slug(name) + ":" + _slug(sorted(phones)[0]))
    if name:
        return _hash("name:" + _slug(name))
    return f"{_ID_PREFIX}{uuid.uuid4().hex[:16]}"
