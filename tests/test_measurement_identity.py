import unittest

from scripts.measurement_identity import (
    build_identifier,
    canonical_identity_bytes,
    identity_key,
    validate_metric_version_pin,
    validate_record_identity,
    validate_uuid7,
)


class MeasurementIdentityTests(unittest.TestCase):
    def setUp(self):
        self.measurement = {
            "applies_metric": "dea:metric-api-availability@1.0.0",
            "measures_subject": "systems:api-gateway",
            "reporting_period_start": "2026-10-01",
            "reporting_period_end": "2026-10-31",
            "logical_measurement_event": "availability-october",
            "measurement_occurrence_id": "0192f3b8-7c00-7000-8000-000000000001",
        }

    def test_measurement_identity_vector(self):
        self.assertEqual(
            build_identifier("Measurement", self.measurement),
            "dea:measurement-c2a5ac8198a02ea4f9d43669dc7874fe3dd88f289712af49effd087f0f1edce3",
        )

    def test_observation_identity_vector(self):
        record = {
            "produced_by": "dea:measurement-" + "0" * 64,
            "observation_occurrence_id": "0192f3b8-7c00-7000-8000-000000000002",
        }
        self.assertEqual(
            build_identifier("MeasurementObservation", record),
            "dea:measurement-observation-21c9cb4d813ad2118e956d9999b66bb935a0543db8875ee8777a1193bc9c1994",
        )

    def test_baseline_scope_is_sorted_and_deduplicated(self):
        record = {
            "reference_metric_ref": "dea:metric-api-availability@1.0.0",
            "subject_ref": "systems:api-gateway",
            "kind": "operational",
            "applicable_period": "periods:2026-q4",
            "organizational_scope": ["enterprise", "business_unit", "enterprise"],
        }
        self.assertEqual(
            build_identifier("Baseline", record),
            "dea:baseline-ca5140e615c468a323501aad7f4aa9f631e597ef8921a884219d5b3b3dd9b964",
        )

    def test_target_identity_vector_includes_null_objective(self):
        record = {
            "target_metric_ref": "dea:metric-api-availability@1.0.0",
            "target_subject_ref": "systems:api-gateway",
            "target_scope": ["business_unit", "enterprise"],
            "effective_period": "periods:2027-q1",
            "associated_objective_ref": None,
        }
        self.assertEqual(
            build_identifier("PerformanceTarget", record),
            "dea:performance-target-0fb4d3d59d6b423bf1ae0c62c078ebd5634dd5f00b5da9c402d92c9e39c456f0",
        )

    def test_mutable_fields_do_not_change_identity(self):
        first = dict(self.measurement, description="Original", version="1.0.0")
        second = dict(self.measurement, description="Revised", version="2.0.0")
        self.assertEqual(
            build_identifier("Measurement", first),
            build_identifier("Measurement", second),
        )

    def test_scope_order_does_not_change_identity(self):
        first = {"reference_metric_ref":"dea:metric-api-availability@1.0.0",
                 "subject_ref":"systems:api-gateway","kind":"operational",
                 "applicable_period":"periods:2026-q4",
                 "organizational_scope":["enterprise","business_unit"]}
        second = dict(first, organizational_scope=["business_unit","enterprise","enterprise"])
        self.assertEqual(identity_key("Baseline", first), identity_key("Baseline", second))

    def test_unicode_is_normalized_to_nfc(self):
        first = dict(self.measurement, measures_subject="systems:cafe\u0301")
        second = dict(self.measurement, measures_subject="systems:caf\u00e9")
        self.assertEqual(canonical_identity_bytes("Measurement", first),
                         canonical_identity_bytes("Measurement", second))

    def test_uuid7_rejects_other_versions(self):
        validate_uuid7("0192f3b8-7c00-7000-8000-000000000001", "occurrence")
        with self.assertRaises(ValueError):
            validate_uuid7("0192f3b8-7c00-4000-8000-000000000001", "occurrence")

    def test_metric_reference_must_be_version_pinned(self):
        validate_metric_version_pin("dea:metric-api-availability@1.0.0", "metric")
        with self.assertRaises(ValueError):
            validate_metric_version_pin("dea:metric-api-availability", "metric")

    def test_missing_identity_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            build_identifier("Measurement", {
                "measurement_occurrence_id": self.measurement["measurement_occurrence_id"]
            })

    def test_record_identifier_is_verified(self):
        record = dict(self.measurement)
        record["id"] = build_identifier("Measurement", record)
        validate_record_identity("Measurement", record)
        record["id"] = "dea:measurement-" + "0" * 64
        with self.assertRaises(ValueError):
            validate_record_identity("Measurement", record)


if __name__ == "__main__":
    unittest.main()
