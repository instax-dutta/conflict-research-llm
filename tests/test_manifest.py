import csv
import json

from conflict_research.manifest import collect_rows, sha256_file


def write(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for item in records:
            handle.write(json.dumps(item) + "\n")


def test_hashes_are_computed_from_the_file(tmp_path):
    target = tmp_path / "a.jsonl"
    target.write_text('{"x":1}\n')
    assert sha256_file(target) == __import__("hashlib").sha256(target.read_bytes()).hexdigest()


def test_rows_report_current_counts_and_hashes(tmp_path):
    (tmp_path / "ucdp" / "processed").mkdir(parents=True)
    write(tmp_path / "ucdp" / "processed" / "ged-26.1.jsonl", [{"a": 1}, {"a": 2}])
    (tmp_path / "processed" / "hdx").mkdir(parents=True)
    write(tmp_path / "processed" / "hdx" / "hdx.jsonl", [{"a": 1}])
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "corpus-stats.json").write_text(
        json.dumps({"per_source": {"ucdp_ged": 2, "hdx": 1}, "records": 3, "corpus_version": "v1"})
    )
    write(tmp_path / "corpus" / "corpus.jsonl", [{"a": 1}, {"a": 2}, {"a": 3}])

    rows = collect_rows(tmp_path)
    by_source = {r["source"]: r for r in rows}

    assert by_source["ucdp_ged"]["records_collected"] == 2
    assert by_source["ucdp_ged"]["version"] == "26.1"
    assert by_source["hdx"]["records_in_corpus"] == 1
    assert by_source["ucdp_ged"]["sha256"] == sha256_file(tmp_path / "ucdp" / "processed" / "ged-26.1.jsonl")


def test_gdelt_shards_are_aggregated(tmp_path):
    (tmp_path / "processed" / "gdelt").mkdir(parents=True)
    write(tmp_path / "processed" / "gdelt" / "20260101.jsonl", [{"a": 1}])
    write(tmp_path / "processed" / "gdelt" / "20260102.jsonl", [{"a": 2}, {"a": 3}])
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "corpus-stats.json").write_text(json.dumps({"per_source": {"gdelt": 3}}))

    rows = collect_rows(tmp_path)
    gdelt = next(r for r in rows if r["source"] == "gdelt")
    assert gdelt["records_collected"] == 3
    assert "2 shards" in gdelt["version"]
    assert len(gdelt["sha256"]) == 64


def test_every_row_has_a_current_hash(tmp_path):
    (tmp_path / "processed" / "cow").mkdir(parents=True)
    for name in ("cow_mid", "cow_nmc"):
        write(tmp_path / "processed" / "cow" / f"{name}.jsonl", [{"a": 1}])
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "corpus-stats.json").write_text(json.dumps({"per_source": {}}))

    rows = collect_rows(tmp_path)
    assert len(rows) == 2
    for row in rows:
        assert len(row["sha256"]) == 64
        assert row["bytes"] > 0


def test_cow_sources_named_after_files_with_real_versions(tmp_path):
    (tmp_path / "processed" / "cow").mkdir(parents=True)
    write(tmp_path / "processed" / "cow" / "cow_mid.jsonl", [{"a": 1}])
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "corpus-stats.json").write_text(
        json.dumps({"per_source": {"cow_mid": 1}})
    )
    (tmp_path / "cow-report.json").write_text(
        json.dumps({"datasets": [{"dataset": "cow_mid", "version": "5.0"}]})
    )

    rows = collect_rows(tmp_path)
    row = next(r for r in rows if r["source"] == "cow_mid")
    assert row["version"] == "5.0"
    assert row["records_in_corpus"] == 1
