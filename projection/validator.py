"""Output validation.

Before any record leaves the pipeline we check it against a JSON Schema for the
canonical shape. This guards against a parser/merger bug silently emitting the
wrong type (e.g. a string where a list belongs) — a structural form of the
"wrong-but-confident" failure we care about.

Design notes:
- No top-level ``required`` list: the schema validates *types and structure* but
  not field presence, so a **projected subset** (e.g. ``contact_card``) is just
  as valid as the full record. The merger always emits every field anyway.
- ``additionalProperties: false`` everywhere catches stray/misspelled keys.
- ``provenance[].value`` is intentionally unconstrained (it mirrors arbitrary
  source values for audit).
- We collect *all* errors rather than raising on the first, and never crash — a
  failed validation is reported, not thrown, so the CLI can degrade gracefully.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from jsonschema import Draft202012Validator

_NULLABLE_STRING = {"type": ["string", "null"]}
_STRING_ARRAY = {"type": "array", "items": {"type": "string"}}

CANONICAL_SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "candidate_id": {"type": "string"},
        "full_name": {"type": "string"},
        "emails": _STRING_ARRAY,
        "phones": _STRING_ARRAY,
        "location": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "city": _NULLABLE_STRING,
                "region": _NULLABLE_STRING,
                "country": _NULLABLE_STRING,
            },
        },
        "links": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "github": _NULLABLE_STRING,
                "linkedin": _NULLABLE_STRING,
                "portfolio": _NULLABLE_STRING,
                "other": _STRING_ARRAY,
            },
        },
        "headline": _NULLABLE_STRING,
        "years_experience": {"type": ["number", "null"]},
        "skills": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "confidence", "sources"],
                "properties": {
                    "name": {"type": "string"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "sources": _STRING_ARRAY,
                },
            },
        },
        "experience": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "company": _NULLABLE_STRING,
                    "title": _NULLABLE_STRING,
                    "start": _NULLABLE_STRING,
                    "end": _NULLABLE_STRING,
                    "summary": _NULLABLE_STRING,
                },
            },
        },
        "education": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "institution": _NULLABLE_STRING,
                    "degree": _NULLABLE_STRING,
                    "field": _NULLABLE_STRING,
                    "end_year": {"type": ["integer", "null"]},
                },
            },
        },
        "provenance": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["field", "source", "method"],
                "properties": {
                    "field": {"type": "string"},
                    "source": {"type": "string"},
                    "method": {"type": "string"},
                    "value": {},
                },
            },
        },
        "overall_confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
}

_VALIDATOR = Draft202012Validator(CANONICAL_SCHEMA)


def validate_output(record: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Validate a (full or projected) record against the canonical schema.

    Returns ``(is_valid, errors)`` where ``errors`` is a list of human-readable
    messages. Never raises — even a non-dict input is reported as an error.
    """
    if not isinstance(record, dict):
        return False, [f"expected an object, got {type(record).__name__}"]

    errors: List[str] = []
    for error in sorted(_VALIDATOR.iter_errors(record), key=lambda e: list(e.path)):
        location = "/".join(str(p) for p in error.path) or "<root>"
        errors.append(f"{location}: {error.message}")
    return (not errors), errors
