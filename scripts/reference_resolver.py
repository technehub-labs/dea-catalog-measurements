"""Resolve measurement references against immutable owner-controlled catalogue snapshots.

This module is intended for CI/conformance-time use only. It does not perform
live catalogue lookups from deployed runtimes. Every upstream read is pinned
to a commit SHA in reference-snapshots.yaml.
"""
from __future__ import annotations

import re
import urllib.parse
import urllib.request
from typing import Any, Callable, Mapping
import yaml

FetchText = Callable[[str, str, str], str]
METRIC_REF = re.compile(r"^(?P<id>[a-z][a-z0-9-]*:[a-z0-9-]+)@(?P<version>\d+\.\d+\.\d+)$")
ALLOWED_SUBJECT_TYPES = {
    "AIMLModel", "ApplicationComponent", "AssessmentDimension",
    "BusinessCapability", "BusinessProcess", "BusinessService", "Control",
    "DataEntity", "MaturityModel", "OrganizationalUnit", "Outcome", "Policy",
    "Risk", "Service", "StrategicObjective", "Actor", "Role", "ValueStream",
}


class ReferenceResolutionError(ValueError):
    """Raised when a reference cannot be proven against its pinned owner index."""


def fetch_raw_text(repository: str, commit: str, path: str) -> str:
    """Fetch a file from an immutable public Git commit."""
    encoded_path = urllib.parse.quote(path, safe="/:@-._")
    url = f"https://raw.githubusercontent.com/{repository}/{commit}/{encoded_path}"
    request = urllib.request.Request(url, headers={"User-Agent": "OpenDEA-measurement-conformance/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def _safe_catalogue_path(value: Any) -> str:
    if not isinstance(value, str) or not value or value.startswith("/"):
        raise ReferenceResolutionError("catalogue index entry has no safe relative path")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ReferenceResolutionError(f"unsafe catalogue record path: {value!r}")
    return value


def _yaml_mapping(text: str, source: str) -> dict[str, Any]:
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ReferenceResolutionError(f"invalid YAML from {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise ReferenceResolutionError(f"{source} must parse to a YAML mapping")
    return value


class SnapshotReferenceResolver:
    def __init__(self, pins: Mapping[str, Any], fetch_text: FetchText | None = None):
        self.pins = dict(pins)
        self.fetch_text = fetch_text or fetch_raw_text
        self._indexes: dict[str, dict[str, dict[str, Any]]] = {}
        subject_types = [item.get("entity_type") for item in self.pins.get("subject_catalogues", [])]
        blocked_types = [item.get("entity_type") for item in self.pins.get("blocked_subject_types", [])]
        if len(subject_types) != len(set(subject_types)) or len(blocked_types) != len(set(blocked_types)):
            raise ReferenceResolutionError("subject type appears more than once in the snapshot manifest")
        if set(subject_types) & set(blocked_types):
            raise ReferenceResolutionError("subject type cannot be both pinned and blocked")
        declared = set(subject_types) | set(blocked_types)
        if declared != ALLOWED_SUBJECT_TYPES:
            raise ReferenceResolutionError(
                f"snapshot manifest must account for all 18 eligible subject types; "
                f"missing={sorted(ALLOWED_SUBJECT_TYPES - declared)}, "
                f"unexpected={sorted(declared - ALLOWED_SUBJECT_TYPES)}"
            )

    @classmethod
    def from_file(cls, path: str = "reference-snapshots.yaml",
                  fetch_text: FetchText | None = None) -> "SnapshotReferenceResolver":
        payload = _yaml_mapping(open(path, encoding="utf-8").read(), path)
        return cls(payload, fetch_text=fetch_text)

    def _catalogue_index(self, repository: str, commit: str) -> dict[str, dict[str, Any]]:
        cache_key = f"{repository}@{commit}"
        if cache_key in self._indexes:
            return self._indexes[cache_key]
        text = self.fetch_text(repository, commit, "CATALOG.yaml")
        payload = _yaml_mapping(text, f"{repository}@{commit}:CATALOG.yaml")
        catalog = payload.get("catalog")
        if not isinstance(catalog, dict) or not isinstance(catalog.get("entities"), list):
            raise ReferenceResolutionError(
                f"{repository}@{commit} has no catalogue.entities index"
            )
        index: dict[str, dict[str, Any]] = {}
        for entry in catalog["entities"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                raise ReferenceResolutionError(
                    f"{repository}@{commit} contains a malformed entity index entry"
                )
            entity_id = entry["id"]
            if entity_id in index:
                raise ReferenceResolutionError(
                    f"{repository}@{commit} contains duplicate entity id {entity_id}"
                )
            index[entity_id] = entry
        self._indexes[cache_key] = index
        return index

    @staticmethod
    def _require_admitted(entry: Mapping[str, Any], entity_id: str) -> None:
        state = entry.get("state")
        lifecycle = entry.get("lifecycle_status")
        if state is not None and state != "canonical":
            raise ReferenceResolutionError(f"{entity_id} is not canonical (state={state!r})")
        if lifecycle not in {"active", "admitted"}:
            raise ReferenceResolutionError(
                f"{entity_id} is not admitted for reference (lifecycle_status={lifecycle!r})"
            )

    def qualify_pinned_catalogues(self) -> dict[str, int]:
        """Fetch and structurally qualify every pinned CATALOG.yaml snapshot."""
        result: dict[str, int] = {}
        metric = self.pins["authority"]["metric_catalogue"]
        result[metric["repository"]] = len(
            self._catalogue_index(metric["repository"], metric["commit"])
        )
        for item in self.pins.get("subject_catalogues", []):
            result[item["repository"]] = len(
                self._catalogue_index(item["repository"], item["commit"])
            )
            if result[item["repository"]] == 0:
                raise ReferenceResolutionError(
                    f"{item['repository']} has an empty subject index for {item['entity_type']}"
                )
        return result

    def resolve_metric(self, metric_reference: str) -> dict[str, Any]:
        match = METRIC_REF.fullmatch(metric_reference or "")
        if not match:
            raise ReferenceResolutionError(
                "Metric reference must include an exact semantic version (id@x.y.z)"
            )
        metric_id, expected_version = match.group("id"), match.group("version")
        pin = self.pins["authority"]["metric_catalogue"]
        index = self._catalogue_index(pin["repository"], pin["commit"])
        entry = index.get(metric_id)
        if entry is None:
            raise ReferenceResolutionError(
                f"Metric {metric_id} is absent from {pin['repository']}@{pin['commit']}"
            )
        self._require_admitted(entry, metric_id)
        path = _safe_catalogue_path(entry.get("path"))
        record = _yaml_mapping(
            self.fetch_text(pin["repository"], pin["commit"], path),
            f"{pin['repository']}@{pin['commit']}:{path}",
        )
        if record.get("id") != metric_id or record.get("type") != "Metric":
            raise ReferenceResolutionError(f"Metric index path does not resolve to {metric_id}")
        actual_version = record.get("version")
        if actual_version != expected_version:
            raise ReferenceResolutionError(
                f"Metric {metric_id} is version {actual_version!r} in the pinned snapshot, "
                f"not requested version {expected_version}"
            )
        if record.get("lifecycle_status") not in {"active", "admitted"}:
            raise ReferenceResolutionError(
                f"Metric {metric_id} is not active/admitted in the pinned snapshot"
            )
        return {
            "entity_type": "PerformanceMetric",
            "id": metric_id,
            "version": actual_version,
            "repository": pin["repository"],
            "commit": pin["commit"],
            "path": path,
        }

    def resolve_subject(self, subject_id: str) -> dict[str, Any]:
        if not isinstance(subject_id, str) or not subject_id:
            raise ReferenceResolutionError("measured subject reference must be a non-empty id")
        matches: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for pin in self.pins.get("subject_catalogues", []):
            index = self._catalogue_index(pin["repository"], pin["commit"])
            entry = index.get(subject_id)
            if entry is not None:
                matches.append((pin, entry))
        if not matches:
            blocked = {
                item["entity_type"]: item.get("reason")
                for item in self.pins.get("blocked_subject_types", [])
            }
            raise ReferenceResolutionError(
                f"subject {subject_id} is not present in any pinned eligible subject catalogue; "
                f"some eligible types are unavailable: {blocked}"
            )
        if len(matches) != 1:
            owners = [pin["repository"] for pin, _ in matches]
            raise ReferenceResolutionError(
                f"subject {subject_id} is ambiguous across owner catalogues: {owners}"
            )
        pin, entry = matches[0]
        self._require_admitted(entry, subject_id)
        path = _safe_catalogue_path(entry.get("path"))
        record = _yaml_mapping(
            self.fetch_text(pin["repository"], pin["commit"], path),
            f"{pin['repository']}@{pin['commit']}:{path}",
        )
        if record.get("id") != subject_id or record.get("type") != pin["entity_type"]:
            raise ReferenceResolutionError(
                f"subject index path does not resolve to {pin['entity_type']} {subject_id}"
            )
        if record.get("lifecycle_status") not in {"active", "admitted"}:
            raise ReferenceResolutionError(
                f"subject {subject_id} is not active/admitted in the pinned snapshot"
            )
        return {
            "entity_type": pin["entity_type"],
            "id": subject_id,
            "version": record.get("version"),
            "repository": pin["repository"],
            "commit": pin["commit"],
            "path": path,
        }


def validate_record_references(record_type: str, record: Mapping[str, Any],
                                resolver: SnapshotReferenceResolver) -> list[dict[str, Any]]:
    """Resolve the external Metric and subject references carried by a governed record."""
    if record_type == "Measurement":
        metric_ref, subject_ref = record.get("applies_metric"), record.get("measures_subject")
    elif record_type == "Baseline":
        metric_ref, subject_ref = record.get("reference_metric_ref"), record.get("subject_ref")
    elif record_type == "PerformanceTarget":
        metric_ref, subject_ref = record.get("target_metric_ref"), record.get("target_subject_ref")
    elif record_type == "MeasurementObservation":
        return []
    else:
        raise ReferenceResolutionError(f"unsupported measurement record type: {record_type}")
    return [
        resolver.resolve_metric(metric_ref),
        resolver.resolve_subject(subject_ref),
    ]
