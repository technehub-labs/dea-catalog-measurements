# Catalogue admission schemas

The four catalogue admission profiles are layered over the canonical metamodel entity schemas pinned to immutable metamodel commit `08ae017bcf3a60e6dd8be216d5e3e007fe355845`:

- `measurement-admission.schema.json`
- `measurement-observation-admission.schema.json`
- `baseline-admission.schema.json`
- `performance-target-admission.schema.json`

The metamodel remains the semantic and base-schema authority. These profiles add only catalogue-specific admission constraints: deterministic identifier forms, occurrence UUIDv7 requirements, exact Metric version pins, and required attribution/provenance fields. They do not redefine entity semantics.

Identity digests are computed by `scripts/measurement_identity.py` under the CR-MET-027 canonical encoding and immutable identity tuples. Hashes are over identity keys, never mutable record payloads. The test suite includes fixed digest vectors and verifies Unicode NFC normalization, scope-array normalization, UUIDv7 validation, version-pinned Metric references, and identity continuity across mutable revisions.

These profiles are an admission-contract foundation. They do not by themselves establish upstream Metric/subject resolution, cross-record uniqueness, lifecycle transition conformance, or record admission. Those gates remain subsequent implementation work.

## Deterministic index schemas

- `catalogue-index.schema.json` validates the generated `CATALOG.yaml` root index. Its record paths are constrained to the Measurement, Observation and governance partition roots.
- `partition-index.schema.json` validates monthly UTC Measurement and MeasurementObservation shards.
- `governance-index.schema.json` validates the Baseline and PerformanceTarget index.
- `root-index.schema.json` validates the catalogue index manifest and its partition pointers.

The generated index projection preserves the common catalogue index field contract while constraining paths to this catalogue's record layout.
