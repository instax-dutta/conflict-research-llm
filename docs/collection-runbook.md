# Collection runbook

## Purpose

Production procedure for collecting and processing the corpus. Collection runs on the collection server, never on the laptop. Every run is rights-gated, resumable and leaves a verifiable trail.

## Isolation rules

- Work only inside `~/conflict-research-llm` on the collection server.
- Never stop, restart, reconfigure or upgrade any other service on that host.
- One collection job at a time; the host has 12 vCPUs shared with other workloads.
- No `sudo`, no global package installs. Use the project venv.

## Rights gate

Collection is refused unless the source is approved in `manifests/licenses.csv` and enabled in `configs/sources.yaml` (gitignored). Curation does not grant rights; only a recorded resource-level review does.

Current approved source: UCDP, CC BY 4.0, attribution recorded in each record.

## Setup

```bash
rsync -az --exclude '.git' --exclude 'data' --exclude '.venv' ./ <user>@<collector-host>:~/conflict-research-llm/
ssh <user>@<collector-host> 'cd ~/conflict-research-llm && python3 -m venv .venv \
  && .venv/bin/pip -q install requests jsonschema pyyaml'
```

## Run

```bash
ssh <user>@<collector-host> 'cd ~/conflict-research-llm && mkdir -p data \
  && PYTHONPATH=src nohup .venv/bin/python -m conflict_research.ingestion.ucdp_bulk \
     --workdir data/ucdp > data/collection.log 2>&1 &'
```

Smoke test before a full run:

```bash
PYTHONPATH=src .venv/bin/python -m conflict_research.ingestion.ucdp_bulk \
  --workdir data/ucdp --datasets ged --max-rows 50
```

## Artifacts

| Path | Contents |
| --- | --- |
| `data/ucdp/raw/<dataset>/` | original archive plus a `.json` manifest with URL, bytes, sha256 and retrieval time |
| `data/ucdp/processed/<dataset>-<version>.jsonl` | release-safe records: country or admin-region geography, no coordinates |
| `data/ucdp/processed-internal/<dataset>-<version>.jsonl` | internal records: full precision, `internal_only: true`, validated against the internal schema |
| `data/ucdp/collection-report.json` | per-dataset row counts, records out, invalid, duplicates, output sha256, and the geo mode used |

Nothing under `data/` is committed.

## Collection modes

```bash
# release-safe store (default)
PYTHONPATH=src .venv/bin/python -m conflict_research.ingestion.ucdp_bulk --workdir data/ucdp

# internal full-precision store, written to processed-internal/
PYTHONPATH=src .venv/bin/python -m conflict_research.ingestion.ucdp_bulk \
  --workdir data/ucdp --geo-precision full
```

The two modes write to different directories with different schemas, so a release record and an internal record can never be mistaken for each other.

Internal only. The full-precision mode and its artifacts stay in the private repository. Do not describe them in the public dataset card, the attribution file or any published documentation.

## GDELT

```bash
PYTHONPATH=src .venv/bin/python -m conflict_research.ingestion.gdelt_bulk --workdir data --days 365
```

Walks a bounded UTC window of 15-minute exports, keeps India-located events plus assault, fight and mass-violence events anywhere, and writes `data/processed/gdelt/<YYYYMMDD>.jsonl`. Re-running skips days that already have a shard, so extending the window is just a larger `--days`. SOURCEURL is never stored.

## HDX

```bash
PYTHONPATH=src .venv/bin/python -m conflict_research.ingestion.hdx_bulk --workdir data
```

Searches the configured queries, reads each dataset's `license_id`, and downloads only `cc-by`, `cc-by-sa` and `cc-by-igo` datasets. Two further gates apply: the title must name a country in India's strategic neighbourhood, and it must concern conflict or displacement, so World Bank and food-price tables for the same countries are rejected as irrelevant. Any `ucdp-data-for-*` export is skipped as a mirror of the authoritative UCDP release. Output is `data/processed/hdx/hdx.jsonl`; the run report holds one decision line per dataset seen with its skip reason.

## COW

```bash
PYTHONPATH=src .venv/bin/python -m conflict_research.ingestion.cow_bulk --workdir data
```

Six resources (four war files, MIDB 5.0, NMC 5.0). Country comes from the state columns, never from `WhereFought`, which holds region codes in these files.

## Corpus build

```bash
PYTHONPATH=src .venv/bin/python -m conflict_research.corpus --workdir data --out data/corpus
```

Streams every release-store record, validates, normalizes, drops unknown-precision and country-less rows, dedupes on record id and content hash, and assigns an 80/10/10 split from a hash of `source:country:year`. Writes `data/corpus/corpus.jsonl` and `corpus-stats.json`.

Reference run (2026-12-11): 5,287,009 records from 5,447,886 considered, 6.34 GB, splits 4,229,607 / 528,701 / 528,701, years 1823-2026. Sources: GDELT 4,785,370, UCDP 446,582, HDX 33,118, COW 21,939. Rejected: 160,014 unknown precision, 826 without a country, 37 duplicate ids.

Manifest is generated, not hand-written:

```bash
PYTHONPATH=src .venv/bin/python -m conflict_research.manifest --workdir data --out corpus-manifest.csv
```

Corpus-specific checks:

```bash
grep -c -E '"(lat|latitude|longitude|lon|geom_wkt)"' data/corpus/corpus.jsonl   # expect 0
python -c "import json,jsonschema; ..."   # validate sample against schemas/corpus-record.schema.json
```


## Verification

1. `collection-report.json` shows `invalid: 0` for every dataset.
2. No processed record contains a forbidden field. Scan the output:

```bash
grep -c -E '"(lat|lon|geom_wkt|where_coordinates|where_description|adm_2|priogrid_gid|source_article|source_headline)"' \
  data/ucdp/processed/*.jsonl
```

Expect `0` for every file.

3. Confirm geography precision is only `country`, `broad_admin_region` or `unknown`:

```bash
grep -o '"precision": "[a-z_]*"' data/ucdp/processed/*.jsonl | sort | uniq -c
```

4. Record the resulting counts and sha256 values in `manifests/dataset-manifest.csv` and commit them.

For the internal store, verification is the inverse: every record must carry `internal_only: true`, and no internal file may appear under `processed/`.

```bash
grep -c '"internal_only": true' data/ucdp/processed-internal/*.jsonl
```

## Reproducibility

- Pin the dataset version in `REGISTRY` (`ucdp_bulk.py`).
- Verify downloads against the sha256 in the raw manifest; a mismatch triggers a re-download.
- Re-running is idempotent: verified archives are skipped, output is written atomically via a temporary file and rename.

## Failure handling

- Download retries with exponential backoff, up to four attempts.
- Partial downloads are deleted; `.part` files never become inputs.
- Any dataset with `invalid > 0` makes the command exit non-zero.

## Continuous GPU use

On a paid VM, a watcher starts the held-out evaluation the moment training exits, so the GPU does
not sit idle between jobs. The watcher lives on the VM, not in this repository:

```bash
while pgrep -f "training/train_qlora.py" >/dev/null; do sleep 20; done
python3 evaluation/evaluate_adapter.py --base /workspace/model \
  --adapter /workspace/output/adapters/conflict-corpus-4b \
  --data /workspace/data/sft/test.jsonl --out /workspace/output/eval.json --limit 3000
```

The evaluator compares base and adapter with deterministic checks: does the answer name the
expected publisher, the expected date, hedge its claims, and abstain where the corpus has no
record. No judge model is involved.

## Retrieval (RAG) on CPU

No GPU is needed for lexical retrieval. FTS5 indexes the whole corpus in a single SQLite file:

```bash
PYTHONPATH=src python -m conflict_research.rag --corpus data/corpus/corpus.jsonl --db data/rag/evidence.sqlite3
PYTHONPATH=src python -m conflict_research.rag --db data/rag/evidence.sqlite3 --query "fighting India" --top-k 5
PYTHONPATH=src python -m evaluation.rag_eval
```

The index stores only claim text plus coarse metadata. Results are rendered with
attribution, so retrieved context cannot reintroduce coordinates or article links.
This is lexical matching, not semantic search; a dense arm would need embeddings.
