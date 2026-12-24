# Baselines and Performance Targets

Governed comparison records are stored separately from high-volume runtime observations:

- Baselines: `governance/baselines/<record-id>.yaml`
- PerformanceTargets: `governance/performance-targets/<record-id>.yaml`

Both use stable SHA-256 identifiers derived from their immutable identity tuples. Mutable content revisions preserve the identifier and must use explicit revision/supersession semantics. Metric references are exact-version pins; subject references resolve through the pinned owner catalogues.

No Baseline or PerformanceTarget records are currently admitted.
