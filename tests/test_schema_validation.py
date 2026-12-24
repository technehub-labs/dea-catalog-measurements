import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.schema_validation import (
    PinnedRecordSchemaValidator,
    RecordSchemaValidationError,
    validate_record_schemas,
    qualify_schema_bundle,
)


class PinnedSchemaValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "schemas").mkdir()
        self.profile = {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "$id": "https://example.test/profiles/measurement-admission.schema.json",
            "allOf": [
                {"$ref": "https://raw.example.test/metamodel/measurement.json"},
                {
                    "type": "object",
                    "required": ["responsible_party"],
                    "properties": {"responsible_party": {"type": "string", "minLength": 1}},
                },
            ],
        }
        (self.root / "schemas/measurement-admission.schema.json").write_text(
            json.dumps(self.profile), encoding="utf-8"
        )
        project_schemas = Path(__file__).resolve().parents[1] / "schemas"
        for profile_name in (
            "measurement-observation-admission.schema.json",
            "baseline-admission.schema.json",
            "performance-target-admission.schema.json",
        ):
            (self.root / "schemas" / profile_name).write_text(
                (project_schemas / profile_name).read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        self.base = {
            "$id": "https://example.test/schemas/entities/measurement.json",
            "type": "object",
            "required": ["type", "metadata", "relationships"],
            "properties": {
                "type": {"const": "Measurement"},
                "metadata": {"$ref": "entity.json#/properties/metadata"},
                "relationships": {
                    "type": "array",
                    "items": {"$ref": "../relationships/relationship-instance.json"},
                },
            },
        }
        self.entity = {
            "$id": "https://example.test/schemas/entities/entity.json",
            "type": "object",
            "properties": {
                "metadata": {
                    "type": "object",
                    "required": ["source"],
                    "properties": {"source": {"type": "string", "minLength": 1}},
                }
            },
        }
        self.relationship = {
            "$id": "https://example.test/schemas/relationships/relationship-instance.json",
            "type": "object",
            "required": ["source_id", "target_id", "relationship_type"],
            "properties": {
                "source_id": {"type": "string"},
                "target_id": {"type": "string"},
                "relationship_type": {"type": "string"},
            },
        }
        self.pins = {
            "authority": {
                "metamodel": {
                    "repository": "technehub-labs/dea-metamodel",
                    "commit": "a" * 40,
                }
            }
        }
        self.fetches = []

        def fetch_text(repository, commit, path):
            self.fetches.append((repository, commit, path))
            base_schemas = {
                "schemas/entities/measurement.json": self.base,
                "schemas/entities/measurement-observation.json": {
                    "$id": "https://example.test/schemas/entities/measurement-observation.json",
                    "type": "object",
                },
                "schemas/entities/baseline.json": {
                    "$id": "https://example.test/schemas/entities/baseline.json",
                    "type": "object",
                },
                "schemas/entities/performance-target.json": {
                    "$id": "https://example.test/schemas/entities/performance-target.json",
                    "type": "object",
                },
                "schemas/entities/entity.json": self.entity,
                "schemas/relationships/relationship-instance.json": self.relationship,
            }
            return json.dumps(base_schemas[path])

        self.fetch_text = fetch_text
        self.validator = PinnedRecordSchemaValidator(self.root, self.pins, fetch_text)

    def tearDown(self):
        self.temp.cleanup()

    def valid_record(self):
        return {
            "type": "Measurement",
            "metadata": {"source": "instrument"},
            "relationships": [{
                "source_id": "dea:measurement-" + "1" * 64,
                "target_id": "systems:api-gateway",
                "relationship_type": "measures",
            }],
            "responsible_party": "operations-team",
        }

    def test_valid_record_resolves_nested_pinned_schema_refs(self):
        self.validator.validate("Measurement", self.valid_record())
        self.assertEqual(len(self.fetches), 3)

    def test_missing_nested_metadata_field_is_rejected(self):
        record = self.valid_record()
        record["metadata"] = {}
        with self.assertRaises(RecordSchemaValidationError):
            self.validator.validate("Measurement", record)

    def test_invalid_relationship_instance_is_rejected(self):
        record = self.valid_record()
        record["relationships"][0].pop("relationship_type")
        with self.assertRaises(RecordSchemaValidationError):
            self.validator.validate("Measurement", record)

    def test_schema_bundle_preflight_resolves_all_nested_refs(self):
        resolved = qualify_schema_bundle(self.root, self.pins, self.fetch_text)
        self.assertIn("entity.json#/properties/metadata", resolved["Measurement"])
        self.assertIn("../relationships/relationship-instance.json", resolved["Measurement"])
        self.assertEqual(set(resolved), {"Measurement", "MeasurementObservation", "Baseline", "PerformanceTarget"})

    def test_catalogue_record_batch_reports_schema_failures(self):
        valid = SimpleNamespace(record_type="Measurement", value=self.valid_record(), path=Path("valid.yaml"))
        invalid_record = self.valid_record()
        invalid_record["responsible_party"] = ""
        invalid = SimpleNamespace(record_type="Measurement", value=invalid_record, path=Path("invalid.yaml"))
        errors = validate_record_schemas([valid, invalid], self.root, self.pins, self.fetch_text)
        self.assertEqual(len(errors), 1)
        self.assertIn("invalid.yaml", errors[0])


if __name__ == "__main__":
    unittest.main()
