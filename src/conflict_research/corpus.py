"""Build the conflict corpus from collected release-store records.

Streaming pipeline: validate -> normalize -> filter -> dedupe -> split -> write.

Splits are grouped by source/country/year so the same event family never lands
in two splits, and assignment is a deterministic hash of the group key so a
rebuild produces the same split without storing randomness.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

SPLITS = ("train", "validation", "test")
SPLIT_WEIGHTS = {"train": 80, "validation": 10, "test": 10}
ALLOWED_PRECISION = {"country", "broad_admin_region"}


def _log() -> logging.Logger:
    logger = logging.getLogger("corpus")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def split_group_id(record: dict[str, Any]) -> str:
    """Group key: the same source, country and event year never spans splits."""
    source = record.get("source_id", "unknown")
    country = (record.get("geography") or {}).get("country") or "unknown"
    date = record.get("event_date") or ""
    year = date[:4] if len(date) >= 4 and date[:4].isdigit() else "undated"
    return f"{source}:{country}:{year}"


def allocate_splits(group_counts: dict[str, int]) -> dict[str, str]:
    """Assign whole groups to splits, balancing record counts.

    Hashing each group independently is deterministic but wildly unbalanced once a
    few groups dominate (India 2026 alone is over a million records). Greedy
    allocation by descending group size keeps every group intact and still lands
    near the target proportions. Ordering is by size then group id, so the result
    is reproducible without stored randomness.
    """
    total = sum(group_counts.values())
    if total == 0:
        return {}
    remaining = {name: total * weight / 100.0 for name, weight in SPLIT_WEIGHTS.items()}
    assignment: dict[str, str] = {}
    for group in sorted(group_counts, key=lambda g: (-group_counts[g], g)):
        choice = max(remaining, key=lambda name: (remaining[name], -SPLIT_WEIGHTS[name]))
        assignment[group] = choice
        remaining[choice] -= group_counts[group]
    return assignment


def content_hash(record: dict[str, Any]) -> str:
    """Identity of the underlying claim, independent of run metadata."""
    claims = " ".join(c.get("claim", "") for c in record.get("claims") or [])
    payload = f"{record.get('source_id')}|{record.get('source_record_id')}|{claims}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def normalize(record: dict[str, Any], split: str | None = None) -> dict[str, Any]:
    """Trim, canonicalise and attach split metadata."""
    geo = record.get("geography") or {}
    country = (geo.get("country") or "").strip() or None
    if country and country.lower().endswith("(general)"):
        country = country[: country.lower().rfind("(general)")].strip() or None
    region = (geo.get("admin_region") or "").strip() or None
    # "United Kingdom (general)", region==country and bare region codes are not regions.
    if region and (
        region.lower() == (country or "").lower()
        or "(general)" in region.lower()
        or re.match(r"^[A-Z0-9-]{2,8}$", region)
    ):
        region = None
    precision = "broad_admin_region" if region else ("country" if country else "unknown")
    normalized_geo = {
        "country": country,
        "admin_region": region,
        "precision": precision,
    }
    cleaned_claims = [
        {**claim, "claim": re.sub(r"\s*\(general\)", "", claim.get("claim") or "")}
        for claim in record.get("claims") or []
    ]
    group = split_group_id({**record, "geography": normalized_geo})
    return {
        **record,
        "geography": normalized_geo,
        "claims": cleaned_claims,
        "split_group_id": group,
        "split": split or group,
    }


def iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def accepted(record: dict[str, Any], errors: Counter) -> bool:
    from conflict_research.validation import validate_record_shape

    problems = validate_record_shape(record)
    if problems:
        errors[f"shape: {problems[0]}"] += 1
        return False
    geo = record.get("geography") or {}
    if geo.get("precision") not in ALLOWED_PRECISION:
        errors[f"precision: {geo.get('precision')}"] += 1
        return False
    if not geo.get("country"):
        errors["missing country"] += 1
        return False
    if not record.get("claims"):
        errors["no claims"] += 1
        return False
    if not (record["claims"][0].get("claim") or "").strip():
        errors["empty claim"] += 1
        return False
    date = record.get("event_date")
    if date and (len(date) < 10 or date[4] != "-"):
        errors["event_date not ISO"] += 1
        return False
    return True


def _prepare(record: dict[str, Any], errors: Counter) -> dict[str, Any] | None:
    """Validate and normalize one record, or record why it was rejected."""
    if not accepted(record, errors):
        return None
    return normalize(record)


def build(
    inputs: list[Path],
    out_dir: Path,
    max_records: int | None = None,
    corpus_version: str = "v1",
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "corpus.jsonl"
    tmp = target.with_suffix(f".jsonl.{os.getpid()}.tmp")

    errors: Counter = Counter()
    pass1_errors: Counter = Counter()

    # Pass 1: count accepted, deduped records per split group.
    seen_ids: set[str] = set()
    seen_hashes: set[str] = set()
    group_counts: Counter = Counter()
    for path in inputs:
        if not path.exists():
            _log().warning("missing input: %s", path)
            continue
        _log().info("pass 1 %s", path.name)
        for record in iter_jsonl(path):
            if max_records and sum(group_counts.values()) >= max_records:
                break
            prepared = _prepare(record, pass1_errors)
            if prepared is None:
                continue
            if record["record_id"] in seen_ids:
                continue
            digest = content_hash(record)
            if digest in seen_hashes:
                continue
            seen_ids.add(record["record_id"])
            seen_hashes.add(digest)
            group_counts[prepared["split_group_id"]] += 1

    assignment = allocate_splits(dict(group_counts))
    _log().info("pass 1 done: %d groups, %d records", len(assignment), sum(group_counts.values()))

    # Pass 2: write with the allocated split.
    seen_ids = set()
    seen_hashes = set()
    per_source: Counter = Counter()
    per_split: Counter = Counter()
    per_country: Counter = Counter()
    per_year: Counter = Counter()
    written = 0
    considered = 0

    with tmp.open("w", encoding="utf-8") as handle:
        for path in inputs:
            if not path.exists():
                continue
            _log().info("pass 2 %s", path.name)
            for record in iter_jsonl(path):
                considered += 1
                if max_records and written >= max_records:
                    break
                prepared = _prepare(record, errors)
                if prepared is None:
                    continue
                if record["record_id"] in seen_ids:
                    errors["duplicate record_id"] += 1
                    continue
                digest = content_hash(record)
                if digest in seen_hashes:
                    errors["duplicate content"] += 1
                    continue
                seen_ids.add(record["record_id"])
                seen_hashes.add(digest)

                prepared["split"] = assignment.get(prepared["split_group_id"], "train")
                handle.write(json.dumps(prepared, sort_keys=True) + "\n")
                written += 1
                per_source[prepared["source_id"]] += 1
                per_split[prepared["split"]] += 1
                per_country[prepared["geography"]["country"]] += 1
                year = (prepared.get("event_date") or "")[:4] or "undated"
                per_year[year] += 1

    os.replace(tmp, target)

    stats = {
        "corpus_version": corpus_version,
        "records": written,
        "considered": considered,
        "groups": len(assignment),
        "inputs": [str(p) for p in inputs],
        "per_source": dict(per_source.most_common()),
        "per_split": {s: per_split[s] for s in SPLITS},
        "per_split_share": {
            s: round(per_split[s] / written, 4) if written else 0.0 for s in SPLITS
        },
        "top_countries": dict(per_country.most_common(25)),
        "year_range": {
            "min": min((y for y in per_year if y.isdigit()), default=None),
            "max": max((y for y in per_year if y.isdigit()), default=None),
        },
        "rejected": dict(errors.most_common(20)),
        "output_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "output_bytes": target.stat().st_size,
    }
    stats_path = out_dir / "corpus-stats.json"
    tmp_stats = stats_path.with_suffix(f".json.{os.getpid()}.tmp")
    tmp_stats.write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_stats, stats_path)
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the conflict corpus")
    parser.add_argument("--workdir", default="data")
    parser.add_argument("--out", default="data/corpus")
    parser.add_argument("--max-records", type=int, default=None)
    parser.add_argument("--version", default="v1")
    args = parser.parse_args()

    workdir = Path(args.workdir)
    inputs = (
        sorted(workdir.glob("ucdp/processed/*.jsonl"))
        + sorted(workdir.glob("processed/gdelt/*.jsonl"))
        + sorted(workdir.glob("processed/hdx/*.jsonl"))
        + sorted(workdir.glob("processed/cow/*.jsonl"))
    )
    if not inputs:
        print("no inputs found", file=sys.stderr)
        return 1

    stats = build(inputs, Path(args.out), args.max_records, args.version)
    print(json.dumps({k: stats[k] for k in ("records", "considered", "per_split")}, indent=2))
    print(json.dumps(stats["rejected"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
