"""GDELT 2.0 event collection with India/conflict filtering.

GDELT permits redistribution, rehosting and mirroring of its datasets with
citation (https://www.gdeltproject.org/about.html). Linked third-party article
text is excluded and the SOURCEURL column is never stored.

Each 15-minute export is ~1,200 rows. The collector walks a bounded UTC window,
keeps events that are India-located or that are conflict/violence events
anywhere, and writes one JSONL shard per UTC day.
"""
from __future__ import annotations

import argparse
import concurrent.futures as futures
import hashlib
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any, Iterator

BASE = "http://data.gdeltproject.org/gdeltv2/"
USER_AGENT = "conflict-research-llm/0.1 (provenance-tracked research collection)"

# GDELT CAMEO root codes 18/19/20 are assault, fight and mass violence.
CONFLICT_ROOT_CODES = {"18", "19", "20"}
INDIA_FIPS = "IN"
INDIA_ISO3 = "IND"

ATTRIBUTION = (
    "The GDELT Project, https://www.gdeltproject.org/. GDELT datasets may be "
    "redistributed with citation."
)

COLUMNS = 61


def _log() -> logging.Logger:
    logger = logging.getLogger("gdelt")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def window_stamps(days: int, now: datetime | None = None) -> list[datetime]:
    """15-minute stamps for the last `days` days, oldest first, aligned and past-only."""
    now = now or datetime.now(timezone.utc)
    end = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
    start = end - timedelta(days=days)
    stamps = []
    current = start
    while current <= end:
        stamps.append(current)
        current += timedelta(minutes=15)
    return stamps


def stamp_name(stamp: datetime) -> str:
    return stamp.strftime("%Y%m%d%H%M%S")


def fetch_rows(stamp: datetime, retries: int = 3) -> list[list[str]] | None:
    """Return the export rows for one 15-minute stamp, or None when absent."""
    url = f"{BASE}{stamp_name(stamp)}.export.CSV.zip"
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = response.read()
            with zipfile.ZipFile(BytesIO(payload)) as bundle:
                name = bundle.namelist()[0]
                text = bundle.read(name).decode("utf-8", errors="replace")
            rows = [line.split("\t") for line in text.splitlines() if line.count("\t") >= COLUMNS - 1]
            return rows
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt == retries:
                _log().warning("giving up on %s after HTTP %s", url, exc.code)
                return None
            time.sleep(2**attempt)
        except Exception as exc:  # noqa: BLE001
            if attempt == retries:
                _log().warning("giving up on %s: %s", url, exc)
                return None
            time.sleep(2**attempt)
    return None


REGION_CODE = re.compile(r"^[A-Z0-9-]{2,8}$")


def clean_country(country: str | None) -> str | None:
    """Strip GDELT's " (general)" placeholder suffix from a country name."""
    if not country:
        return None
    text = country.strip()
    if text.lower().endswith("(general)"):
        text = text[: text.lower().rfind("(general)")].strip()
    return text or None


def is_region_code(region: str | None) -> bool:
    """Region codes such as "RB00" or "INJK" are not region names."""
    if not region:
        return False
    return bool(REGION_CODE.match(region.strip()))


def is_pseudo_region(region: str | None, country: str | None) -> bool:
    """GDELT emits "United Kingdom (general)" style placeholders that are not regions."""
    if not region:
        return False
    text = region.strip().lower()
    if "(general)" in text:
        return True
    if text == (country or "").strip().lower():
        return True
    return is_region_code(region)


def split_fullname(fullname: str) -> tuple[str | None, str | None]:
    """Split ActionGeo_Fullname into (admin region, country).

    The field is documented as "City, ADM1, Country" but GDELT also emits
    two-part and code-suffixed variants, so code-like parts are removed first.
    """
    parts = [p.strip() for p in (fullname or "").split(",") if p.strip()]
    parts = [p for p in parts if not is_region_code(p)]
    if not parts:
        return None, None
    if len(parts) == 1:
        return None, clean_country(parts[0])
    return clean_country(parts[-2]), clean_country(parts[-1])


def is_relevant(row: list[str]) -> bool:
    action_cc = row[53].strip()
    root = row[28].strip()
    a1 = row[7].strip()
    a2 = row[17].strip()
    if action_cc == INDIA_FIPS or a1 == INDIA_ISO3 or a2 == INDIA_ISO3:
        return True
    return root in CONFLICT_ROOT_CODES


def to_record(row: list[str], dataset_version: str) -> dict[str, Any] | None:
    """Release-safe record: country and admin region only, no coordinates, no URLs."""
    try:
        global_id = row[0].strip()
        day = row[1].strip()
        root = row[28].strip()
        quad = row[29].strip()
        goldstein = row[30].strip()
        mentions = row[31].strip()
        tone = row[34].strip()
        fullname = row[52].strip()
        adm1 = row[54].strip()
        date_added = row[59].strip()
    except IndexError:
        return None
    if not global_id:
        return None

    adm1_name, country = split_fullname(fullname)
    country = clean_country(country)
    # Only the human-readable region from Fullname is usable; the ADM1 column is a
    # code like "INJK" and would read as a region name if used as a fallback.
    admin_region = adm1_name
    if admin_region and is_pseudo_region(admin_region, country):
        admin_region = None
    precision = "broad_admin_region" if admin_region else ("country" if country else "unknown")

    event_date = None
    if len(day) == 8:
        event_date = f"{day[0:4]}-{day[4:6]}-{day[6:8]}"
    retrieved = None
    if len(date_added) >= 8:
        retrieved = f"{date_added[0:4]}-{date_added[4:6]}-{date_added[6:8]}T00:00:00+00:00"

    actors = " and ".join(x for x in (row[6].strip(), row[16].strip()) if x) or "unspecified actors"
    claim = (
        f"GDELT codes event root {root} (quad class {quad}) involving {actors}"
        f"{f' in {country}' if country else ''} on {event_date or 'an unspecified date'}, "
        f"Goldstein scale {goldstein or 'n/a'}, average tone {tone or 'n/a'}, "
        f"{mentions or '0'} mentions."
    )

    return {
        "record_id": f"gdelt-{global_id}",
        "source_id": "gdelt",
        "source_record_id": global_id,
        "publisher": "The GDELT Project",
        "source_url": None,
        "document_type": "structured_event",
        "event_date": event_date,
        "publication_date": event_date,
        "retrieved_at": retrieved or "1970-01-01T00:00:00+00:00",
        "corrected_at": None,
        "geography": {"country": country, "admin_region": admin_region, "precision": precision},
        "claims": [{"claim": claim, "epistemic_status": "source_reported", "supporting_source_ids": []}],
        "rights": {
            "licence_name": "GDELT-OPEN-ACCESS",
            "licence_url": "https://www.gdeltproject.org/about.html",
            "training_allowed": True,
            "redistribution_allowed": True,
            "attribution_text": ATTRIBUTION,
            "status": "approved",
            "reviewer": "resource-level review",
            "reviewed_at": "2026-12-11",
        },
        "content_text": None,
        "content_sha256": None,
        "dataset_version": dataset_version,
    }


def collect_day(
    day: datetime,
    stamp_cache: dict[str, list[list[str]]],
    dataset_version: str,
    max_files: int | None = None,
) -> dict[str, Any]:
    stamps = [s for s in window_stamps(1, now=day) if s.date() == day.date()]
    if max_files:
        stamps = stamps[:max_files]

    rows = 0
    kept = 0
    records: dict[str, dict[str, Any]] = {}
    for stamp in stamps:
        cached = stamp_cache.pop(stamp_name(stamp), None)
        batch = cached if cached is not None else fetch_rows(stamp)
        if not batch:
            continue
        rows += len(batch)
        for row in batch:
            if not is_relevant(row):
                continue
            record = to_record(row, dataset_version)
            if record and record["record_id"] not in records:
                records[record["record_id"]] = record
                kept += 1
    return {"day": day.strftime("%Y%m%d"), "rows_seen": rows, "records": list(records.values()), "kept": kept}


def run(workdir: Path, days: int, workers: int = 8, max_files: int | None = None) -> dict[str, Any]:
    raw_dir = workdir / "raw" / "gdelt"
    out_dir = workdir / "processed" / "gdelt"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    stamps = window_stamps(days)
    dataset_version = f"gdeltv2-{stamps[0].strftime('%Y%m%d')}-{stamps[-1].strftime('%Y%m%d')}"
    _log().info("collecting %d stamps across %d days", len(stamps), days)

    by_day: dict[str, list[datetime]] = {}
    for stamp in stamps:
        by_day.setdefault(stamp.strftime("%Y%m%d"), []).append(stamp)

    summary = {"dataset_version": dataset_version, "days": [], "totals": {}}
    all_rows = all_kept = 0
    for day_key, day_stamps in sorted(by_day.items()):
        target = out_dir / f"{day_key}.jsonl"
        if target.exists() and target.stat().st_size > 0:
            _log().info("%s already collected, skipping", day_key)
            continue
        day = day_stamps[0]

        rows_seen = 0
        collected: dict[str, dict[str, Any]] = {}

        def work(stamp: datetime) -> list[list[str]] | None:
            return fetch_rows(stamp)

        with futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for batch in pool.map(work, day_stamps):
                if not batch:
                    continue
                rows_seen += len(batch)
                for row in batch:
                    if not is_relevant(row):
                        continue
                    record = to_record(row, dataset_version)
                    if record:
                        collected.setdefault(record["record_id"], record)

        tmp = target.with_suffix(f".jsonl.{os.getpid()}.tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            for key in sorted(collected):
                handle.write(json.dumps(collected[key], sort_keys=True) + "\n")
        os.replace(tmp, target)

        shard_sha = hashlib.sha256(target.read_bytes()).hexdigest()
        entry = {
            "day": day_key,
            "rows_seen": rows_seen,
            "records": len(collected),
            "sha256": shard_sha,
            "bytes": target.stat().st_size,
        }
        summary["days"].append(entry)
        all_rows += rows_seen
        all_kept += len(collected)
        _log().info("%s rows=%d kept=%d", day_key, rows_seen, len(collected))

    summary["totals"] = {
        "days": len(summary["days"]),
        "rows_seen": all_rows,
        "records": all_kept,
    }
    manifest = workdir / "gdelt-report.json"
    tmp = manifest.with_suffix(f".json.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, manifest)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="GDELT 2.0 collection with India/conflict filtering")
    parser.add_argument("--workdir", default="data")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    report = run(Path(args.workdir), args.days, args.workers)
    print(json.dumps(report["totals"], indent=2))
    print(json.dumps(report["dataset_version"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
