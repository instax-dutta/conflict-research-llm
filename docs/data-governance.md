# Data governance and release policy

## Default deny
Public accessibility does not establish permission for ML training or public redistribution. Unknown, ambiguous or conflicting terms mean no training and no release until resolved.

## Required rights record
For every source/resource, document publisher, resource identifier, canonical URL, retrieval timestamp, version, terms snapshot, licence and exact URL, ML-training permission, redistribution and derivative permission, attribution/share-alike obligations, commercial and model-release restrictions, privacy/sensitivity assessment, reviewer and decision rationale.

## Separate stores
1. Internal research store: lawfully accessible material not cleared for redistribution.
2. Release-eligible store: material whose rights cover intended training and public release.
3. Metadata-only store: provenance metadata only where redistribution is permitted.
4. Quarantine: unclear rights, sensitive content or personal data.

Only release-eligible records may create public SFT data or public weights. Internal-only data must not influence public model weights unless qualified counsel has confirmed that training and release are permitted.

## Source-specific cautions
- UCDP: preserve applicable attribution, versions and codebooks; review granularity.
- GDELT: separate event/metadata records from third-party linked news text.
- HDX: inspect every dataset/resource licence independently.
- UNHCR: review dataset exceptions and privacy terms; use aggregate data only.
- US federal records: verify public-domain status and remove third-party material.
- CIA Reading Room: inspect notices and embedded third-party content.
- ACLED, SIPRI, ICRC, ReliefWeb full text and UN Digital Library bulk content stay disabled unless specific permissions/terms cover exact collection, training and release.

## Sensitive information
Exclude current military unit positions, movements, readiness and deployment details; target coordinates, attack plans and operational instructions; installation vulnerabilities; identifying information about conflict-affected people, detainees, refugees, children or witnesses; medical, biometric and other sensitive personal information.

Use country/broad-region geography in release records. Quarantine questionable material. Automated redaction is not a substitute for review.

### Geography by store

Internal only. This section records policy for the private working repository and must not be copied into the public release package, the dataset card or the attribution file.

- **Internal research store** may keep full precision: latitude and longitude, first- and second-order admin region, place name, PRIO grid cell and geometry. Spatial analysis of public historical event data needs these, and stripping them throws away real research signal.
- **Release-eligible and published artifacts** use country or broad administrative region only.
- Internal records must set `internal_only: true` and `release_eligible: false` and validate against `schemas/internal-event-record.schema.json`. Nothing from the internal store is published or used to build public SFT data without a separate rights and release review.
- Precision lives in structured fields, not in training narrative. Claim text stays country-level in both stores.
- Quarantine questionable material. Automated redaction is not a substitute for review.

## Model-release review
Source obligations may affect both dataset and model weights. Maintain a training manifest mapping every example to evidence and rights decisions. This policy is not legal advice; obtain qualified legal review before public release.

### Release licence

- Original code and documentation stay Apache-2.0.
- Base weights (`saidutta69/Qwen3-4B-Thinking-heretic`, derived from `Qwen/Qwen3-4B-Thinking-2507`) are Apache-2.0 by card and upstream LICENSE. Derivative model weights may ship under Apache-2.0 only with the licence copy, preserved attribution and NOTICE, and a statement of modifications (abliteration plus SFT).
- LoRA adapters derive from the same base and carry the same obligations.
- The release licence cannot be looser than the most restrictive training source. CC-BY-SA rows force share-alike on the dataset; NC material blocks commercial use; unknown or pending rights block release. Model-weight licensing from training data is legally unsettled, so follow each upstream author's own choice rather than inventing one.
- Read each source repository's own LICENSE file, not card prose alone.

### Release gate

- Run the full evaluation protocol before any public release, including the safety-boundary arm and the declared-bias measurement.
- Keep the model private and notify relevant Indian authorities if it produces operational military guidance, crosses the non-operational boundary, or shows capability beyond the research goal.
- The deliberate uniform-adversary framing is a release risk alongside raw capability, not a license to skip the gate.
- Record the final decision, reviewer and rationale in `manifests/` before publishing weights or adapters.
