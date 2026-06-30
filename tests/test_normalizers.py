"""Normalizer unit tests, including the CA=California-vs-Canada edge case."""

from normalizers.date_normalizer import normalize_month, normalize_year
from normalizers.location_normalizer import normalize_country, parse_location_string
from normalizers.phone_normalizer import normalize_phone, normalize_phones
from normalizers.skill_normalizer import canonicalize_skills


def test_phone_to_e164():
    assert normalize_phone("(415) 555-0132") == "+14155550132"
    assert normalize_phone("415-555-0132") == "+14155550132"


def test_phone_garbage_is_none():
    assert normalize_phone("not a phone") is None
    assert normalize_phone("") is None
    assert normalize_phone(None) is None


def test_phone_list_dedupes():
    assert normalize_phones(["(415) 555-0132", "415-555-0132"]) == ["+14155550132"]


def test_date_month_formats():
    assert normalize_month("2021-03") == "2021-03"
    assert normalize_month("2021/03") == "2021-03"
    assert normalize_month("March 2021") == "2021-03"
    assert normalize_month("present") == "present"
    assert normalize_month(2018) == "2018"   # year-only, never invents a month
    assert normalize_month("garbage") is None


def test_year_extraction():
    assert normalize_year("class of 2018") == 2018
    assert normalize_year(2018) == 2018
    assert normalize_year("no year here") is None


def test_location_ca_stays_region_not_canada():
    # The key edge case: "CA" is California (a region), not Canada (a country).
    loc = parse_location_string("San Francisco, CA")
    assert loc["city"] == "San Francisco"
    assert loc["region"] == "CA"
    assert loc["country"] is None


def test_location_full_string():
    loc = parse_location_string("San Francisco, CA, United States")
    assert loc["country"] == "US"
    assert loc["region"] == "CA"


def test_country_normalization():
    assert normalize_country("United States") == "US"
    assert normalize_country("usa") == "US"
    # A dedicated country field *may* accept a bare code.
    assert normalize_country("CA", allow_bare_code=True) == "CA"
    # Free-text parsing must not.
    assert normalize_country("CA", allow_bare_code=False) is None


def test_skill_canonicalization_and_dedup():
    assert canonicalize_skills(["JS", "js", "Python", "k8s"]) == [
        "JavaScript",
        "Python",
        "Kubernetes",
    ]
