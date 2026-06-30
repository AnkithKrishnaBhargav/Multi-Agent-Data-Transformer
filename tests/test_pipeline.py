"""End-to-end pipeline tests via the orchestration entry point."""

import os

from app.main import run_pipeline


def test_run_pipeline_default(sample_dir, config_file):
    report = run_pipeline(
        os.path.join(sample_dir, "sources.json"),
        config_name="default",
        config_file=config_file,
    )
    assert report["source_count"] == 3
    assert report["merged_valid"] is True
    assert report["output_valid"] is True
    assert report["merged"]["candidate_id"]
    assert report["merged"]["overall_confidence"] > 0.8
    assert report["output"]["full_name"] == "Alexander Johnson"


def test_run_pipeline_contact_card(sample_dir, config_file):
    report = run_pipeline(
        os.path.join(sample_dir, "sources.json"),
        config_name="contact_card",
        config_file=config_file,
    )
    assert report["output_valid"] is True
    assert "skills" not in report["output"]
    assert "provenance" not in report["output"]
