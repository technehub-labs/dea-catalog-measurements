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
- Subject references resolve to one of the 18 eligible subject entity types and its owner-controlled catalogue index at an immutable snapshot.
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
6. Entity-specific admission profiles, deterministic identity hashing, pinned external reference resolution and local cross-record lineage gates are implemented.
7. Deterministic root, monthly and governance index generation is implemented and checked against committed projections.
8. Immutable publication snapshots, retention/roll-up policy and post-merge conformance remain required before runtime ingestion.

## Pinned reference snapshots

`reference-snapshots.yaml` records immutable commit pins for the root model, metamodel, Metric catalogue and every currently available subject catalogue. The conformance resolver:

1. Confirms the four measurement allocations remain `planned`, in `measurement-dimension`, with exact L1–L5 scope in OpenDEAM v0.9.4.
2. Confirms the four metamodel `catalog_repo` bindings agree in the normative source and generated entity registry.
3. Confirms the `dea:measured-by` subject endpoint remains exactly the 18 types ratified by CR-MET-007 and CR-MET-025.
4. Resolves Metric IDs and exact semantic versions against the pinned Metrics catalogue snapshot.
5. Resolves subject IDs against the pinned owner catalogue index and verifies the entity record's ID, type and admitted lifecycle state.

The current manifest pins nine populated subject catalogues. The remaining nine eligible types are explicitly blocked; this is a fail-closed disposition, not a change to metamodel eligibility. In particular, a type with no owner allocation or no published index cannot be used as a resolved subject until its owner catalogue is available and pinned. The resolver fetches only immutable commit URLs during CI/conformance and is not a live runtime service.

## Allocation projection receiver

`.github/workflows/opendeam-projection.yml` accepts only the registered repository-dispatch event. `scripts/prepare_opendeam_projection.py` checks the event type, target repository, exact immutable model commit, model version/ref, event hash and exact allocated entity set. It calls the root model's canonical projector and modifies only `metamodel-pointer.yaml`. The resulting change is submitted as a pull request for consumer-side review.
