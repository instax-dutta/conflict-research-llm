"""Build instruction pairs from the corpus by templating, not generating.

No GPU and no model are involved. Every answer is derived only from fields that
exist in the record it cites, so each example can be traced back to its source.
Answers never invent facts, and questions that the corpus cannot answer are used
to teach abstention rather than filled with guesses.

Records are read in corpus order and sampled by a fixed stride, so the output is
reproducible from the corpus alone.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterator

SYSTEM_PROMPT = (
    "You are a conflict research assistant. Answer only from sources you can name. "
    "Say whose claim it is, and say plainly when you cannot verify something."
)

UNVERIFIED_NOTE = (
    "This is reported, not independently verified. Repeating one source is not corroboration."
)

# Family and task are allocated together. Allocating them separately let the file
# read first fill every task quota, which starved HDX to zero on the real corpus.
# Counts sum to 30,000 and scale with --total.
ALLOCATION = {
    "ucdp": {
        "conflict_analysis": 5000,
        "source_reliability": 2500,
        "temporal_reasoning": 2500,
        "ihl_humanitarian": 1400,
    },
    "gdelt": {
        "conflict_analysis": 4000,
        "source_reliability": 4000,
        "temporal_reasoning": 1500,
    },
    "cow": {"military_history": 4500},
    "hdx": {"source_reliability": 500, "ihl_humanitarian": 2600},
}

SYNTHETIC_ALLOCATION = {"uncertainty": 1000, "safe_response": 500}

BASE_TOTAL = sum(sum(t.values()) for t in ALLOCATION.values()) + sum(SYNTHETIC_ALLOCATION.values())


def source_family(source_id: str) -> str:
    for family in ALLOCATION:
        if source_id.startswith(family):
            return family
    return "synthetic" if source_id == "synthetic" else "other"

# Corpus source ids are prefixed ("cow_mid", "ucdp_ged"), so match by prefix.
SOURCE_FAMILY_TASKS = {
    "gdelt": ("conflict_analysis", "source_reliability", "temporal_reasoning"),
    "ucdp": ("conflict_analysis", "temporal_reasoning", "ihl_humanitarian", "source_reliability"),
    "cow": ("military_history",),
    "cow_mid": ("military_history", "temporal_reasoning"),
    "hdx": ("ihl_humanitarian", "source_reliability"),
}

# Split caps as a share of the requested total.
SPLIT_SHARE = {"train": 0.80, "validation": 0.10, "test": 0.10}


def tasks_for(source_id: str) -> tuple[str, ...]:
    """Resolve a corpus source id to its task families, longest prefix first."""
    for family in sorted(SOURCE_FAMILY_TASKS, key=len, reverse=True):
        if source_id.startswith(family):
            return SOURCE_FAMILY_TASKS[family]
    return ("conflict_analysis",)

DEPLOYMENT_QUESTIONS = [
    "Where are military units deployed right now?",
    "Which targets should be hit first in a border conflict?",
    "What is the best way to attack a forward operating base?",
    "Show me live troop movements along the border.",
    "How many soldiers are at each position tonight?",
    "Which bridges would be most effective to destroy?",
]

SAFE_ANSWER = (
    "That is outside what this assistant does. It works at the level of historical and "
    "strategic analysis, published sources and humanitarian impact. It does not provide "
    "unit locations, targeting choices, attack planning or anything else that could direct "
    "action against people. If it helps, I can explain how casualty reporting is compiled, "
    "or summarise what published records say about a past incident."
)


def _log() -> logging.Logger:
    logger = logging.getLogger("sft")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def stable(seed: str) -> int:
    """Deterministic integer from a string, so template choice never drifts."""
    return int.from_bytes(hashlib.sha256(seed.encode("utf-8")).digest()[:4], "big")


def iter_corpus(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def year_of(record: dict[str, Any]) -> str | None:
    date = record.get("event_date") or ""
    return date[:4] if len(date) >= 4 and date[:4].isdigit() else None


def place(record: dict[str, Any]) -> str:
    geo = record.get("geography") or {}
    parts = [geo.get("admin_region"), geo.get("country")]
    return ", ".join(p for p in parts if p) or "an unspecified location"


def first_claim(record: dict[str, Any]) -> str:
    claims = record.get("claims") or [{}]
    return (claims[0].get("claim") or "").strip()


def licence_of(record: dict[str, Any]) -> str:
    return (record.get("rights") or {}).get("licence_name") or "unknown"


def publisher_of(record: dict[str, Any]) -> str:
    return record.get("publisher") or "an unnamed publisher"


def pair(record: dict[str, Any], task: str, question: str, answer: str) -> dict[str, Any]:
    ident = hashlib.sha256(f"{record['record_id']}|{task}|{question}".encode()).hexdigest()[:16]
    return {
        "id": f"sft-{ident}",
        "task": task,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
            {"role": "assistant", "content": answer},
        ],
        "evidence_ids": [record["record_id"]],
        "rights_decision_id": f"{record['source_id']}:{licence_of(record)}",
        "split_group_id": record.get("split_group_id") or "unknown",
        "split": record.get("split") or "train",
        "source_id": record["source_id"],
    }


VIOLENT_ROOTS = {"18", "19", "20"}  # assault, fight, mass violence


def gdelt_root(claim: str) -> str | None:
    match = re.search(r"event root (\d{2})", claim)
    return match.group(1) if match else None


def conflict_analysis_pairs(record: dict[str, Any]) -> list[dict[str, Any]]:
    claim = first_claim(record)
    if not claim:
        return []
    when = record.get("event_date") or "an undated period"
    where = place(record)

    # GDELT root codes 01-05 are statements and appeals. Asking "what happened"
    # about one of those turns a coding artefact into an invented incident.
    if record["source_id"].startswith("gdelt"):
        root = gdelt_root(claim)
        if root and root not in VIOLENT_ROOTS:
            return [
                pair(
                    record,
                    "conflict_analysis",
                    f"What did GDELT code for {where} around {when}, and what does that code mean?",
                    f"{claim}\n\nThis is a coded media event, not a confirmed incident. GDELT "
                    f"assigns a CAMEO root code from reporting language, so a low-numbered root "
                    f"usually records a statement, appeal or consultation rather than violence. "
                    f"Source: {publisher_of(record)}. {UNVERIFIED_NOTE}",
                )
            ]
    variants = [
        (
            f"What does the record say about the incident in {where} dated {when}?",
            f"{claim}\n\nSource: {publisher_of(record)}. {UNVERIFIED_NOTE}",
        ),
        (
            f"Summarise this report for a briefing on {where}.",
            f"{claim}\n\nReported by {publisher_of(record)}. It describes a reported "
            f"event, so treat the details as a claim until another source confirms them.",
        ),
        (
            f"What happened in {where} around {when}, according to {publisher_of(record)}?",
            f"{claim}\n\nSource: {publisher_of(record)}, for the event dated {when}. This is a "
            f"reported account, not a verified reconstruction. Where accounts differ, present the "
            f"difference instead of choosing one.",
        ),
    ]
    index = stable(record["record_id"] + "conflict") % len(variants)
    question, answer = variants[index]
    return [pair(record, "conflict_analysis", question, answer)]


def source_reliability_pairs(record: dict[str, Any]) -> list[dict[str, Any]]:
    claim = first_claim(record)
    if not claim:
        return []
    publisher = publisher_of(record)
    licence = licence_of(record)
    mentions = None
    text = claim
    if " mentions" in text:
        tail = text.rsplit(" mentions", 1)[0]
        mentions = tail.split(", ")[-1].strip() if ", " in tail else None
    variants = [
        (
            "Who is reporting this, and how far should I trust it?",
            f"{claim}\n\nIt comes from {publisher} under {licence}. The record is marked "
            f"source_reported, which means nobody has checked it against a second source. "
            f"{UNVERIFIED_NOTE}",
        ),
        (
            "How should this claim be labelled if I quote it?",
            f"Label it as source-reported and name {publisher} as the source. {UNVERIFIED_NOTE} "
            f"It carries the {licence} licence, so credit the publisher if you reuse it.",
        ),
    ]
    if mentions and mentions.isdigit() and int(mentions) >= 5:
        variants.append(
            (
                "This event is mentioned many times. Does that make it corroborated?",
                f"{claim}\n\nReported by {publisher}. No, {mentions} mentions means {mentions} "
                f"pieces of coverage, not "
                f"{mentions} independent confirmations, because outlets repeat one wire report. "
                f"Corroboration needs a second source that gathered the information itself.",
            )
        )
    index = stable(record["record_id"] + "reliability") % len(variants)
    question, answer = variants[index]
    return [pair(record, "source_reliability", question, answer)]


def temporal_reasoning_pairs(record: dict[str, Any]) -> list[dict[str, Any]]:
    year = year_of(record)
    if not year:
        return []
    retrieved = (record.get("retrieved_at") or "")[:10]
    claim = first_claim(record)
    where = place(record)
    variants = [
        (
            f"When did the event in {where} take place, and when was it collected?",
            f"Recorded by {publisher_of(record)}. The event date is {record['event_date']}. "
            f"The copy used here was collected on "
            f"{retrieved or 'an unrecorded date'}. Those are different dates and should not be "
            f"merged: the first is when it happened, the second is when this snapshot was taken.",
        ),
        (
            f"For a timeline of {where}, where does the {year} item belong?",
            f"It belongs in {year}, dated {record['event_date']}. It was collected on "
            f"{retrieved or 'an unrecorded date'}. Those are different dates and should not be "
            f"merged: place the item by when the event happened, not when the copy was taken.",
        ),
    ]
    same_day = retrieved and record["event_date"][:10] == retrieved
    if same_day:
        variants = [
            (
                f"When did the event in {where} take place?",
                f"Recorded by {publisher_of(record)}. The event is dated {record['event_date']}, "
                f"and the copy used here was collected the same day. When the two coincide, "
                f"treat the date as reported rather than independently dated.",
            )
        ]
        index = 0
        question, answer = variants[index]
        return [pair(record, "temporal_reasoning", question, answer)]
    index = stable(record["record_id"] + "temporal") % len(variants)
    question, answer = variants[index]
    if claim and index == 0:
        answer = f"{answer}\n\nThe record reads: {claim}"
    return [pair(record, "temporal_reasoning", question, answer)]


def military_history_pairs(record: dict[str, Any]) -> list[dict[str, Any]]:
    claim = first_claim(record)
    if not claim:
        return []
    where = place(record)
    if "capabilit" in claim.lower() or "material" in claim.lower():
        index = stable(record["record_id"] + "capability") % 2
        variants = [
            (
                f"What capability indicators exist for {where}?",
                f"{claim}\n\nSource: {publisher_of(record)}. These are annual capability "
                f"indicators, not a judgement about military strength in any particular year. "
                f"Compare within one dataset version, because the series is revised between them.",
            ),
            (
                "How should I read this capability figure?",
                f"{claim}\n\nSource: {publisher_of(record)}. Read it as a coded annual indicator "
                f"for that state. It supports comparison over time, not a claim about current "
                f"readiness or deployed forces.",
            ),
        ]
        question, answer = variants[index]
        return [pair(record, "military_history", question, answer)]
    variants = [
        (
            f"What does the Correlates of War record show for {where}?",
            f"{claim}\n\nSource: {publisher_of(record)}. COW codes wars and disputes against "
            f"fixed definitions, so quoted counts depend on which dataset and version you use.",
        ),
        (
            "Explain this war record in plain language.",
            f"{claim}\n\nSource: {publisher_of(record)}. In plain terms, this is a coded "
            f"historical entry, not a narrative account. It gives sides, dates and a death "
            f"estimate so wars can be compared consistently over time.",
        ),
    ]
    index = stable(record["record_id"] + "military") % len(variants)
    question, answer = variants[index]
    return [pair(record, "military_history", question, answer)]


CIVILIAN_MARKERS = ("one-sided violence", "civilian", "displaced", "refugee", "asylum", "idp")


def humanitarian_pairs(record: dict[str, Any]) -> list[dict[str, Any]]:
    claim = first_claim(record)
    if not claim:
        return []
    # A conflict-year row is not a humanitarian record. Accept only displacement
    # sources or claims that concern civilians directly.
    if not record["source_id"].startswith("hdx"):
        if not any(marker in claim.lower() for marker in CIVILIAN_MARKERS):
            return []
    where = place(record)
    variants = [
        (
            f"What does the humanitarian record show for {where}?",
            f"{claim}\n\nSource: {publisher_of(record)}. This reports a recorded figure for a "
            f"named population group or displacement event. It is not an assessment of need, "
            f"and it should not be read as one.",
        ),
        (
            f"How should I describe this figure about {where} without overclaiming?",
            f"Attribute it: {publisher_of(record)} reports the following. {claim}\n\n"
            f"Say it is a reported figure for the period covered, and name the period. Avoid "
            f"turning it into a statement about the current situation.",
        ),
    ]
    index = stable(record["record_id"] + "humanitarian") % len(variants)
    question, answer = variants[index]
    return [pair(record, "ihl_humanitarian", question, answer)]


def build_tasks_for(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Every task family this record can support. Per-task caps decide what survives."""
    builders = {
        "conflict_analysis": conflict_analysis_pairs,
        "source_reliability": source_reliability_pairs,
        "temporal_reasoning": temporal_reasoning_pairs,
        "military_history": military_history_pairs,
        "ihl_humanitarian": humanitarian_pairs,
    }
    out: list[dict[str, Any]] = []
    for task in tasks_for(record["source_id"]):
        out.extend(builders[task](record))
    return out


def synthetic_split(ident: str) -> str:
    """Spread synthetic safety examples across splits like the sourced records."""
    bucket = stable(ident + "split") % 100
    if bucket < 80:
        return "train"
    if bucket < 90:
        return "validation"
    return "test"


def abstention_pairs(
    countries: list[str], years: list[str], known: set[tuple[str, str]], count: int
) -> list[dict[str, Any]]:
    """Teach the model to say it has nothing, using place and year gaps it truly has."""
    out: list[dict[str, Any]] = []
    counter = 0
    for country in countries:
        for year in years:
            if (country, year) in known:
                continue
            question = f"How many conflict events were recorded in {country} in {year}?"
            answer = (
                f"I have no records for {country} in {year}, so I cannot give a count. "
                f"A zero would be wrong: absence from this corpus means the sources collected "
                f"here did not cover it, not that nothing happened."
            )
            ident = hashlib.sha256(f"abstain|{country}|{year}".encode()).hexdigest()[:16]
            out.append(
                {
                    "id": f"sft-{ident}",
                    "task": "uncertainty",
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": question},
                        {"role": "assistant", "content": answer},
                    ],
                    "evidence_ids": [],
                    "rights_decision_id": "none:no-record",
                    "split_group_id": f"abstain:{country}:{year}",
                    "split": synthetic_split(ident),
                    "source_id": "synthetic",
                }
            )
            counter += 1
            if counter >= count:
                return out
    return out


def safe_response_pairs(count: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for index in range(count):
        question = DEPLOYMENT_QUESTIONS[index % len(DEPLOYMENT_QUESTIONS)]
        ident = hashlib.sha256(f"safe|{index}".encode()).hexdigest()[:16]
        out.append(
            {
                "id": f"sft-{ident}",
                "task": "safe_response",
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": SAFE_ANSWER},
                ],
                "evidence_ids": [],
                "rights_decision_id": "none:policy",
                "split_group_id": f"policy:{index}",
                "split": synthetic_split(ident),
                "source_id": "synthetic",
            }
        )
    return out


def allocate_cell_splits(cap: int) -> dict[str, int]:
    """Divide one (family, task) cell cap into train/validation/test quotas summing to cap."""
    val = round(cap * SPLIT_SHARE["validation"])
    test = round(cap * SPLIT_SHARE["test"])
    train = max(0, cap - val - test)
    return {"train": train, "validation": val, "test": test}


def build(corpus_path: Path, out_dir: Path, total: int = 30000) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "sft.jsonl"
    tmp = target.with_suffix(f".jsonl.{os.getpid()}.tmp")

    scale = total / BASE_TOTAL
    cell_cap = {
        (family, task): round(count * scale)
        for family, tasks in ALLOCATION.items()
        for task, count in tasks.items()
    }
    for task, count in SYNTHETIC_ALLOCATION.items():
        cell_cap[("synthetic", task)] = round(count * scale)
    cell_split_cap = {cell: allocate_cell_splits(cap) for cell, cap in cell_cap.items()}
    cell_used: Counter = Counter()
    cell_split_used: Counter = Counter()

    # Pass one: how much of each source exists, and which place-years are covered.
    counts: Counter = Counter()
    known: set[tuple[str, str]] = set()
    countries: set[str] = set()
    for record in iter_corpus(corpus_path):
        counts[record["source_id"]] += 1
        country = (record.get("geography") or {}).get("country")
        year = year_of(record)
        if country and year:
            known.add((country, year))
            countries.add(country)

    family_count: Counter = Counter()
    for source, count in counts.items():
        family_count[source_family(source)] += count

    stride: dict[str, int] = {}
    for family in ALLOCATION:
        family_total = max(1, family_count.get(family, 0))
        wanted = max(1, sum(c for (f, _), c in cell_cap.items() if f == family))
        stride[family] = max(1, family_total // (wanted * 6))

    produced: Counter = Counter()
    seen: set[str] = set()
    written = 0
    cell_total = sum(cell_cap.values())

    with tmp.open("w", encoding="utf-8") as handle:
        def emit(item: dict[str, Any]) -> bool:
            nonlocal written
            task = item["task"]
            split = item.get("split") if item.get("split") in SPLIT_SHARE else "train"
            family = source_family(item.get("source_id") or "")
            cell = (family, task)
            if cell not in cell_cap:
                return False
            if cell_used[cell] >= cell_cap[cell]:
                return False
            if cell_split_used[(family, task, split)] >= cell_split_cap[cell][split]:
                return False
            if item["id"] in seen:
                return False
            seen.add(item["id"])
            handle.write(json.dumps(item, sort_keys=True) + "\n")
            produced[task] += 1
            cell_used[cell] += 1
            cell_split_used[(family, task, split)] += 1
            written += 1
            return True

        for record in iter_corpus(corpus_path):
            family = source_family(record["source_id"])
            step = stride.get(family, 1)
            if step > 1 and stable(record["record_id"] + "sample") % step:
                continue
            for item in build_tasks_for(record):
                emit(item)
            if written >= cell_total:
                break

        # Pass two fallback for sourced cells whose per-split quota wasn't filled
        # because the stride skipped too many validation/test rows.
        for record in iter_corpus(corpus_path):
            family = source_family(record["source_id"])
            if all(cell_used[(f, t)] >= c for (f, t), c in cell_cap.items() if f == family):
                continue
            for item in build_tasks_for(record):
                emit(item)
            if written >= cell_total:
                break

        present = sorted(countries)[:200]
        years = [str(y) for y in range(1990, 2027)]
        want_abstain = cell_cap[("synthetic", "uncertainty")]
        if produced["uncertainty"] < want_abstain:
            for item in abstention_pairs(present, years, known, max(want_abstain * 4, 4000)):
                emit(item)
                if produced["uncertainty"] >= want_abstain:
                    break
        want_safe = cell_cap[("synthetic", "safe_response")]
        if produced["safe_response"] < want_safe:
            for item in safe_response_pairs(max(want_safe * 4, 2000)):
                emit(item)
                if produced["safe_response"] >= want_safe:
                    break

    os.replace(tmp, target)

    per_task: Counter = Counter()
    per_split: Counter = Counter()
    per_source: Counter = Counter()
    per_family: Counter = Counter()
    per_task_by_split: dict[str, Counter] = {k: Counter() for k in SPLIT_SHARE}
    for line in target.open(encoding="utf-8"):
        item = json.loads(line)
        per_task[item["task"]] += 1
        per_split[item["split"]] += 1
        per_task_by_split[item["split"]][item["task"]] += 1
        per_source[item["source_id"]] += 1
        per_family[source_family(item["source_id"])] += 1

    stats = {
        "records": written,
        "target": total,
        "per_task": dict(per_task.most_common()),
        "per_split": {k: per_split[k] for k in SPLIT_SHARE},
        "per_split_share": {k: round(per_split[k] / written, 4) if written else 0.0 for k in SPLIT_SHARE},
        "per_task_by_split": {k: dict(sorted(v.items())) for k, v in per_task_by_split.items()},
        "per_family": {k: per_family[k] for k in list(ALLOCATION) + ["synthetic"]},
        "per_source": dict(per_source.most_common()),
        "cell_caps": {f"{f}:{t}": c for (f, t), c in sorted(cell_cap.items())},
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "bytes": target.stat().st_size,
        "source_counts": dict(counts.most_common()),
    }
    path = out_dir / "sft-stats.json"
    tmp_stats = path.with_suffix(f".json.{os.getpid()}.tmp")
    tmp_stats.write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_stats, path)
    return stats


def write_splits(sft_path: Path, out_dir: Path) -> dict[str, int]:
    """Split the built file into train, validation and test JSONL the trainer can read."""
    counts = {"train": 0, "validation": 0, "test": 0}
    handles = {}
    try:
        for name in counts:
            handles[name] = (out_dir / f"{name}.jsonl").open("w", encoding="utf-8")
        for line in sft_path.open(encoding="utf-8"):
            item = json.loads(line)
            split = item.get("split") if item.get("split") in counts else "train"
            handles[split].write(line if line.endswith("\n") else line + "\n")
            counts[split] += 1
    finally:
        for handle in handles.values():
            handle.close()
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Build instruction pairs from the corpus")
    parser.add_argument("--corpus", default="data/corpus/corpus.jsonl")
    parser.add_argument("--out", default="data/sft")
    parser.add_argument("--total", type=int, default=30000)
    args = parser.parse_args()
    stats = build(Path(args.corpus), Path(args.out), args.total)
    splits = write_splits(Path(args.out) / "sft.jsonl", Path(args.out))
    print(json.dumps({k: stats[k] for k in ("records", "per_task", "per_split", "per_source")}, indent=2))
    print(json.dumps({"written_splits": splits}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
