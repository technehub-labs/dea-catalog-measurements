"""Canonical identity-key hashing for dea-catalog-measurements.

The identity tuples and encoding are normative in CR-MET-027. Mutable record
content is deliberately excluded from every identifier.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import uuid
from typing import Any, Mapping

UUID7_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
METRIC_REF_PATTERN = re.compile(
    r"^[a-z][a-z0-9-]*:[a-z0-9-]+@\d+\.\d+\.\d+$"
)

IDENTITY_FIELDS = {
    "Measurement": (
        "applies_metric", "measures_subject", "reporting_period_start",
        "reporting_period_end", "logical_measurement_event",
        "measurement_occurrence_id",
    ),
    "MeasurementObservation": ("produced_by", "observation_occurrence_id"),
    "Baseline": (
        "reference_metric_ref", "subject_ref", "kind", "applicable_period",
        "organizational_scope",
    ),
    "PerformanceTarget": (
        "target_metric_ref", "target_subject_ref", "target_scope",
        "effective_period", "associated_objective_ref",
    ),
}
REQUIRED_IDENTITY_FIELDS = {
    "Measurement": ("applies_metric", "measures_subject", "measurement_occurrence_id"),
    "MeasurementObservation": ("produced_by", "observation_occurrence_id"),
    "Baseline": ("reference_metric_ref", "subject_ref", "kind", "applicable_period", "organizational_scope"),
    "PerformanceTarget": ("target_metric_ref", "target_subject_ref", "target_scope", "effective_period"),
}
PREFIXES = {
    "Measurement": "dea:measurement-",
    "MeasurementObservation": "dea:measurement-observation-",
    "Baseline": "dea:baseline-",
    "PerformanceTarget": "dea:performance-target-",
}


def _normalise(value: Any) -> Any:
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, list):
        return [_normalise(item) for item in value]
    if isinstance(value, dict):
        return {_normalise(key): _normalise(item) for key, item in value.items()}
    return value


def identity_tuple(record_type: str, record: Mapping[str, Any]) -> dict[str, Any]:
    """Return the immutable identity tuple; absent optional keys become null."""
    if record_type not in IDENTITY_FIELDS:
        raise ValueError(f"unsupported record type: {record_type}")
    missing = [key for key in REQUIRED_IDENTITY_FIELDS[record_type] if record.get(key) is None]
    if missing:
        raise ValueError(f"missing identity fields for {record_type}: {', '.join(missing)}")
    result = {key: record.get(key) for key in IDENTITY_FIELDS[record_type]}
    scope_key = "organizational_scope" if record_type == "Baseline" else "target_scope"
    if record_type in {"Baseline", "PerformanceTarget"}:
        scope = result[scope_key]
        if isinstance(scope, list):
            if not all(isinstance(item, str) for item in scope):
                raise ValueError(f"{scope_key} array must contain only strings")
            result[scope_key] = sorted({unicodedata.normalize("NFC", item) for item in scope})
        elif not isinstance(scope, str) or not scope.strip():
            raise ValueError(f"{scope_key} must be a non-empty string or string array")
    return _normalise(result)


def canonical_identity_bytes(record_type: str, record: Mapping[str, Any]) -> bytes:
    """UTF-8 JSON, lexicographic object keys, compact separators, NFC strings."""
    value = identity_tuple(record_type, record)
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def identity_digest(record_type: str, record: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_identity_bytes(record_type, record)).hexdigest()


def build_identifier(record_type: str, record: Mapping[str, Any]) -> str:
    return PREFIXES[record_type] + identity_digest(record_type, record)


def validate_uuid7(value: Any, field: str) -> None:
    if not isinstance(value, str) or not UUID7_PATTERN.fullmatch(value):
        raise ValueError(f"{field} must be a canonical lowercase UUIDv7")
    try:
        parsed = uuid.UUID(value)
    except ValueError as exc:
        raise ValueError(f"{field} is not a valid UUID") from exc
    if parsed.version != 7 or parsed.variant != uuid.RFC_4122:
        raise ValueError(f"{field} must be an RFC 4122 UUIDv7")


def validate_metric_version_pin(value: Any, field: str) -> None:
    if not isinstance(value, str) or not METRIC_REF_PATTERN.fullmatch(value):
        raise ValueError(f"{field} must pin an exact semantic version")


def validate_record_identity(record_type: str, record: Mapping[str, Any]) -> None:
    """Validate occurrence identity and verify the record's catalogue identifier."""
    if record_type == "Measurement":
        validate_uuid7(record.get("measurement_occurrence_id"), "measurement_occurrence_id")
        validate_metric_version_pin(record.get("applies_metric"), "applies_metric")
    elif record_type == "MeasurementObservation":
        validate_uuid7(record.get("observation_occurrence_id"), "observation_occurrence_id")
        parent = record.get("produced_by")
        if not isinstance(parent, str) or not re.fullmatch(r"^dea:measurement-[0-9a-f]{64}$", parent):
            raise ValueError("produced_by must reference a catalogue Measurement identifier")
    elif record_type == "Baseline":
        validate_metric_version_pin(record.get("reference_metric_ref"), "reference_metric_ref")
    elif record_type == "PerformanceTarget":
        validate_metric_version_pin(record.get("target_metric_ref"), "target_metric_ref")
    else:
        raise ValueError(f"unsupported record type: {record_type}")

    expected = build_identifier(record_type, record)
    if record.get("id") != expected:
        raise ValueError(f"id does not match immutable identity tuple; expected {expected}")


def identity_key(record_type: str, record: Mapping[str, Any]) -> bytes:
    """Stable byte key for duplicate-identity detection in generated indexes."""
    return canonical_identity_bytes(record_type, record)
