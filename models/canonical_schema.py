"""Canonical internal record definition.

Every parser emits a *partial* canonical record using this exact shape, the
merger combines many partials into one, and the projector reads from it. Keeping
one fixed internal shape means the rest of the pipeline never has to care which
source a value came from.

The internal record is deliberately a plain ``dict`` (not a frozen dataclass) so
that parsers/normalizers/merger can build it incrementally. The TypedDicts below
exist purely for editor support and documentation; they are not enforced at
runtime. Output-shape enforcement happens later in ``projection/validator.py``.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, TypedDict


# --------------------------------------------------------------------------- #
# Typed shapes (documentation / editor hints only)
# --------------------------------------------------------------------------- #
class Location(TypedDict):
    city: Optional[str]
    region: Optional[str]
    country: Optional[str]  # ISO-3166 alpha-2


class Links(TypedDict):
    github: Optional[str]
    linkedin: Optional[str]
    portfolio: Optional[str]
    other: List[str]


class Skill(TypedDict):
    name: str            # canonical skill name
    confidence: float
    sources: List[str]


class ExperienceItem(TypedDict):
    company: Optional[str]
    title: Optional[str]
    start: Optional[str]   # YYYY-MM
    end: Optional[str]     # YYYY-MM or "present"
    summary: Optional[str]


class EducationItem(TypedDict):
    institution: Optional[str]
    degree: Optional[str]
    field: Optional[str]
    end_year: Optional[int]


class ProvenanceEntry(TypedDict):
    field: str       # canonical field path, e.g. "emails" / "location.country"
    source: str      # one of utils.constants.ALL_SOURCES
    method: str      # one of utils.constants.ALL_METHODS
    value: Any       # the raw-ish value this source contributed (for audit)


class CanonicalRecord(TypedDict):
    candidate_id: str
    full_name: str
    emails: List[str]
    phones: List[str]
    location: Location
    links: Links
    headline: Optional[str]
    years_experience: Optional[float]
    skills: List[Skill]
    experience: List[ExperienceItem]
    education: List[EducationItem]
    provenance: List[ProvenanceEntry]
    overall_confidence: float


# --------------------------------------------------------------------------- #
# Empty-record factory
# --------------------------------------------------------------------------- #
_TEMPLATE: Dict[str, Any] = {
    "candidate_id": "",
    "full_name": "",
    "emails": [],
    "phones": [],
    "location": {
        "city": None,
        "region": None,
        "country": None,
    },
    "links": {
        "github": None,
        "linkedin": None,
        "portfolio": None,
        "other": [],
    },
    "headline": None,
    "years_experience": None,
    "skills": [],
    "experience": [],
    "education": [],
    "provenance": [],
    "overall_confidence": 0.0,
}


def empty_canonical_record() -> Dict[str, Any]:
    """Return a fresh, independent empty canonical record.

    Always use this instead of copying ``_TEMPLATE`` by hand so that nested
    lists/dicts are never accidentally shared between records.
    """
    return copy.deepcopy(_TEMPLATE)


# Ordered list of the top-level canonical fields. Useful for projection,
# validation, and iterating deterministically.
CANONICAL_FIELDS: List[str] = list(_TEMPLATE.keys())
