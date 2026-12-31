# Source blockers

One row per source still absent from the corpus. Each blocker is recorded with the probe that produced it, so "blocked" is evidence rather than assertion.

Probe date: 2026-12-11.

## Collected

| Source | Status | Records in corpus |
| --- | --- | --- |
| UCDP 26.1 (8 releases) | approved, collected | 446,582 |
| COW (4 war files, MIDB 5.0, NMC 5.0) | approved, collected | 21,939 |
| GDELT 2.0 (366 daily shards) | approved, collected | 4,785,370 |
| HDX (13 conflict and displacement datasets, India and neighbourhood) | approved per dataset, collected | 33,118 |

## Blocked

| Source | Blocker | Evidence | What would unblock it | Owner |
| --- | --- | --- | --- | --- |
| ACLED | Written permission required for ML training; registration gate on download | Terms page exposes an attribution policy but no training permission; downloads behind a registration portal | Written permission from ACLED covering training and corpus use | You |
| data.gov.in | No API key, so the GODL licence text cannot be read and the data API rejects calls | `https://www.data.gov.in/government-open-data-license-india` returns 302 to an unreadable page; `api.data.gov.in/resource` without a key returns 404 | Register an API key, then read GODL and confirm it covers training | You (key) |
| SIPRI | Licence must be obtained; no terms statement located | `sipri.org/about/terms-use` returned no licence wording | Written licence terms covering training and redistribution | You |
| ICRC | Copyrighted publication, no bulk text licence | Customary IHL study is a Cambridge University Press publication | Permission or an explicit open licence | You |
| ReliefWeb | API v1 retired; v2 requires a pre-approved `appname` issued by ReliefWeb after an emailed review | v1 returns 410; v2 returns 403 "You are not using an approved appname"; docs say to request one with a short form and ReliefWeb replies by email | Submit the appname form and receive approval | You |
| UNHCR | **Resolved via HDX.** Direct API still pending: `www.unhcr.org` returns 403 and `api.unhcr.org/docs` returns 404 | UNHCR population data is published on HDX under CC BY-IGO and is collected there (29,937 records); direct API has no retrievable licence | Nothing for the licence; a direct-API statement would only add convenience | Resolved |
| GovInfo | **Credential only.** `api.govinfo.gov` returns 401 without an `api_key` | `GET /collections?api_key=` returns 401; rights are otherwise workable because US federal works are public domain | A free self-service key from api.data.gov, then a per-document check for third-party material | You (key) |
| CIA Reading Room | **Excluded.** robots.txt disallows the only usable route and no machine-readable index exists | `User-agent: *` line lists `Disallow: /readingroom/search/`, `Disallow: /readingroom/advanced-search-view/`, `Crawl-delay: 10`; collection, search and sitemap URLs all return the same HTML shell with zero document links, including in a real browser | Repeated requests to CIA for a data feed, or an API | You |
| UN Digital Library | **Excluded.** The UN grants personal non-commercial use only, with no redistribution, compilation or derivative works | Terms of use: "for the User's personal, non-commercial use, without any right to resell or redistribute them or to compile or create derivative works therefrom". OAI-PMH and MARCXML export both answer, but the terms forbid our use | Written permission from the UN covering training and corpus release | You |
| PRS Legislative Research | Publication-level copyright | Standard copyrighted publication, no open licence | Permission | You |
| LIAR (PolitiFact) | Research-use terms; no statement covering corpus redistribution | Only academic-use conventions published | Written confirmation of terms | You |

## Notes

- COW was previously listed as blocked on the claim that no licence wording existed. That was wrong: the FAQ states the terms clearly, and the site was simply unreachable from the development laptop while responding normally from the collection server. See `licence-evidence.md`.
- `hdx/ucdp-data-for-india` was collected, then excluded: it mirrors UCDP GED and double-counted India events. 1,747 of 2,295 sampled ids matched UCDP GED records.
