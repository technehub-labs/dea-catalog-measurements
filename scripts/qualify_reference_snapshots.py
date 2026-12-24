"""Qualify pinned upstream CATALOG.yaml snapshots for measurement references."""
from __future__ import annotations

import argparse
from pathlib import Path
import yaml

from scripts.reference_resolver import ReferenceResolutionError, SnapshotReferenceResolver
from scripts.schema_validation import qualify_schema_bundle



MEASUREMENT_ENTITIES = {
    "dea:entity-measurement",
    "dea:entity-measurement-observation",
    "dea:entity-baseline",
    "dea:entity-performance-target",
}
EXPECTED_SCOPE = ["L1", "L2", "L3", "L4", "L5"]


def _load_yaml(resolver, repository: str, commit: str, path: str) -> dict:
    return yaml.safe_load(resolver.fetch_text(repository, commit, path))


def qualify_authority_contracts(resolver: SnapshotReferenceResolver) -> None:
    authority = resolver.pins["authority"]
    root_pin = authority["root_model"]
    root = _load_yaml(resolver, root_pin["repository"], root_pin["commit"],
                      "model/opendeam-model.yaml")
    if root.get("model", {}).get("version") != "0.9.4":
        raise ReferenceResolutionError("pinned OpenDEAM model is not v0.9.4")
    root_entities = root.get("allocation", {}).get("entities", [])
    root_by_id = {entry.get("entity_id"): entry for entry in root_entities if isinstance(entry, dict)}
    for entity_id in MEASUREMENT_ENTITIES:
        entry = root_by_id.get(entity_id)
        if not entry:
            raise ReferenceResolutionError(f"{entity_id} is absent from the pinned OpenDEAM allocation")
        if entry.get("catalog_repo") != "dea-catalog-measurements":
            raise ReferenceResolutionError(f"{entity_id} has an unexpected root-model catalogue owner")
        if entry.get("status") != "planned" or entry.get("dimension") != "measurement-dimension":
            raise ReferenceResolutionError(f"{entity_id} changed its governed allocation status or dimension")
        if entry.get("scope_layers") != EXPECTED_SCOPE:
            raise ReferenceResolutionError(f"{entity_id} no longer has exact L1-L5 scope")

    mm_pin = authority["metamodel"]
    source = _load_yaml(resolver, mm_pin["repository"], mm_pin["commit"],
                        "metamodel/dea-metamodel.yaml")
    source_entities = {entry.get("id"): entry for entry in source.get("entities", []) if isinstance(entry, dict)}
    registry = _load_yaml(resolver, mm_pin["repository"], mm_pin["commit"],
                           "metamodel/registry/entities.yaml")
    registry_entities = {entry.get("id"): entry for entry in registry.get("entities", []) if isinstance(entry, dict)}
    semantic_ids = {
        "dea:entity-measurement": "dea:Measurement",
        "dea:entity-measurement-observation": "dea:MeasurementObservation",
        "dea:entity-baseline": "dea:Baseline",
        "dea:entity-performance-target": "dea:PerformanceTarget",
    }
    for _, semantic_id in semantic_ids.items():
        for label, index in (("source", source_entities), ("registry", registry_entities)):
            entry = index.get(semantic_id)
            if not entry or entry.get("catalog_repo") != "dea-catalog-measurements":
                raise ReferenceResolutionError(
                    f"{label} metamodel binding for {semantic_id} is missing or inconsistent"
                )

    relationships = source.get("relationships", [])
    measured_by = next((r for r in relationships if r.get("id") == "dea:measured-by"), None)
    if not measured_by:
        raise ReferenceResolutionError("pinned metamodel has no dea:measured-by relationship")
    eligible = {
        value.removeprefix("dea:")
        for value in measured_by.get("source", {}).get("types", [])
    }
    expected = {
        "AIMLModel", "ApplicationComponent", "AssessmentDimension",
        "BusinessCapability", "BusinessProcess", "BusinessService", "Control",
        "DataEntity", "MaturityModel", "OrganizationalUnit", "Outcome", "Policy",
        "Risk", "Service", "StrategicObjective", "Actor", "Role", "ValueStream",
    }
    if eligible != expected:
        raise ReferenceResolutionError(
            f"pinned metamodel measured-by subject set drifted: "
            f"missing={sorted(expected - eligible)}, extra={sorted(eligible - expected)}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="reference-snapshots.yaml")
    args = parser.parse_args()
    payload = yaml.safe_load(Path(args.manifest).read_text(encoding="utf-8"))
    resolver = SnapshotReferenceResolver(payload)
    qualify_authority_contracts(resolver)
    schema_refs = qualify_schema_bundle(Path("."), resolver.pins, resolver.fetch_text)
    print("PASS pinned admission schema bundle: " + ", ".join(sorted(schema_refs)))
    print("PASS OpenDEAM v0.9.4 allocation, metamodel bindings and 18-type subject eligibility")
    counts = resolver.qualify_pinned_catalogues()
    for repository, count in sorted(counts.items()):
        print(f"PASS {repository}: {count} indexed entities")
    blocked = payload.get("blocked_subject_types", [])
    print(f"BLOCKED subject types: {len(blocked)} (fail-closed; see {args.manifest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
