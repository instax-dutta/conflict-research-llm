# Source catalogue

## Purpose

Ranked, rights-aware shortlist of datasets for the corpus. Curation does not grant rights. Every source stays disabled in `configs/sources.yaml` until its exact resource and version is approved in `manifests/licenses.csv`.

## Tier 1: strategic conflict and event data

| Source | Why it matters | Access | Rights signal | India relevance | Pipeline |
| --- | --- | --- | --- | --- | --- |
| UCDP (GED 26.1, UCDP/PRIO 26.1, One-sided, Non-state, Battle deaths, monthly Candidate) | Main provider of organised-violence data; conflict definition is the research standard | Free downloads and JSON API, no registration | **Approved**: CC BY 4.0, free to use and redistribute with citation | GED covers South Asia; reduce geography to country/broad region before release | `ucdp_bulk.run_collection` |
| Correlates of War (Wars v4.0, Intra v5.1, MIDB v5.0, NMC v5.0) | Longest historical series for interstate war, disputes and national capability | Free downloads | **Approved**: FAQ invites use with citation and forbids charging for access | Interstate dispute and capability history for strategic analysis | `cow_bulk.run` |
| GDELT (event data, GKG, tone) | Largest open news-derived event and tone archive | Raw files, analysis service, BigQuery | **Approved** for its own datasets with citation; linked article text stays excluded | News-derived event and theme signals | `gdelt.fetch_text_manifest` with host allowlist |
| ACLED | High-resolution event, fatality and protest data | Registration and export tool | Written permission required for ML training | India profile covers Jammu and Kashmir, Naxal-Maoist insurgency, northeast, protests | none until approved |

## Tier 2: humanitarian and IHL

| Source | Why it matters | Access | Rights signal | India relevance | Pipeline |
| --- | --- | --- | --- | --- | --- |
| HDX (OCHA and UN datasets) | Central humanitarian data exchange | CKAN API | **Collected**: three India datasets under CC BY-IGO. The rest stay unapproved; `cc-by-sa` forces share-alike and `hdx-other` needs reading | Displacement and conflict data for India | `hdx_bulk.run` |
| UNHCR Refugee Data Finder | Authoritative forced-displacement statistics | Official API and downloads | Per dataset and exception review; privacy | Aggregate refugee figures only | `unhcr.get_json` |
| ICRC Customary IHL Database | 161 rules plus state practice, the core IHL reference | Online database and PDFs | Copyrighted publication, no bulk text | IHL domain goals | manual, metadata only |
| ReliefWeb | Humanitarian reports and situation updates | API and site | Publisher rights on individual reports | Situation-report metadata | metadata only |
| SIPRI Military Expenditure | Long-run defence spending series | Database | Licence required for training and release | Strategic capability context | none until approved |

## Tier 3: official documents and source reliability

| Source | Why it matters | Access | Rights signal | India relevance | Pipeline |
| --- | --- | --- | --- | --- | --- |
| GovInfo and CIA Reading Room | US federal records and declassified documents | API and manual download | Document-level public domain check, third-party material | Strategic and historical primary sources | `govinfo.search_collections` |
| UN Digital Library | UN documents and resolutions | Bulk and API | Automation and document terms review | IHL and humanitarian resolutions | none until approved |
| data.gov.in | India open government data portal | API with registered key | **Pending**: GODL text not yet retrieved | India-first source priority | adapter needed |
| PRS Legislative Research and ministry reports | Indian legislative and defence policy primary material | Reports and annual reports | Rights review per publication | India-first strategic context | manual, rights review |
| PolitiFact LIAR and FakeNewsNet | Source-reliability and misinformation research benchmarks | Research downloads | Research-use terms, review before training | Source-reliability domain goals | adapter needed |

## Approval status

Approved and collected: UCDP 26.1, GDELT 2.0, HDX India tables (CC BY-IGO) and six COW datasets. Per-dataset approval: HDX. Pending with no retrievable licence: COW, data.gov.in, UNHCR, and the permission-required sources. The quoted evidence for each decision is in `manifests/licence-evidence.md`.

## Rights workflow

1. Copy `configs/sources.example.yaml` to `configs/sources.yaml` (gitignored).
2. Resolve `REPLACE_WITH_*` in `manifests/licenses.csv` with the exact resource, version, licence URL, hash, reviewer and date.
3. Set `enabled: true` and `rights_status: approved` only after that review.
4. Run `python -m conflict_research.ingestion.ucdp_bulk --workdir data/ucdp` for approved UCDP datasets, or `python -m conflict_research.ingestion.pipeline --source <source_id> --params '<json>'` for single-adapter sources.
5. Raw snapshots and output stay under `data/` and are never committed; the counts and hashes are recorded in `manifests/dataset-manifest.csv`.

The pipeline fails closed: disabled, unapproved or unregistered sources are refused before any network call. Sources not in the adapter table need a new thin adapter, not a bypass of the gate.

## Next actions

- Resolve the licence register before enabling any source.
- Pin immutable versions and hashes for every approved resource.
- Add adapters for COW, data.gov.in and the source-reliability benchmarks once approved.
- Reduce event geographies to country or broad administrative region before any release record is built.
