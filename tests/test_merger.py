"""Merger tests: conflict resolution, fuzzy company dedup, confidence, robustness."""

from merger.resolver import merge_records


def _skill(record, name):
    for s in record["skills"]:
        if s["name"] == name:
            return s
    return None


def test_name_conflict_resolution(merged):
    # ATS "Alexander Johnson" (trusted) beats GitHub "Alex Johnson".
    assert merged["full_name"] == "Alexander Johnson"


def test_emails_unioned_phones_deduped(merged):
    assert set(merged["emails"]) == {"alex.johnson@example.com", "alex.j@gmail.com"}
    assert merged["phones"] == ["+14155550132"]


def test_location_resolved_subfield_wise(merged):
    # "San Francisco" (ATS/GitHub) beats notes' "SF Bay Area"; country from ATS.
    assert merged["location"] == {"city": "San Francisco", "region": "CA", "country": "US"}


def test_fuzzy_company_dedup(merged):
    # Notes' bare "Acme" must fold into ATS "Acme Corp" -> no duplicate row.
    companies = [e["company"] for e in merged["experience"]]
    assert companies == ["Acme Corp", "Globex"]


def test_corroboration_increases_confidence(merged):
    python = _skill(merged, "Python")   # ats + github + notes
    go = _skill(merged, "Go")           # github + notes
    kube = _skill(merged, "Kubernetes")  # notes only
    assert python["sources"] == ["ats", "github", "recruiter_notes"]
    assert python["confidence"] > go["confidence"] > kube["confidence"]
    # Free-text-only skill stays honestly low.
    assert kube["confidence"] < 0.5


def test_overall_confidence_reasonable(merged):
    assert 0.7 < merged["overall_confidence"] <= 1.0


def test_determinism_regardless_of_order(ats_partial, github_partial, notes_partial):
    a = merge_records([ats_partial, github_partial, notes_partial])
    b = merge_records([notes_partial, github_partial, ats_partial])
    assert a["candidate_id"] == b["candidate_id"]
    assert a["full_name"] == b["full_name"]


def test_all_sources_empty_degrades():
    empty = merge_records([])
    assert empty["full_name"] == ""
    assert empty["overall_confidence"] == 0.0
    # candidate_id still populated (uuid fallback), never empty.
    assert empty["candidate_id"]


def test_notes_only_is_low_confidence(notes_partial, merged):
    notes_only = merge_records([notes_partial])
    assert notes_only["overall_confidence"] < merged["overall_confidence"]
