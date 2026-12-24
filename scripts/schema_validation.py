"""Execute catalogue admission profiles against pinned canonical metamodel schemas."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Mapping

from jsonschema import Draft7Validator, FormatChecker, RefResolver

from scripts.catalogue_integrity import CatalogueRecord

FetchText = Callable[[str, str, str], str]
PROFILE_PATHS = {
    "Measurement": "schemas/measurement-admission.schema.json",
    "MeasurementObservation": "schemas/measurement-observation-admission.schema.json",
    "Baseline": "schemas/baseline-admission.schema.json",
    "PerformanceTarget": "schemas/performance-target-admission.schema.json",
}
BASE_SCHEMA_PATHS = {
    "Measurement": "schemas/entities/measurement.json",
    "MeasurementObservation": "schemas/entities/measurement-observation.json",
    "Baseline": "schemas/entities/baseline.json",
    "PerformanceTarget": "schemas/entities/performance-target.json",
}
SUPPORTING_SCHEMA_PATHS = (
    "schemas/entities/entity.json",
    "schemas/relationships/relationship-instance.json",
)


class RecordSchemaValidationError(ValueError):
    """Raised when a catalogue record fails its admission profile."""


class PinnedRecordSchemaValidator:
    def __init__(self, catalogue_root: Path, pins: Mapping[str, Any],
                 fetch_text: FetchText):
        self.catalogue_root = catalogue_root
        self.pins = pins
        self.fetch_text = fetch_text
        self._validators: dict[str, Draft7Validator] = {}

    def _validator(self, record_type: str) -> Draft7Validator:
        if record_type in self._validators:
            return self._validators[record_type]
        if record_type not in PROFILE_PATHS:
            raise RecordSchemaValidationError(f"unsupported catalogue record type: {record_type}")
        metamodel = self.pins["authority"]["metamodel"]
        repository, commit = metamodel["repository"], metamodel["commit"]
        profile_path = self.catalogue_root / PROFILE_PATHS[record_type]
        try:
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            base = json.loads(self.fetch_text(repository, commit, BASE_SCHEMA_PATHS[record_type]))
            supporting = [
                json.loads(self.fetch_text(repository, commit, path))
                for path in SUPPORTING_SCHEMA_PATHS
            ]
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
            raise RecordSchemaValidationError(
                f"cannot load pinned admission schema for {record_type}: {exc}"
            ) from exc
        if not isinstance(profile.get("allOf"), list) or not profile["allOf"]:
            raise RecordSchemaValidationError(f"{PROFILE_PATHS[record_type]} has no base-schema allOf reference")
        # Embed the exact pinned base schema. Its relative refs are resolved
        # through the immutable $id documents supplied in the store.
        profile["allOf"][0] = base
        store = {}
        for schema in [base, *supporting]:
            schema_id = schema.get("$id")
            if not isinstance(schema_id, str):
                raise RecordSchemaValidationError(
                    f"pinned metamodel schema from {repository}@{commit} has no $id"
                )
            store[schema_id] = schema
        resolver = RefResolver.from_schema(profile, store=store)
        validator = Draft7Validator(profile, resolver=resolver, format_checker=FormatChecker())
        self._validators[record_type] = validator
        return validator

    def validate(self, record_type: str, record: Mapping[str, Any], path: Path | None = None) -> None:
        validator = self._validator(record_type)
        errors = sorted(
            validator.iter_errors(dict(record)),
            key=lambda error: (list(error.absolute_path), error.message),
        )
        if errors:
            location = str(path) if path is not None else record.get("id", record_type)
            details = "; ".join(
                f"{'/'.join(str(part) for part in error.absolute_path) or '<root>'}: {error.message}"
                for error in errors
            )
            raise RecordSchemaValidationError(f"{location}: {details}")


def validate_record_schemas(records: list[CatalogueRecord], catalogue_root: Path,
                            pins: Mapping[str, Any], fetch_text: FetchText) -> list[str]:
    validator = PinnedRecordSchemaValidator(catalogue_root, pins, fetch_text)
    errors: list[str] = []
    for item in records:
        try:
            validator.validate(item.record_type, item.value, item.path)
        except RecordSchemaValidationError as exc:
            errors.append(str(exc))
    return errors
