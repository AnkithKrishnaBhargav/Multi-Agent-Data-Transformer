"""Merge resolver.

Takes the list of *partial* canonical records emitted by the parsers (all known
to describe one candidate, grouped upstream by the run manifest) and produces a
single canonical record with:

- **scalar conflict resolution** — for ``full_name`` / ``headline`` /
  ``years_experience`` and each ``location.*`` / ``links.*`` subfield, the value
  backed by the strongest (corroboration-aware) confidence wins; a disagreement
  penalty is applied when sources genuinely conflict.
- **list dedup/union** — ``emails`` / ``phones`` are unioned (dedup on
  normalized value); ``skills`` are merged by canonical name with their sources
  unioned; ``experience`` is merged with **fuzzy company matching** so notes'
  bare "Acme" folds into the ATS "Acme Corp" row instead of duplicating;
  ``education`` is deduped by institution + grad year.
- **provenance** — every retained value keeps the provenance entries that back
  it, so the output stays auditable.
- **confidence** — per-field scores (via :mod:`merger.confidence`) plus
  ``overall_confidence``.
- **candidate_id** — derived last from the merged identity fields.

Everything keys off the provenance the parsers already attached, so the resolver
never needs to know which concrete source a value came from.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from merger.confidence import (
    DISAGREEMENT_PENALTY,
    combine,
    contribution_confidence,
    overall_confidence,
)
from models.canonical_schema import empty_canonical_record
from utils.constants import DEFAULT_SOURCE_TRUST, SOURCE_TRUST
from utils.ids import generate_candidate_id

# Company suffixes stripped when matching experience rows across sources.
_COMPANY_SUFFIXES = {
    "corp", "corporation", "inc", "incorporated", "llc", "ltd", "limited",
    "co", "company", "gmbh", "plc", "group", "labs", "technologies", "tech",
}


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def _source_trust(source: str) -> float:
    return SOURCE_TRUST.get(source, DEFAULT_SOURCE_TRUST)


def _scalar_key(value: Any) -> Any:
    """Normalized grouping key so equal-but-differently-cased values group."""
    if isinstance(value, str):
        return value.strip().lower()
    return value


def _company_key(name: Optional[str]) -> str:
    """Fuzzy key for matching company names across sources.

    Lowercases, drops punctuation and common corporate suffixes, so
    ``"Acme Corp"`` and ``"Acme"`` both key to ``"acme"``.
    """
    if not name:
        return ""
    tokens = re.sub(r"[^a-z0-9 ]", " ", name.lower()).split()
    tokens = [t for t in tokens if t not in _COMPANY_SUFFIXES]
    return " ".join(tokens)


def _index_provenance(partials: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Group every provenance entry across all partials by its ``field``."""
    by_field: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for partial in partials:
        for entry in partial.get("provenance", []):
            if isinstance(entry, dict) and "field" in entry:
                by_field[entry["field"]].append(entry)
    return by_field


# --------------------------------------------------------------------------- #
# Scalar resolution
# --------------------------------------------------------------------------- #
def _resolve_scalar(
    contributions: List[Dict[str, Any]],
) -> Optional[Tuple[Any, float, List[Dict[str, Any]]]]:
    """Pick a winning value among competing contributions for one scalar field.

    Returns ``(value, confidence, supporting_provenance_entries)`` or ``None``
    when there are no contributions. Groups contributions by normalized value,
    scores each group with noisy-OR, and picks the strongest. The display value
    is taken from the most trusted single source in the winning group. A
    disagreement penalty is applied if any other value competed.
    """
    if not contributions:
        return None

    groups: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for entry in contributions:
        groups[_scalar_key(entry.get("value"))].append(entry)

    scored: List[Tuple[float, Any, List[Dict[str, Any]]]] = []
    for entries in groups.values():
        group_conf = combine(
            contribution_confidence(e["source"], e["method"]) for e in entries
        )
        # Display value = the variant from the most trusted source in the group.
        best_entry = max(entries, key=lambda e: _source_trust(e["source"]))
        scored.append((group_conf, best_entry.get("value"), entries))

    scored.sort(key=lambda t: t[0], reverse=True)
    winner_conf, winner_value, winner_entries = scored[0]

    if len(scored) > 1:
        winner_conf = round(winner_conf * DISAGREEMENT_PENALTY, 4)

    return winner_value, winner_conf, winner_entries


# --------------------------------------------------------------------------- #
# List resolution (emails / phones)
# --------------------------------------------------------------------------- #
def _resolve_value_list(
    contributions: List[Dict[str, Any]],
) -> Tuple[List[Any], float, List[Dict[str, Any]]]:
    """Union of distinct values, ordered by confidence (strongest first).

    Returns ``(values, field_confidence, provenance_entries)``. Field confidence
    is the best single-value confidence (the strength of the primary value).
    """
    groups: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for entry in contributions:
        groups[_scalar_key(entry.get("value"))].append(entry)

    ranked: List[Tuple[float, Any, List[Dict[str, Any]]]] = []
    for entries in groups.values():
        conf = combine(contribution_confidence(e["source"], e["method"]) for e in entries)
        display = max(entries, key=lambda e: _source_trust(e["source"])).get("value")
        ranked.append((conf, display, entries))

    ranked.sort(key=lambda t: t[0], reverse=True)
    values = [display for _, display, _ in ranked]
    provenance = [e for _, _, entries in ranked for e in entries]
    field_conf = ranked[0][0] if ranked else 0.0
    return values, field_conf, provenance


# --------------------------------------------------------------------------- #
# Skills
# --------------------------------------------------------------------------- #
def _resolve_skills(
    contributions: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], float, List[Dict[str, Any]]]:
    """Merge skills by canonical name; union sources; score each via noisy-OR."""
    by_name: Dict[str, Dict[str, Any]] = {}
    for entry in contributions:
        name = entry.get("value")
        if not isinstance(name, str) or not name.strip():
            continue
        key = name.lower()
        bucket = by_name.setdefault(
            key, {"name": name, "sources": [], "confs": []}
        )
        if entry["source"] not in bucket["sources"]:
            bucket["sources"].append(entry["source"])
        bucket["confs"].append(contribution_confidence(entry["source"], entry["method"]))

    skills: List[Dict[str, Any]] = []
    for bucket in by_name.values():
        skills.append(
            {
                "name": bucket["name"],
                "confidence": combine(bucket["confs"]),
                "sources": bucket["sources"],
            }
        )
    skills.sort(key=lambda s: (-s["confidence"], s["name"].lower()))

    field_conf = round(sum(s["confidence"] for s in skills) / len(skills), 4) if skills else 0.0
    return skills, field_conf, list(contributions)


# --------------------------------------------------------------------------- #
# Experience (fuzzy company dedup)
# --------------------------------------------------------------------------- #
def _merge_experience(
    contributions: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], float, List[Dict[str, Any]]]:
    """Merge experience rows across sources with fuzzy company matching.

    Higher-trust sources are processed first so their richer, dated rows set the
    canonical values; lower-trust rows (e.g. a bare company from notes) only
    corroborate or fill gaps, never overwrite.
    """
    ordered = sorted(
        contributions, key=lambda e: _source_trust(e["source"]), reverse=True
    )

    groups: List[Dict[str, Any]] = []
    by_key: Dict[str, Dict[str, Any]] = {}

    for entry in ordered:
        item = entry.get("value")
        if not isinstance(item, dict):
            continue
        key = _company_key(item.get("company"))
        # Empty company key -> can't fuzzy match; keep as its own group.
        target = by_key.get(key) if key else None

        if target is None:
            group = {
                "entry": {
                    "company": item.get("company"),
                    "title": item.get("title"),
                    "start": item.get("start"),
                    "end": item.get("end"),
                    "summary": item.get("summary"),
                },
                "confs": [contribution_confidence(entry["source"], entry["method"])],
            }
            groups.append(group)
            if key:
                by_key[key] = group
        else:
            # Fill only missing fields; trusted source (processed first) wins.
            for fld in ("company", "title", "start", "end", "summary"):
                if target["entry"].get(fld) is None and item.get(fld) is not None:
                    target["entry"][fld] = item.get(fld)
            target["confs"].append(
                contribution_confidence(entry["source"], entry["method"])
            )

    entries = [g["entry"] for g in groups]
    if groups:
        field_conf = round(sum(combine(g["confs"]) for g in groups) / len(groups), 4)
    else:
        field_conf = 0.0
    return entries, field_conf, list(contributions)


# --------------------------------------------------------------------------- #
# Education (dedup by institution + grad year)
# --------------------------------------------------------------------------- #
def _merge_education(
    contributions: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], float, List[Dict[str, Any]]]:
    ordered = sorted(
        contributions, key=lambda e: _source_trust(e["source"]), reverse=True
    )
    groups: List[Dict[str, Any]] = []
    by_key: Dict[Tuple[str, Any], Dict[str, Any]] = {}

    for entry in ordered:
        item = entry.get("value")
        if not isinstance(item, dict):
            continue
        inst = re.sub(r"[^a-z0-9]", "", (item.get("institution") or "").lower())
        key = (inst, item.get("end_year"))
        target = by_key.get(key) if inst else None
        if target is None:
            group = {
                "entry": {
                    "institution": item.get("institution"),
                    "degree": item.get("degree"),
                    "field": item.get("field"),
                    "end_year": item.get("end_year"),
                },
                "confs": [contribution_confidence(entry["source"], entry["method"])],
            }
            groups.append(group)
            if inst:
                by_key[key] = group
        else:
            for fld in ("institution", "degree", "field", "end_year"):
                if target["entry"].get(fld) is None and item.get(fld) is not None:
                    target["entry"][fld] = item.get(fld)
            target["confs"].append(
                contribution_confidence(entry["source"], entry["method"])
            )

    entries = [g["entry"] for g in groups]
    if groups:
        field_conf = round(sum(combine(g["confs"]) for g in groups) / len(groups), 4)
    else:
        field_conf = 0.0
    return entries, field_conf, list(contributions)


# --------------------------------------------------------------------------- #
# Top-level merge
# --------------------------------------------------------------------------- #
def merge_records(partials: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Merge partial canonical records into one resolved canonical record.

    Empty partials (failed/garbage sources contribute no provenance) naturally
    fall out, so a missing source degrades gracefully.
    """
    record = empty_canonical_record()
    # No early-return for an empty list: the logic below handles it and still
    # assigns a (uuid-fallback) candidate_id, so "no data" behaves uniformly
    # whether the list is empty or full of empty records.
    prov = _index_provenance(partials)
    field_conf: Dict[str, float] = {}

    def keep(entries: List[Dict[str, Any]]) -> None:
        record["provenance"].extend(entries)

    # --- scalar identity / soft fields ------------------------------------
    for field in ("full_name", "headline", "years_experience"):
        resolved = _resolve_scalar(prov.get(field, []))
        if resolved is not None:
            value, conf, entries = resolved
            record[field] = value
            field_conf[field] = conf
            keep(entries)

    # --- emails / phones ---------------------------------------------------
    for field in ("emails", "phones"):
        if prov.get(field):
            values, conf, entries = _resolve_value_list(prov[field])
            record[field] = values
            field_conf[field] = conf
            keep(entries)

    # --- location (resolve each subfield independently) -------------------
    location_confs: List[float] = []
    for part in ("city", "region", "country"):
        resolved = _resolve_scalar(prov.get(f"location.{part}", []))
        if resolved is not None:
            value, conf, entries = resolved
            record["location"][part] = value
            location_confs.append(conf)
            keep(entries)
    if location_confs:
        field_conf["location"] = round(sum(location_confs) / len(location_confs), 4)

    # --- links (named subfields resolved; "other" unioned) ----------------
    link_confs: List[float] = []
    for part in ("github", "linkedin", "portfolio"):
        resolved = _resolve_scalar(prov.get(f"links.{part}", []))
        if resolved is not None:
            value, conf, entries = resolved
            record["links"][part] = value
            link_confs.append(conf)
            keep(entries)
    if prov.get("links.other"):
        seen = set()
        for entry in prov["links.other"]:
            url = entry.get("value")
            if url and url not in seen:
                seen.add(url)
                record["links"]["other"].append(url)
            keep([entry])
    if link_confs:
        field_conf["links"] = round(sum(link_confs) / len(link_confs), 4)

    # --- skills ------------------------------------------------------------
    if prov.get("skills"):
        skills, conf, entries = _resolve_skills(prov["skills"])
        record["skills"] = skills
        field_conf["skills"] = conf
        keep(entries)

    # --- experience / education -------------------------------------------
    if prov.get("experience"):
        exp, conf, entries = _merge_experience(prov["experience"])
        record["experience"] = exp
        field_conf["experience"] = conf
        keep(entries)
    if prov.get("education"):
        edu, conf, entries = _merge_education(prov["education"])
        record["education"] = edu
        field_conf["education"] = conf
        keep(entries)

    # --- identity + overall confidence ------------------------------------
    record["candidate_id"] = generate_candidate_id(
        full_name=record["full_name"],
        emails=record["emails"],
        phones=record["phones"],
    )
    record["overall_confidence"] = overall_confidence(field_conf)

    return record
