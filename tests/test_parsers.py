"""Parser tests: happy paths, graceful degradation, and source-specific quirks."""

import os

from parsers.ats_parser import parse_ats_json
from parsers.github_parser import extract_username, parse_github
from parsers.recruiter_notes_parser import (
    extract_companies,
    extract_links,
    parse_notes,
)


def test_ats_happy_path(ats_partial):
    assert ats_partial["full_name"] == "Alexander Johnson"
    assert "alex.johnson@example.com" in ats_partial["emails"]
    assert ats_partial["phones"] == ["+14155550132"]
    assert ats_partial["location"] == {"city": "San Francisco", "region": "CA", "country": "US"}
    assert len(ats_partial["experience"]) == 2
    assert ats_partial["education"][0]["institution"] == "UC Berkeley"
    assert ats_partial["years_experience"] == 8.0  # inferred from earliest start


def test_ats_missing_file_degrades():
    rec = parse_ats_json("does_not_exist.json")
    assert rec["full_name"] == ""
    assert rec["provenance"] == []


def test_ats_malformed_json_degrades(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{ this is not valid json ", encoding="utf-8")
    rec = parse_ats_json(str(bad))
    assert rec["full_name"] == ""


def test_github_cache_and_skills(github_partial):
    assert github_partial["full_name"] == "Alex Johnson"
    names = {s["name"] for s in github_partial["skills"]}
    # Skills come from repo languages + bio; tools like Docker never appear here.
    assert names == {"Go", "Python"}
    assert "Docker" not in names
    assert github_partial["links"]["github"] == "https://github.com/alexjohnson"
    # GitHub gives city/region but not a country.
    assert github_partial["location"]["country"] is None


def test_extract_username():
    assert extract_username("https://github.com/alexjohnson/") == "alexjohnson"
    assert extract_username("https://github.com/foo?tab=repos") == "foo"
    assert extract_username("alexjohnson") == "alexjohnson"


def test_github_missing_everything_degrades():
    rec = parse_github(cache_path="nope.json")
    assert rec["full_name"] == ""


def test_notes_extraction(notes_partial):
    assert "alex.j@gmail.com" in notes_partial["emails"]
    assert notes_partial["phones"] == ["+14155550132"]
    skill_names = {s["name"] for s in notes_partial["skills"]}
    assert {"Python", "Go", "Kubernetes"} <= skill_names
    assert notes_partial["links"]["linkedin"] == "https://linkedin.com/in/alexjohnson"
    assert notes_partial["years_experience"] == 8.0


def test_notes_company_stops_at_sentence_boundary():
    # Regression: must capture "Acme", not "Acme.\nReachable".
    text = "Currently a backend lead at Acme.\nReachable at someone@x.com."
    assert extract_companies(text) == ["Acme"]


def test_notes_links_classification():
    text = "LinkedIn: https://linkedin.com/in/x Portfolio: https://x.dev"
    links = extract_links(text)
    assert links["linkedin"] == "https://linkedin.com/in/x"
    assert links["portfolio"] == "https://x.dev"
