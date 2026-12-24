# Measurement Catalogue Architecture

## Decision boundary

This catalogue owns four runtime entities: Measurement (MMT), MeasurementObservation (MOBS), Baseline (BSL) and PerformanceTarget (PTG). It does not own Metric specifications, Assessment records, Threshold or PerformanceInterpretation.

The catalogue is allocated to the OpenDEAM `measurement-dimension` across L1–L5. The dimension is orthogonal to architecture layers and must be emitted explicitly in the generated allocation pointer.

## Identity contract

| Record | Identity basis | Occurrence/revision treatment |
|---|---|---|
| Measurement | Stable logical event key: Metric × subject × reporting context | UUIDv7 `measurement_occurrence_id` for each execution attempt; retries/corrections remain separately traceable. |
| MeasurementObservation | Parent Measurement + observation identity context | UUIDv7 `observation_occurrence_id` for each observation occurrence. |
| Baseline | Stable governed identity-key hash | Content revisions retain identity and use explicit revision/supersession. |
| PerformanceTarget | Stable governed identity-key hash | Content revisions retain identity and use explicit revision/supersession. |

Hashes are computed from canonical identity keys, not mutable payload content. Occurrence identifiers are required by the catalogue admission profile; base metamodel schemas may retain optionality for compatibility.

## Admission invariants

- Metric references resolve to an immutable specification version.
- Subject references resolve to the eligible subject entity and its owning catalogue.
- A Measurement's logical event key does not collapse distinct execution attempts.
- MeasurementObservations remain distinct from assessment-side Observations.
- Baselines and PerformanceTargets resolve to compatible Metric and subject identities and effective periods.
- Provenance and responsible-party attribution are mandatory for admitted runtime records.
- Corrections preserve history; no in-place destructive overwrite of admitted observations.
- The repository remains a governed ledger, not an unbounded telemetry/time-series store.

## Implementation dependencies

1. CR-MET-027 establishes the metamodel identity and schema contract.
2. CR-AR-FMWK-21 allocates the four entities in OpenDEAM.
3. CR-013 registers the repository and its allocated entities.
4. The root-model release fan-out generates `metamodel-pointer.yaml` from an immutable model commit.
5. The metamodel binds all four `catalog_repo` pointers only after the preceding allocation and registration are qualified.
6. Entity-specific record schemas, deterministic index generation, admission gates, partition/snapshot/retention controls and post-merge conformance are implemented before runtime ingestion.

## Allocation projection receiver

`.github/workflows/opendeam-projection.yml` accepts only the registered repository-dispatch event. `scripts/prepare_opendeam_projection.py` checks the event type, target repository, exact immutable model commit, model version/ref, event hash and exact allocated entity set. It calls the root model's canonical projector and modifies only `metamodel-pointer.yaml`. The resulting change is submitted as a pull request for consumer-side review.
