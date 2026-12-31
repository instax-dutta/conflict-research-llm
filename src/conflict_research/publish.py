"""Publish the corpus to Hugging Face, and verify what actually landed.

Public repo: the release-safe corpus, CC BY-SA 4.0, no coordinates.
Private repo: the internal full-precision store, coordinates included.

Verification reads the remote card data back, because a correct local file
proves nothing about what is served.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PUBLIC_REPO = "saidutta69/global-conflict-provenance-corpus"
PRIVATE_REPO = os.environ.get("HF_PRIVATE_ARCHIVE_REPO", "REPLACE_WITH_PRIVATE_ARCHIVE_REPO")

PRIVATE_CARD = """---
license: cc-by-sa-4.0
private: true
pretty_name: Private Research Archive
tags:
  - conflict
  - geospatial
  - internal-only
---

# Private Research Archive

The internal, full-precision half of the corpus. **Private on purpose.**

> **Priorities:** Precision > Privacy > Convenience

## What this is

UCDP events with exact latitude and longitude parsed from `geom_wkt`, first- and
second-order administrative units, place names and PRIO grid cells.

Every record carries `internal_only: true` and `release_eligible: false`.

## Why it is separate

The public corpus (`saidutta69/global-conflict-provenance-corpus`) deliberately carries country
and first-order region only. Precise coordinates are useful for spatial research
and are kept here rather than dropped, out of the public release.

## Licence

The underlying UCDP data is CC BY 4.0 and may be redistributed with citation.
See `ATTRIBUTION.md`. This repository is private, but the same attribution
obligations apply to any further sharing.
"""


def publish_public(api, staging: Path, dry_run: bool) -> dict:
    files = {
        "corpus.jsonl.gz": staging / "corpus.jsonl.gz",
        "README.md": staging / "README.md",
        "LICENSE": staging / "LICENSE",
        "ATTRIBUTION.md": staging / "ATTRIBUTION.md",
        "CITATION.cff": staging / "CITATION.cff",
        "geo/countries.csv": staging / "geo" / "countries.csv",
        "geo/admin_regions.csv": staging / "geo" / "admin_regions.csv",
        "geo/coverage.json": staging / "geo" / "coverage.json",
    }
    missing = [name for name, path in files.items() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"missing release files: {missing}")

    if not dry_run:
        api.create_repo(repo_id=PUBLIC_REPO, repo_type="dataset", private=False, exist_ok=True)
        for name, path in files.items():
            api.upload_file(
                path_or_fileobj=str(path),
                path_in_repo=name,
                repo_id=PUBLIC_REPO,
                repo_type="dataset",
                commit_message=f"Add {name}",
            )
    return {"repo": PUBLIC_REPO, "files": list(files), "dry_run": dry_run}


def publish_private(api, staging: Path, dry_run: bool) -> dict:
    card = staging / "PRIVATE_README.md"
    card.write_text(PRIVATE_CARD, encoding="utf-8")
    files = {
        "ucdp-internal.jsonl.gz": staging / "internal.jsonl.gz",
        "README.md": card,
        "ATTRIBUTION.md": staging / "ATTRIBUTION.md",
    }
    if not dry_run:
        api.create_repo(repo_id=PRIVATE_REPO, repo_type="dataset", private=True, exist_ok=True)
        for name, path in files.items():
            api.upload_file(
                path_or_fileobj=str(path),
                path_in_repo=name,
                repo_id=PRIVATE_REPO,
                repo_type="dataset",
                commit_message=f"Add {name}",
            )
    return {"repo": PRIVATE_REPO, "files": list(files), "dry_run": dry_run}


def verify(api) -> dict:
    out = {}
    for repo in (PUBLIC_REPO, PRIVATE_REPO):
        info = api.repo_info(repo_id=repo, repo_type="dataset")
        card = info.cardData or {}
        files = api.list_repo_files(repo_id=repo, repo_type="dataset")
        out[repo] = {
            "private": info.private,
            "card_license": card.get("license"),
            "files": sorted(files),
            "size_bytes": sum(
                f.size for f in api.list_repo_tree(repo_id=repo, repo_type="dataset") if hasattr(f, "size")
            ),
        }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish and verify the corpus release")
    parser.add_argument("--staging", default="/tmp/hf")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    from huggingface_hub import HfApi

    api = HfApi()
    who = api.whoami().get("name")
    print(f"authenticated as {who}")

    staging = Path(args.staging)
    public = publish_public(api, staging, args.dry_run)
    private = publish_private(api, staging, args.dry_run)
    print(json.dumps({"public": public, "private": private}, indent=2))

    if args.dry_run:
        return 0

    report = verify(api)
    print(json.dumps(report, indent=2))
    Path("/tmp/hf/verify.json").write_text(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
