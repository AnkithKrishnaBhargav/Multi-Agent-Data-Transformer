"""Phone normalization to E.164.

Downstream products expect phones in E.164 (``+14155550132``). Raw sources give
us all kinds of shapes: ``(415) 555-0132``, ``415-555-0132``, ``+1 415 555
0132``. We lean on Google's ``phonenumbers`` library to parse and re-format so we
don't hand-roll fragile regexes.

Design choices:
- A bare number with no country code is parsed against ``DEFAULT_REGION`` (US).
- A number that already starts with ``+`` is parsed as international.
- We accept a number when the library says it is *possible* (length/shape is
  right for its region). We deliberately do **not** require ``is_valid_number``
  because the sample data uses ``555-01xx`` fictional numbers, which are valid in
  shape but flagged invalid by the library's metadata. The merger assigns a
  lower confidence to regex-extracted phones, so "possible but unverified" is
  represented as lower confidence rather than silent data loss.
"""

from __future__ import annotations

from typing import List, Optional

import phonenumbers

DEFAULT_REGION = "US"


def normalize_phone(raw: object, default_region: str = DEFAULT_REGION) -> Optional[str]:
    """Return a single phone as E.164, or ``None`` if it can't be parsed.

    Never raises on garbage input — bad values become ``None`` so a malformed
    source degrades gracefully instead of crashing the pipeline.
    """
    if not isinstance(raw, str):
        return None
    candidate = raw.strip()
    if not candidate:
        return None

    # A leading "+" means the country code is already present; parse as
    # international (region=None). Otherwise assume the default region.
    region = None if candidate.startswith("+") else default_region
    try:
        parsed = phonenumbers.parse(candidate, region)
    except phonenumbers.NumberParseException:
        return None

    # Accept "possible" numbers (right length/shape) even if metadata marks them
    # invalid; see module docstring for the 555-number rationale.
    if not phonenumbers.is_possible_number(parsed):
        return None

    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def normalize_phones(
    raws: Optional[List[object]],
    default_region: str = DEFAULT_REGION,
) -> List[str]:
    """Normalize a list of raw phones, dropping junk and de-duplicating.

    Order is preserved (first occurrence wins) so output is deterministic.
    """
    out: List[str] = []
    seen = set()
    for raw in raws or []:
        normalized = normalize_phone(raw, default_region)
        if normalized and normalized not in seen:
            seen.add(normalized)
            out.append(normalized)
    return out
