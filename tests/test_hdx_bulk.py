from conflict_research.ingestion.hdx_bulk import (
    APPROVED_LICENCES,
    csv_resources,
    records_from_csv,
)
from conflict_research.validation import FORBIDDEN_RELEASE_FIELDS, validate_record_shape


def dataset(license_id="cc-by-igo", title="India - Data on Conflict Events"):
    return {
        "name": "india-data-on-conflict-events",
        "title": title,
        "url": "https://data.humdata.org/dataset/india-data-on-conflict-events",
        "license_id": license_id,
        "organization": {"title": "OCHA"},
        "resources": [{"format": "CSV", "name": "data", "url": "https://example.org/a.csv"}],
    }


def test_only_csv_resources_are_selected():
    ds = dataset()
    ds["resources"].append({"format": "XLSX", "name": "x", "url": "https://example.org/b.xlsx"})
    assert len(csv_resources(ds)) == 1


def test_approved_licences_are_explicit():
    assert APPROVED_LICENCES == {"cc-by", "cc-by-sa", "cc-by-igo"}
    assert "hdx-other" not in APPROVED_LICENCES


def test_records_are_release_safe_and_carry_licence():
    text = (
        "event_date,event_type,admin1,country,latitude,longitude\n"
        "2026-03-01,Explosion,Jammu And Kashmir,India,33.7,74.8\n"
    )
    record = next(records_from_csv(text, dataset(), dataset()["resources"][0]))

    assert not FORBIDDEN_RELEASE_FIELDS.intersection(record)
    assert "latitude" not in record["geography"]
    assert record["geography"] == {
        "country": "India",
        "admin_region": "Jammu And Kashmir",
        "precision": "broad_admin_region",
    }
    assert record["rights"]["licence_name"] == "cc-by-igo"
    assert record["rights"]["status"] == "approved"
    assert "33.7" not in str(record)
    assert validate_record_shape(record) == []


def test_records_without_region_fall_back_to_country_precision():
    text = "date,type,country\n2026-03-01,Flood,India\n"
    record = next(records_from_csv(text, dataset(), dataset()["resources"][0]))
    assert record["geography"]["precision"] == "country"
    assert record["geography"]["admin_region"] is None


def test_record_ids_are_unique_per_row():
    text = "event_date,event_type,admin1,country\n2026-03-01,A,Bihar,India\n2026-03-02,B,Bihar,India\n"
    rows = list(records_from_csv(text, dataset(), dataset()["resources"][0]))
    assert len({r["record_id"] for r in rows}) == 2


def test_max_rows_is_respected():
    text = "event_date,event_type,admin1,country\n" + "".join(
        f"2026-03-0{i},A,Bihar,India\n" for i in range(1, 6)
    )
    assert len(list(records_from_csv(text, dataset(), dataset()["resources"][0], max_rows=3))) == 3


def test_default_country_comes_from_the_title():
    from conflict_research.ingestion.hdx_bulk import default_country

    assert default_country("India - Data on Conflict Events") == "India"
    assert default_country("Afghanistan - Conflict Induced Displacements in 2021") == "Afghanistan"
    assert default_country("No separator here") is None


def test_tables_without_date_or_type_are_rejected():
    from conflict_research.ingestion.hdx_bulk import has_usable_columns

    assert has_usable_columns(["event_date", "admin1"])
    assert has_usable_columns(["type", "country"])
    assert not has_usable_columns(["a", "b", "c"])
    assert not has_usable_columns(None)


def test_country_falls_back_to_title_not_india():
    text = "event_date,event_type,admin1\n2026-03-01,Explosion,Kabul\n"
    ds = dataset(title="Afghanistan - Conflict Induced Displacements in 2021")
    record = next(records_from_csv(text, ds, ds["resources"][0]))
    assert record["geography"]["country"] == "Afghanistan"


def test_macro_regions_are_not_admin_regions():
    from conflict_research.ingestion.hdx_bulk import clean_region

    assert clean_region("Asia") is None
    assert clean_region("South Asia") is None
    assert clean_region("Bihar") == "Bihar"


def test_only_iso_dates_are_kept():
    from conflict_research.ingestion.hdx_bulk import iso_date

    assert iso_date("1989") is None
    assert iso_date("2026-03") is None
    assert iso_date("2026-03-01") == "2026-03-01"
    assert iso_date("2026-03-01T00:00:00") == "2026-03-01"


def test_macro_region_and_year_only_date_are_dropped_from_records():
    text = "event_date,event_type,region\n1989,Explosion,Asia\n"
    record = next(records_from_csv(text, dataset(), dataset()["resources"][0]))
    assert record["geography"]["admin_region"] is None
    assert record["geography"]["precision"] == "country"
    assert record["event_date"] is None


def test_claim_never_cites_a_date_the_record_dropped():
    text = "event_date,event_type,admin1\n1989,Explosion,Bihar\n"
    record = next(records_from_csv(text, dataset(), dataset()["resources"][0]))
    assert record["event_date"] is None
    assert "1989" not in record["claims"][0]["claim"]
    assert "unspecified date" in record["claims"][0]["claim"]


def test_content_hash_is_full_length():
    text = "event_date,event_type,admin1\n2026-03-01,A,Bihar\n"
    record = next(records_from_csv(text, dataset(), dataset()["resources"][0]))
    assert len(record["content_sha256"]) == 64
    int(record["content_sha256"], 16)  # hex


def test_date_start_column_is_recognised():
    """HDX UCDP-style exports put the date in date_start, not event_date."""
    text = "date_start,type,country\n1989-01-01 00:00:00.000,Battle,India\n"
    record = next(records_from_csv(text, dataset(), dataset()["resources"][0]))
    assert record["event_date"] == "1989-01-01"


def test_duplicate_datasets_are_excluded():
    from conflict_research.ingestion.hdx_bulk import EXCLUDED_DATASETS

    assert "ucdp-data-for-india" in EXCLUDED_DATASETS
    assert "UCDP GED" in EXCLUDED_DATASETS["ucdp-data-for-india"]


def test_year_only_sources_legitimately_have_no_date():
    """IDMC and UNHCR publish year columns only; null dates there are correct."""
    text = "iso3,country_name,year,new_displacement\nIND,India,2023,5000\n"
    record = next(records_from_csv(text, dataset(title="India - Internal Displacements (New Displacements)"), dataset()["resources"][0]))
    assert record["event_date"] is None


def test_neighbourhood_prefixes_include_india_and_region():
    from conflict_research.ingestion.hdx_bulk import DEFAULT_COUNTRY_PREFIXES, matches_prefix

    for title in (
        "India - Data on Conflict Events",
        "Pakistan - Conflict Events",
        "Afghanistan - Conflict Induced Displacements in 2021",
        "Myanmar - Displacement",
    ):
        assert matches_prefix(title, DEFAULT_COUNTRY_PREFIXES), title
    assert not matches_prefix("Sudan - Subnational Displacement Forecasts", DEFAULT_COUNTRY_PREFIXES)


def test_empty_prefixes_disable_the_filter():
    from conflict_research.ingestion.hdx_bulk import matches_prefix

    assert matches_prefix("Sudan - Anything", None)


def test_topic_gate_rejects_development_indicators():
    from conflict_research.ingestion.hdx_bulk import is_relevant_topic

    assert is_relevant_topic("India - Data on Conflict Events")
    assert is_relevant_topic("UNHCR Global Trends: Forced Displacement in 2020")
    assert is_relevant_topic("India - Internal Displacements (New Displacements) - IDPs")
    assert not is_relevant_topic("unesco-data-for-sri-lanka")
    assert not is_relevant_topic("World Bank education indicators for Sri Lanka")
    assert not is_relevant_topic("lka-faostat-food-prices")


def test_all_ucdp_mirrors_are_excluded_by_pattern():
    from conflict_research.ingestion.hdx_bulk import is_excluded_name

    assert is_excluded_name("ucdp-data-for-india")
    assert is_excluded_name("ucdp-data-for-afghanistan")
    assert is_excluded_name("ucdp-data-for-pakistan")
    assert not is_excluded_name("unhcr-population-data-for-ind")
