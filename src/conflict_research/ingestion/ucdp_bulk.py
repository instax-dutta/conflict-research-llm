"""UCDP bulk collection and constraint-preserving processing.

Downloads UCDP's official CC BY 4.0 CSV releases and converts them into
evidence records that satisfy this repository's release constraints:
no coordinates, no precise locations, no third-party article text,
geography reduced to country or first-order admin region.

Licence: UCDP datasets are CC BY 4.0. Citation is required.
https://ucdp.uu.se/downloads/
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import os
import sys
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

PUBLISHER = "Uppsala Conflict Data Program (UCDP)"
LICENCE_NAME = "CC-BY-4.0"
LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
ATTRIBUTION = (
    "Uppsala Conflict Data Program (UCDP). Davies, Pettersson and Oberg, "
    "Organized violence 1989-2025, Journal of Peace Research, 2026. CC BY 4.0."
)
USER_AGENT = "conflict-research-llm/0.1 (provenance-tracked research collection)"

# Fields that must never survive into a release record.
DROP_FIELDS = frozenset(
    {
        "lat",
        "lon",
        "geom_wkt",
        "where_coordinates",
        "where_description",
        "adm_2",
        "priogrid_gid",
        "source_article",
        "source_office",
        "source_original",
        "source_headline",
        "source_date",
    }
)


@dataclass(frozen=True)
class Dataset:
    key: str
    version: str
    url: str
    kind: str  # "event" or "year"
    compressed: bool = True


REGISTRY: dict[str, Dataset] = {
    "ged": Dataset("ged", "26.1", "https://ucdp.uu.se/downloads/ged/ged261-csv.zip", "event"),
    "acd": Dataset(
        "acd", "26.1", "https://ucdp.uu.se/downloads/ucdpprio/ucdp-prio-acd-261-csv.zip", "year"
    ),
    "dyadic": Dataset(
        "dyadic", "26.1", "https://ucdp.uu.se/downloads/dyadic/ucdp-dyadic-261-csv.zip", "year"
    ),
    "onesided": Dataset(
        "onesided", "26.1", "https://ucdp.uu.se/downloads/nsos/ucdp-onesided-261-csv.zip", "year"
    ),
    "nonstate": Dataset(
        "nonstate", "26.1", "https://ucdp.uu.se/downloads/nsos/ucdp-nonstate-261-csv.zip", "year"
    ),
    "brd": Dataset(
        "brd", "26.1", "https://ucdp.uu.se/downloads/brd/ucdp-brd-dyadic-261-csv.zip", "year"
    ),
    "candidate": Dataset(
        "candidate",
        "26.0.10",
        "https://ucdp.uu.se/downloads/candidateged/GEDEvent_v26_0_10.csv",
        "event",
        compressed=False,
    ),
    "candidate_ytd": Dataset(
        "candidate_ytd",
        "26.01.26.09",
        "https://ucdp.uu.se/downloads/candidateged/GEDEvent_v26_01_26_09.csv",
        "event",
        compressed=False,
    ),
}


@dataclass
class Stats:
    dataset: str
    rows_in: int = 0
    records_out: int = 0
    duplicates: int = 0
    skipped_missing_id: int = 0
    invalid: int = 0
    errors: list[str] = field(default_factory=list)


def _log() -> logging.Logger:
    logger = logging.getLogger("ucdp")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(dataset: Dataset, dest_dir: Path, retries: int = 4) -> tuple[Path, dict[str, Any]]:
    """Resumable, verified download. Returns the file and its recorded manifest."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / Path(dataset.url).name
    manifest_path = dest_dir / f"{target.name}.json"

    if target.exists() and manifest_path.exists():
        try:
            prior = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            prior = {}
        if prior.get("sha256") and prior["sha256"] == sha256_file(target):
            _log().info("%s already present and verified", target.name)
            return target, prior

    part = target.with_suffix(target.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            _log().info("downloading %s (attempt %d)", dataset.url, attempt)
            request = urllib.request.Request(dataset.url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as response, part.open("wb") as handle:
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    handle.write(chunk)
            if part.stat().st_size == 0:
                raise ValueError("empty download")
            os.replace(part, target)
            break
        except Exception as exc:  # noqa: BLE001 - retry any transport failure
            if part.exists():
                part.unlink()
            if attempt == retries:
                raise RuntimeError(f"download failed for {dataset.url}") from exc
            time.sleep(2**attempt)

    manifest = {
        "dataset": dataset.key,
        "version": dataset.version,
        "url": dataset.url,
        "file": target.name,
        "bytes": target.stat().st_size,
        "sha256": sha256_file(target),
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_json_atomic(manifest_path, manifest)
    return target, manifest


def _write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class AlreadyRunning(RuntimeError):
    """Raised when another collection process holds the work directory lock."""


class workdir_lock:
    """Exclusive, non-blocking lock so two runs can never share a work directory."""

    def __init__(self, workdir: Path) -> None:
        self.path = Path(workdir) / ".collection.lock"
        self._handle = None

    def __enter__(self) -> "workdir_lock":
        import fcntl

        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("w", encoding="utf-8")
        try:
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self._handle.close()
            self._handle = None
            raise AlreadyRunning(f"another collection holds {self.path}") from exc
        self._handle.write(str(os.getpid()))
        self._handle.flush()
        return self

    def __exit__(self, *exc_info: object) -> None:
        import fcntl

        if self._handle is not None:
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
            self._handle.close()
            self._handle = None


def extract_csv(archive: Path, out_dir: Path) -> Path:
    if archive.suffix.lower() == ".csv":
        return archive
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        names = [n for n in bundle.namelist() if n.lower().endswith(".csv")]
        if not names:
            raise ValueError(f"no CSV inside {archive}")
        bundle.extractall(out_dir)
    return out_dir / names[0]


def _rights(reviewer: str, reviewed_at: str) -> dict[str, Any]:
    return {
        "licence_name": LICENCE_NAME,
        "licence_url": LICENCE_URL,
        "training_allowed": True,
        "redistribution_allowed": True,
        "attribution_text": ATTRIBUTION,
        "status": "approved",
        "reviewer": reviewer,
        "reviewed_at": reviewed_at,
    }


VIOLENCE = {"1": "state-based conflict", "2": "non-state conflict", "3": "one-sided violence"}


def _geo(row: dict[str, str]) -> dict[str, Any]:
    country = (row.get("country") or "").strip() or None
    adm1 = (row.get("adm_1") or "").strip() or None
    precision = "broad_admin_region" if adm1 else "country"
    return {"country": country, "admin_region": adm1, "precision": precision}


def _num(value: str | None) -> float | None:
    try:
        return float((value or "").strip())
    except ValueError:
        return None


def point_from_wkt(geom: str | None) -> tuple[float | None, float | None]:
    """Return (longitude, latitude) from a WKT POINT, or (None, None).

    GED 26.1 ships geom_wkt only; there are no lat/lon columns.
    """
    text = (geom or "").strip()
    if not text.upper().startswith("POINT"):
        return None, None
    inner = text[text.find("(") + 1 : text.rfind(")")] if "(" in text else ""
    parts = [p for p in inner.replace(",", " ").split() if p]
    if len(parts) < 2:
        return None, None
    return _num(parts[0]), _num(parts[1])


def _geo_full(row: dict[str, str]) -> dict[str, Any]:
    """Full-precision geography for the internal research store only."""
    geo = _geo(row)
    geom = (row.get("geom_wkt") or "").strip() or None
    lon, lat = point_from_wkt(geom)
    if lat is None:
        lat, lon = _num(row.get("lat")), _num(row.get("lon"))
    return {
        "country": geo["country"],
        "admin_region": geo["admin_region"],
        "admin_district": (row.get("adm_2") or "").strip() or None,
        "place_name": (row.get("where_coordinates") or "").strip() or None,
        "latitude": lat,
        "longitude": lon,
        "geom_wkt": geom,
        "priogrid_gid": (row.get("priogrid_gid") or "").strip() or None,
        "precision": "point" if lat is not None and lon is not None else geo["precision"],
    }


def ged_records(
    csv_path: Path,
    retrieved_at: str,
    reviewer: str,
    reviewed_at: str,
    max_rows: int | None = None,
    dataset: Dataset | None = None,
    full_geo: bool = False,
) -> Iterator[tuple[dict[str, Any], Stats]]:
    dataset = dataset or REGISTRY["ged"]
    stats = Stats(dataset.key)
    with csv_path.open(encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle):
            stats.rows_in += 1
            if max_rows and stats.records_out >= max_rows:
                break
            raw_id = (row.get("id") or "").strip()
            if not raw_id:
                stats.skipped_missing_id += 1
                continue
            geo = _geo_full(row) if full_geo else _geo(row)
            violence = VIOLENCE.get((row.get("type_of_violence") or "").strip(), "organized violence")
            side_a = (row.get("side_a") or "unknown actor").strip()
            side_b = (row.get("side_b") or "unknown actor").strip()
            best = (row.get("best") or "0").strip()
            low = (row.get("low") or "0").strip()
            high = (row.get("high") or "0").strip()
            date_start = (row.get("date_start") or "").strip() or None
            if date_start:
                # UCDP writes "YYYY-MM-DD 00:00:00.000"; the schema declares format: date.
                date_start = date_start.split(" ")[0].split("T")[0] or None
            claim = (
                f"UCDP records {violence} in {geo['country'] or 'an unspecified country'} "
                f"on {date_start or 'an unspecified date'} between {side_a} and {side_b}, "
                f"with a best fatality estimate of {best} (low {low}, high {high})."
            )
            record = {
                "record_id": f"ucdp-{dataset.key}-{raw_id}",
                "source_id": f"ucdp_{dataset.key}",
                "source_record_id": raw_id,
                "publisher": PUBLISHER,
                "source_url": "https://ucdp.uu.se/downloads/",
                "document_type": "structured_event",
                "event_date": date_start,
                "publication_date": None,
                "retrieved_at": retrieved_at,
                "corrected_at": None,
                "geography": geo,
                "claims": [{"claim": claim, "epistemic_status": "source_reported", "supporting_source_ids": []}],
                "rights": _rights(reviewer, reviewed_at),
                "content_text": None,
                "content_sha256": None,
                "dataset_version": dataset.version,
            }
            if full_geo:
                record["internal_only"] = True
                record["release_eligible"] = False
            stats.records_out += 1
            yield record, stats


def year_records(
    csv_path: Path,
    dataset: Dataset,
    retrieved_at: str,
    reviewer: str,
    reviewed_at: str,
    max_rows: int | None = None,
    full_geo: bool = False,
) -> Iterator[tuple[dict[str, Any], Stats]]:
    stats = Stats(dataset.key)
    with csv_path.open(encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle):
            stats.rows_in += 1
            if max_rows and stats.records_out >= max_rows:
                break
            raw_id = (
                row.get("dyad_id")
                or row.get("conflict_id")
                or row.get("id")
                or row.get("actor_id")
                or ""
            ).strip()
            year = (row.get("year") or "").strip()
            if not raw_id or not year:
                stats.skipped_missing_id += 1
                continue
            country = (row.get("location") or row.get("country") or "").strip() or None
            region = (row.get("region") or "").strip() or None
            intensity = (row.get("intensity_level") or "").strip()
            deaths = (row.get("bd_best") or row.get("deaths_best") or "").strip()
            claim = f"UCDP {dataset.key} records a conflict-year for {country or 'an unspecified location'} in {year}"
            if intensity:
                claim += f" at intensity level {intensity}"
            if deaths:
                claim += f" with a best battle-death estimate of {deaths}"
            claim += f" (dataset {dataset.key} v{dataset.version})."
            record = {
                "record_id": f"ucdp-{dataset.key}-{raw_id}-{year}",
                "source_id": f"ucdp_{dataset.key}",
                "source_record_id": f"{raw_id}:{year}",
                "publisher": PUBLISHER,
                "source_url": "https://ucdp.uu.se/downloads/",
                "document_type": "dataset_row",
                "event_date": None,
                "publication_date": None,
                "retrieved_at": retrieved_at,
                "corrected_at": None,
                "geography": {
                    "country": country,
                    "admin_region": None,
                    "precision": "country" if country else "unknown",
                },
                "claims": [{"claim": claim, "epistemic_status": "source_reported", "supporting_source_ids": []}],
                "rights": _rights(reviewer, reviewed_at),
                "content_text": None,
                "content_sha256": None,
                "dataset_version": dataset.version,
            }
            if full_geo:
                record["internal_only"] = True
                record["release_eligible"] = False
            stats.records_out += 1
            yield record, stats


def process(
    dataset: Dataset,
    csv_path: Path,
    out_dir: Path,
    retrieved_at: str,
    reviewer: str,
    reviewed_at: str,
    max_rows: int | None = None,
    schema_path: Path | None = None,
    full_geo: bool = False,
) -> dict[str, Any]:
    """Stream records to JSONL with dedupe and per-record validation.

    full_geo writes the internal research store: coordinates and precise places
    are kept, the record is marked internal_only, and it is validated against the
    internal schema instead of the release shape check.
    """
    from conflict_research.validation import validate_record_shape

    validator = None
    if schema_path and schema_path.exists():
        import jsonschema

        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(
            schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
        )

    if full_geo:
        out_dir = out_dir.parent / f"{out_dir.name}-internal"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{dataset.key}-{dataset.version}.jsonl"
    tmp = target.with_suffix(f".jsonl.{os.getpid()}.tmp")

    seen: set[str] = set()
    stats = Stats(dataset.key)
    source = (
        ged_records(csv_path, retrieved_at, reviewer, reviewed_at, max_rows, dataset, full_geo)
        if dataset.kind == "event"
        else year_records(csv_path, dataset, retrieved_at, reviewer, reviewed_at, max_rows, full_geo)
    )
    with tmp.open("w", encoding="utf-8") as handle:
        for record, stats in source:
            if record["record_id"] in seen:
                stats.duplicates += 1
                continue
            seen.add(record["record_id"])
            problems = [] if full_geo else validate_record_shape(record)
            if validator is not None:
                problems += [f"schema: {e.message}" for e in validator.iter_errors(record)]
            if problems:
                stats.invalid += 1
                if len(stats.errors) < 10:
                    stats.errors.append(f"{record['record_id']}: {'; '.join(problems[:3])}")
                continue
            handle.write(json.dumps(record, sort_keys=True) + "\n")
    os.replace(tmp, target)

    return {
        "dataset": dataset.key,
        "version": dataset.version,
        "csv": str(csv_path),
        "output": str(target),
        "rows_in": stats.rows_in,
        "records_out": stats.records_out - stats.invalid - stats.duplicates,
        "duplicates": stats.duplicates,
        "skipped_missing_id": stats.skipped_missing_id,
        "invalid": stats.invalid,
        "errors": stats.errors,
        "sha256": sha256_file(target),
        "bytes": target.stat().st_size,
        "retrieved_at": retrieved_at,
        "rights": LICENCE_NAME,
    }


def run_collection(
    workdir: Path,
    datasets: Iterable[str] | None = None,
    reviewer: str = "resource-level review",
    reviewed_at: str = "2026-12-10",
    max_rows: int | None = None,
    keep_raw: bool = True,
    geo_precision: str = "aggregate",
) -> dict[str, Any]:
    keys = list(datasets) if datasets else list(REGISTRY)
    unknown = [k for k in keys if k not in REGISTRY]
    if unknown:
        raise ValueError(f"unknown datasets: {unknown}")

    if geo_precision not in {"aggregate", "full"}:
        raise ValueError(f"geo_precision must be 'aggregate' or 'full', got {geo_precision!r}")

    retrieved_at = datetime.now(timezone.utc).isoformat()
    raw_dir = workdir / "raw"
    out_dir = workdir / "processed"
    full_geo = geo_precision == "full"
    schema_path = Path(
        "schemas/internal-event-record.schema.json"
        if full_geo
        else "schemas/evidence-record.schema.json"
    )

    results = []
    with workdir_lock(workdir):
        for key in keys:
            dataset = REGISTRY[key]
            archive, raw_meta = download(dataset, raw_dir / key)
            csv_path = extract_csv(archive, raw_dir / key / "extracted")
            # Record records carry the snapshot's retrieval time, not the processing time,
            # so reprocessing an unchanged archive is byte-stable.
            results.append(
                process(
                    dataset,
                    csv_path,
                    out_dir,
                    raw_meta.get("retrieved_at", retrieved_at),
                    reviewer,
                    reviewed_at,
                    max_rows,
                    schema_path,
                    full_geo,
                )
            )

        report = {
            "generated_at": retrieved_at,
            "workdir": str(workdir),
            "geo_precision": geo_precision,
            "datasets": results,
            "totals": {
                "rows_in": sum(r["rows_in"] for r in results),
                "records_out": sum(r["records_out"] for r in results),
                "invalid": sum(r["invalid"] for r in results),
                "duplicates": sum(r["duplicates"] for r in results),
            },
        }
        report_name = "collection-report.json" if not full_geo else "collection-report-internal.json"
        _write_json_atomic(workdir / report_name, report)
    if not keep_raw:
        _log().info("raw retained at %s", raw_dir)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="UCDP bulk collection and processing")
    parser.add_argument("--workdir", default="data/ucdp")
    parser.add_argument("--datasets", nargs="*", default=None)
    parser.add_argument("--reviewer", default="resource-level review")
    parser.add_argument("--reviewed-at", default="2026-12-10")
    parser.add_argument("--max-rows", type=int, default=None)
    parser.add_argument(
        "--geo-precision",
        choices=["aggregate", "full"],
        default="aggregate",
        help="aggregate: release-safe geography. full: internal research store with coordinates.",
    )
    args = parser.parse_args()

    report = run_collection(
        Path(args.workdir),
        datasets=args.datasets,
        reviewer=args.reviewer,
        reviewed_at=args.reviewed_at,
        max_rows=args.max_rows,
        geo_precision=args.geo_precision,
    )
    print(json.dumps({"geo_precision": report["geo_precision"], **report["totals"]}, indent=2))
    for item in report["datasets"]:
        print(
            f"{item['dataset']:<9} v{item['version']:<5} rows={item['rows_in']:<8} "
            f"records={item['records_out']:<8} invalid={item['invalid']:<4} "
            f"dupes={item['duplicates']}"
        )
    failed = [d for d in report["datasets"] if d["invalid"]]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
