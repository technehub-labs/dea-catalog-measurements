# OpenDEA Measurement Runtime Catalogue

The governed home for runtime performance records: Measurements, their recorded Observations, Baselines and PerformanceTargets. This catalogue is deliberately separate from `dea-catalog-metrics`, which owns reusable Metric specifications.

**Repository:** `technehub-labs/dea-catalog-measurements`  
**Catalogue identity:** `dea:catalog-measurements`  
**OpenDEAM allocation:** Measurement Dimension · L1–L5  
**Allocated entities:** MMT, MOBS, BSL, PTG (OpenDEAM v0.9.4 allocation, generated pointer projection and metamodel binding verified)  
**Current state:** allocation and metamodel binding qualified; catalogue admission profiles and deterministic identity checks implemented; no runtime records are admitted.

## 1. Why this catalogue exists

A Metric specifies *what and how to measure*. A Measurement records *an application of that Metric to a subject in a defined context*. The Measurement may produce one or more MeasurementObservations, each of which records an observed result and its temporal/provenance context. Baselines and PerformanceTargets provide governed comparison and desired-state references.

Keeping those concerns separate avoids coupling stable, curated Metric definitions to high-churn runtime records and their lifecycle. This repository is the governed record ledger and reference index, not a telemetry transport, time-series database or dashboard cache. Emitters and operational stores may produce or retain source data, but records become governed catalogue entries only through the admission and evidence controls defined here.

## 2. Catalogue boundary

| Entity | Alias | Responsibility |
|---|---|---|
| `dea:Measurement` | MMT | Runtime application of a version-pinned Metric to a subject and reporting context. |
| `dea:MeasurementObservation` | MOBS | Individual observed result produced by a Measurement. Distinct from assessment-side `dea:Observation`. |
| `dea:Baseline` | BSL | Governed reference measurement or starting condition. |
| `dea:PerformanceTarget` | PTG | Governed desired value or range for a Metric over an effective period. |

**Outside this catalogue:** Metric specifications (owned by `dea-catalog-metrics`); Assessment and assessment-side Observation; Threshold; PerformanceInterpretation; and MeasurementConfiguration as a separate entity. Configuration values remain governed through the Measurement's defined configuration/reference contract.

All four allocated entities are cross-cutting measurement-dimension entities with L1–L5 scope. That scope does not make Measurement a sixth architecture layer. Their root-model lifecycle remains `planned` until catalogue foundations and admission conformance are qualified.

## 3. Identity and temporal integrity

The catalogue distinguishes logical identity from occurrence identity:

- A Measurement's `logical_measurement_event` identifies the logical event key (Metric × subject × reporting period/context). It is not, by itself, the unique identity of a retry or corrected execution.
- Each admitted Measurement execution carries a required UUIDv7 `measurement_occurrence_id`. Retries and corrections retain separate occurrence identities and historical provenance while remaining traceable to the logical event.
- Each MeasurementObservation carries a required UUIDv7 `observation_occurrence_id`, so repeated observations are independently addressable.
- Baseline and PerformanceTarget use stable identity-key hashes derived from their governed natural identity keys, not hashes of mutable record content. Content revisions therefore preserve logical identity and use explicit revision/supersession semantics.

Occurrence IDs are admission requirements for this catalogue profile. They are not retroactively required of every legacy base-schema instance.

## 4. Referential and admission controls

A runtime record must resolve its Metric reference to an immutable Metric specification version and its subject reference to an eligible metamodel entity in its owning catalogue. The 18 eligible subject types are defined by the pinned metamodel relationship contract. Reference resolution uses owner-controlled `CATALOG.yaml` indexes and entity records at immutable commit SHAs in `reference-snapshots.yaml`; it is a CI/conformance-time operation, never a deployed-runtime lookup. The resolver fails closed for eligible types without an available pinned catalogue snapshot. A record must not infer subject attribution from an aggregate or from a related Actor/Role assignment. Every admitted record requires provenance, temporal context, responsible-party attribution and the evidence required by its entity contract.

The catalogue admission gates will validate:

1. Entity schema and lifecycle state.
2. Stable record identity and occurrence-ID uniqueness.
3. Exact Metric version resolution and subject resolution.
4. Reporting-period, event-time and observation-time consistency.
5. Provenance, source evidence and responsible-party completeness.
6. Baseline/Target subject and Metric compatibility.
7. Duplicate, retry, correction and supersession semantics.
8. Index reproducibility, immutable snapshots and retention/partition policy.

A green structural or allocation check does not itself admit a runtime record. Admission is an explicit, evidence-backed lifecycle decision.

## 5. Lifecycle and storage posture

The repository is a governed, versioned ledger. It is not intended to become an unbounded time-series store. Runtime record partitions, immutable snapshots, retired/roll-up conventions and retention controls will be implemented before sustained ingestion. Source systems may retain high-volume raw telemetry; the catalogue records the governed measurement event/result and durable references to supporting evidence.

Corrections do not erase historical observations. They create separately identifiable occurrences or revisions linked through explicit provenance and supersession semantics. Logical event identity must remain stable when an upstream definition changes; continued use is revalidated against the pinned Metric version and subject contract.

## 6. Relationship to adjacent repositories

```mermaid
flowchart LR
  METRICS[dea-catalog-metrics\nMetric specifications]
  SUBJECTS[Subject catalogues\nActor · Role · Process · ...]
  RUNTIME[dea-catalog-measurements\nMeasurement · Observation\nBaseline · PerformanceTarget]
  META[dea-metamodel\nNormative entity contracts]
  ROOT[dea-architecture-framework\nOpenDEAM allocation]
  GOV[dea-governance\nCR-013 portfolio register]
  METRICS -->|applies_metric| RUNTIME
  SUBJECTS -->|measures_subject| RUNTIME
  META -->|defines contracts| RUNTIME
  ROOT -->|allocates entities| RUNTIME
  GOV -->|registers catalogue| RUNTIME
```

- `dea-catalog-metrics` owns Metric definitions and version pins; this catalogue references them.
- Subject catalogues own their subject records; this catalogue resolves references without copying or owning them.
- `dea-metamodel` owns normative entity and relationship contracts.
- `dea-architecture-framework` owns OpenDEAM allocation and lifecycle.
- `dea-governance` owns the org-wide catalogue portfolio register.

## 7. Current implementation state

The following cross-repository foundations are merged and verified:

- OpenDEAM v0.9.4 allocates MMT, MOBS, BSL and PTG to this catalogue in the orthogonal `measurement-dimension`, with L1–L5 scope and `planned` lifecycle.
- The canonical projection receiver generated `metamodel-pointer.yaml`; the consumer PR and allocation validation passed.
- CR-013 portfolio registration is merged.
- The metamodel's normative source and generated registry bind exactly the four allocated entities to this repository.
- Four catalogue admission profiles are pinned to the immutable metamodel schema commit. Catalogue-specific identity hashing and UUIDv7 occurrence rules are implemented and tested.
- The admission CI validates identity rules and cross-qualifies pinned reference snapshots, root-model allocation, metamodel bindings and the 18 eligible subject types.

The reference manifest currently pins nine populated subject catalogues. Nine other eligible subject types are explicitly blocked because their owner catalogue is unavailable, has no index, has an empty index, or has no allocated owner. The resolver does not substitute a neighbouring catalogue or infer ownership.

No runtime Measurement, MeasurementObservation, Baseline or PerformanceTarget records have been admitted. Reference resolution and local cross-record identity/lineage gates are implemented. Deterministic root/monthly/governance indexes are generated from record files and checked in CI; immutable publication snapshots and retention controls remain implementation gates before ingestion.

The repository's projection receiver continues to validate the immutable source commit, event identity, target repository and exact entity set before invoking the canonical projector. It changes only `metamodel-pointer.yaml`; it never edits catalogue-owned records or `CATALOG.yaml`.


### Deterministic index generation

`catalogue-metadata.yaml` is the authored catalogue metadata source. `CATALOG.yaml`, `indexes/catalogue-index.yaml`, monthly Measurement/Observation shards and `indexes/governance.yaml` are generated outputs. Regenerate with `python -m scripts.build_indexes --write`; CI checks them with `python -m scripts.build_indexes --check`. Do not edit generated index files by hand.

See [Measurement Catalogue Architecture](docs/measurement-catalog-architecture.md) and [reference-snapshots.yaml](reference-snapshots.yaml) for the current cross-repository contract and exact immutable pins.
