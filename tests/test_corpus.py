import json

from conflict_research.corpus import (
    allocate_splits,
    build,
    content_hash,
    normalize,
    split_group_id,
)


def record(**overrides):
    base = {
        "record_id": "ucdp-ged-1",
        "source_id": "ucdp_ged",
        "source_record_id": "1",
        "publisher": "Uppsala Conflict Data Program (UCDP)",
        "source_url": None,
        "document_type": "structured_event",
        "event_date": "2024-02-14",
        "publication_date": None,
        "retrieved_at": "2026-12-10T00:00:00+00:00",
        "corrected_at": None,
        "geography": {"country": "India", "admin_region": "Jammu and Kashmir", "precision": "broad_admin_region"},
        "claims": [{"claim": "UCDP records a fight.", "epistemic_status": "source_reported", "supporting_source_ids": []}],
        "rights": {
            "licence_name": "CC-BY-4.0",
            "licence_url": "https://creativecommons.org/licenses/by/4.0/",
            "training_allowed": True,
            "redistribution_allowed": True,
            "attribution_text": "UCDP",
            "status": "approved",
            "reviewer": "r",
            "reviewed_at": "2026-12-10",
        },
        "content_text": None,
        "content_sha256": None,
        "dataset_version": "26.1",
    }
    base.update(overrides)
    return base


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as handle:
        for item in records:
            handle.write(json.dumps(item) + "\n")


def test_allocation_is_deterministic():
    counts = {"a": 100, "b": 50, "c": 25}
    assert allocate_splits(counts) == allocate_splits(counts)


def test_allocation_balances_by_record_count_not_group_count():
    """One giant group must not skew the shares the way a per-group hash does."""
    counts = {"huge": 9000, **{f"small{i}": 10 for i in range(100)}}
    assignment = allocate_splits(counts)
    totals = {"train": 0, "validation": 0, "test": 0}
    for group, split in assignment.items():
        totals[split] += counts[group]
    total = sum(totals.values())
    assert 0.70 <= totals["train"] / total <= 0.90
    assert 0.02 <= totals["validation"] / total <= 0.15
    assert 0.02 <= totals["test"] / total <= 0.15
    assert len(assignment) == len(counts)


def test_group_key_uses_source_country_year():
    assert split_group_id(record()) == "ucdp_ged:India:2024"


def test_undated_records_get_their_own_group():
    assert split_group_id(record(event_date=None)).endswith(":undated")


def test_content_hash_ignores_run_metadata():
    a = record(retrieved_at="2026-01-01T00:00:00+00:00")
    b = record(retrieved_at="2026-06-01T00:00:00+00:00")
    assert content_hash(a) == content_hash(b)


def test_normalize_attaches_group_metadata():
    out = normalize(record())
    assert out["split_group_id"] == "ucdp_ged:India:2024"


def test_build_dedupes_and_filters(tmp_path):
    good = record()
    duplicate_content = record(record_id="ucdp-ged-2")
    unknown_precision = record(
        record_id="ucdp-ged-3", geography={"country": "India", "admin_region": None, "precision": "unknown"}
    )
    no_country = record(
        record_id="ucdp-ged-4", geography={"country": None, "admin_region": None, "precision": "country"}
    )
    src = tmp_path / "in.jsonl"
    write_jsonl(src, [good, duplicate_content, unknown_precision, no_country])

    stats = build([src], tmp_path / "out")

    assert stats["records"] == 1
    assert stats["considered"] == 4
    assert sum(stats["per_split"].values()) == 1
    assert stats["rejected"]["duplicate content"] == 1
    assert stats["rejected"]["precision: unknown"] == 1
    assert stats["rejected"]["missing country"] == 1


def test_no_group_spans_two_splits(tmp_path):
    records = [record(record_id=f"ucdp-ged-{i}") for i in range(20)]
    for i, item in enumerate(records):
        item["claims"][0]["claim"] = f"distinct claim {i}"
    src = tmp_path / "in.jsonl"
    write_jsonl(src, records)

    stats = build([src], tmp_path / "out")

    lines = [json.loads(l) for l in (tmp_path / "out" / "corpus.jsonl").read_text().splitlines()]
    groups = {}
    for line in lines:
        groups.setdefault(line["split_group_id"], set()).add(line["split"])
    assert all(len(splits) == 1 for splits in groups.values())
    assert stats["records"] == 20


def test_stats_are_written_with_hash(tmp_path):
    src = tmp_path / "in.jsonl"
    write_jsonl(src, [record()])
    stats = build([src], tmp_path / "out")
    on_disk = json.loads((tmp_path / "out" / "corpus-stats.json").read_text())
    assert on_disk["records"] == 1
    assert len(stats["output_sha256"]) == 64


def test_normalize_drops_pseudo_regions():
    out = normalize(
        record(geography={"country": "United Kingdom", "admin_region": "United Kingdom (general)", "precision": "broad_admin_region"})
    )
    assert out["geography"]["admin_region"] is None
    assert out["geography"]["precision"] == "country"


def test_normalize_cleans_general_suffix_and_region_codes():
    out = normalize(
        record(geography={"country": "Serbia (general)", "admin_region": "RB00", "precision": "broad_admin_region"})
    )
    assert out["geography"]["country"] == "Serbia"
    assert out["geography"]["admin_region"] is None
    assert out["geography"]["precision"] == "country"


def test_normalize_scrubs_general_placeholder_from_claim_text():
    out = normalize(
        record(claims=[{"claim": "an event in Serbia (general) today", "epistemic_status": "source_reported", "supporting_source_ids": []}])
    )
    assert "(general)" not in out["claims"][0]["claim"]
    assert "Serbia today" in out["claims"][0]["claim"]


def test_corpus_output_matches_the_corpus_schema(tmp_path):
    import jsonschema

    schema = __import__("json").loads(
        (__import__("pathlib").Path(__file__).parents[1] / "schemas" / "corpus-record.schema.json").read_text()
    )
    validator = jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
    )
    records = [record(record_id=f"ucdp-ged-{i}") for i in range(5)]
    for i, item in enumerate(records):
        item["claims"][0]["claim"] = f"claim {i}"
    src = tmp_path / "in.jsonl"
    write_jsonl(src, records)
    build([src], tmp_path / "out")
    for line in (tmp_path / "out" / "corpus.jsonl").read_text().splitlines():
        assert not list(validator.iter_errors(__import__("json").loads(line)))


def test_main_includes_hdx_shards(tmp_path, monkeypatch):
    """The default input set must cover every collected release store."""
    import conflict_research.corpus as corpus_module

    for sub in ("ucdp/processed", "processed/gdelt", "processed/hdx", "processed/cow"):
        (tmp_path / sub).mkdir(parents=True)
        (tmp_path / sub / "a.jsonl").write_text("")

    captured = {}

    def fake_build(inputs, out_dir, max_records=None, corpus_version="v1"):
        captured["inputs"] = [str(p) for p in inputs]
        return {"records": 0, "considered": 0, "per_split": {}, "rejected": {}}

    monkeypatch.setattr(corpus_module, "build", fake_build)
    monkeypatch.setattr("sys.argv", ["corpus", "--workdir", str(tmp_path), "--out", str(tmp_path / "out")])
    corpus_module.main()

    assert any("processed/hdx" in i for i in captured["inputs"])
    assert any("processed/cow" in i for i in captured["inputs"])
    assert any("processed/gdelt" in i for i in captured["inputs"])
    assert any("ucdp/processed" in i for i in captured["inputs"])
