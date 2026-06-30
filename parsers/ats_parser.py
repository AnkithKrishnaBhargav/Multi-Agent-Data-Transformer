"""ATS JSON parser (structured source).

The ATS export is structured but uses its *own* field names that don't match
our canonical schema (``fullName`` vs ``full_name``, ``contact.mobile`` vs
``phones``, ``workHistory`` vs ``experience``, ...). This module maps one ATS
blob into a *partial canonical record* and records provenance for every value.

Contract (shared by all parsers):
- Returns a full canonical-shaped dict (see ``models.canonical_schema``), never
  a bare ``{}`` — so the merger never has to special-case a source.
- Never raises. A missing file, malformed JSON, or null/garbage fields degrade
  to an empty canonical record (with whatever could be salvaged).
- Leaves ``candidate_id`` empty and ``overall_confidence`` at 0.0; both are
  computed later by the merger.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any, Dict, List, Optional

from models.canonical_schema import empty_canonical_record
from normalizers.date_normalizer import normalize_month, normalize_year
from normalizers.location_normalizer import is_empty_location, normalize_location
from normalizers.phone_normalizer import normalize_phone
from normalizers.skill_normalizer import canonicalize_skills
from utils.constants import METHOD_DIRECT, METHOD_INFERENCE, SOURCE_ATS
from utils.provenance import add_provenance


def _clean_str(value: object) -> Optional[str]:
    """Return a trimmed non-empty string, else ``None``."""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _clean_email(value: object) -> Optional[str]:
    """Minimal email cleanup: trim + lowercase + sanity check for an ``@``."""
    cleaned = _clean_str(value)
    if not cleaned:
        return None
    cleaned = cleaned.lower()
    # Cheap structural check; full RFC validation is out of scope on purpose.
    if "@" not in cleaned or cleaned.startswith("@") or cleaned.endswith("@"):
        return None
    return cleaned


def _load_json(path: Optional[str]) -> Optional[Dict[str, Any]]:
    """Read + parse a JSON file, returning ``None`` on any failure."""
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _infer_years_experience(work_history: List[Dict[str, Any]]) -> Optional[float]:
    """Approximate total years of experience from the earliest job start.

    This is a deliberate *inference* (assumes a roughly continuous career with
    no large gaps), so it is recorded with ``METHOD_INFERENCE`` and the merger
    weights it accordingly. We compute whole years from the earliest start year
    to today; precision beyond that would be false confidence.
    """
    start_years: List[int] = []
    for job in work_history:
        if not isinstance(job, dict):
            continue
        start = normalize_month(job.get("startDate"))
        if start and start != "present" and start[:4].isdigit():
            start_years.append(int(start[:4]))
    if not start_years:
        return None
    earliest = min(start_years)
    years = date.today().year - earliest
    return float(years) if years >= 0 else None


def parse_ats_json(path: Optional[str]) -> Dict[str, Any]:
    """Parse an ATS JSON export into a partial canonical record.

    Always returns a canonical-shaped dict; on any failure it returns an empty
    canonical record so the pipeline degrades gracefully.
    """
    record = empty_canonical_record()
    data = _load_json(path)
    if data is None:
        return record

    # The sample wraps everything under "applicant"; tolerate a bare blob too.
    app = data.get("applicant", data)
    if not isinstance(app, dict):
        return record

    # --- full_name ---------------------------------------------------------
    full_name = _clean_str(app.get("fullName"))
    if full_name:
        record["full_name"] = full_name
        add_provenance(record, "full_name", SOURCE_ATS, METHOD_DIRECT, full_name)

    # --- contact: emails / phones -----------------------------------------
    contact = app.get("contact") if isinstance(app.get("contact"), dict) else {}
    email = _clean_email(contact.get("emailAddress"))
    if email:
        record["emails"].append(email)
        add_provenance(record, "emails", SOURCE_ATS, METHOD_DIRECT, email)

    phone = normalize_phone(contact.get("mobile"))
    if phone:
        record["phones"].append(phone)
        add_provenance(record, "phones", SOURCE_ATS, METHOD_DIRECT, phone)

    # --- headline (current title) -----------------------------------------
    title = _clean_str(app.get("jobTitle"))
    if title:
        record["headline"] = title
        add_provenance(record, "headline", SOURCE_ATS, METHOD_DIRECT, title)

    # --- location ----------------------------------------------------------
    location = normalize_location(
        app.get("locationCity"),
        app.get("locationState"),
        app.get("locationCountry"),
    )
    if not is_empty_location(location):
        record["location"] = location
        for part in ("city", "region", "country"):
            if location.get(part):
                add_provenance(
                    record, f"location.{part}", SOURCE_ATS, METHOD_DIRECT, location[part]
                )

    # --- skills ------------------------------------------------------------
    raw_skills = app.get("skills") if isinstance(app.get("skills"), list) else []
    for name in canonicalize_skills(raw_skills):
        record["skills"].append({"name": name, "sources": [SOURCE_ATS]})
        add_provenance(record, "skills", SOURCE_ATS, METHOD_DIRECT, name)

    # --- experience (workHistory) -----------------------------------------
    work_history = app.get("workHistory") if isinstance(app.get("workHistory"), list) else []
    for job in work_history:
        if not isinstance(job, dict):
            continue
        company = _clean_str(job.get("employer"))
        position = _clean_str(job.get("position"))
        if not company and not position:
            continue
        entry = {
            "company": company,
            "title": position,
            "start": normalize_month(job.get("startDate")),
            "end": normalize_month(job.get("endDate")),
            "summary": None,
        }
        record["experience"].append(entry)
        add_provenance(record, "experience", SOURCE_ATS, METHOD_DIRECT, entry)

    # --- education ---------------------------------------------------------
    education = app.get("education") if isinstance(app.get("education"), list) else []
    for edu in education:
        if not isinstance(edu, dict):
            continue
        institution = _clean_str(edu.get("school"))
        degree = _clean_str(edu.get("degreeName"))
        field = _clean_str(edu.get("major"))
        if not any((institution, degree, field)):
            continue
        entry = {
            "institution": institution,
            "degree": degree,
            "field": field,
            "end_year": normalize_year(edu.get("gradYear")),
        }
        record["education"].append(entry)
        add_provenance(record, "education", SOURCE_ATS, METHOD_DIRECT, entry)

    # --- years_experience (inferred) --------------------------------------
    years = _infer_years_experience(work_history)
    if years is not None:
        record["years_experience"] = years
        add_provenance(
            record, "years_experience", SOURCE_ATS, METHOD_INFERENCE, years
        )

    return record
