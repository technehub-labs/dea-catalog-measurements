# Publication and retention controls

Publication is a separate governance decision from catalogue construction, schema conformance, reference resolution or index generation. A green CI run does not itself authorise publication.

## Readiness gate

Run `python -m scripts.publication_snapshot --check` to evaluate the publication gates without writing files. The command fails closed unless all of the following are true:

- Catalogue lifecycle is active and its version is a non-zero release.
- At least one runtime record is admitted and represented in the deterministic root index.
- All 18 eligible measured-subject types have qualified owner-catalogue coverage.
- The four OpenDEAM allocations have reached `existing`.
- The four metamodel entities have reached lifecycle `existing`.
- Publication and retention approvals are explicitly evidenced.
- Approved positive retention durations are defined.
- Automatic deletion and snapshot deletion remain disabled; existing manifests cannot be overwritten.

## Immutable manifest

Only `python -m scripts.publication_snapshot --publish` can create a snapshot manifest. It writes once to `snapshots/<sha256>/manifest.yaml`, where the directory digest is calculated from the canonical manifest payload. The manifest binds SHA-256 hashes of the catalogue, record payloads, admission schemas, indexes and governance inputs to exact root-model, metamodel, metric and subject-catalogue commit pins. The publication command revalidates local record integrity, pinned schemas, external references and deterministic index projections before writing. Existing snapshot paths are never overwritten.

The manifest is not generated while any gate is blocked. A snapshot is an immutable publication record, not a mutable pointer to current catalogue state.

## Retention and disposition

`governance/publication-policy.yaml` is deliberately unapproved and leaves retention durations unset. It does not authorise deletion. Retention periods require an explicit owner/governance decision recorded with an approval reference, approver and approval date. Automatic deletion remains prohibited by this implementation; no scheduled purge or deletion workflow is introduced.

## Current posture

The present catalogue remains draft version `0.0.0`, has no admitted runtime records, retains nine blocked subject types, and its OpenDEAM/metamodel lifecycle states remain planned/proposed. The readiness check is therefore expected to return BLOCKED and create no snapshot.
