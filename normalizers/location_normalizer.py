"""Location normalization.

Canonical location is ``{city, region, country}`` with ``country`` as an
ISO-3166 alpha-2 code. Structured sources hand us the three parts separately;
unstructured sources give a single string like ``"San Francisco, CA"`` or
``"San Francisco, CA, United States"``.

We expose:
- :func:`normalize_country` -> ISO alpha-2 code | ``None``
- :func:`normalize_location` -> ``{city, region, country}`` from separate parts
- :func:`parse_location_string` -> ``{city, region, country}`` from one string

Country inference from a US state code (e.g. region ``"CA"`` -> country ``"US"``)
is intentionally **not** done here; it is a heuristic the parser can choose to
apply and record in provenance. The normalizer only standardizes what it is
explicitly given.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from utils.constants import COUNTRY_TO_ISO, ISO_ALPHA2_CODES


def _clean(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    stripped = value.strip().strip(",").strip()
    return stripped or None


def normalize_country(value: object, allow_bare_code: bool = True) -> Optional[str]:
    """Map a country name/alias/code to ISO-3166 alpha-2, else ``None``.

    ``allow_bare_code`` controls whether a 2-letter token may be accepted as an
    ISO code. For a *dedicated* country field (e.g. ATS ``locationCountry``) we
    want that passthrough. For free-text parsing it must be ``False``, otherwise
    a US state code collides with a country code — ``"CA"`` (California) would be
    misread as Canada. That is precisely the wrong-but-confident error we avoid.
    """
    cleaned = _clean(value)
    if not cleaned:
        return None
    if allow_bare_code:
        upper = cleaned.upper()
        if len(upper) == 2 and upper in ISO_ALPHA2_CODES:
            return upper
    return COUNTRY_TO_ISO.get(cleaned.lower())


def _empty() -> Dict[str, Optional[str]]:
    return {"city": None, "region": None, "country": None}


def normalize_location(
    city: object = None,
    region: object = None,
    country: object = None,
) -> Dict[str, Optional[str]]:
    """Build a canonical location dict from separate parts."""
    return {
        "city": _clean(city),
        "region": _clean(region),
        "country": normalize_country(country),
    }


def parse_location_string(raw: object) -> Dict[str, Optional[str]]:
    """Parse a free-form location string into ``{city, region, country}``.

    Splits on commas and interprets parts positionally:
    - ``"City, Region, Country"`` -> all three
    - ``"City, Region/Country"``  -> city + (country if the 2nd part maps to a
      known country, otherwise region)
    - ``"City"``                  -> city only

    This is best-effort; ambiguous single values land in ``city`` rather than
    being mislabeled.
    """
    cleaned = _clean(raw)
    if not cleaned:
        return _empty()

    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    result = _empty()

    if len(parts) == 1:
        result["city"] = parts[0]
        return result

    if len(parts) == 2:
        result["city"] = parts[0]
        # Free text: only a *named* country counts, never a bare 2-letter code,
        # so "San Francisco, CA" keeps CA as region (California), not Canada.
        maybe_country = normalize_country(parts[1], allow_bare_code=False)
        if maybe_country:
            result["country"] = maybe_country
        else:
            result["region"] = parts[1]
        return result

    # 3+ parts: first is city, last is country (if recognized), middle is region.
    result["city"] = parts[0]
    maybe_country = normalize_country(parts[-1], allow_bare_code=False)
    if maybe_country:
        result["country"] = maybe_country
        result["region"] = parts[1]
    else:
        # Unrecognized trailing token -> treat the 2nd part as region.
        result["region"] = parts[1]
    return result


def is_empty_location(loc: Dict[str, Any]) -> bool:
    """True when no part of a location dict is populated."""
    if not loc:
        return True
    return not any(loc.get(k) for k in ("city", "region", "country"))
