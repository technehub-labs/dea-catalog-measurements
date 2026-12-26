"""Fail-closed publication readiness and content-addressed snapshot manifests."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

import yaml

from scripts.reference_resolver import SnapshotReferenceResolver, validate_record_references
from scripts.catalogue_integrity import collect_records, validate_local_records, validate_external_references
from scripts.schema_validation import validate_record_schemas
from scripts.build_indexes import render_outputs, check_outputs

FetchText = Callable[[str, str, str], str]
MEASUREMENT_IDS = {
    "dea:entity-measurement": "dea:Measurement",
    "dea:entity-measurement-observation": "dea:MeasurementObservation",
    "dea:entity-baseline": "dea:Baseline",
    "dea:entity-performance-target": "dea:PerformanceTarget",
}


def load_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected YAML mapping")
    return value


def authority_lifecycle(pins: dict[str, Any], fetch_text: FetchText) -> tuple[dict, dict]:
    root_pin = pins["authority"]["root_model"]
    root = yaml.safe_load(fetch_text(root_pin["repository"], root_pin["commit"], "model/opendeam-model.yaml"))
    root_entities = {e.get("entity_id"): e for e in root.get("allocation", {}).get("entities", [])}
    root_states = {entity_id: root_entities.get(entity_id, {}).get("status") for entity_id in MEASUREMENT_IDS}
    mm_pin = pins["authority"]["metamodel"]
    registry = yaml.safe_load(fetch_text(mm_pin["repository"], mm_pin["commit"], "metamodel/registry/entities.yaml"))
    mm_entities = {e.get("id"): e for e in registry.get("entities", [])}
    mm_states = {semantic_id: mm_entities.get(semantic_id, {}).get("lifecycle") for semantic_id in MEASUREMENT_IDS.values()}
    return root_states, mm_states


def evaluate_readiness(root: Path, fetch_text: FetchText) -> dict[str, Any]:
    catalog = load_yaml(root / "CATALOG.yaml").get("catalog", {})
    root_index = load_yaml(root / "indexes/catalogue-index.yaml").get("index", {})
    pins = load_yaml(root / "reference-snapshots.yaml")
    policy = load_yaml(root / "governance/publication-policy.yaml")
    resolver = SnapshotReferenceResolver(pins, fetch_text=fetch_text)
    resolver.qualify_pinned_catalogues()
    root_states, mm_states = authority_lifecycle(pins, fetch_text)
    blockers: list[str] = []

    if catalog.get("status") != "active":
        blockers.append(f"catalogue status must be active (actual: {catalog.get('status')!r})")
    version = str(catalog.get("version", ""))
    if version in {"", "0.0.0"} or version.startswith("0.0.0-"):
        blockers.append(f"catalogue version must be a released non-zero version (actual: {version!r})")
    counts = root_index.get("counts", {})
    if counts.get("total", 0) <= 0:
        blockers.append("catalogue must contain at least one admitted runtime record")
    if pins.get("blocked_subject_types"):
        blockers.append(f"{len(pins['blocked_subject_types'])} eligible subject types remain without qualified owner coverage")
    if any(state != "existing" for state in root_states.values()):
        blockers.append(f"OpenDEAM allocation lifecycle is not fully existing: {root_states}")
    if any(state != "existing" for state in mm_states.values()):
        blockers.append(f"metamodel entity lifecycle is not fully existing: {mm_states}")

    publication = policy.get("publication", {})
    if publication.get("status") != "approved" or not publication.get("approval_reference") or not publication.get("approved_by") or not publication.get("approved_at"):
        blockers.append("publication approval is absent or incomplete")
    retention = policy.get("retention", {})
    if retention.get("status") != "approved" or not retention.get("policy_reference") or not retention.get("approved_by") or not retention.get("approved_at"):
        blockers.append("retention policy approval is absent or incomplete")
    durations = retention.get("durations")
    if not isinstance(durations, dict) or not durations or any(not isinstance(v, (int, float)) or v <= 0 for v in durations.values()):
        blockers.append("approved positive retention durations are not defined")
    if retention.get("automatic_deletion") is not False:
        blockers.append("automatic deletion must remain explicitly disabled")
    controls = policy.get("controls", {})
    if controls.get("snapshot_publication_requires_all_gates") is not True or controls.get("snapshots_are_immutable") is not True or controls.get("overwrite_existing_snapshot") is not False or controls.get("deletion_enabled") is not False:
        blockers.append("mandatory immutable/no-overwrite/no-deletion controls are not all enabled")

    return {
        "ready": not blockers,
        "blockers": blockers,
        "root_model_lifecycle": root_states,
        "metamodel_lifecycle": mm_states,
        "record_count": counts.get("total", 0),
        "blocked_subject_type_count": len(pins.get("blocked_subject_types", [])),
        "catalogue_version": version,
    }


def artifact_hashes(root: Path) -> dict[str, str]:
    """Hash all published record, schema, index and governance payloads."""
    fixed = [
        root / "CATALOG.yaml", root / "catalogue-metadata.yaml",
        root / "metamodel-pointer.yaml", root / "reference-snapshots.yaml",
        root / "governance/publication-policy.yaml",
    ]
    directories = ("entities", "measurements", "observations", "indexes",
                   "classifications", "contributions", "change-requests", "schemas")
    paths = list(fixed)
    for directory in directories:
        base = root / directory
        if base.exists():
            paths.extend(path for path in base.rglob("*")
                         if path.is_file() and path.suffix.lower() in {".yaml", ".yml", ".json"})
    hashes: dict[str, str] = {}
    for path in paths:
        if path.is_file():
            relative = path.relative_to(root).as_posix()
            hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return dict(sorted(hashes.items()))

