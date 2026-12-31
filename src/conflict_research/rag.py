"""GPU-free retrieval over the conflict corpus using SQLite FTS5.

FTS5 gives BM25 ranking in a single local file, with no service, embeddings or
GPU. Lexical retrieval is a deliberate limitation: it finds records by the words
they contain, not by meaning. Metadata filters and a fixed evidence shape keep
the results safe to use as context for a language model.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE VIRTUAL TABLE evidence USING fts5(
    claim,
    record_id UNINDEXED,
    source_id UNINDEXED,
    country,
    admin_region,
    event_date UNINDEXED,
    precision UNINDEXED,
    licence UNINDEXED,
    tokenize='unicode61'
);
"""

COLUMNS = (
    "claim", "record_id", "source_id", "country", "admin_region",
    "event_date", "precision", "licence",
)


def connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA cache_size=-200000")
    return conn


def initialise(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def iter_records(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def row_for(record: dict[str, Any]) -> tuple[str, ...]:
    geo = record.get("geography") or {}
    claims = record.get("claims") or [{}]
    return (
        (claims[0].get("claim") or "").strip(),
        record.get("record_id") or "",
        record.get("source_id") or "",
        geo.get("country") or "",
        geo.get("admin_region") or "",
        record.get("event_date") or "",
        geo.get("precision") or "",
        (record.get("rights") or {}).get("licence_name") or "",
    )


def build_index(corpus_path: Path, db_path: Path, batch_size: int = 50000) -> dict[str, Any]:
    if db_path.exists():
        db_path.unlink()
    conn = connect(db_path)
    initialise(conn)
    started = time.time()
    total = 0
    batch: list[tuple[str, ...]] = []
    sql = f"INSERT INTO evidence ({', '.join(COLUMNS)}) VALUES ({', '.join('?' for _ in COLUMNS)})"

    for record in iter_records(corpus_path):
        batch.append(row_for(record))
        if len(batch) >= batch_size:
            conn.executemany(sql, batch)
            total += len(batch)
            batch = []
            print(f"indexed {total}", flush=True)
    if batch:
        conn.executemany(sql, batch)
        total += len(batch)
    conn.commit()

    count = conn.execute("SELECT count(*) FROM evidence").fetchone()[0]
    report = {
        "records_indexed": count,
        "rows_read": total,
        "seconds": round(time.time() - started, 1),
        "db_bytes": db_path.stat().st_size,
    }
    conn.close()
    return report


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "of", "on", "or", "that", "the", "to", "was", "were", "with", "1",
    "2", "how", "many", "what", "when", "where", "does", "did", "do",
}


def clean_query(query: str) -> str:
    """Turn free text into a safe FTS5 phrase query of literal terms."""
    terms = [t for t in re.findall(r"[\w]+", query.lower()) if t not in STOPWORDS]
    return " ".join(f'"{term}"' for term in terms[:12])


def retrieve(
    conn: sqlite3.Connection,
    query: str,
    top_k: int = 10,
    country: str | None = None,
    source: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[dict[str, Any]]:
    expression = clean_query(query)
    if not expression:
        return []
    where = ["evidence MATCH ?"]
    params: list[Any] = [expression]
    if country:
        where.append("country = ?")
        params.append(country)
    if source:
        where.append("source_id = ?")
        params.append(source)
    if date_from:
        where.append("event_date >= ?")
        params.append(date_from)
    if date_to:
        where.append("event_date <= ?")
        params.append(date_to)
    params.append(top_k)
    sql = (
        "SELECT record_id, source_id, country, admin_region, event_date, precision, "
        "licence, claim, bm25(evidence, 1.0, 0.0, 0.0, 0.5, 0.75, 0.0, 0.0, 0.0) AS score FROM evidence "
        f"WHERE {' AND '.join(where)} ORDER BY score LIMIT ?"
    )
    return [dict(row) for row in conn.execute(sql, params)]


def context_block(results: list[dict[str, Any]]) -> str:
    """Render retrieved evidence for a prompt, with attribution and no operational fields."""
    lines = []
    for i, item in enumerate(results, 1):
        lines.append(
            f"[{i}] {item['claim']}\n"
            f"    source={item['source_id']} licence={item['licence']} "
            f"date={item['event_date'] or 'unknown'} "
            f"geography={item['country'] or 'unknown'}"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build or query the FTS5 RAG index")
    parser.add_argument("--corpus", default="data/corpus/corpus.jsonl")
    parser.add_argument("--db", default="data/rag/evidence.sqlite3")
    parser.add_argument("--query", default=None)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if args.query is None:
        db = Path(args.db)
        db.parent.mkdir(parents=True, exist_ok=True)
        print(json.dumps(build_index(Path(args.corpus), db), indent=2))
    else:
        conn = connect(args.db)
        results = retrieve(conn, args.query, args.top_k)
        print(context_block(results) if results else "No matching evidence.")
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
