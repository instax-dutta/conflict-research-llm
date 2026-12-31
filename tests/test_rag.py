import json
import sqlite3

from conflict_research.rag import (
    build_index,
    clean_query,
    connect,
    context_block,
    initialise,
    retrieve,
    row_for,
)


def record(record_id="r1", claim="UCDP records fighting in India in 1999 with 40 deaths.",
           country="India", source="ucdp_ged", date="1999-06-01", licence="CC-BY-4.0"):
    return {
        "record_id": record_id,
        "source_id": source,
        "geography": {"country": country, "admin_region": None, "precision": "country"},
        "event_date": date,
        "claims": [{"claim": claim, "epistemic_status": "source_reported"}],
        "rights": {"licence_name": licence},
    }


def build(tmp_path, records):
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        for item in records:
            handle.write(json.dumps(item) + "\n")
    report = build_index(corpus, tmp_path / "idx.sqlite3")
    return connect(tmp_path / "idx.sqlite3"), report


def test_exact_term_retrieval(tmp_path):
    conn, report = build(tmp_path, [record()])
    assert report["records_indexed"] == 1
    results = retrieve(conn, "fighting India")
    assert len(results) == 1
    assert results[0]["record_id"] == "r1"
    assert results[0]["claim"].startswith("UCDP records")


def test_country_filter(tmp_path):
    conn, _ = build(tmp_path, [record(), record("r2", "Fighting in Sudan", country="Sudan")])
    results = retrieve(conn, "fighting", country="Sudan")
    assert {r["country"] for r in results} == {"Sudan"}


def test_source_filter(tmp_path):
    conn, _ = build(tmp_path, [record(), record("r2", "Fighting in India", source="gdelt")])
    results = retrieve(conn, "fighting", source="gdelt")
    assert {r["source_id"] for r in results} == {"gdelt"}


def test_date_range(tmp_path):
    conn, _ = build(tmp_path, [record(), record("r2", "Fighting in India", date="2010-01-01")])
    results = retrieve(conn, "fighting", date_from="2009-01-01", date_to="2011-01-01")
    assert [r["record_id"] for r in results] == ["r2"]


def test_no_match_returns_empty(tmp_path):
    conn, _ = build(tmp_path, [record()])
    assert retrieve(conn, "telephones") == []


def test_top_k_is_respected(tmp_path):
    conn, _ = build(tmp_path, [record(f"r{i}") for i in range(10)])
    assert len(retrieve(conn, "fighting", top_k=3)) == 3


def test_score_is_present_and_ranked(tmp_path):
    conn, _ = build(tmp_path, [record("r1", "fighting fighting fighting in India"),
                               record("r2", "fighting in India")])
    results = retrieve(conn, "fighting")
    assert results[0]["score"] <= results[1]["score"]
    assert "score" in results[0]


def test_query_is_injection_safe(tmp_path):
    conn, _ = build(tmp_path, [record()])
    for query in ['" OR 1=1 --', "fighting OR", "NEAR(", "*", "()", "a' OR '1'='1"]:
        results = retrieve(conn, query)
        assert isinstance(results, list)


def test_clean_query_quotes_terms():
    assert clean_query('Fighting in India! () OR 1=1') == '"fighting" "india"'


def test_unicode_terms_survive(tmp_path):
    conn, _ = build(tmp_path, [record(claim="Conflict in Badakhshan province")])
    assert retrieve(conn, "Badakhshan")


def test_row_for_contains_no_coordinates():
    item = record()
    item["geography"]["latitude"] = 33.7
    item["geography"]["longitude"] = 74.8
    row = row_for(item)
    assert "33.7" not in row and "74.8" not in row
    assert len(row) == 8


def test_context_block_has_attribution_and_no_coordinates(tmp_path):
    conn, _ = build(tmp_path, [record()])
    text = context_block(retrieve(conn, "fighting"))
    assert "source=" in text and "licence=CC-BY-4.0" in text
    assert "33.7" not in text


def test_build_is_idempotent(tmp_path):
    conn, report = build(tmp_path, [record()])
    assert report["records_indexed"] == 1
    corpus = tmp_path / "corpus.jsonl"
    again = build_index(corpus, tmp_path / "idx.sqlite3")
    assert again["records_indexed"] == 1


def test_admin_region_and_country_are_searchable(tmp_path):
    item = record(claim="Fighting reported near border.", country="Afghanistan")
    item["geography"]["admin_region"] = "Badakhshan"
    conn, _ = build(tmp_path, [item])
    hits = retrieve(conn, "Badakhshan Afghanistan")
    assert [h["record_id"] for h in hits] == ["r1"]
