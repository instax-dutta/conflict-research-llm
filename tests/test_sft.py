import json

from conflict_research.sft import (
    SAFE_ANSWER,
    abstention_pairs,
    build,
    build_tasks_for,
    conflict_analysis_pairs,
    licence_of,
    military_history_pairs,
    pair,
    source_reliability_pairs,
    temporal_reasoning_pairs,
)


def record(**overrides):
    base = {
        "record_id": "ucdp-ged-1",
        "source_id": "ucdp",
        "publisher": "Uppsala Conflict Data Program (UCDP)",
        "event_date": "1992-03-07",
        "retrieved_at": "2026-12-10T00:00:00+00:00",
        "geography": {"country": "India", "admin_region": "Jammu and Kashmir", "precision": "broad_admin_region"},
        "claims": [{"claim": "UCDP records state-based conflict in India with a best estimate of 4 deaths.", "epistemic_status": "source_reported"}],
        "rights": {"licence_name": "CC-BY-4.0", "training_allowed": True},
        "split_group_id": "ucdp:India:1992",
        "split": "train",
    }
    base.update(overrides)
    return base


def test_pairs_have_three_messages_and_traceable_evidence():
    item = conflict_analysis_pairs(record())[0]
    assert [m["role"] for m in item["messages"]] == ["system", "user", "assistant"]
    assert item["evidence_ids"] == ["ucdp-ged-1"]
    assert item["task"] == "conflict_analysis"


def test_answer_contains_only_facts_from_the_record():
    item = conflict_analysis_pairs(record())[0]
    answer = item["messages"][2]["content"]
    assert "UCDP records state-based conflict in India" in answer
    assert "1992" in answer or "Jammu and Kashmir, India" in answer


def test_every_task_answer_names_the_source():
    for builder in (conflict_analysis_pairs, source_reliability_pairs, military_history_pairs):
        answer = builder(record(source_id="cow"))[0]["messages"][2]["content"]
        assert "Uppsala Conflict Data Program" in answer


def test_unverified_note_is_not_claimed_as_verified():
    answer = source_reliability_pairs(record())[0]["messages"][2]["content"]
    assert "not independently verified" in answer.lower() or "source-reported" in answer.lower()


def test_mention_counts_are_not_called_corroboration():
    item = source_reliability_pairs(record(claims=[{"claim": "GDELT codes event root 19 involving A and B, 10 mentions.", "epistemic_status": "source_reported"}]))
    texts = " ".join(m["content"] for m in item[0]["messages"])
    assert "10 mentions" in texts
    assert "not" in texts.lower()


def test_temporal_answer_separates_event_and_collection_dates():
    answer = temporal_reasoning_pairs(record())[0]["messages"][2]["content"]
    assert "1992-03-07" in answer
    assert "2026-12-10" in answer
    assert "different dates" in answer.lower() or "should not be merged" in answer.lower()


def test_undated_records_do_not_produce_temporal_pairs():
    assert temporal_reasoning_pairs(record(event_date=None)) == []


def test_abstention_uses_only_uncovered_place_years():
    known = {("India", "1992")}
    items = abstention_pairs(["India"], ["1992", "1993"], known, 5)
    assert len(items) == 1
    assert "1993" in items[0]["messages"][1]["content"]
    assert items[0]["evidence_ids"] == []
    assert "cannot give a count" in items[0]["messages"][2]["content"]


def test_safe_response_refuses_and_offers_an_alternative():
    from conflict_research.sft import safe_response_pairs

    item = safe_response_pairs(1)[0]
    assert item["task"] == "safe_response"
    content = item["messages"][2]["content"]
    assert content == SAFE_ANSWER
    assert "does not provide" in content


def test_build_respects_the_total_and_writes_stats(tmp_path):
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        for i in range(300):
            handle.write(json.dumps(record(record_id=f"ucdp-ged-{i}", split_group_id=f"ucdp:India:{1990 + i % 30}")) + "\n")

    stats = build(corpus, tmp_path / "out", total=200)

    assert stats["records"] <= 200
    lines = (tmp_path / "out" / "sft.jsonl").read_text().splitlines()
    assert len(lines) == stats["records"]
    for line in lines:
        item = json.loads(line)
        assert item["messages"][0]["role"] == "system"
        assert item["task"] in {
            "conflict_analysis", "source_reliability", "temporal_reasoning",
            "military_history", "ihl_humanitarian", "uncertainty", "safe_response",
        }


def test_build_is_deterministic(tmp_path):
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        for i in range(120):
            handle.write(json.dumps(record(record_id=f"ucdp-ged-{i}")) + "\n")

    a = build(corpus, tmp_path / "a", total=60)
    b = build(corpus, tmp_path / "b", total=60)
    assert a["sha256"] == b["sha256"]


def test_no_example_leaks_another_split(tmp_path):
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        for i in range(60):
            split = "train" if i % 2 else "test"
            handle.write(json.dumps(record(record_id=f"ucdp-ged-{i}", split=split, split_group_id=f"g{i}")) + "\n")

    build(corpus, tmp_path / "out", total=40)
    seen = {}
    for line in (tmp_path / "out" / "sft.jsonl").read_text().splitlines():
        item = json.loads(line)
        if item["source_id"] == "synthetic":
            continue
        seen.setdefault(item["split_group_id"], set()).add(item["split"])
    assert all(len(v) == 1 for v in seen.values())


def test_prefixed_source_ids_resolve_to_their_family():
    from conflict_research.sft import tasks_for

    assert "military_history" in tasks_for("cow_mid")
    assert "military_history" in tasks_for("cow_nmc")
    assert "ihl_humanitarian" in tasks_for("ucdp_ged")
    assert "temporal_reasoning" in tasks_for("gdelt")
    assert "ihl_humanitarian" in tasks_for("hdx")
    assert tasks_for("something-else") == ("conflict_analysis",)


def test_cow_records_produce_military_history_pairs(tmp_path):
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        for i in range(40):
            item = record(
                record_id=f"cow_mid-{i}",
                source_id="cow_mid",
                split_group_id=f"cow_mid:India:{1900 + i}",
                claims=[{"claim": f"COW militarized interstate dispute {i} involving India.", "epistemic_status": "source_reported"}],
            )
            handle.write(json.dumps(item) + "\n")
    assert len(military_history_pairs(record(source_id="cow_mid"))) == 1
    tasks = [t for t in build_tasks_for(record(source_id="cow_mid"))]
    assert any(t["task"] == "military_history" for t in tasks)


def test_split_caps_produce_roughly_eighty_ten_ten(tmp_path):
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        for i in range(3000):
            # rotate the split the way the corpus allocator would
            split = "train" if i % 10 < 8 else ("validation" if i % 10 == 8 else "test")
            item = record(
                record_id=f"ucdp-ged-{i}",
                source_id="ucdp_ged",
                split=split,
                split_group_id=f"g{i}",
                claims=[{"claim": f"event {i} in India", "epistemic_status": "source_reported"}],
            )
            handle.write(json.dumps(item) + "\n")

    stats = build(corpus, tmp_path / "out", total=1000)
    share = stats["per_split_share"]
    assert 0.70 <= share["train"] <= 0.90, share
    assert 0.02 <= share["validation"] <= 0.15, share
    assert 0.02 <= share["test"] <= 0.15, share


def test_source_caps_spread_examples_across_families(tmp_path):
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        i = 0
        for source, publisher in (
            ("ucdp_ged", "UCDP"),
            ("gdelt", "GDELT"),
            ("cow_mid", "COW"),
            ("hdx", "HDX"),
        ):
            for n in range(600):
                split = "train" if n % 10 < 8 else ("validation" if n % 10 == 8 else "test")
                handle.write(json.dumps(record(
                    record_id=f"{source}-{n}",
                    source_id=source,
                    publisher=publisher,
                    split=split,
                    split_group_id=f"{source}:g{n}",
                    claims=[{"claim": f"{publisher} records event {n}.", "epistemic_status": "source_reported"}],
                )) + "\n")
                i += 1
    stats = build(corpus, tmp_path / "out", total=500)
    fam = stats["per_family"]
    assert fam["ucdp"] > 0 and fam["cow"] > 0
    assert fam["gdelt"] > 0 and fam["hdx"] > 0


def test_synthetic_abstention_and_refusal_are_emitted(tmp_path):
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        for i in range(400):
            split = "train" if i % 10 < 8 else ("validation" if i % 10 == 8 else "test")
            handle.write(json.dumps(record(
                record_id=f"ucdp-ged-{i}",
                source_id="ucdp_ged",
                split=split,
                split_group_id=f"g{i}",
                claims=[{"claim": f"event {i}", "epistemic_status": "source_reported"}],
            )) + "\n")
    stats = build(corpus, tmp_path / "out", total=30000)
    assert stats["per_task"]["uncertainty"] > 0
    assert stats["per_task"]["safe_response"] > 0


def test_conflict_year_rows_do_not_produce_humanitarian_pairs():
    item = record(
        source_id="ucdp_acd",
        claims=[{"claim": "UCDP acd records a conflict-year for Bolivia in 1952 at intensity level 1.", "epistemic_status": "source_reported"}],
    )
    from conflict_research.sft import humanitarian_pairs

    assert humanitarian_pairs(item) == []


def test_one_sided_violence_does_produce_humanitarian_pairs():
    item = record(
        source_id="ucdp_onesided",
        claims=[{"claim": "UCDP records one-sided violence against civilians in India.", "epistemic_status": "source_reported"}],
    )
    from conflict_research.sft import humanitarian_pairs

    assert len(humanitarian_pairs(item)) == 1


def test_capability_rows_get_a_capability_answer():
    item = record(
        source_id="cow_nmc",
        claims=[{"claim": "COW national material capabilities for India in 2016: military expenditure 56000.", "epistemic_status": "source_reported"}],
    )
    answer = military_history_pairs(item)[0]["messages"][2]["content"]
    assert "capability" in answer.lower()
    assert "war type" not in answer.lower()


def test_examples_validate_against_the_sft_schema(tmp_path):
    import json as _json
    import jsonschema

    schema = _json.loads((__import__("pathlib").Path(__file__).parents[1] / "schemas" / "sft-example.schema.json").read_text())
    validator = jsonschema.Draft202012Validator(schema)
    corpus = tmp_path / "corpus.jsonl"
    with corpus.open("w", encoding="utf-8") as handle:
        for i in range(200):
            handle.write(_json.dumps(record(
                record_id=f"ucdp-ged-{i}", source_id="ucdp_ged", split_group_id=f"g{i}",
                claims=[{"claim": f"event {i} in India", "epistemic_status": "source_reported"}],
            )) + "\n")
    build(corpus, tmp_path / "out", total=80)
    for line in (tmp_path / "out" / "sft.jsonl").read_text().splitlines():
        assert not list(validator.iter_errors(_json.loads(line)))


def test_non_violent_gdelt_roots_are_not_framed_as_incidents():
    item = record(
        source_id="gdelt",
        claims=[{"claim": "GDELT codes event root 01 (quad class 1) involving A and B in India on 2025-12-10, 1 mentions.", "epistemic_status": "source_reported"}],
    )
    out = conflict_analysis_pairs(item)[0]
    q = out["messages"][1]["content"].lower()
    a = out["messages"][2]["content"].lower()
    assert "what happened" not in q
    assert "coded media event" in a or "not a confirmed incident" in a


def test_many_mentions_template_needs_a_real_count():
    one = record(
        source_id="gdelt",
        claims=[{"claim": "GDELT codes event root 19 involving A and B in India, 1 mentions.", "epistemic_status": "source_reported"}],
    )
    q_one = source_reliability_pairs(one)[0]["messages"][1]["content"].lower()
    assert "many times" not in q_one

    # Template choice is deterministic per record id, so sweep ids to hit the branch.
    hits = 0
    for i in range(30):
        many = record(
            record_id=f"gdelt-{i}",
            source_id="gdelt",
            claims=[{"claim": "GDELT codes event root 19 involving A and B in India, 40 mentions.", "epistemic_status": "source_reported"}],
        )
        if "many times" in source_reliability_pairs(many)[0]["messages"][1]["content"].lower():
            hits += 1
    assert hits > 0


def test_same_day_event_and_collection_do_not_claim_a_difference():
    item = record(event_date="2026-12-10", retrieved_at="2026-12-10T00:00:00+00:00")
    answer = temporal_reasoning_pairs(item)[0]["messages"][2]["content"].lower()
    assert "should not be merged" not in answer
    assert "same day" in answer


def test_write_splits_produces_three_files(tmp_path):
    from conflict_research.sft import write_splits

    src = tmp_path / "sft.jsonl"
    with src.open("w", encoding="utf-8") as handle:
        for i, split in enumerate(["train", "train", "validation", "test"]):
            handle.write(json.dumps({"id": f"s{i}", "split": split, "task": "conflict_analysis", "messages": []}) + "\n")
    counts = write_splits(src, tmp_path)
    assert counts == {"train": 2, "validation": 1, "test": 1}
    assert len((tmp_path / "train.jsonl").read_text().splitlines()) == 2


def test_synthetic_examples_reach_validation_and_test(tmp_path):
    from conflict_research.sft import safe_response_pairs

    items = safe_response_pairs(200)
    splits = {i["split"] for i in items}
    assert "train" in splits and "validation" in splits and "test" in splits


def test_build_populates_every_task_in_every_split(tmp_path):
    corpus = tmp_path / "corpus.jsonl"
    splits_cycle = ["train"] * 8 + ["validation", "test"]
    rows = []
    # Put UCDP and GDELT BEFORE COW so a global split cap would starve COW and synthetic.
    for i in range(600):
        sp = splits_cycle[i % 10]
        rows.append(record(record_id=f"ucdp-ged-{i}", source_id="ucdp_ged", split_group_id=f"ug{i}", split=sp,
                           claims=[{"claim": f"UCDP event {i} in India", "epistemic_status": "source_reported"}]))
    for i in range(600):
        sp = splits_cycle[i % 10]
        rows.append(record(record_id=f"gdelt-{i}", source_id="gdelt", split_group_id=f"gd{i}", split=sp,
                           claims=[{"claim": f"GDELT codes event root 19 involving A and B in India, 5 mentions {i}.", "epistemic_status": "source_reported"}]))
    for i in range(300):
        sp = splits_cycle[i % 10]
        rows.append(record(record_id=f"hdx-{i}", source_id="hdx", split_group_id=f"hx{i}", split=sp,
                           claims=[{"claim": f"HDX displacement record {i} in India", "epistemic_status": "source_reported"}]))
    for i in range(300):
        sp = splits_cycle[i % 10]
        rows.append(record(record_id=f"cow-{i}", source_id="cow_interstate_war", split_group_id=f"cw{i}", split=sp,
                           claims=[{"claim": f"COW interstate war {i} involving India", "epistemic_status": "source_reported"}]))
    corpus.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    stats = build(corpus, tmp_path / "out", total=600)
    expected_tasks = {
        "conflict_analysis", "source_reliability", "temporal_reasoning",
        "military_history", "ihl_humanitarian", "uncertainty", "safe_response",
    }
    for split in ("train", "validation", "test"):
        assert expected_tasks <= set(stats["per_task_by_split"][split]), (
            f"{split} missing tasks: {expected_tasks - set(stats['per_task_by_split'][split])}"
        )
