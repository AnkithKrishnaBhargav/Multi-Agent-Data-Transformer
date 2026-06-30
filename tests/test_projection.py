"""Projection + validation tests across the runtime output configs."""

import pytest

from projection.projector import get_config, load_output_config, project
from projection.validator import validate_output


def test_full_record_valid(merged):
    ok, errors = validate_output(merged)
    assert ok, errors


def test_default_config_round_trips(merged, config_file):
    cfg = get_config(load_output_config(config_file), "default")
    out = project(merged, cfg)
    ok, errors = validate_output(out)
    assert ok, errors
    assert "provenance" in out


def test_contact_card_drops_history(merged, config_file):
    cfg = get_config(load_output_config(config_file), "contact_card")
    out = project(merged, cfg)
    assert "skills" not in out
    assert "experience" not in out
    assert "provenance" not in out
    assert out["full_name"] == "Alexander Johnson"
    assert validate_output(out)[0]


def test_high_confidence_skills_filters(merged, config_file):
    cfg = get_config(load_output_config(config_file), "high_confidence_skills")
    out = project(merged, cfg)
    names = {s["name"] for s in out["skills"]}
    assert "Kubernetes" not in names  # 0.30 < 0.60 threshold
    assert all(s["confidence"] >= 0.6 for s in out["skills"])


def test_min_overall_confidence_suppresses(merged, config_file):
    cfg = dict(get_config(load_output_config(config_file), "default"))
    cfg["min_overall_confidence"] = 0.99
    assert project(merged, cfg) is None


def test_unknown_config_raises(config_file):
    with pytest.raises(ValueError):
        get_config(load_output_config(config_file), "nope")


def test_validator_catches_bad_type(merged):
    bad = dict(merged)
    bad["emails"] = "not-a-list"
    ok, errors = validate_output(bad)
    assert not ok
    assert any("emails" in e for e in errors)
