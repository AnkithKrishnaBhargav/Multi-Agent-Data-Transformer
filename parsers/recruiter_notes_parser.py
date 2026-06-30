"""Recruiter notes parser (unstructured source).

Free-text ``.txt`` notes are the lowest-trust source: everything is pulled out
with regexes/keyword matching, so it is recorded with ``METHOD_REGEX`` (crisp
patterns: emails, phones, URLs, "N years") or ``METHOD_HEURISTIC`` (fuzzier:
skills, companies, locations). The merger trusts these least, which is the whole
point — a confident-but-wrong note shouldn't override structured data.

Each ``extract_*`` helper takes raw text and is independently testable.
``parse_notes(path)`` reads the file and assembles a partial canonical record.

Caveat for Phase 3: companies extracted here are *bare names with no dates*
(e.g. "Acme"), emitted as company-only experience entries. The merger must do
**fuzzy company dedup** so "Acme" folds into the ATS "Acme Corp" row instead of
creating a duplicate.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from models.canonical_schema import empty_canonical_record
from normalizers.location_normalizer import is_empty_location, parse_location_string
from normalizers.phone_normalizer import normalize_phone
from normalizers.skill_normalizer import canonicalize_skill
from utils.constants import (
    METHOD_HEURISTIC,
    METHOD_REGEX,
    SKILL_ALIASES,
    SOURCE_RECRUITER_NOTES,
)
from utils.provenance import add_provenance

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?\d[\d\s().\-]{6,}\d")
_YEARS_RE = re.compile(r"~?\s*(\d+(?:\.\d+)?)\s*\+?\s*years?", re.IGNORECASE)
_URL_RE = re.compile(r"https?://[^\s,;]+", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[^a-zA-Z0-9+#.]+")
# Capitalized token(s) after "at ". A literal space (not \s) for the
# continuation keeps the match on one line, and excluding "." stops it at the
# sentence boundary, so "at Acme.\nReachable ..." captures just "Acme".
_COMPANY_RE = re.compile(r"\bat\s+([A-Z][A-Za-z0-9&]*(?:[ ][A-Z][A-Za-z0-9&]*)*)")
_LOCATION_RE = re.compile(
    r"\b(?:based in|located in|lives? in|relocating to)\s+(?:the\s+)?"
    r"([A-Z][A-Za-z]*(?:[ ,][A-Za-z][A-Za-z]*)*)",
    re.IGNORECASE,
)


def extract_emails(text: str) -> List[str]:
    """All distinct emails (lowercased), order-preserved."""
    out: List[str] = []
    seen = set()
    for raw in _EMAIL_RE.findall(text or ""):
        email = raw.strip().lower()
        if email not in seen:
            seen.add(email)
            out.append(email)
    return out


def extract_phones(text: str) -> List[str]:
    """All distinct phones as E.164. Phone-shaped junk that fails parsing
    (e.g. dates like ``2026-05-12``) is silently dropped by the normalizer."""
    out: List[str] = []
    seen = set()
    for raw in _PHONE_RE.findall(text or ""):
        phone = normalize_phone(raw)
        if phone and phone not in seen:
            seen.add(phone)
            out.append(phone)
    return out


def extract_skills(text: str) -> List[str]:
    """Canonical skills explicitly named in the notes (alias-table matches)."""
    out: List[str] = []
    seen = set()
    for token in _TOKEN_RE.split(text or ""):
        if token.lower() in SKILL_ALIASES:
            canonical = canonicalize_skill(token)
            if canonical and canonical.lower() not in seen:
                seen.add(canonical.lower())
                out.append(canonical)
    return out


def extract_years_experience(text: str) -> Optional[float]:
    """First "~N years" mention as a float, else ``None``."""
    match = _YEARS_RE.search(text or "")
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def extract_companies(text: str) -> List[str]:
    """Company names following an "at <Company>" pattern, de-duplicated.

    Intentionally conservative: only capitalized tokens after "at " count, so
    "at alex.j@gmail.com" is skipped.
    """
    out: List[str] = []
    seen = set()
    for raw in _COMPANY_RE.findall(text or ""):
        company = raw.strip().strip(".,;")
        if company and company.lower() not in seen:
            seen.add(company.lower())
            out.append(company)
    return out


def extract_locations(text: str) -> List[Dict[str, Optional[str]]]:
    """Canonical location dicts parsed from "based in <place>" phrases."""
    out: List[Dict[str, Optional[str]]] = []
    for raw in _LOCATION_RE.findall(text or ""):
        loc = parse_location_string(raw)
        if not is_empty_location(loc):
            out.append(loc)
    return out


def extract_links(text: str) -> Dict[str, Any]:
    """Classify URLs into ``{linkedin, github, portfolio, other[]}``.

    Not in the original brief, but the notes hold the only LinkedIn URL we get,
    so it would be wasteful to ignore them.
    """
    links: Dict[str, Any] = {"linkedin": None, "github": None, "portfolio": None, "other": []}
    for url in _URL_RE.findall(text or ""):
        url = url.strip().rstrip(".,;")
        low = url.lower()
        if "linkedin.com" in low and not links["linkedin"]:
            links["linkedin"] = url
        elif "github.com" in low and not links["github"]:
            links["github"] = url
        elif not links["portfolio"]:
            links["portfolio"] = url
        else:
            links["other"].append(url)
    return links


def parse_notes(path: Optional[str]) -> Dict[str, Any]:
    """Parse a recruiter notes ``.txt`` file into a partial canonical record.

    Always returns a canonical-shaped dict; a missing/unreadable file yields an
    empty canonical record.
    """
    record = empty_canonical_record()
    if not path:
        return record
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return record
    if not text.strip():
        return record

    for email in extract_emails(text):
        record["emails"].append(email)
        add_provenance(record, "emails", SOURCE_RECRUITER_NOTES, METHOD_REGEX, email)

    for phone in extract_phones(text):
        record["phones"].append(phone)
        add_provenance(record, "phones", SOURCE_RECRUITER_NOTES, METHOD_REGEX, phone)

    for name in extract_skills(text):
        record["skills"].append({"name": name, "sources": [SOURCE_RECRUITER_NOTES]})
        add_provenance(record, "skills", SOURCE_RECRUITER_NOTES, METHOD_HEURISTIC, name)

    years = extract_years_experience(text)
    if years is not None:
        record["years_experience"] = years
        add_provenance(
            record, "years_experience", SOURCE_RECRUITER_NOTES, METHOD_REGEX, years
        )

    # Companies -> company-only experience entries (Phase-3 fuzzy dedup needed).
    for company in extract_companies(text):
        entry = {"company": company, "title": None, "start": None, "end": None, "summary": None}
        record["experience"].append(entry)
        add_provenance(record, "experience", SOURCE_RECRUITER_NOTES, METHOD_HEURISTIC, entry)

    # First recognizable location wins for the partial; merger arbitrates across sources.
    locations = extract_locations(text)
    if locations:
        record["location"] = locations[0]
        for part in ("city", "region", "country"):
            if locations[0].get(part):
                add_provenance(
                    record,
                    f"location.{part}",
                    SOURCE_RECRUITER_NOTES,
                    METHOD_HEURISTIC,
                    locations[0][part],
                )

    links = extract_links(text)
    for key in ("linkedin", "github", "portfolio"):
        if links.get(key):
            record["links"][key] = links[key]
            add_provenance(
                record, f"links.{key}", SOURCE_RECRUITER_NOTES, METHOD_REGEX, links[key]
            )
    if links.get("other"):
        record["links"]["other"] = list(links["other"])
        for url in links["other"]:
            add_provenance(record, "links.other", SOURCE_RECRUITER_NOTES, METHOD_REGEX, url)

    return record
