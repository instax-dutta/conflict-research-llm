"""HDX collection for permissively licensed India datasets.

HDX is approved per dataset, not in bulk: the CKAN `license_id` field decides.
Only datasets whose licence is in APPROVED_LICENCES are downloaded, and the
decision for every dataset seen is recorded in the run report so the licence
register can be updated from evidence.

Coordinates are never carried into release records.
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
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

API = "https://data.humdata.org/api/3/action/package_search"
USER_AGENT = "conflict-research-llm/0.1 (provenance-tracked research collection)"

APPROVED_LICENCES = {"cc-by", "cc-by-sa", "cc-by-igo"}

LICENCE_URLS = {
    "cc-by": "https://creativecommons.org/licenses/by/4.0/",
    "cc-by-sa": "https://creativecommons.org/licenses/by-sa/4.0/",
    "cc-by-igo": "https://creativecommons.org/licenses/by/4.0/",
}

# HDX datasets that duplicate a source already held in its authoritative form.
EXCLUDED_DATASETS = {
    "ucdp-data-for-india": "mirrors UCDP GED, already collected as the authoritative release",
}

# Any HDX export of UCDP is a mirror of the authoritative release.
EXCLUDED_NAME_PATTERNS = ("ucdp-data-for-",)

# A country match alone is not enough: HDX also carries World Bank, UNESCO and
# food-price tables for the same countries. Records must concern conflict or
# displacement to belong in this corpus.
RELEVANT_TOPICS = (
    "conflict",
    "displacement",
    "displaced",
    "refugee",
    "idp",
    "violence",
    "humanitarian",
    "asylum",
    "casualt",
    "security incident",
    "attack",
)


def is_relevant_topic(title: str) -> bool:
    lowered = (title or "").lower()
    return any(topic in lowered for topic in RELEVANT_TOPICS)


def is_excluded_name(name: str) -> bool:
    return any(name.startswith(pattern) for pattern in EXCLUDED_NAME_PATTERNS)

# Recognised column names, lowest index wins.
DATE_FIELDS = (
    "event_date",
    "date_start",
    "date",
    "start_date",
    "month",
    "reference_period_start",
    "date_end",
    "year",
)
TYPE_FIELDS = ("sub_event_type", "event_type", "event", "displacement_type", "type")
REGION_FIELDS = ("admin1", "admin_1", "province", "state", "region")
COUNTRY_FIELDS = ("country", "country_name", "admin0")

# Macro-regions are not administrative areas.
MACRO_REGIONS = {
    "asia", "africa", "europe", "americas", "oceania", "global",
    "middle east", "south asia", "east asia", "central asia", "southeast asia",
    "south-east asia", "western asia", "sub-saharan africa", "north africa",
    "latin america", "caribbean", "north america", "world",
}


def iso_date(value: str | None) -> str | None:
    """Keep only YYYY-MM-DD dates; HDX mixes years, months and timestamps."""
    if not value:
        return None
    text = str(value).strip()[:10]
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return text
    return None


def clean_region(value: str | None) -> str | None:
    if not value:
        return None
    return None if value.strip().lower() in MACRO_REGIONS else value.strip()


def _log() -> logging.Logger:
    logger = logging.getLogger("hdx_bulk")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def search(query: str, rows: int = 50) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({"q": query, "rows": rows})
    request = urllib.request.Request(f"{API}?{params}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if not payload.get("success"):
        raise RuntimeError("HDX package_search failed")
    return payload["result"]["results"]


def csv_resources(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for resource in dataset.get("resources") or []:
        if (resource.get("format") or "").upper() == "CSV" and resource.get("url"):
            out.append(resource)
    return out


def default_country(title: str) -> str | None:
    """HDX titles are usually "Country - Topic"; use that as the country fallback."""
    if " - " in title:
        head = title.split(" - ", 1)[0].strip()
        if head and len(head) < 40:
            return head
    return None


def has_usable_columns(fieldnames: list[str] | None) -> bool:
    """A table without a date or a type column cannot become a meaningful record."""
    lowered = {f.lower().strip() for f in (fieldnames or []) if f}
    return bool(lowered & set(DATE_FIELDS)) or bool(lowered & set(TYPE_FIELDS))


def _first(row: dict[str, str], names: tuple[str, ...]) -> str | None:
    lowered = {k.lower().strip(): v for k, v in row.items() if k}
    for name in names:
        value = (lowered.get(name) or "").strip()
        if value:
            return value
    return None


def fetch_text(url: str, timeout: int = 120) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def records_from_csv(
    text: str,
    dataset: dict[str, Any],
    resource: dict[str, Any],
    max_rows: int = 20000,
) -> Iterator[dict[str, Any]]:
    licence_id = dataset.get("license_id") or ""
    title = dataset.get("title") or dataset.get("name") or "HDX dataset"
    org = (dataset.get("organization") or {}).get("title") or "HDX publisher"
    retrieved = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    version = f"{dataset.get('name', 'dataset')}@{resource.get('name', 'resource')}"

    reader = csv.DictReader(io.StringIO(text))
    fallback_country = default_country(title)
    for index, row in enumerate(reader):
        if index >= max_rows:
            break
        date = iso_date(_first(row, DATE_FIELDS))
        event_type = _first(row, TYPE_FIELDS) or "an event"
        region = clean_region(_first(row, REGION_FIELDS))
        country = _first(row, COUNTRY_FIELDS) or fallback_country
        claim = (
            f"HDX dataset '{title}' published by {org} records {event_type} in "
            f"{region + ', ' if region else ''}{country} on {date or 'an unspecified date'}."
        )
        digest = hashlib.sha256(
            f"{version}|{index}|{claim}".encode("utf-8")
        ).hexdigest()
        yield {
            "record_id": f"hdx-{hashlib.sha256(version.encode()).hexdigest()[:10]}-{index}",
            "source_id": "hdx",
            "source_record_id": f"{version}#{index}",
            "publisher": org,
            "source_url": dataset.get("url"),
            "document_type": "dataset_row",
            "event_date": date,
            "publication_date": None,
            "retrieved_at": retrieved,
            "corrected_at": None,
            "geography": {
                "country": country,
                "admin_region": region,
                "precision": "broad_admin_region" if region else "country",
            },
            "claims": [
                {"claim": claim, "epistemic_status": "source_reported", "supporting_source_ids": []}
            ],
            "rights": {
                "licence_name": licence_id,
                "licence_url": LICENCE_URLS.get(licence_id),
                "training_allowed": True,
                "redistribution_allowed": True,
                "attribution_text": f"{title}, {org}, {licence_id}, via HDX",
                "status": "approved",
                "reviewer": "per-dataset CKAN license_id",
                "reviewed_at": "2026-12-11",
            },
            "content_text": None,
            "content_sha256": digest,
            "dataset_version": version,
        }


# India's strategic neighbourhood, per docs/research-plan.md.
DEFAULT_COUNTRY_PREFIXES = (
    "India",
    "Pakistan",
    "Afghanistan",
    "Bangladesh",
    "Sri Lanka",
    "Nepal",
    "Bhutan",
    "Maldives",
    "Myanmar",
)


def matches_prefix(title: str, prefixes: tuple[str, ...] | None) -> bool:
    if not prefixes:
        return True
    lowered = (title or "").lower()
    return any(lowered.startswith(prefix.lower()) for prefix in prefixes)


def run(
    workdir: Path,
    queries: list[str],
    max_rows: int = 20000,
    country_prefixes: tuple[str, ...] | None = DEFAULT_COUNTRY_PREFIXES,
) -> dict[str, Any]:
    raw_dir = workdir / "raw" / "hdx"
    out_dir = workdir / "processed" / "hdx"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    seen: set[str] = set()
    decisions: list[dict[str, Any]] = []
    records: dict[str, dict[str, Any]] = {}

    for query in queries:
        try:
            found = search(query)
        except Exception as exc:  # noqa: BLE001
            _log().warning("search failed for %r: %s", query, exc)
            continue
        _log().info("%r -> %d datasets", query, len(found))
        for dataset in found:
            name = dataset.get("name") or ""
            if not name or name in seen:
                continue
            seen.add(name)
            licence = dataset.get("license_id") or ""
            approved = licence in APPROVED_LICENCES
            decisions.append(
                {
                    "name": name,
                    "title": dataset.get("title"),
                    "license_id": licence,
                    "approved": approved,
                    "resources": len(dataset.get("resources") or []),
                }
            )
            if not approved:
                continue
            if is_excluded_name(name):
                decisions[-1]["skip_reason"] = "mirror of an authoritative release already held"
                _log().info("skipping %s: UCDP mirror", name)
                continue
            if name in EXCLUDED_DATASETS:
                decisions[-1]["skip_reason"] = f"duplicate: {EXCLUDED_DATASETS[name]}"
                _log().info("skipping %s: %s", name, EXCLUDED_DATASETS[name])
                continue
            if not matches_prefix(dataset.get("title") or "", country_prefixes):
                decisions[-1]["skip_reason"] = "outside country scope"
                continue
            if not is_relevant_topic(dataset.get("title") or ""):
                decisions[-1]["skip_reason"] = "not conflict or displacement data"
                continue
            for resource in csv_resources(dataset):
                try:
                    text = fetch_text(resource["url"])
                except Exception as exc:  # noqa: BLE001
                    _log().warning("resource failed %s: %s", resource.get("url"), exc)
                    continue
                header = next(csv.reader(io.StringIO(text)), None)
                if not has_usable_columns(header):
                    decisions[-1]["skip_reason"] = "no date or type column"
                    _log().info("skipping %s: no usable columns", name)
                    continue
                raw_path = raw_dir / f"{name}-{resource.get('name', 'r')}.csv"
                raw_path.write_text(text, encoding="utf-8")
                for record in records_from_csv(text, dataset, resource, max_rows):
                    records.setdefault(record["record_id"], record)
                _log().info("collected %s (%d rows in file)", name, text.count("\n"))

    target = out_dir / "hdx.jsonl"
    tmp = target.with_suffix(f".jsonl.{os.getpid()}.tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        for key in sorted(records):
            handle.write(json.dumps(records[key], sort_keys=True) + "\n")
    os.replace(tmp, target)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "queries": queries,
        "country_prefixes": list(country_prefixes) if country_prefixes else [],
        "datasets_seen": len(decisions),
        "datasets_approved": sum(1 for d in decisions if d["approved"]),
        "datasets_collected": sum(1 for d in decisions if not d.get("skip_reason")),
        "records": len(records),
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "decisions": decisions,
    }
    report_path = workdir / "hdx-report.json"
    tmp_report = report_path.with_suffix(f".json.{os.getpid()}.tmp")
    tmp_report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_report, report_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="HDX collection for approved licences")
    parser.add_argument("--workdir", default="data")
    parser.add_argument("--max-rows", type=int, default=20000)
    parser.add_argument(
        "--country-prefix",
        nargs="*",
        default=list(DEFAULT_COUNTRY_PREFIXES),
        help="collect datasets whose title starts with any of these; empty disables the filter",
    )
    parser.add_argument(
        "--query",
        action="append",
        default=None,
        help="repeatable; defaults to the India conflict, displacement and humanitarian set",
    )
    args = parser.parse_args()
    queries = args.query or [
        "india conflict events",
        "india displacement",
        "india humanitarian",
        "india security incident",
        "pakistan conflict",
        "afghanistan conflict",
        "bangladesh displacement",
        "sri lanka conflict",
        "nepal displacement",
        "myanmar displacement",
    ]
    prefixes = tuple(args.country_prefix) if args.country_prefix else None
    report = run(Path(args.workdir), queries, args.max_rows, prefixes)
    print(
        json.dumps(
            {
                "datasets_seen": report["datasets_seen"],
                "datasets_approved": report["datasets_approved"],
                "records": report["records"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
