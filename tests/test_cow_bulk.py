from conflict_research.ingestion.cow_bulk import (
    iso_date,
    load_country_codes,
    mid_records,
    nmc_records,
    rows_from_text,
    war_records,
)
from conflict_research.validation import validate_record_shape

CODES = {"750": "India", "770": "Pakistan", "710": "China"}


def war_row(**overrides):
    row = {
        "WarNum": "201",
        "WarName": "Second Kashmir War",
        "WarType": "1",
        "SideA": "India",
        "SideB": "Pakistan",
        "WhereFought": "770",
        "StartYear1": "1965",
        "StartMonth1": "8",
        "StartDay1": "5",
        "EndYear1": "1965",
        "EndMonth1": "9",
        "EndDay1": "23",
        "BatDeath": "3417",
        "Outcome": "4",
    }
    row.update(overrides)
    return row


def test_headers_are_trimmed_and_crlf_handled():
    text = "WarNum,WarName ,EndDay2 \r\n1,Test War,5\r\n"
    rows = list(rows_from_text(text))
    assert rows[0]["WarName"] == "Test War"
    assert rows[0]["EndDay2"] == "5"


def test_iso_date_rejects_cow_missing_codes():
    assert iso_date("1965", "8", "5") == "1965-08-05"
    assert iso_date("1965", "-8", "-9") == "1965-01-01"
    assert iso_date("-9", "1", "1") is None
    assert iso_date("", "", "") is None


def test_country_codes_map_keeps_first_occurrence():
    text = "StateAbb,CCode,StateNme\nIND,750,India\nIND,750,India (dup)\nPAK,770,Pakistan\n"
    codes = load_country_codes(text)
    assert codes == {"750": "India", "770": "Pakistan"}


def test_war_record_is_release_safe_and_cites_terms():
    record = next(war_records([war_row()], "cow_interstate_war", "4.0", CODES, "2026-12-11T00:00:00+00:00"))
    assert record["geography"] == {"country": "Pakistan", "admin_region": None, "precision": "country"}
    assert record["event_date"] == "1965-08-05"
    assert record["rights"]["status"] == "approved"
    assert "may not be sold" in record["rights"]["attribution_text"]
    assert "3417" in record["claims"][0]["claim"]
    assert validate_record_shape(record) == []


def test_mid_record_uses_dyad_country():
    row = {
        "dispnum": "4219",
        "ccode": "750",
        "styear": "1999",
        "stmon": "5",
        "stday": "26",
        "endyear": "1999",
        "endmon": "7",
        "endday": "4",
        "hostlev": "4",
        "fatality": "1",
        "sidea": "1",
    }
    record = next(mid_records([row], "cow_mid", "5.0", CODES, "2026-12-11T00:00:00+00:00"))
    assert record["geography"]["country"] == "India"
    assert record["event_date"] == "1999-05-26"
    assert "dispute 4219" in record["claims"][0]["claim"]
    assert validate_record_shape(record) == []


def test_nmc_record_carries_capability_fields():
    row = {"stateabb": "IND", "ccode": "750", "year": "2016", "milex": "56000", "cinc": "0.06"}
    record = next(nmc_records([row], "cow_nmc", "5.0", CODES, "2026-12-11T00:00:00+00:00"))
    assert record["geography"]["country"] == "India"
    assert record["event_date"] == "2016-01-01"
    assert "military expenditure 56000" in record["claims"][0]["claim"]
    assert validate_record_shape(record) == []


def test_unknown_country_is_marked_not_invented():
    record = next(
        war_records([war_row(WhereFought="999")], "cow_interstate_war", "4.0", CODES, "2026-12-11T00:00:00+00:00")
    )
    assert record["geography"]["country"] is None
    assert record["geography"]["precision"] == "unknown"


def test_region_codes_are_never_treated_as_countries():
    """WhereFought holds region codes here; 2 must not become the United States."""
    row = war_row(WhereFought="2", ccode="750")
    record = next(war_records([row], "cow_interstate_war", "4.0", CODES, "2026-12-11T00:00:00+00:00"))
    assert record["geography"]["country"] == "India"


def test_each_participant_row_gets_its_own_record():
    rows = [war_row(ccode="750", Side="1"), war_row(ccode="770", Side="2")]
    records = list(war_records(rows, "cow_interstate_war", "4.0", CODES, "2026-12-11T00:00:00+00:00"))
    assert len({r["record_id"] for r in records}) == 2
    assert {r["geography"]["country"] for r in records} == {"India", "Pakistan"}


def test_region_code_alone_leaves_country_unknown():
    row = war_row(WhereFought="6", ccode="", CcodeA="", ccode1="")
    record = next(war_records([row], "cow_nonstate_war", "4.0", CODES, "2026-12-11T00:00:00+00:00"))
    assert record["geography"]["country"] is None


def test_same_state_on_both_sides_keeps_separate_records():
    rows = [war_row(ccode="750", Side="1"), war_row(ccode="750", Side="2")]
    records = list(war_records(rows, "cow_interstate_war", "4.0", CODES, "2026-12-11T00:00:00+00:00"))
    assert len({r["record_id"] for r in records}) == 2
