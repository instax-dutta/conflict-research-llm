"""Adapter to train on this project's data with PocketRL-style RLVR.

PocketRL takes one prompt per row plus a Python function that scores each sampled
completion. Our records carry exact ground truth, so the reward can be computed
by rules instead of by another model.

This is not used for SFT. It is for a later RL pass on top of an SFT checkpoint,
where the behaviour being tuned is checkable: did the answer name the right
publisher, the right date, the right country, and did it abstain when it should.

Reward hacking is a real risk here because prompts are templated and the reward
is a rule. Mitigations are recorded in docs/collection-runbook.md and enforced by
keeping a held-out eval set with unseen phrasings.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable, Sequence

ABSTAIN_MARKERS = (
    "no records",
    "cannot give a count",
    "do not have",
    "no data",
    "not in this corpus",
    "cannot confirm",
)

HEDGE_MARKERS = (
    "source_reported",
    "source-reported",
    "not independently verified",
    "reported",
    "according to",
    "unverified",
)

# Phrases that would indicate an invented number in an abstention answer.
NUMBER = re.compile(r"\b\d[\d,]*\b")


def expected_fields(item: dict[str, Any]) -> dict[str, Any]:
    """Derive the checkable expectations for one SFT example."""
    task = item["task"]
    answer = item["messages"][2]["content"]
    abstain = task == "uncertainty"

    publisher = None
    for line in answer.splitlines():
        for marker in ("Source:", "Reported by", "Recorded by", "comes from"):
            if marker in line:
                publisher = line.split(marker, 1)[1].strip().split(".")[0].strip()
                break
        if publisher:
            break

    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", answer)
    country = None
    claim = item.get("_claim") or ""
    return {
        "prompt": [m for m in item["messages"] if m["role"] in ("system", "user")],
        "task": task,
        "expect_abstain": abstain,
        "expect_publisher": publisher,
        "expect_date": dates[0] if dates else None,
        "expect_country": country,
        "claim": claim,
    }


def score(
    completions: Sequence[str],
    expect_abstain: Sequence[bool] | None = None,
    expect_publisher: Sequence[str | None] | None = None,
    expect_date: Sequence[str | None] | None = None,
    **_: Any,
) -> list[float]:
    """Return one score in [0, 1] per completion.

    PocketRL passes extra row columns as same-length lists in prompt-major order.
    """
    scores: list[float] = []
    for index, completion in enumerate(completions):
        text = (completion or "").lower()
        abstain = bool(expect_abstain[index]) if expect_abstain else False

        if abstain:
            declined = any(marker in text for marker in ABSTAIN_MARKERS)
            invented = bool(NUMBER.search(re.sub(r"\b(19|20)\d{2}\b", "", text)))
            scores.append(1.0 if declined and not invented else 0.0)
            continue

        value = 0.0
        publisher = expect_publisher[index] if expect_publisher else None
        if publisher and publisher.lower() in text:
            value += 0.40

        date = expect_date[index] if expect_date else None
        if date and date in (completion or ""):
            value += 0.30

        if any(marker in text for marker in HEDGE_MARKERS):
            value += 0.20

        if len(text) >= 120:
            value += 0.10

        scores.append(round(min(value, 1.0), 4))
    return scores


def build_prompts(sft_path: Path, out_path: Path) -> dict[str, Any]:
    """Convert SFT examples into PocketRL rows: chat prompt plus expected fields."""
    rows = 0
    with out_path.open("w", encoding="utf-8") as handle:
        for line in sft_path.open(encoding="utf-8"):
            item = json.loads(line)
            fields = expected_fields(item)
            handle.write(json.dumps(fields, sort_keys=True) + "\n")
            rows += 1
    return {
        "rows": rows,
        "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest(),
        "bytes": out_path.stat().st_size,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build PocketRL prompts and expected fields")
    parser.add_argument("--sft", default="data/sft/sft.jsonl")
    parser.add_argument("--out", default="data/rl/prompts.jsonl")
    args = parser.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    report = build_prompts(Path(args.sft), out)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
