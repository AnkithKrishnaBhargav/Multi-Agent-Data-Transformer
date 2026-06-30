"""GitHub profile parser (unstructured source).

GitHub exposes a public REST API (``GET /users/{user}`` and
``/users/{user}/repos``). To keep the pipeline deterministic and runnable
offline, we prefer a cached JSON fixture (see ``sample_inputs/github_*.json``)
and only hit the live API when no cache is supplied.

Output contract matches the other parsers: a *partial canonical record* plus
provenance. (Your brief sketched a 5-key dict; we return the full canonical
shape instead so the merger treats every source identically.)

Skills are inferred two ways, each recorded with its own method:
- ``repo.language``  -> programming languages (``METHOD_INFERENCE``)
- bio keyword mining -> known tools/skills mentioned in the bio (``METHOD_HEURISTIC``)

Note: GitHub's ``language`` field only ever reports *programming languages*
detected from source files, never tools like Docker — so those simply won't
appear from this source, which is correct rather than a gap.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import requests

from models.canonical_schema import empty_canonical_record
from normalizers.location_normalizer import is_empty_location, parse_location_string
from normalizers.skill_normalizer import canonicalize_skill, canonicalize_skills
from utils.constants import (
    METHOD_API,
    METHOD_HEURISTIC,
    METHOD_INFERENCE,
    SKILL_ALIASES,
    SOURCE_GITHUB,
)
from utils.provenance import add_provenance

_API_BASE = "https://api.github.com"
_REQUEST_TIMEOUT = 10
_USERNAME_RE = re.compile(r"github\.com/([^/?#]+)", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[^a-zA-Z0-9+#.]+")


def extract_username(url: object) -> Optional[str]:
    """Pull the username out of a GitHub profile URL, else ``None``.

    Tolerant of trailing slashes, query strings, and a bare username passed in
    place of a URL.
    """
    if not isinstance(url, str):
        return None
    text = url.strip()
    if not text:
        return None
    match = _USERNAME_RE.search(text)
    if match:
        return match.group(1).strip("/") or None
    # A bare token with no slashes/spaces is treated as the username itself.
    if "/" not in text and " " not in text:
        return text
    return None


def _request_json(url: str) -> Optional[Any]:
    """GET + parse JSON, returning ``None`` on any network/parse failure."""
    try:
        resp = requests.get(
            url,
            headers={"Accept": "application/vnd.github+json"},
            timeout=_REQUEST_TIMEOUT,
        )
        if resp.status_code != 200:
            return None
        return resp.json()
    except (requests.RequestException, ValueError):
        return None


def fetch_profile(username: str) -> Optional[Dict[str, Any]]:
    """Fetch the live GitHub user profile, or ``None`` on failure."""
    if not username:
        return None
    data = _request_json(f"{_API_BASE}/users/{username}")
    return data if isinstance(data, dict) else None


def fetch_repositories(username: str) -> Optional[List[Dict[str, Any]]]:
    """Fetch the live GitHub repo list, or ``None`` on failure."""
    if not username:
        return None
    data = _request_json(f"{_API_BASE}/users/{username}/repos?per_page=100")
    return data if isinstance(data, list) else None


def _load_cache(cache_path: Optional[str]) -> Optional[Dict[str, Any]]:
    if not cache_path:
        return None
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _mine_bio_skills(bio: str) -> List[str]:
    """Return canonical skills explicitly named in the bio.

    Only tokens that exist in the alias table are kept, so arbitrary prose words
    never become skills.
    """
    found: List[str] = []
    for token in _TOKEN_RE.split(bio):
        key = token.lower()
        if key in SKILL_ALIASES:
            canonical = canonicalize_skill(token)
            if canonical and canonical not in found:
                found.append(canonical)
    return found


def _build_record(
    profile: Optional[Dict[str, Any]],
    repos: Optional[List[Dict[str, Any]]],
    fallback_username: Optional[str],
    fallback_url: Optional[str],
) -> Dict[str, Any]:
    record = empty_canonical_record()
    profile = profile or {}
    repos = repos or []

    # --- full_name ---------------------------------------------------------
    name = profile.get("name")
    if isinstance(name, str) and name.strip():
        record["full_name"] = name.strip()
        add_provenance(record, "full_name", SOURCE_GITHUB, METHOD_API, name.strip())

    # --- headline (bio) ----------------------------------------------------
    bio = profile.get("bio")
    if isinstance(bio, str) and bio.strip():
        record["headline"] = bio.strip()
        add_provenance(record, "headline", SOURCE_GITHUB, METHOD_API, bio.strip())

    # --- location ----------------------------------------------------------
    location = parse_location_string(profile.get("location"))
    if not is_empty_location(location):
        record["location"] = location
        for part in ("city", "region", "country"):
            if location.get(part):
                add_provenance(
                    record, f"location.{part}", SOURCE_GITHUB, METHOD_API, location[part]
                )

    # --- links: github + portfolio ----------------------------------------
    github_url = profile.get("html_url") or fallback_url
    if not github_url and fallback_username:
        github_url = f"https://github.com/{fallback_username}"
    if isinstance(github_url, str) and github_url.strip():
        record["links"]["github"] = github_url.strip()
        add_provenance(record, "links.github", SOURCE_GITHUB, METHOD_API, github_url.strip())

    blog = profile.get("blog")
    if isinstance(blog, str) and blog.strip():
        # A personal blog/site is a reasonable but not certain portfolio link.
        record["links"]["portfolio"] = blog.strip()
        add_provenance(
            record, "links.portfolio", SOURCE_GITHUB, METHOD_HEURISTIC, blog.strip()
        )

    # --- skills: repo languages (inference) + bio mining (heuristic) -------
    skill_methods: Dict[str, str] = {}

    languages = [r.get("language") for r in repos if isinstance(r, dict)]
    for name in canonicalize_skills(languages):
        skill_methods.setdefault(name, METHOD_INFERENCE)

    if isinstance(bio, str) and bio.strip():
        for name in _mine_bio_skills(bio):
            # Languages (inference) outrank bio mention (heuristic) if both.
            skill_methods.setdefault(name, METHOD_HEURISTIC)

    for name, method in skill_methods.items():
        record["skills"].append({"name": name, "sources": [SOURCE_GITHUB]})
        add_provenance(record, "skills", SOURCE_GITHUB, method, name)

    return record


def parse_github(
    username: Optional[str] = None,
    url: Optional[str] = None,
    cache_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse a GitHub profile into a partial canonical record.

    Resolution order: explicit ``username`` -> ``username`` from ``url`` ->
    cache fixture -> live API. Always returns a canonical-shaped dict and never
    raises; a fully failed lookup yields an empty canonical record.
    """
    if not username and url:
        username = extract_username(url)

    profile: Optional[Dict[str, Any]] = None
    repos: Optional[List[Dict[str, Any]]] = None

    cache = _load_cache(cache_path)
    if cache is not None:
        profile = cache.get("user") if isinstance(cache.get("user"), dict) else None
        repos = cache.get("repos") if isinstance(cache.get("repos"), list) else None

    if profile is None and username:
        profile = fetch_profile(username)
    if repos is None and username:
        repos = fetch_repositories(username)

    if profile is None and not repos:
        return empty_canonical_record()

    return _build_record(profile, repos, username, url)
