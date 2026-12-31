import csv
import json

from conflict_research.ingestion.ucdp_bulk import REGISTRY, ged_records, process, year_records
from conflict_research.validation import FORBIDDEN_RELEASE_FIELDS, validate_record_shape

GED_COLUMNS = [
    "id", "country", "region", "adm_1", "adm_2", "lat", "lon", "geom_wkt",
    "where_coordinates", "where_description", "priogrid_gid", "type_of_violence",
    "side_a", "side_b", "best", "low", "high", "date_start",
    "source_article", "source_headline",
]


def write_ged(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=GED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def ged_row(**overrides):
    row = {
        "id": "1", "country": "India", "region": "3", "adm_1": "Jammu and Kashmir",
        "adm_2": "Pulwama", "lat": "33.77", "lon": "74.89", "geom_wkt": "POINT(74.89 33.77)",
        "where_coordinates": "Pulwama", "where_description": "Pulwama district",
        "priogrid_gid": "12345", "type_of_violence": "1", "side_a": "Government of India",
        "side_b": "Armed group", "best": "4", "low": "2", "high": "7",
        "date_start": "2024-02-14", "source_article": "https://news.example/x",
        "source_headline": "Third party headline text",
    }
    row.update(overrides)
    return row


def test_ged_record_drops_coordinates_and_precise_places(tmp_path):
    path = tmp_path / "ged261.csv"
    write_ged(path, [ged_row()])
    record, _ = next(ged_records(path, "2026-12-10T00:00:00+00:00", "r", "2026-12-10"))

    assert not FORBIDDEN_RELEASE_FIELDS.intersection(record)
    assert "lat" not in record and "lon" not in record
    assert "Pulwama" not in json.dumps(record)
    assert record["geography"]["precision"] == "broad_admin_region"
    assert validate_record_shape(record) == []


def test_ged_record_without_admin_region_is_country_precision(tmp_path):
    path = tmp_path / "ged261.csv"
    write_ged(path, [ged_row(adm_1="")])
    record, _ = next(ged_records(path, "2026-12-10T00:00:00+00:00", "r", "2026-12-10"))
    assert record["geography"]["precision"] == "country"
    assert validate_record_shape(record) == []


def test_process_writes_valid_jsonl_and_dedupes(tmp_path):
    path = tmp_path / "ged261.csv"
    write_ged(path, [ged_row(id="1"), ged_row(id="1"), ged_row(id="2"), ged_row(id="")])
    report = process(REGISTRY["ged"], path, tmp_path / "out", "2026-12-10T00:00:00+00:00", "r", "2026-12-10")

    assert report["rows_in"] == 4
    assert report["records_out"] == 2
    assert report["duplicates"] == 1
    assert report["skipped_missing_id"] == 1
    assert report["invalid"] == 0

    lines = [json.loads(line) for line in (tmp_path / "out" / "ged-26.1.jsonl").read_text().splitlines()]
    assert [r["record_id"] for r in lines] == ["ucdp-ged-1", "ucdp-ged-2"]


def test_year_records_use_dataset_row_type(tmp_path):
    path = tmp_path / "acd.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["conflict_id", "year", "location", "intensity_level", "bd_best"])
        writer.writeheader()
        writer.writerow({"conflict_id": "123", "year": "2023", "location": "India", "intensity_level": "2", "bd_best": "40"})
    record, _ = next(year_records(path, REGISTRY["acd"], "2026-12-10T00:00:00+00:00", "r", "2026-12-10"))
    assert record["document_type"] == "dataset_row"
    assert record["geography"] == {"country": "India", "admin_region": None, "precision": "country"}
    assert record["rights"]["status"] == "approved"
    assert validate_record_shape(record) == []


def test_dyadic_rows_sharing_a_conflict_are_not_collapsed(tmp_path):
    """A conflict has many dyads; keying on conflict_id silently merged them."""
    path = tmp_path / "dyadic.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["dyad_id", "conflict_id", "year", "location"])
        writer.writeheader()
        writer.writerow({"dyad_id": "10", "conflict_id": "123", "year": "2023", "location": "India"})
        writer.writerow({"dyad_id": "11", "conflict_id": "123", "year": "2023", "location": "India"})
    report = process(
        REGISTRY["dyadic"], path, tmp_path / "out", "2026-12-10T00:00:00+00:00", "r", "2026-12-10"
    )
    assert report["records_out"] == 2
    assert report["duplicates"] == 0


def test_second_run_on_the_same_workdir_is_refused(tmp_path):
    from conflict_research.ingestion.ucdp_bulk import AlreadyRunning, workdir_lock

    with workdir_lock(tmp_path):
        try:
            with workdir_lock(tmp_path):
                raise AssertionError("second lock should not be granted")
        except AlreadyRunning:
            pass


def test_uncompressed_csv_dataset_is_accepted(tmp_path):
    from conflict_research.ingestion.ucdp_bulk import extract_csv

    path = tmp_path / "GEDEvent_v26_0_10.csv"
    path.write_text("id,country\n1,India\n")
    assert extract_csv(path, tmp_path / "out") == path


def test_candidate_dataset_keeps_its_own_version(tmp_path):
    path = tmp_path / "candidate.csv"
    write_ged(path, [ged_row(id="900")])
    record, _ = next(
        ged_records(path, "2026-12-10T00:00:00+00:00", "r", "2026-12-10", None, REGISTRY["candidate"])
    )
    assert record["source_id"] == "ucdp_candidate"
    assert record["dataset_version"] == "26.0.10"
    assert record["record_id"] == "ucdp-candidate-900"


def test_event_date_is_a_plain_iso_date(tmp_path):
    path = tmp_path / "ged261.csv"
    write_ged(path, [ged_row(date_start="2024-02-14 00:00:00.000")])
    record, _ = next(ged_records(path, "2026-12-10T00:00:00+00:00", "r", "2026-12-10"))
    assert record["event_date"] == "2024-02-14"


def test_full_geo_is_internal_only_and_keeps_coordinates(tmp_path):
    path = tmp_path / "ged261.csv"
    write_ged(path, [ged_row()])
    report = process(
        REGISTRY["ged"],
        path,
        tmp_path / "processed",
        "2026-12-10T00:00:00+00:00",
        "r",
        "2026-12-10",
        full_geo=True,
    )
    import json

    record = json.loads(open(report["output"]).readline())

    assert record["internal_only"] is True
    assert record["release_eligible"] is False
    assert record["geography"]["latitude"] == 33.77
    assert record["geography"]["longitude"] == 74.89
    assert record["geography"]["admin_district"] == "Pulwama"
    assert record["geography"]["place_name"] == "Pulwama"
    assert record["geography"]["precision"] == "point"
    # written to the internal sibling directory, never the release one
    assert "/processed-internal/" in report["output"]


def test_aggregate_geo_never_contains_coordinates(tmp_path):
    path = tmp_path / "ged261.csv"
    write_ged(path, [ged_row()])
    report = process(
        REGISTRY["ged"], path, tmp_path / "processed", "2026-12-10T00:00:00+00:00", "r", "2026-12-10"
    )
    import json

    record = json.loads(open(report["output"]).readline())
    assert "internal_only" not in record
    assert "latitude" not in record["geography"]
    assert "/processed-internal/" not in report["output"]


def test_year_dataset_also_gets_internal_markers(tmp_path):
    """Yearly datasets must satisfy the internal schema too, not just events."""
    path = tmp_path / "acd.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["conflict_id", "year", "location"])
        writer.writeheader()
        writer.writerow({"conflict_id": "123", "year": "2023", "location": "India"})
    report = process(
        REGISTRY["acd"],
        path,
        tmp_path / "processed",
        "2026-12-10T00:00:00+00:00",
        "r",
        "2026-12-10",
        full_geo=True,
    )
    assert report["invalid"] == 0
    assert report["records_out"] == 1


def test_coordinates_are_parsed_from_geom_wkt(tmp_path):
    """GED 26.1 has no lat/lon columns; the point lives in geom_wkt."""
    from conflict_research.ingestion.ucdp_bulk import point_from_wkt

    lon, lat = point_from_wkt("POINT (74.934837 33.836438)")
    assert (round(lon, 6), round(lat, 6)) == (74.934837, 33.836438)
    assert point_from_wkt("") == (None, None)
    assert point_from_wkt(None) == (None, None)


def test_full_geo_marks_point_precision_from_wkt(tmp_path):
    path = tmp_path / "ged261.csv"
    row = ged_row(lat="", lon="", geom_wkt="POINT (74.934837 33.836438)")
    write_ged(path, [row])
    record, _ = next(
        ged_records(path, "2026-12-10T00:00:00+00:00", "r", "2026-12-10", None, None, True)
    )
    assert record["geography"]["precision"] == "point"
    assert record["geography"]["latitude"] == 33.836438
    assert record["geography"]["longitude"] == 74.934837
