"""Fail-closed gathering pipeline: gate -> adapter -> local raw snapshot and provenance."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from conflict_research.ingestion import gdelt, govinfo, hdx, ucdp, unhcr

ADAPTERS: dict[str, Callable[..., Any]] = {
    "ucdp": ucdp.validate_download,
    "cow": ucdp.validate_download,
    "gdelt": gdelt.fetch_text_manifest,
    "hdx": hdx.search_catalogue,
    "unhcr": unhcr.get_json,
    "govinfo": govinfo.search_collections,
}


def load_config(path: str | Path) -> dict:
    import yaml

    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def gather(
    source_id: str,
    config: dict,
    params: dict | None = None,
    out_dir: str | Path = "data/raw",
) -> Path:
    source = (config.get("sources") or {}).get(source_id)
    if source is None:
        raise ValueError(f"unknown source: {source_id}")
    if not source.get("enabled", False):
        raise PermissionError(f"{source_id} is disabled")
    if source.get("rights_status") != "approved":
        raise PermissionError(f"{source_id} rights status {source.get('rights_status')!r} is not approved")

    adapter = ADAPTERS.get(source_id)
    if adapter is None:
        raise ValueError(f"no adapter for {source_id}")

    payload = adapter(**(params or {}))
    text = payload if isinstance(payload, str) else json.dumps(payload, default=str, sort_keys=True)

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    out = target / f"{source_id}-{stamp}.txt"
    out.write_text(text, encoding="utf-8")

    entry = {
        "record_id": f"{source_id}-{stamp}",
        "source_id": source_id,
        "retrieved_at": now.isoformat(),
        "rights_status": source["rights_status"],
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "path": str(out),
    }
    with (target / "provenance.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Rights-gated source gathering")
    parser.add_argument("--config", default="configs/sources.yaml")
    parser.add_argument("--source", required=True)
    parser.add_argument("--params", default="{}")
    parser.add_argument("--out-dir", default="data/raw")
    args = parser.parse_args()
    out = gather(args.source, load_config(args.config), json.loads(args.params), args.out_dir)
    print(f"Gathered {args.source}: {out}")


if __name__ == "__main__":
    main()
