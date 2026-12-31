"""Correlates of War collection: wars, militarized disputes and capabilities.

COW terms, from https://correlatesofwar.org/faq/ :
"We encourage the use of COW data under certain guidelines. 1) The data be
properly cited. 2) COW data users cannot charge for access."

So records are approved for training and research redistribution with
attribution, and must never be sold or put behind paid access. That condition
is written into every record's attribution text.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import logging
import os
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

BASE = "https://correlatesofwar.org/wp-content/uploads/"
USER_AGENT = "conflict-research-llm/0.1 (provenance-tracked research collection)"

ATTRIBUTION = (
    "The Correlates of War Project, https://correlatesofwar.org/. "
    "Cite the dataset as instructed on its data page. COW data may not be sold "
    "or placed behind paid access."
)

DATASETS: dict[str, dict[str, Any]] = {
    "cow_interstate_war": {
        "file": "Inter-StateWarData_v4.0.csv",
        "version": "4.0",
        "kind": "war",
    },
    "cow_intrastate_war": {
        "file": "Intra-StateWarData_v4.1.csv",
        "version": "5.1",
        "kind": "war",
    },
    "cow_extrastate_war": {
        "file": "Extra-StateWarData_v4.0.csv",
        "version": "4.0",
        "kind": "war",
    },
    "cow_nonstate_war": {
        "file": "Non-StateWarData_v4.0.csv",
        "version": "4.0",
        "kind": "war",
    },
    "cow_mid": {
        "file": "MID-5-Data-and-Supporting-Materials.zip",
        "member": "MIDB 5.0.csv",
        "version": "5.0",
        "kind": "mid",
    },
    "cow_nmc": {
        "file": "NMC_5_0.zip",
        "member": "NMC_5_0.csv",
        "version": "5.0",
        "kind": "nmc",
    },
}

COUNTRY_CODES_FILE = "COW-country-codes.csv"


def _log() -> logging.Logger:
    logger = logging.getLogger("cow")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def _clean(text: str | None) -> str:
    return (text or "").strip()


def _int(value: str | None) -> int | None:
    try:
        return int(float(_clean(value)))
    except (TypeError, ValueError):
        return None


def iso_date(year: str | None, month: str | None, day: str | None) -> str | None:
    """Build a valid ISO date, or None. COW uses -8/-9 style missing codes."""
    y, m, d = _int(year), _int(month), _int(day)
    if not y or y < 1000 or y > 2100:
        return None
    m = m if m and 1 <= m <= 12 else 1
    d = d if d and 1 <= d <= 31 else 1
    try:
        return datetime(y, m, d).strftime("%Y-%m-%d")
    except ValueError:
        return None


def rows_from_text(text: str) -> Iterator[dict[str, str]]:
    """Parse a COW CSV, tolerating \\r line endings and padded headers."""
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    reader = csv.DictReader(io.StringIO(normalised))
    reader.fieldnames = [_clean(name) for name in (reader.fieldnames or [])]
    for row in reader:
        yield {_clean(k): v for k, v in row.items() if k is not None}


def load_country_codes(text: str) -> dict[str, str]:
    """Map COW numeric code to state name; later rows do not overwrite earlier ones."""
    mapping: dict[str, str] = {}
    for row in rows_from_text(text):
        code = _clean(row.get("CCode"))
        name = _clean(row.get("StateNme"))
        if code and name and code not in mapping:
            mapping[code] = name
    return mapping


def _rights(dataset_version: str) -> dict[str, Any]:
    return {
        "licence_name": "COW-TERMS-OF-USE",
        "licence_url": "https://correlatesofwar.org/faq/",
        "training_allowed": True,
        "redistribution_allowed": True,
        "attribution_text": ATTRIBUTION,
        "status": "approved",
        "reviewer": "resource-level review",
        "reviewed_at": "2026-12-11",
    }


def _record(
    source_id: str,
    record_id: str,
    source_record_id: str,
    claim: str,
    event_date: str | None,
    country: str | None,
    retrieved_at: str,
    dataset_version: str,
) -> dict[str, Any]:
    return {
        "record_id": record_id,
        "source_id": source_id,
        "source_record_id": source_record_id,
        "publisher": "The Correlates of War Project",
        "source_url": "https://correlatesofwar.org/data-sets/",
        "document_type": "dataset_row",
        "event_date": event_date,
        "publication_date": None,
        "retrieved_at": retrieved_at,
        "corrected_at": None,
        "geography": {
            "country": country,
            "admin_region": None,
            "precision": "country" if country else "unknown",
        },
        "claims": [{"claim": claim, "epistemic_status": "source_reported", "supporting_source_ids": []}],
        "rights": _rights(dataset_version),
        "content_text": None,
        "content_sha256": None,
        "dataset_version": dataset_version,
    }


def war_records(
    rows: list[dict[str, str]],
    source_id: str,
    dataset_version: str,
    codes: dict[str, str],
    retrieved_at: str,
) -> Iterator[dict[str, Any]]:
    for row in rows:
        war_num = _clean(row.get("WarNum"))
        if not war_num:
            continue
        name = _clean(row.get("WarName")) or "unnamed war"
        war_type = _clean(row.get("WarType"))
        side_a = _clean(row.get("SideA") or row.get("SideA1") or row.get("StateName"))
        side_b = _clean(row.get("SideB") or row.get("SideB1"))
        # The state columns are unambiguous COW country codes. WhereFought is NOT:
        # it holds region codes in this file (1, 2, 4, 6, 7 ...), so mapping it as a
        # country would label a European war as the United States.
        state_code = (
            _clean(row.get("ccode"))
            or _clean(row.get("CcodeA"))
            or _clean(row.get("ccode1"))
            or _clean(row.get("CcodeB"))
            or _clean(row.get("ccode2"))
        )
        country = codes.get(state_code) if state_code else None
        if country is None:
            # Non-state wars carry no state column; derive only when the value is a
            # real country code, never a region code.
            where = _clean(row.get("WhereFought"))
            country = codes.get(where) if where in codes else None
        start = iso_date(
            row.get("StartYear1") or row.get("StartYear"),
            row.get("StartMonth1") or row.get("StartMonth"),
            row.get("StartDay1") or row.get("StartDay"),
        )
        end = iso_date(
            row.get("EndYear1") or row.get("EndYear"),
            row.get("EndMonth1") or row.get("EndMonth"),
            row.get("EndDay1") or row.get("EndDay"),
        )
        deaths = (
            row.get("BatDeath")
            or row.get("TotalCombatDeaths")
            or row.get("SideADeaths")
            or ""
        )
        outcome = _clean(row.get("Outcome"))
        claim = f"COW records war type {war_type or 'unknown'} '{name}'"
        if side_a or side_b:
            claim += f" between {side_a or 'unknown side'} and {side_b or 'unspecified side'}"
        if start:
            claim += f" starting {start}"
        if end:
            claim += f" ending {end}"
        if country:
            claim += f", involving {country}"
        if deaths:
            claim += f", battle deaths {deaths}"
        if outcome:
            claim += f", outcome {outcome}"
        claim += "."
        # A war has one row per participant, and a state can appear on either side,
        # so the key needs the state code and the side.
        side = _clean(row.get("Side") or row.get("sidea"))
        key = f"{war_num}-{state_code}" if state_code else war_num
        if side:
            key = f"{key}-{side}"
        yield _record(
            source_id,
            f"{source_id}-{key}",
            key,
            claim,
            start,
            country,
            retrieved_at,
            dataset_version,
        )


def mid_records(
    rows: list[dict[str, str]],
    source_id: str,
    dataset_version: str,
    codes: dict[str, str],
    retrieved_at: str,
) -> Iterator[dict[str, Any]]:
    for index, row in enumerate(rows):
        dispnum = _clean(row.get("dispnum"))
        if not dispnum:
            continue
        ccode = _clean(row.get("ccode"))
        country = codes.get(ccode)
        start = iso_date(row.get("styear"), row.get("stmon"), row.get("stday"))
        end = iso_date(row.get("endyear"), row.get("endmon"), row.get("endday"))
        hostlev = _clean(row.get("hostlev"))
        fatality = _clean(row.get("fatality"))
        sidea = _clean(row.get("sidea"))
        claim = f"COW militarized interstate dispute {dispnum}"
        if country:
            claim += f" involving {country}"
        if sidea:
            claim += f" on side {sidea}"
        if start:
            claim += f", starting {start}"
        if end:
            claim += f", ending {end}"
        if hostlev:
            claim += f", hostility level {hostlev}"
        if fatality:
            claim += f", fatality level {fatality}"
        claim += "."
        yield _record(
            source_id,
            f"{source_id}-{dispnum}-{ccode or index}",
            f"{dispnum}:{ccode or index}",
            claim,
            start,
            country,
            retrieved_at,
            dataset_version,
        )


def nmc_records(
    rows: list[dict[str, str]],
    source_id: str,
    dataset_version: str,
    codes: dict[str, str],
    retrieved_at: str,
) -> Iterator[dict[str, Any]]:
    for row in rows:
        ccode = _clean(row.get("ccode"))
        year = _clean(row.get("year"))
        if not ccode or not year:
            continue
        country = codes.get(ccode) or _clean(row.get("stateabb"))
        parts = []
        for label, key in (
            ("military expenditure", "milex"),
            ("military personnel", "milper"),
            ("iron and steel production", "irst"),
            ("energy consumption", "pec"),
            ("total population", "tpop"),
            ("urban population", "upop"),
            ("composite capability index", "cinc"),
        ):
            value = _clean(row.get(key))
            if value:
                parts.append(f"{label} {value}")
        claim = f"COW national material capabilities for {country or ccode} in {year}"
        claim += f": {', '.join(parts)}." if parts else "."
        yield _record(
            source_id,
            f"{source_id}-{ccode}-{year}",
            f"{ccode}:{year}",
            claim,
            iso_date(year, None, None),
            country,
            retrieved_at,
            dataset_version,
        )


def download(name: str, out_dir: Path, dataset: dict[str, Any], retries: int = 3) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / dataset["file"]
    if target.exists() and target.stat().st_size > 0:
        return target
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(BASE + dataset["file"], headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = response.read()
            if not payload:
                raise ValueError("empty download")
            target.write_bytes(payload)
            return target
        except Exception as exc:  # noqa: BLE001
            if attempt == retries:
                raise RuntimeError(f"download failed for {dataset['file']}") from exc
            time.sleep(2**attempt)
    return target


def dataset_text(archive: Path, dataset: dict[str, Any]) -> str:
    if "member" in dataset and archive.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive) as bundle:
            return bundle.read(dataset["member"]).decode("utf-8", errors="replace")
    return archive.read_text(encoding="utf-8", errors="replace")


def run(workdir: Path, names: list[str] | None = None) -> dict[str, Any]:
    raw_dir = workdir / "raw" / "cow"
    out_dir = workdir / "processed" / "cow"
    out_dir.mkdir(parents=True, exist_ok=True)

    codes_archive = raw_dir / COUNTRY_CODES_FILE
    if not codes_archive.exists():
        request = urllib.request.Request(BASE + COUNTRY_CODES_FILE, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response:
            codes_archive.parent.mkdir(parents=True, exist_ok=True)
            codes_archive.write_bytes(response.read())
    codes = load_country_codes(codes_archive.read_text(encoding="utf-8", errors="replace"))
    _log().info("loaded %d country codes", len(codes))

    retrieved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    results = []

    for name in names or list(DATASETS):
        dataset = DATASETS[name]
        archive = download(name, raw_dir, dataset)
        text = dataset_text(archive, dataset)
        rows = list(rows_from_text(text))
        builder = {"war": war_records, "mid": mid_records, "nmc": nmc_records}[dataset["kind"]]
        records = list(builder(rows, name, dataset["version"], codes, retrieved_at))

        target = out_dir / f"{name}.jsonl"
        tmp = target.with_suffix(f".jsonl.{os.getpid()}.tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, sort_keys=True) + "\n")
        os.replace(tmp, target)

        results.append(
            {
                "dataset": name,
                "version": dataset["version"],
                "file": dataset["file"],
                "rows_in": len(rows),
                "records": len(records),
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "bytes": target.stat().st_size,
            }
        )
        _log().info("%s rows=%d records=%d", name, len(rows), len(records))

    report = {
        "generated_at": retrieved_at,
        "datasets": results,
        "totals": {
            "rows_in": sum(r["rows_in"] for r in results),
            "records": sum(r["records"] for r in results),
        },
    }
    path = workdir / "cow-report.json"
    tmp = path.with_suffix(f".json.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Correlates of War collection")
    parser.add_argument("--workdir", default="data")
    parser.add_argument("--datasets", nargs="*", default=None)
    args = parser.parse_args()
    report = run(Path(args.workdir), args.datasets)
    print(json.dumps(report["totals"], indent=2))
    for item in report["datasets"]:
        print(f"{item['dataset']:<22} v{item['version']:<5} rows={item['rows_in']:<6} records={item['records']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
