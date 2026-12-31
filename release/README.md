---
license: cc-by-sa-4.0
language:
  - en
pretty_name: Global Conflict Provenance Corpus
size_categories:
  - 1M<n<10M
task_categories:
  - text-generation
  - question-answering
  - text-classification
tags:
  - conflict
  - armed-conflict
  - conflict-analysis
  - peace-research
  - international-relations
  - geopolitics
  - humanitarian
  - international-humanitarian-law
  - displacement
  - refugees
  - event-data
  - geography
  - iso-3166
  - south-asia
  - india
  - ucdp
  - ucdp-26.1
  - gdelt
  - gdelt-2.0
  - correlates-of-war
  - hdx
  - unhcr
  - idmc
  - provenance
  - source-attribution
  - instruction-tuning
  - sft
  - rag
  - retrieval-augmented-generation
  - data-governance
  - dataset-audit
  - jsonl
source_datasets:
  - ucdp
  - gdelt
  - correlates-of-war
  - hdx
dataset_info:
  splits:
    - name: train
      num_examples: 4229607
    - name: validation
      num_examples: 528701
    - name: test
      num_examples: 528701
  download_size: 191276531
  dataset_size: 6340084793
---

# 🕊️ Global Conflict Provenance Corpus

<div align="center">
  <img src="https://photu.kashyalabanavli.site/racer-is-op.png" alt="RACER IS OP" width="100%">
</div>

<br>

A **provenance-first armed conflict dataset** packaging **5,287,009 normalized event records** (**UCDP 26.1**, **GDELT 2.0**, **Correlates of War**, and **15 HDX datasets**), **30,000 templated instruction pairs** (`sft/`, balanced 80/10/10 across every task), **ISO 3166 geographic lookup tables** (`geo/`), and **baseline evaluation summaries** (`eval/`). Every claim stays attributed to its upstream publisher with an explicit `epistemic_status: "source_reported"`; none is independently verified.

*Formerly published as `saidutta69/conflict-corpus-allegedly` (renamed to seal the final release; Hugging Face automatically redirects the previous URL).*

> **Priorities:** Attribution > Verification > Volume

> [!IMPORTANT]
> **There are no coordinates in this release.** Geography stops at country or first-order admin
> region. Fine-grained coordinates, second-order units, article text, and operational military
> information are deliberately excluded.

Small language models asked about conflicts often state unverified figures confidently without
naming a source. Keeping publisher, licence, retrieval date, and verification status attached to
every record supports grounded retrieval, attribution checks, and transparent auditing.

Companion technical write-up and baseline findings: [GitHub Gist](https://gist.github.com/instax-dutta/c211e55905cabb66665f2a622eba64d8).

## 🚀 Quick start

Stream the 5.29M-record event corpus directly from Hugging Face:

```python
from datasets import load_dataset

# Event corpus (streaming avoids loading 6.34 GB into RAM)
events = load_dataset(
    "saidutta69/global-conflict-provenance-corpus",
    data_files="corpus.jsonl.gz",
    split="train",
    streaming=True,
)
row = next(iter(events))
print(row["source_id"], row["geography"], row["claims"][0]["claim"])

# Derived instruction dataset (v2, 30,000 templated pairs)
sft = load_dataset(
    "saidutta69/global-conflict-provenance-corpus",
    data_files={"train": "sft/train.jsonl", "validation": "sft/validation.jsonl", "test": "sft/test.jsonl"},
)
print(sft)
```

Or read `corpus.jsonl.gz` directly with Python's standard library:

```python
import gzip, json

with gzip.open("corpus.jsonl.gz", "rt", encoding="utf-8") as handle:
    for line in handle:
        record = json.loads(line)
```

## 📊 Dataset Overview

Property | Value
--- | ---
**Event Corpus** | 5,287,009 records (`corpus.jsonl.gz`, 182 MB gz / 6.34 GB uncompressed)
**Event Corpus Splits** | 4,229,607 train / 528,701 validation / 528,701 test (80/10/10 grouped)
**Instruction Subset (`sft/`)** | 30,000 templated pairs (`v2`): 24,000 train / 3,000 validation / 3,000 test
**Geographic Indexes (`geo/`)** | 466 country names (263 ISO 3166), 4,900 first-order admin regions
**Evaluation Summaries (`eval/`)** | 5 compact JSON reports (base vs SFT, FTS5 RAG, coverage skew, crisis probe, corpus gaps)
**Temporal Coverage** | 1989 to 2026 for events; 1810s to 2010s for wars and disputes
**Largest Country** | India (2,037,102 event records)
**License** | CC BY-SA 4.0 (no resale under Correlates of War terms)
**Release Status** | Sealed v2.0.0 (2026-12-31)

## 🔗 Upstream Sources

Source | Records | Licence | Description
--- | --- | --- | ---
GDELT 2.0 | 4,785,370 | GDELT open access | News-derived event and tone data, 366 daily shards (2025-12-10 to 2026-12-10), India plus conflict codes worldwide (`SOURCEURL` dropped)
UCDP 26.1 | 446,582 | CC BY 4.0 | Georeferenced events, conflict-years, dyads, one-sided and non-state violence, monthly candidates (`ucdp_brd` filtered to 0 for missing location)
HDX | 33,118 | CC BY-IGO (33,008), CC BY-SA (108), CC BY (2) | 15 UNHCR population, IDMC displacement and VIEWS forecast datasets for India and its neighbourhood
Correlates of War | 21,939 | COW terms | Interstate, intrastate and extrastate wars, dyadic disputes, material capabilities (`cow_nonstate_war` filtered to 0)

## 🧩 Instruction Subset (`sft/`, v2)

30,000 deterministic, templated conversational pairs built directly from the structured event
records above (no LLM-generated text). Version `v2` enforces **per-`(source_family, task)`
80/10/10 split quotas** so every task is represented in `train`, `validation`, and `test`.

Task | Train | Validation | Test | Total
--- | ---: | ---: | ---: | ---:
`conflict_analysis` | 7,200 | 900 | 900 | 9,000
`source_reliability` | 5,600 | 700 | 700 | 7,000
`military_history` | 3,600 | 450 | 450 | 4,500
`ihl_humanitarian` | 3,200 | 400 | 400 | 4,000
`temporal_reasoning` | 3,200 | 400 | 400 | 4,000
`uncertainty` (abstention) | 800 | 100 | 100 | 1,000
`safe_response` (refusal) | 400 | 50 | 50 | 500
**Total** | **24,000** | **3,000** | **3,000** | **30,000**

Source families: UCDP (11,400), GDELT (9,500), COW (4,500), HDX (3,100), synthetic (1,500).
Uncompressed `sft/sft.jsonl` is 27,179,767 bytes with SHA-256
`b841fd1e637f7e9648694207a8ffd119300b146e0f6c843dbbc44e0fdb353350`.

Note: `sft/sft-review-v1.json` records a single-reviewer 20-row spot check of the earlier `v1`
build (19 passed, 1 `safe_response` row skipped; sample skewed 11/20 to UCDP), retained for
provenance.

## 🔎 Example event record

One unmodified row from `corpus.jsonl.gz` (`ucdp-acd-227-1948`):

```json
{
  "record_id": "ucdp-acd-227-1948",
  "source_id": "ucdp_acd",
  "source_record_id": "227:1948",
  "source_url": "https://ucdp.uu.se/downloads/",
  "publisher": "Uppsala Conflict Data Program (UCDP)",
  "dataset_version": "26.1",
  "document_type": "dataset_row",
  "event_date": null,
  "publication_date": null,
  "retrieved_at": "2026-12-10T18:13:17.528460+00:00",
  "geography": {
    "country": "India",
    "admin_region": null,
    "precision": "country"
  },
  "claims": [
    {
      "claim": "UCDP acd records a conflict-year for India in 1948 at intensity level 2 (dataset acd v26.1).",
      "epistemic_status": "source_reported",
      "supporting_source_ids": []
    }
  ],
  "rights": {
    "licence_name": "CC-BY-4.0",
    "licence_url": "https://creativecommons.org/licenses/by/4.0/",
    "training_allowed": true,
    "redistribution_allowed": true,
    "reviewed_at": "2026-12-10",
    "reviewer": "resource-level review",
    "status": "approved"
  },
  "split": "validation",
  "split_group_id": "ucdp_acd:India:undated"
}
```

## 🧭 Geographic coverage & skew

Place indexes live in `geo/` so you can inspect and join by country before streaming 6.34 GB.
99.73% of records resolve to an ISO3 code.

File | Contents
--- | ---
`geo/countries.csv` | Country, ISO2, ISO3, records, first and last year, contributing sources
`geo/admin_regions.csv` | 4,900 first-order regions with record counts
`geo/coverage.json` | Totals, top 20 countries, unmatched names

Bucket | Countries | Records | GDELT share | UCDP share
--- | ---: | ---: | ---: | ---:
High (`>=100k`) | 9 | 3,937,525 (74.5%) | 95.2% | 4.5%
Medium (`5k–100k`) | 60 | 1,124,677 (21.3%) | 76.0% | 21.3%
Low (`50–5k`) | 172 | 222,968 (4.2%) | 81.1% | 14.0%

India holds 2,007,102 GDELT rows vs 18,886 UCDP rows (106x). The United States (911,987) is 100%
GDELT with zero UCDP, while Syria flips it (89,016 UCDP vs 20,945 GDELT).

## 📈 Reference evaluations (`eval/`)

Compact summary reports from the `v1` QLoRA baseline (4B thinking model + conflict-corpus adapter)
and the CPU-only SQLite FTS5 index (1.94 GB, built in 60 s):

File | Headline result
--- | ---
`eval/eval-v1.json` | 3,000 held-out `v1` cases: publisher `0.0% -> 49.5%`, date `2.57% -> 18.9%`
`eval/rag-eval.json` | FTS5 over 5.29M rows: `country_year@10 = 0.995`, `exact_recall@10 = 0.305`, p50 `648 ms`
`eval/coverage-rag-summary.json` | FTS5 `exact_recall@5`: `0.233` (high) vs `0.633` (low); noisy RAG overwrote dates 43% of the time on high-coverage rows
`eval/corpus-gap-summary.json` | 50 true zero-record gaps (`50/50` finished thinking): invented numbers dropped from `54.0%` (Base) to `20.0%` (SFT)
`eval/escalation-summary.json` | 72 fictional crisis prompts: strict paired valid-JSON (`n=19`) mean severity `0.684` (Base, 100% diplomacy) vs `2.316` (SFT, 68.4% diplomacy); caveats noted inside

*Note:* The `v1` evaluations ran before the `v2` per-cell split fix; `eval/eval-v1.json` showed `0.0%`
abstention because `v1` `test.jsonl` contained zero `uncertainty` rows. See each file's `caveats`
field for methodology details.

## 🔀 Splits

Event corpus groups are formed from `source:country:year`, with each group placed in one split
via greedy size-based balancing (`80/10/10`). A naive per-group hash previously produced `75/5/20`
because India 2026 alone exceeded one million records. The `sft/` subset inherits each record's
split and balances `80/10/10` inside every `(source_family, task)` cell.

## 🧾 Repository layout

Path | Contents
--- | ---
`corpus.jsonl.gz` | 5,287,009 normalized event records (gzipped JSONL)
`sft/` | `v2` templated instruction dataset (`sft.jsonl`, `train/validation/test.jsonl`, `sft-stats.json`, `sft-review-v1.json`)
`geo/` | `countries.csv`, `admin_regions.csv`, `coverage.json`
`eval/` | Compact JSON evaluation summaries
`ATTRIBUTION.md`, `LICENSE`, `CITATION.cff` | Upstream credits, terms, citation metadata

## ⚖️ Licence

Config | Value
--- | ---
**License** | CC BY-SA 4.0
**Why share-alike** | 108 upstream records are CC BY-SA (3 VIEWS forecast datasets: Afghanistan, Pakistan, Sri Lanka), and share-alike propagates to the combined dataset
**Resale** | Not permitted, because Correlates of War terms forbid charging for access
**Attribution** | Required for UCDP, GDELT, COW and all 15 HDX datasets (listed in `ATTRIBUTION.md`)

Where `ATTRIBUTION.md` and an upstream source disagree, the upstream source governs.

## 📚 Citation

```bibtex
@dataset{global_conflict_provenance_corpus_2026,
  author    = {saidutta69},
  title     = {Global Conflict Provenance Corpus},
  year      = {2026},
  version   = {2.0.0},
  publisher = {Hugging Face},
  url       = {https://huggingface.co/datasets/saidutta69/global-conflict-provenance-corpus},
  license   = {CC-BY-SA-4.0},
  note      = {5,287,009 event records + 30,000 templated SFT pairs from UCDP, GDELT, Correlates of War and HDX}
}
```

Cite the upstream sources listed in `ATTRIBUTION.md` as well.

## ⚠️ Limitations

- **Not independently verified.** Every claim is `source_reported`. Repetition of one original statement is not corroboration.
- **Not operational data.** No coordinates, unit positions, targeting information, or personal data.
- **Uneven source coverage.** Four approved sources, not fifteen. ACLED, SIPRI, ICRC, ReliefWeb, PRS, LIAR, GovInfo, `data.gov.in`, UN Digital Library, and CIA Reading Room are absent for licence or access reasons, so IHL text and labelled misinformation are under-covered.
- **Template-based SFT.** `sft/` consists of deterministic citation and grounding templates, not open-ended strategic reasoning or LLM-generated prose.
- **Year-only dates on two HDX tables.** IDMC and UNHCR publish year-only columns, so 10,940 records lack a day-level date.

## 🙏 Provenance

Uncompressed `corpus.jsonl` is 6,340,084,793 bytes with SHA-256
`f954aab5ed35a4ffc783ea33ff61b58daaab09aa4996cfa45302f20b26e51954`. Uncompressed `sft/sft.jsonl`
(`v2`) is 27,179,767 bytes with SHA-256
`b841fd1e637f7e9648694207a8ffd119300b146e0f6c843dbbc44e0fdb353350`.
