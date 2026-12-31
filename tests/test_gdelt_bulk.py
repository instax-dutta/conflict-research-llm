from datetime import datetime, timezone

from conflict_research.ingestion.gdelt_bulk import (
    is_relevant,
    stamp_name,
    to_record,
    window_stamps,
)
from conflict_research.validation import FORBIDDEN_RELEASE_FIELDS, validate_record_shape


def row(**overrides):
    """A 61-column GDELT export row with India-relevant defaults."""
    values = [""] * 61
    values[0] = "1337426763"
    values[1] = "20261210"
    values[6] = "GOVERNMENT OF INDIA"
    values[7] = "IND"
    values[16] = "ARMED GROUP"
    values[17] = "PAK"
    values[28] = "19"  # fight
    values[29] = "4"
    values[30] = "-10.0"
    values[31] = "12"
    values[34] = "-4.5"
    values[51] = "4"
    values[52] = "Pulwama, Jammu And Kashmir, India"
    values[53] = "IN"
    values[54] = "INJK"
    values[56] = "33.9"
    values[57] = "74.9"
    values[59] = "20261210"
    values[60] = "https://news.example/third-party-article"
    for index, value in overrides.items():
        values[int(index)] = value
    return values


def test_window_is_aligned_and_past_only():
    now = datetime(2026, 12, 11, 10, 7, 30, tzinfo=timezone.utc)
    stamps = window_stamps(1, now=now)
    assert all(s.minute % 15 == 0 and s.second == 0 for s in stamps)
    assert stamps[-1] == datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
    assert stamps[0] == datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
    assert len(stamps) == 97  # inclusive of both ends


def test_stamp_name_format():
    stamp = datetime(2026, 12, 10, 19, 15, tzinfo=timezone.utc)
    assert stamp_name(stamp) == "20261210191500"


def test_india_located_event_is_relevant():
    assert is_relevant(row())


def test_conflict_event_elsewhere_is_relevant():
    assert is_relevant(row(**{"53": "UK", "52": "London, England, United Kingdom", "7": "GBR", "17": "GBR"}))


def test_quiet_foreign_event_is_filtered_out():
    assert not is_relevant(row(**{"53": "UK", "52": "London, England, United Kingdom", "7": "GBR", "17": "GBR", "28": "02"}))


def test_record_is_release_safe():
    record = to_record(row(), "gdeltv2-test")
    assert not FORBIDDEN_RELEASE_FIELDS.intersection(record)
    assert "latitude" not in record["geography"] and "longitude" not in record["geography"]
    assert record["geography"] == {
        "country": "India",
        "admin_region": "Jammu And Kashmir",
        "precision": "broad_admin_region",
    }
    assert record["event_date"] == "2026-12-10"
    assert validate_record_shape(record) == []


def test_source_url_is_never_stored():
    record = to_record(row(), "gdeltv2-test")
    assert record["source_url"] is None
    assert "news.example" not in str(record)


def test_record_id_is_stable():
    assert to_record(row(), "v")["record_id"] == "gdelt-1337426763"


def test_pseudo_region_is_dropped():
    from conflict_research.ingestion.gdelt_bulk import is_pseudo_region

    assert is_pseudo_region("United Kingdom (general)", "United Kingdom")
    assert is_pseudo_region("India", "India")
    assert not is_pseudo_region("Bihar", "India")
    assert not is_pseudo_region(None, "India")


def test_general_placeholder_becomes_country_precision():
    record = to_record(row(**{"52": "United Kingdom (general), United Kingdom", "53": "UK", "7": "GBR", "17": "GBR"}), "v")
    assert record["geography"]["admin_region"] is None
    assert record["geography"]["precision"] == "country"


def test_country_placeholder_suffix_is_stripped():
    from conflict_research.ingestion.gdelt_bulk import clean_country, is_region_code

    assert clean_country("Serbia (general)") == "Serbia"
    assert clean_country("India") == "India"
    assert is_region_code("RB00") and is_region_code("INJK")
    assert not is_region_code("Jammu And Kashmir")


def test_country_general_suffix_and_region_code_are_cleaned():
    record = to_record(row(**{"52": "Serbia (general), RB00", "53": "RI"}), "v")
    assert record["geography"]["country"] == "Serbia"
    assert record["geography"]["admin_region"] is None
