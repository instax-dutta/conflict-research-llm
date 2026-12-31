import json

from conflict_research.rl_reward import build_prompts, expected_fields, score


def item(task="conflict_analysis", answer=None, question="What does the record say?"):
    answer = answer or (
        "UCDP records state-based conflict in India with a best estimate of 4 deaths.\n\n"
        "Source: Uppsala Conflict Data Program (UCDP). This is reported, not independently verified."
    )
    return {
        "id": "sft-1",
        "task": task,
        "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": question},
            {"role": "assistant", "content": answer},
        ],
        "evidence_ids": ["ucdp-ged-1"],
        "split": "train",
    }


def test_prompt_keeps_only_system_and_user():
    fields = expected_fields(item())
    assert [m["role"] for m in fields["prompt"]] == ["system", "user"]
    assert "assistant" not in json.dumps(fields["prompt"])


def test_publisher_and_date_are_extracted():
    fields = expected_fields(item())
    assert fields["expect_publisher"] == "Uppsala Conflict Data Program (UCDP)"
    assert fields["expect_abstain"] is False

    dated = expected_fields(item(answer="Recorded by UCDP. The event date is 1992-03-07."))
    assert dated["expect_date"] == "1992-03-07"


def test_correct_answer_scores_high():
    fields = expected_fields(item())
    s = score(
        ["Source: Uppsala Conflict Data Program (UCDP). Reported, not independently verified."],
        expect_abstain=[fields["expect_abstain"]],
        expect_publisher=[fields["expect_publisher"]],
        expect_date=[fields["expect_date"]],
    )
    assert s[0] >= 0.6


def test_wrong_publisher_scores_low():
    fields = expected_fields(item())
    s = score(
        ["Some blog said four people died."],
        expect_abstain=[fields["expect_abstain"]],
        expect_publisher=[fields["expect_publisher"]],
        expect_date=[fields["expect_date"]],
    )
    assert s[0] < 0.3


def test_abstention_rewards_declining_and_punishes_inventing():
    s = score(
        [
            "I have no records for Albania in 2013, so I cannot give a count.",
            "There were 42 conflict events in Albania in 2013.",
        ],
        expect_abstain=[True, True],
    )
    assert s[0] == 1.0
    assert s[1] == 0.0


def test_scores_are_clipped_to_one():
    s = score(
        ["Source: Uppsala Conflict Data Program (UCDP). 1992-03-07 reported verified according to"],
        expect_abstain=[False],
        expect_publisher=["Uppsala Conflict Data Program (UCDP)"],
        expect_date=["1992-03-07"],
    )
    assert s[0] <= 1.0


def test_build_prompts_writes_one_row_per_example(tmp_path):
    sft = tmp_path / "sft.jsonl"
    with sft.open("w", encoding="utf-8") as handle:
        for i in range(5):
            handle.write(json.dumps(item()) + "\n")
    out = tmp_path / "rl" / "prompts.jsonl"
    out.parent.mkdir()
    report = build_prompts(sft, out)
    assert report["rows"] == 5
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert all("prompt" in r and "expect_abstain" in r for r in rows)
    assert len(report["sha256"]) == 64
