"""Date normalization.

The canonical schema wants experience dates as ``YYYY-MM`` (with ``"present"``
allowed for an ongoing role) and education ``end_year`` as an ``int``. Sources
give us a zoo of formats: ``2021-03``, ``2021/03``, ``03/2021``, ``March 2021``,
``Mar 2021``, a bare ``2018``, or words like ``present`` / ``current`` / ``now``.

We expose two entry points:
- :func:`normalize_month` -> ``"YYYY-MM"`` | ``"present"`` | ``"YYYY"`` | ``None``
- :func:`normalize_year`  -> ``int`` | ``None``

When only a year is known we return ``"YYYY"`` rather than guessing a month —
inventing ``-01`` would be a wrong-but-confident value.
"""

from __future__ import annotations

import re
from typing import Optional

PRESENT = "present"
_PRESENT_WORDS = {"present", "current", "now", "ongoing", "till date", "to date"}

# month name / abbreviation -> month number
_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


def _fmt(year: int, month: Optional[int]) -> str:
    if month is None:
        return f"{year:04d}"
    return f"{year:04d}-{month:02d}"


def normalize_month(raw: object) -> Optional[str]:
    """Normalize a single date-ish value to ``YYYY-MM`` / ``"present"`` / ``YYYY``.

    Returns ``None`` for anything unparseable. Never raises.
    """
    if isinstance(raw, int):
        # A bare integer is almost always a year.
        if 1900 <= raw <= 2100:
            return _fmt(raw, None)
        return None
    if not isinstance(raw, str):
        return None

    text = raw.strip()
    if not text:
        return None
    if text.lower() in _PRESENT_WORDS:
        return PRESENT

    # ISO-ish: YYYY-MM, YYYY/MM, YYYY-MM-DD, YYYY.MM
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})(?:[-/.]\d{1,2})?", text)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            return _fmt(year, month)
        return _fmt(year, None)

    # US-ish: MM/YYYY or MM-YYYY
    m = re.fullmatch(r"(\d{1,2})[-/](\d{4})", text)
    if m:
        month, year = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12:
            return _fmt(year, month)
        return _fmt(year, None)

    # Month name + year, in either order: "March 2021" / "2021 March".
    lowered = text.lower()
    year_match = _YEAR_RE.search(lowered)
    if year_match:
        year = int(year_match.group(0))
        for token in re.findall(r"[a-z]+", lowered):
            if token in _MONTHS:
                return _fmt(year, _MONTHS[token])
        # Year present but no recognizable month -> year-only.
        return _fmt(year, None)

    return None


def normalize_year(raw: object) -> Optional[int]:
    """Extract a 4-digit year as an ``int`` from a value, else ``None``."""
    if isinstance(raw, int):
        return raw if 1900 <= raw <= 2100 else None
    if not isinstance(raw, str):
        return None
    match = _YEAR_RE.search(raw)
    return int(match.group(0)) if match else None
