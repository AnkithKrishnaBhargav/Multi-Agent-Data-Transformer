"""Pipeline orchestration + CLI.

Wires the whole transformer together for one candidate:

    detect -> extract (parse) -> normalize -> merge -> confidence -> project -> validate

A *run manifest* (``sources.json``) lists which source files belong to one
candidate. Each entry has a ``type`` that we dispatch to the right parser:

    ats             -> parsers.ats_parser.parse_ats_json
    github          -> parsers.github_parser.parse_github
    recruiter_notes -> parsers.recruiter_notes_parser.parse_notes

Source paths in the manifest are resolved relative to the manifest's own
directory. Any single source that is missing/garbage is logged and skipped — the
pipeline degrades gracefully and still emits a profile from whatever survived.

Usage:
    python -m app.main --sources sample_inputs/sources.json --config default
    python -m app.main --sources sample_inputs/sources.json --config contact_card --out out.json
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional

from merger.resolver import merge_records
from parsers.ats_parser import parse_ats_json
from parsers.github_parser import parse_github
from parsers.recruiter_notes_parser import parse_notes
from projection.projector import get_config, load_output_config, project
from projection.validator import validate_output
from utils.constants import SOURCE_ATS, SOURCE_GITHUB, SOURCE_RECRUITER_NOTES

logger = logging.getLogger("transformer")

DEFAULT_CONFIG_FILE = os.path.join("config", "output_config.json")


def _resolve(base_dir: str, path: Optional[str]) -> Optional[str]:
    """Resolve a manifest-relative path against the manifest's directory."""
    if not path:
        return None
    return path if os.path.isabs(path) else os.path.join(base_dir, path)


def _parse_source(entry: Dict[str, Any], base_dir: str) -> Optional[Dict[str, Any]]:
    """Dispatch one manifest entry to its parser (the detect+extract step).

    Returns a partial canonical record, or ``None`` for an unknown/invalid entry
    (logged). Parser-level failures already degrade to empty canonical records,
    so they're returned as-is and contribute nothing to the merge.
    """
    if not isinstance(entry, dict):
        logger.warning("Skipping malformed source entry: %r", entry)
        return None

    source_type = (entry.get("type") or "").strip().lower()

    if source_type == SOURCE_ATS:
        return parse_ats_json(_resolve(base_dir, entry.get("path")))

    if source_type == SOURCE_GITHUB:
        return parse_github(
            username=entry.get("username"),
            url=entry.get("url"),
            cache_path=_resolve(base_dir, entry.get("cache")),
        )

    if source_type == SOURCE_RECRUITER_NOTES:
        return parse_notes(_resolve(base_dir, entry.get("path")))

    logger.warning("Unknown source type %r; skipping.", source_type)
    return None


def _load_manifest(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError(
            "Manifest must be a JSON object with a 'sources' array."
        )
    return data


def run_pipeline(
    sources_path: str,
    config_name: Optional[str] = None,
    config_file: str = DEFAULT_CONFIG_FILE,
) -> Dict[str, Any]:
    """Run the full pipeline for one candidate manifest.

    Returns a report dict with the merged record, the projected output, the
    chosen config name, and validation results for both. Raises only on
    operator errors (bad manifest / bad config); source-level problems are
    handled gracefully inside.
    """
    manifest = _load_manifest(sources_path)
    base_dir = os.path.dirname(os.path.abspath(sources_path))

    # detect + extract + normalize (normalization lives inside each parser)
    partials: List[Dict[str, Any]] = []
    for entry in manifest["sources"]:
        partial = _parse_source(entry, base_dir)
        if partial is not None:
            partials.append(partial)

    # merge + confidence
    merged = merge_records(partials)
    merged_valid, merged_errors = validate_output(merged)
    if not merged_valid:
        logger.error("Merged record failed validation: %s", merged_errors)

    # project + validate output
    full_config = load_output_config(config_file)
    config = get_config(full_config, config_name)
    projected = project(merged, config)

    if projected is None:
        logger.warning(
            "Profile suppressed: overall_confidence %.4f below min_overall_confidence.",
            merged.get("overall_confidence", 0.0),
        )
        projected_valid, projected_errors = True, []
    else:
        projected_valid, projected_errors = validate_output(projected)
        if not projected_valid:
            logger.error("Projected output failed validation: %s", projected_errors)

    return {
        "candidate_label": manifest.get("candidate_label"),
        "config": config_name or full_config.get("active") or "default",
        "source_count": len(partials),
        "merged": merged,
        "merged_valid": merged_valid,
        "merged_errors": merged_errors,
        "output": projected,
        "output_valid": projected_valid,
        "output_errors": projected_errors,
    }


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="candidate-transformer",
        description="Transform multi-source candidate data into one canonical profile.",
    )
    parser.add_argument(
        "--sources", required=True,
        help="Path to the run manifest (sources.json) for one candidate.",
    )
    parser.add_argument(
        "--config", default=None,
        help="Output config name (default: the file's 'active' config).",
    )
    parser.add_argument(
        "--config-file", default=DEFAULT_CONFIG_FILE,
        help=f"Path to the output config file (default: {DEFAULT_CONFIG_FILE}).",
    )
    parser.add_argument(
        "--out", default=None,
        help="Write the output JSON to this file (also printed to stdout).",
    )
    parser.add_argument(
        "--compact", action="store_true",
        help="Emit compact JSON instead of indented.",
    )
    parser.add_argument(
        "--quiet", action="store_true",
        help="Only log warnings/errors (suppress info).",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    try:
        report = run_pipeline(args.sources, args.config, args.config_file)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        logger.error("Pipeline failed: %s", exc)
        return 2

    logger.info(
        "Merged %d source(s) -> candidate_id=%s, overall_confidence=%.4f, config=%s",
        report["source_count"],
        report["merged"].get("candidate_id"),
        report["merged"].get("overall_confidence", 0.0),
        report["config"],
    )

    output = report["output"]
    payload = {} if output is None else output
    indent = None if args.compact else 2
    text = json.dumps(payload, indent=indent, ensure_ascii=False)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + ("\n" if not args.compact else ""))
        logger.info("Wrote output to %s", args.out)

    print(text)

    # Non-zero exit if anything failed validation, so CI/callers can detect it.
    if not report["merged_valid"] or not report["output_valid"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
