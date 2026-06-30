"""Shared pytest fixtures + import-path setup.

The project uses namespace packages and is meant to be run from its root
(``python -m app.main`` / ``pytest`` from ``candidate-transformer/``). Inserting
the project root here guarantees ``import parsers`` etc. resolve regardless of
how pytest is invoked.
"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from merger.resolver import merge_records  # noqa: E402
from parsers.ats_parser import parse_ats_json  # noqa: E402
from parsers.github_parser import parse_github  # noqa: E402
from parsers.recruiter_notes_parser import parse_notes  # noqa: E402


@pytest.fixture(scope="session")
def sample_dir():
    return os.path.join(ROOT, "sample_inputs")


@pytest.fixture(scope="session")
def config_file():
    return os.path.join(ROOT, "config", "output_config.json")


@pytest.fixture
def ats_partial(sample_dir):
    return parse_ats_json(os.path.join(sample_dir, "ats_alex_johnson.json"))


@pytest.fixture
def github_partial(sample_dir):
    return parse_github(
        username="alexjohnson",
        cache_path=os.path.join(sample_dir, "github_alexjohnson.json"),
    )


@pytest.fixture
def notes_partial(sample_dir):
    return parse_notes(os.path.join(sample_dir, "notes_alex_johnson.txt"))


@pytest.fixture
def merged(ats_partial, github_partial, notes_partial):
    return merge_records([ats_partial, github_partial, notes_partial])
