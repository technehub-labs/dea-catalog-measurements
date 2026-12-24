"""Deterministic root, monthly and governance index generation.

CATALOG.yaml and files under indexes/ are generated outputs. The authored
metadata source is catalogue-metadata.yaml. Run with --write to regenerate or
--check in CI to prove the committed projections are current.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import yaml
from jsonschema import Draft7Validator

from scripts.catalogue_integrity import CatalogueRecord, collect_records, validate_local_records

SEMVER = re.compile(r"^\\d+\\.\\d+\\.\\d+(?:-[0-9A-Za-z.-]+)?$")
RECORD_TYPES = {
    "Measurement": "measurements",
    "MeasurementObservation": "observations",
    "Baseline": "baselines",
    "PerformanceTarget": "performance_targets",
}


def _dump_yaml(value: Any) -> str:
    return yaml.safe_dump(value, sort_keys=False, allow_unicode=True, width=120)


def _load_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected YAML mapping")
    return value


def _git_last_modified(root: Path, record: CatalogueRecord) -> str:
    relative = record.path.relative_to(root).as_posix()
    result = subprocess.run(
        ["git", "log", "-1", "--format=%cs", "--", relative],
        cwd=str(root), capture_output=True, text=True, check=False,
    )
    value = result.stdout.strip()
    if result.returncode != 0 or not re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}", value):
        raise ValueError(f"{relative}: cannot determine deterministic Git last-modified date")
    return value


def _lifecycle(record: dict[str, Any]) -> tuple[str, str]:
    lifecycle = record.get("lifecycle_status")
    if lifecycle in {"proposed", "planned", "candidate"}:
        return "candidate", "candidate"
    if lifecycle in {"active", "admitted"}:
        return "canonical", "active"
    if lifecycle == "deprecated":
        return "canonical", "deprecated"
    if lifecycle == "retired":
        return "retired", "retired"
    return "candidate", "unknown"


def _month(value: str, field: str) -> str:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must have an explicit timezone")
    return parsed.astimezone().astimezone(datetime.now().astimezone().tzinfo).strftime("%Y-%m") if False else parsed.astimezone(__import__("datetime").timezone.utc).strftime("%Y-%m")


def _record_entry(root: Path, item: CatalogueRecord,
                  last_modified: Callable[[Path, CatalogueRecord], str]) -> dict[str, Any]:
    record = item.value
    state, lifecycle = _lifecycle(record)
    version = str(record.get("version") or "0.0.0")
    if not SEMVER.fullmatch(version):
        raise ValueError(f"{item.path}: version {version!r} is not semantic version syntax")
    modified = record.get("last_modified") or last_modified(root, item)
    if not re.fullmatch(r"\\d{4}-\\d{2}-\\d{2}", str(modified)):
        raise ValueError(f"{item.path}: last_modified must be YYYY-MM-DD")
    return {
        "id": record["id"],
        "type": item.record_type,
        "state": state,
        "path": item.path.relative_to(root).as_posix(),
        "research_count": 0,
        "candidate_count": 1 if state == "candidate" else 0,
        "canonical_count": 1 if state == "canonical" else 0,
        "retired_count": 1 if state == "retired" else 0,
        "last_modified": str(modified),
        "version": version,
        "lifecycle_status": lifecycle,
    }


def render_outputs(root: Path, records: list[CatalogueRecord],
                   last_modified: Callable[[Path, CatalogueRecord], str] = _git_last_modified) -> dict[str, str]:
    metadata = _load_yaml(root / "catalogue-metadata.yaml").get("catalog")
    if not isinstance(metadata, dict):
        raise ValueError("catalogue-metadata.yaml must contain a catalog mapping")
    entries = [_record_entry(root, item, last_modified) for item in records]
    entries.sort(key=lambda entry: entry["id"])

    counts = {
        "entities": len(entries),
        "research_files": 0,
        "candidates": sum(entry["state"] == "candidate" for entry in entries),
        "canonical": sum(entry["state"] == "canonical" for entry in entries),
        "retired": sum(entry["state"] == "retired" for entry in entries),
        "open_change_requests": 0,
    }
    catalog = dict(metadata)
    catalog["entities"] = entries
    catalog["counts"] = counts
    catalog["research_registers"] = []
    catalog_payload = {"catalog": catalog}

    measurement_partitions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    observation_partitions: dict[str, list[dict[str, Any]]] = defaultdict(list)
    baselines: list[dict[str, Any]] = []
    targets: list[dict[str, Any]] = []

    for item in records:
        record = item.value
        path = item.path.relative_to(root).as_posix()
        if item.record_type == "Measurement":
            period = _month(record["measurement_time"], "measurement_time")
            measurement_partitions[period].append({
                "id": record["id"], "path": path,
                "metric_ref": record["applies_metric"],
                "subject_ref": record["measures_subject"],
                "logical_measurement_event": record.get("logical_measurement_event"),
                "measurement_occurrence_id": record["measurement_occurrence_id"],
                "measurement_time": record["measurement_time"],
                "measurement_status": record["measurement_status"],
            })
        elif item.record_type == "MeasurementObservation":
            period = _month(record["observed_at"], "observed_at")
            observation_partitions[period].append({
                "id": record["id"], "path": path,
                "produced_by": record["produced_by"],
                "observation_occurrence_id": record["observation_occurrence_id"],
                "observed_at": record["observed_at"],
                "record_state": record.get("record_state", "original"),
            })
        elif item.record_type == "Baseline":
            baselines.append({
                "id": record["id"], "path": path,
                "metric_ref": record["reference_metric_ref"],
                "subject_ref": record["subject_ref"],
                "applicable_period": record["applicable_period"],
            })
        elif item.record_type == "PerformanceTarget":
            targets.append({
                "id": record["id"], "path": path,
                "metric_ref": record["target_metric_ref"],
                "subject_ref": record["target_subject_ref"],
                "effective_period": record["effective_period"],
            })

    for group in (measurement_partitions, observation_partitions):
        for period_entries in group.values():
            period_entries.sort(key=lambda entry: entry["id"])
    baselines.sort(key=lambda entry: entry["id"])
    targets.sort(key=lambda entry: entry["id"])

    outputs: dict[str, str] = {"CATALOG.yaml": _dump_yaml(catalog_payload)}
    partition_refs = {"measurements": [], "observations": []}
    for kind, partitions in (("measurements", measurement_partitions), ("observations", observation_partitions)):
        for period in sorted(partitions):
            year, month = period.split("-")
            relative = f"indexes/{kind}/{year}/{month}.yaml"
            entries_for_period = partitions[period]
            outputs[relative] = _dump_yaml({
                "index": {
                    "kind": kind,
                    "period": period,
                    "count": len(entries_for_period),
                    "entries": entries_for_period,
                }
            })
            partition_refs[kind].append({
                "period": period, "path": relative, "count": len(entries_for_period)
            })

    governance_path = "indexes/governance.yaml"
    outputs[governance_path] = _dump_yaml({
        "index": {
            "kind": "governance",
            "baselines": baselines,
            "performance_targets": targets,
            "counts": {"baselines": len(baselines), "performance_targets": len(targets)},
        }
    })
    total = len(records)
    outputs["indexes/catalogue-index.yaml"] = _dump_yaml({
        "index": {
            "catalogue_id": catalog["id"],
            "catalogue_version": catalog["version"],
            "metamodel_version": catalog["metamodel_version"],
            "root_model_version": "v0.9.4",
            "counts": {
                "total": total,
                "measurements": len(measurement_partitions and [r for r in records if r.record_type == "Measurement"]),
                "observations": len([r for r in records if r.record_type == "MeasurementObservation"]),
                "baselines": len(baselines),
                "performance_targets": len(targets),
            },
            "partitions": partition_refs,
            "governance_index": governance_path,
        }
    })

    catalogue_schema = _load_yaml(root / "schemas/catalogue-index.schema.json")
    Draft7Validator(catalogue_schema).validate(catalog_payload)
    for relative, content in outputs.items():
        if relative.endswith(".yaml") and relative != "CATALOG.yaml":
            schema_path = root / ("schemas/governance-index.schema.json" if relative.endswith("governance.yaml") else "schemas/partition-index.schema.json" if "/measurements/" in relative or "/observations/" in relative else "schemas/root-index.schema.json")
            Draft7Validator(_load_yaml(schema_path)).validate(_load_yaml_from_text(content, relative))
    return outputs


def _load_yaml_from_text(content: str, source: str) -> dict[str, Any]:
    value = yaml.safe_load(content)
    if not isinstance(value, dict):
        raise ValueError(f"generated {source} is not a YAML mapping")
    return value


def write_outputs(root: Path, outputs: dict[str, str]) -> None:
    for relative, content in outputs.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    index_root = root / "indexes"
    if index_root.exists():
        expected = {str((root / name).resolve()) for name in outputs if name.startswith("indexes/")}
        for stale in index_root.rglob("*.yaml"):
            if str(stale.resolve()) not in expected:
                stale.unlink()


def check_outputs(root: Path, outputs: dict[str, str]) -> list[str]:
    errors = []
    expected = set(outputs)
    for relative, content in outputs.items():
        path = root / relative
        if not path.is_file():
            errors.append(f"missing generated file: {relative}")
        elif path.read_text(encoding="utf-8") != content:
            errors.append(f"stale generated file: {relative}")
    index_root = root / "indexes"
    if index_root.exists():
        actual = {p.relative_to(root).as_posix() for p in index_root.rglob("*.yaml")}
        errors.extend(f"stale generated file: {path}" for path in sorted(actual - {p for p in expected if p.startswith("indexes/")}))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--catalogue-root", default=".")
    args = parser.parse_args()
    root = Path(args.catalogue_root)
    records = collect_records(root)
    integrity_errors = validate_local_records(records)
    if integrity_errors:
        for error in integrity_errors:
            print(f"FAIL {error}")
        return 1
    try:
        outputs = render_outputs(root, records)
    except Exception as exc:
        print(f"ERROR {exc}")
        return 1
    if args.write:
        write_outputs(root, outputs)
        print(f"UPDATED {len(outputs)} deterministic catalogue/index files")
        return 0
    errors = check_outputs(root, outputs)
    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print(f"PASS deterministic catalogue/index projection: {len(records)} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
