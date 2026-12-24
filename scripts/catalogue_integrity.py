"""Local measurement catalogue integrity gates.

Validates immutable identities, partition placement, local observation links,
occurrence uniqueness, completed logical-event uniqueness and correction /
supersession history. External Metric and subject resolution is delegated to
SnapshotReferenceResolver and uses the pinned CI snapshots only.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import yaml

from scripts.measurement_identity import (
    identity_key,
    validate_record_identity,
)
from scripts.schema_validation import validate_record_schemas
from scripts.reference_resolver import (
    ReferenceResolutionError,
    SnapshotReferenceResolver,
    validate_record_references,
)

RECORD_ROOTS = {
    "measurements": ("Measurement", "measurements"),
    "observations": ("MeasurementObservation", "observations"),
    "governance/baselines": ("Baseline", "governance/baselines"),
    "governance/performance-targets": ("PerformanceTarget", "governance/performance-targets"),
}


@dataclass(frozen=True)
class CatalogueRecord:
    record_type: str
    path: Path
    value: dict[str, Any]


def _parse_yaml(path: Path) -> dict[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"{path}: cannot read valid YAML: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path}: record must be a YAML mapping")
    return value


def collect_records(catalogue_root: Path) -> list[CatalogueRecord]:
    records: list[CatalogueRecord] = []
    for relative_root, (record_type, _) in RECORD_ROOTS.items():
        directory = catalogue_root / relative_root
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*.yaml")):
            if path.name.startswith("."):
                continue
            records.append(CatalogueRecord(record_type, path, _parse_yaml(path)))
    return records


def _utc_partition(value: Any, field: str, path: Path) -> tuple[str, str]:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{path}: {field} is required for UTC partition placement")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{path}: {field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{path}: {field} must include an explicit timezone")
    utc = parsed.astimezone(timezone.utc)
    return f"{utc.year:04d}", f"{utc.month:02d}"


def _record_file_stem(record_id: str) -> str:
    """Portable filename stem: namespace colons become hyphens (Windows-safe)."""
    return record_id.replace(":", "-")


def _check_partition(record: CatalogueRecord) -> list[str]:
    path, value = record.path, record.value
    errors: list[str] = []
    record_id = value.get("id")
    if not isinstance(record_id, str) or path.stem != _record_file_stem(record_id):
        errors.append(f"{path}: filename stem must equal id with ':' normalized to '-'")
    if record.record_type == "Measurement":
        try:
            year, month = _utc_partition(value.get("measurement_time"), "measurement_time", path)
            expected = Path("measurements") / year / month
            if path.parent.relative_to(path.parents[3]) != expected:
                errors.append(f"{path}: Measurement must be stored under {expected}/ using UTC measurement_time")
        except ValueError as exc:
            errors.append(str(exc))
    elif record.record_type == "MeasurementObservation":
        try:
            year, month = _utc_partition(value.get("observed_at"), "observed_at", path)
            expected = Path("observations") / year / month
            if path.parent.relative_to(path.parents[3]) != expected:
                errors.append(f"{path}: MeasurementObservation must be stored under {expected}/ using UTC observed_at")
        except ValueError as exc:
            errors.append(str(exc))
    elif record.record_type == "Baseline" and path.parent != path.parents[1] / "baselines":
        errors.append(f"{path}: Baseline must be stored under governance/baselines/")
    elif record.record_type == "PerformanceTarget" and path.parent != path.parents[1] / "performance-targets":
        errors.append(f"{path}: PerformanceTarget must be stored under governance/performance-targets/")
    return errors


def validate_local_records(records: list[CatalogueRecord]) -> list[str]:
    errors: list[str] = []
    ids: dict[str, CatalogueRecord] = {}
    measurements: dict[str, CatalogueRecord] = {}
    observations: dict[str, CatalogueRecord] = {}
    measurement_occurrences: dict[str, str] = {}
    observation_occurrences: dict[str, str] = {}
    identity_keys: dict[tuple[str, bytes], str] = {}
    completed_events: dict[str, str] = {}

    for item in records:
        record = item.value
        record_id = record.get("id")
        if record.get("type") != item.record_type:
            errors.append(f"{item.path}: type must be {item.record_type!r}")
        if not isinstance(record_id, str):
            errors.append(f"{item.path}: id is required")
            continue
        if record_id in ids:
            errors.append(f"{item.path}: duplicate record id {record_id} (also {ids[record_id].path})")
        else:
            ids[record_id] = item
        errors.extend(_check_partition(item))
        try:
            validate_record_identity(item.record_type, record)
        except (ValueError, KeyError) as exc:
            errors.append(f"{item.path}: {exc}")

        if item.record_type == "Measurement":
            measurements[record_id] = item
            occurrence = record.get("measurement_occurrence_id")
            if isinstance(occurrence, str):
                if occurrence in measurement_occurrences:
                    errors.append(f"{item.path}: duplicate measurement_occurrence_id {occurrence}")
                measurement_occurrences[occurrence] = record_id
            logical_event = record.get("logical_measurement_event")
            if logical_event is not None and record.get("measurement_status") == "completed":
                if logical_event in completed_events:
                    errors.append(
                        f"{item.path}: logical_measurement_event {logical_event!r} is already completed "
                        f"by {completed_events[logical_event]}"
                    )
                completed_events[logical_event] = record_id

        elif item.record_type == "MeasurementObservation":
            observations[record_id] = item
            occurrence = record.get("observation_occurrence_id")
            if isinstance(occurrence, str):
                if occurrence in observation_occurrences:
                    errors.append(f"{item.path}: duplicate observation_occurrence_id {occurrence}")
                observation_occurrences[occurrence] = record_id

        elif item.record_type in {"Baseline", "PerformanceTarget"}:
            try:
                key = identity_key(item.record_type, record)
                compound = (item.record_type, key)
                if compound in identity_keys:
                    errors.append(
                        f"{item.path}: duplicate {item.record_type} identity tuple; "
                        f"first record is {identity_keys[compound]}"
                    )
                identity_keys[compound] = record_id
            except ValueError as exc:
                errors.append(f"{item.path}: {exc}")

    superseded_by: dict[str, set[str]] = {}
    for record_id, item in observations.items():
        record = item.value
        parent_id = record.get("produced_by")
        if parent_id not in measurements:
            errors.append(f"{item.path}: produced_by {parent_id!r} does not resolve to a local Measurement")
        record_state = record.get("record_state", "original")
        if record_state not in {"original", "corrected", "superseded", "invalid", "retracted"}:
            errors.append(f"{item.path}: unsupported record_state {record_state!r}")
        relationships = record.get("relationships") or []
        if not isinstance(relationships, list):
            errors.append(f"{item.path}: relationships must be an array")
            relationships = []
        relation_targets: dict[str, set[str]] = {"corrects": set(), "supersedes": set()}
        for relation in relationships:
            if not isinstance(relation, dict):
                errors.append(f"{item.path}: relationship entries must be mappings")
                continue
            relation_type = relation.get("relationship_type")
            if relation_type in relation_targets:
                if relation.get("source_id") != record_id:
                    errors.append(f"{item.path}: {relation_type} source_id must equal this observation id")
                if relation.get("status") != "active":
                    errors.append(f"{item.path}: {relation_type} relationship must have active status")
                target_id = relation.get("target_id")
                if not isinstance(target_id, str) or target_id not in observations:
                    errors.append(f"{item.path}: {relation_type} target {target_id!r} does not resolve")
                elif target_id == record_id:
                    errors.append(f"{item.path}: an observation cannot {relation_type} itself")
                else:
                    relation_targets[relation_type].add(target_id)
                    target_record = observations[target_id].value
                    if target_record.get("produced_by") != parent_id:
                        errors.append(f"{item.path}: {relation_type} target must belong to the same parent Measurement")
                    if relation_type == "supersedes":
                        superseded_by.setdefault(target_id, set()).add(record_id)

        corrects_ref = record.get("corrects_observation_ref")
        if record_state == "corrected":
            if not record.get("correction_reason"):
                errors.append(f"{item.path}: corrected observation requires correction_reason")
            if not isinstance(corrects_ref, str) or corrects_ref not in observations:
                errors.append(f"{item.path}: corrected observation must reference an existing corrects_observation_ref")
            elif corrects_ref not in relation_targets["corrects"]:
                errors.append(f"{item.path}: corrects_observation_ref must have a matching dea:corrects relationship")
        elif corrects_ref not in (None, ""):
            errors.append(f"{item.path}: corrects_observation_ref is only valid when record_state is corrected")
        if record_state != "corrected" and record.get("correction_reason") not in (None, ""):
            errors.append(f"{item.path}: correction_reason is only valid when record_state is corrected")

        if record_state == "superseded":
            if not record.get("supersedes_observation_reason"):
                errors.append(f"{item.path}: superseded observation requires supersedes_observation_reason")
        elif record.get("supersedes_observation_reason") not in (None, ""):
            errors.append(f"{item.path}: supersedes_observation_reason is only valid when record_state is superseded")

    for record_id, item in observations.items():
        if item.value.get("record_state", "original") == "superseded" and not superseded_by.get(record_id):
            errors.append(
                f"{item.path}: superseded observation must be the target of an active dea:supersedes "
                "relationship from a newer observation"
            )

    return errors


def validate_external_references(records: list[CatalogueRecord],
                                 resolver: SnapshotReferenceResolver) -> list[str]:
    errors: list[str] = []
    for item in records:
        if item.record_type == "MeasurementObservation":
            continue
        try:
            validate_record_references(item.record_type, item.value, resolver)
        except (ReferenceResolutionError, ValueError) as exc:
            errors.append(f"{item.path}: {exc}")
    return errors


def run(catalogue_root: Path = Path("."), manifest: str = "reference-snapshots.yaml") -> int:
    try:
        records = collect_records(catalogue_root)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1
    errors = validate_local_records(records)
    if records:
        try:
            pins = yaml.safe_load((catalogue_root / manifest).read_text(encoding="utf-8"))
            resolver = SnapshotReferenceResolver(pins)
            errors.extend(validate_record_schemas(records, catalogue_root, pins, resolver.fetch_text))
            errors.extend(validate_external_references(records, resolver))
        except (OSError, ValueError, yaml.YAMLError) as exc:
            errors.append(f"pinned reference/schema resolver unavailable: {exc}")
    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print(f"PASS local catalogue integrity: {len(records)} records")
    if not records:
        print("No runtime records admitted; empty catalogue is valid at this stage.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue-root", default=".")
    parser.add_argument("--manifest", default="reference-snapshots.yaml")
    args = parser.parse_args()
    return run(Path(args.catalogue_root), args.manifest)


if __name__ == "__main__":
    raise SystemExit(main())
