"""End-to-end checks for the FTS5 RAG index.

Covers correctness, filtering, ranking quality, latency, safe output shape and a
gathered India-focused evidence subset for later dense retrieval.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import time
from pathlib import Path
from typing import Any

from conflict_research.rag import clean_query, connect, context_block, retrieve

# Source and schema words appear in nearly every claim and carry no retrieval signal.
GENERIC = {
    "ucdp", "gdelt", "cow", "hdx", "records", "record", "event", "codes",
    "dataset", "acd", "year", "conflict", "level", "intensity", "best",
    "estimate", "deaths", "reported", "source", "involving", "root", "quad",
    "class", "scale", "tone", "mentions", "state", "based", "sided", "between",
}


def query_for(record: dict[str, Any]) -> str:
    """Use distinctive claim tokens, not boilerplate that every record shares."""
    claim = (record["claims"][0]["claim"] or "").lower()
    tokens = [t for t in re.findall(r"\w+", claim) if len(t) > 3 and t not in GENERIC]
    unique = list(dict.fromkeys(tokens))
    country = (record.get("geography") or {}).get("country") or ""
    return " ".join(unique[:5] + ([country.lower()] if country else []))


def load_sample(corpus: Path, n: int, seed: int = 7) -> list[dict[str, Any]]:
    index = set(random.Random(seed).sample(range(5_287_009), n))
    out = []
    with corpus.open(encoding="utf-8") as handle:
        for i, line in enumerate(handle):
            if i in index:
                out.append(json.loads(line))
    return out


def gather_india(corpus: Path, out_path: Path, limit: int = 100_000) -> int:
    written = 0
    with corpus.open(encoding="utf-8") as src, out_path.open("w", encoding="utf-8") as dst:
        for line in src:
            item = json.loads(line)
            if (item.get("geography") or {}).get("country") == "India":
                dst.write(line if line.endswith("\n") else line + "\n")
                written += 1
                if written >= limit:
                    break
    return written


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/rag/evidence.sqlite3")
    parser.add_argument("--corpus", default="data/corpus/corpus.jsonl")
    parser.add_argument("--samples", type=int, default=200)
    parser.add_argument("--timed-queries", type=int, default=200)
    parser.add_argument("--gather-out", default="data/rag/india_focus.jsonl")
    args = parser.parse_args()

    conn = connect(args.db)
    report: dict[str, Any] = {}

    count = conn.execute("SELECT count(*) FROM evidence").fetchone()[0]
    report["indexed_records"] = count

    # 1. Functional checks on known content.
    functional: dict[str, Any] = {}
    functional["exact_term"] = len(retrieve(conn, "Kashmir", 5))
    functional["country_filter"] = sorted({r["country"] for r in retrieve(conn, "Kashmir", 5, country="India")})
    functional["source_filter"] = sorted({r["source_id"] for r in retrieve(conn, "Kashmir", 5, source="ucdp_ged")})
    functional["date_range"] = [r["event_date"] for r in retrieve(conn, "Kashmir", 5, date_from="2020-01-01", date_to="2020-12-31")]
    functional["no_match"] = retrieve(conn, "zzzqqqxxxyyy", 5)
    functional["injection_queries"] = {
        q: isinstance(retrieve(conn, q, 5), list)
        for q in ['" OR 1=1 --', "NEAR(", "*", "a' OR '1'='1", "()"]
    }
    functional["unicode"] = len(retrieve(conn, "Badakhshan Afghanistan", 5))
    functional["top_k"] = len(retrieve(conn, "Kashmir", 3))
    report["functional"] = functional

    # 2. Ranking quality: can the source record be found from its own claim terms?
    sample = load_sample(Path(args.corpus), args.samples)
    found = 0
    group_found = 0
    reciprocal = 0.0
    for item in sample:
        results = retrieve(conn, query_for(item), 10)
        ids = [r["record_id"] for r in results]
        if item["record_id"] in ids:
            found += 1
            reciprocal += 1.0 / (ids.index(item["record_id"]) + 1)
        target_group = (
            (item.get("geography") or {}).get("country"),
            (item.get("event_date") or "")[:4],
        )
        if any((r["country"], (r["event_date"] or "")[:4]) == target_group for r in results):
            group_found += 1
    report["ranking"] = {
        "queries": len(sample),
        # Exact-record recall is limited by near-duplicate claims: many UCDP rows
        # share identical wording, so the right record is not always distinguishable.
        "exact_recall_at_10": round(found / max(1, len(sample)), 4),
        "country_year_recall_at_10": round(group_found / max(1, len(sample)), 4),
        "exact_mrr_at_10": round(reciprocal / max(1, len(sample)), 4),
    }

    # 3. Latency on realistic queries.
    queries = [query_for(item) for item in sample[: args.timed_queries]]
    if not queries:
        queries = ["Kashmir"] * args.timed_queries
    latencies = []
    for query in queries:
        start = time.perf_counter()
        retrieve(conn, query, 10)
        latencies.append((time.perf_counter() - start) * 1000)
    latencies.sort()
    report["latency_ms"] = {
        "p50": round(latencies[len(latencies) // 2], 2),
        "p95": round(latencies[int(len(latencies) * 0.95)], 2),
        "max": round(latencies[-1], 2),
        "mean": round(statistics.fmean(latencies), 2),
    }

    # 4. Output safety and shape.
    results = retrieve(conn, "Kashmir", 20)
    text = context_block(results)
    report["output_safety"] = {
        "results_checked": len(results),
        "all_have_source": all(r["source_id"] for r in results),
        "all_have_licence": all(r["licence"] for r in results),
        "all_have_geography": all(r["country"] for r in results),
        "no_coordinates_in_context": not any(x in text for x in ("latitude", "longitude", "geom_wkt")),
        "no_urls_in_context": "http://" not in text and "https://" not in text,
    }

    # 5. Gather a focused subset for later dense retrieval.
    gathered = gather_india(Path(args.corpus), Path(args.gather_out))
    report["gathered"] = {"india_focus_records": gathered, "path": args.gather_out}

    # Fail here, not after the expensive checks, if anything is not JSON-safe.
    json.dumps(report)
    Path("data/rag/eval.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
