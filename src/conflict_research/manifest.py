"""Generate the corpus manifest from the files that actually exist.

Every hash here is computed by reading the current file, so the manifest cannot
drift from the data it describes.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

COLUMNS = [
    "source",
    "version",
    "records_in_corpus",
    "records_collected",
    "rows_scanned",
    "sha256",
    "bytes",
    "path",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_lines(path: Path) -> int:
    with path.open("rb") as handle:
        return sum(1 for _ in handle)


def collect_rows(workdir: Path) -> list[dict[str, Any]]:
    stats_path = workdir / "corpus" / "corpus-stats.json"
    stats = json.loads(stats_path.read_text()) if stats_path.exists() else {}
    per_source = stats.get("per_source", {})
    rows: list[dict[str, Any]] = []

    def add(source: str, version: str, path: Path, scanned: int | None) -> None:
        rows.append(
            {
                "source": source,
                "version": version,
                "records_in_corpus": per_source.get(source, 0),
                "records_collected": count_lines(path),
                "rows_scanned": scanned if scanned is not None else "",
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
                "path": str(path.relative_to(workdir)),
            }
        )

    # UCDP release store
    for path in sorted((workdir / "ucdp" / "processed").glob("*.jsonl")):
        name = path.stem.rsplit("-", 1)[0]
        add(f"ucdp_{name}", path.stem.rsplit("-", 1)[-1], path, None)

    # GDELT daily shards, aggregated
    gdelt_dir = workdir / "processed" / "gdelt"
    shards = sorted(gdelt_dir.glob("*.jsonl"))
    if shards:
        combined = hashlib.sha256()
        total_bytes = total_lines = 0
        for shard in shards:
            combined.update(sha256_file(shard).encode())
            total_bytes += shard.stat().st_size
            total_lines += count_lines(shard)
        rows.append(
            {
                "source": "gdelt",
                "version": f"{shards[0].stem}-{shards[-1].stem} ({len(shards)} shards)",
                "records_in_corpus": per_source.get("gdelt", 0),
                "records_collected": total_lines,
                "rows_scanned": "",
                "sha256": combined.hexdigest(),
                "bytes": total_bytes,
                "path": str(gdelt_dir.relative_to(workdir)),
            }
        )

    # Per-store versions come from each collector's run report when present.
    versions: dict[str, str] = {}
    cow_report = workdir / "cow-report.json"
    if cow_report.exists():
        for item in json.loads(cow_report.read_text()).get("datasets", []):
            versions[item["dataset"]] = item["version"]

    for name in ("hdx", "cow"):
        directory = workdir / "processed" / name
        files = sorted(directory.glob("*.jsonl"))
        for path in files:
            source = path.stem if len(files) > 1 or name == "cow" else name
            add(source, versions.get(path.stem, "v1"), path, None)

    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Write the corpus manifest from actual files")
    parser.add_argument("--workdir", default="data")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    workdir = Path(args.workdir)
    rows = collect_rows(workdir)
    if not rows:
        print("no processed stores found", file=sys.stderr)
        return 1

    stats_path = workdir / "corpus" / "corpus-stats.json"
    stats = json.loads(stats_path.read_text()) if stats_path.exists() else {}
    corpus = workdir / "corpus" / "corpus.jsonl"
    if corpus.exists():
        rows.append(
            {
                "source": "TOTAL",
                "version": stats.get("corpus_version", "v1"),
                "records_in_corpus": stats.get("records", count_lines(corpus)),
                "records_collected": sum(int(r["records_collected"]) for r in rows),
                "rows_scanned": "",
                "sha256": sha256_file(corpus),
                "bytes": corpus.stat().st_size,
                "path": "corpus/corpus.jsonl",
            }
        )

    out = Path(args.out) if args.out else None
    if out:
        handle = out.open("w", newline="")
    else:
        handle = sys.stdout
    writer = csv.DictWriter(handle, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    if out:
        handle.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
