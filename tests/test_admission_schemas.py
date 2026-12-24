import json
import unittest
from pathlib import Path

from jsonschema import Draft7Validator
import yaml

ROOT = Path(__file__).resolve().parents[1]
PINS = yaml.safe_load((ROOT / "reference-snapshots.yaml").read_text(encoding="utf-8"))
METAMODEL_SHA = PINS["authority"]["metamodel"]["commit"]
SCHEMAS = {
    "measurement-admission.schema.json": "schemas/entities/measurement.json",
    "measurement-observation-admission.schema.json": "schemas/entities/measurement-observation.json",
    "baseline-admission.schema.json": "schemas/entities/baseline.json",
    "performance-target-admission.schema.json": "schemas/entities/performance-target.json",
}


class AdmissionSchemaTests(unittest.TestCase):
    def test_profiles_are_valid_draft7_schemas_and_pin_base_schema(self):
        for filename, base_path in SCHEMAS.items():
            with self.subTest(filename=filename):
                schema = json.loads((ROOT / "schemas" / filename).read_text())
                Draft7Validator.check_schema(schema)
                expected = (
                    "https://raw.githubusercontent.com/technehub-labs/dea-metamodel/"
                    + METAMODEL_SHA + "/" + base_path
                )
                self.assertEqual(schema["allOf"][0]["$ref"], expected)

    def test_measurement_profiles_require_occurrence_and_attribution(self):
        schema = json.loads((ROOT / "schemas/measurement-admission.schema.json").read_text())
        self.assertIn("measurement_occurrence_id", schema["allOf"][1]["required"])
        self.assertIn("responsible_party", schema["allOf"][1]["required"])

    def test_observation_profile_requires_occurrence_and_provenance(self):
        schema = json.loads((ROOT / "schemas/measurement-observation-admission.schema.json").read_text())
        required = schema["allOf"][1]["required"]
        self.assertIn("observation_occurrence_id", required)
        self.assertIn("provenance_reference", required)


if __name__ == "__main__":
    unittest.main()
