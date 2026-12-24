import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.catalogue_integrity import (
    CatalogueRecord,
    collect_records,
    validate_local_records,
)
from scripts.measurement_identity import build_identifier


class CatalogueIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def measurement(self, occurrence, logical_event="event-2026-10", when="2026-10-31T23:30:00Z"):
        record = {
            "type": "Measurement",
            "applies_metric": "dea:metric-api-availability@1.1.0",
            "measures_subject": "actors:actor-customer-dsay5c",
            "reporting_period_start": "2026-10-01",
            "reporting_period_end": "2026-10-31",
            "logical_measurement_event": logical_event,
            "measurement_occurrence_id": occurrence,
            "measurement_time": when,
            "measurement_status": "completed",
        }
        record["id"] = build_identifier("Measurement", record)
        return record

    def observation(self, parent, occurrence, when="2026-10-31T23:45:00Z", **extra):
        record = {
            "type": "MeasurementObservation",
            "produced_by": parent,
            "observation_occurrence_id": occurrence,
            "observed_at": when,
            "record_state": "original",
            "relationships": [],
        }
        record.update(extra)
        record["id"] = build_identifier("MeasurementObservation", record)
        return record

    def write(self, relative, record):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
        return path

    @staticmethod
    def file_stem(record):
        return record["id"].replace(":", "-")

    def item(self, record_type, relative, record):
        path = self.write(relative, record)
        return CatalogueRecord(record_type, path, record)

    def test_empty_catalogue_is_valid(self):
        self.assertEqual(collect_records(self.root), [])
        self.assertEqual(validate_local_records([]), [])

    def test_valid_measurement_and_observation_parent_link(self):
        measurement = self.measurement("0192f3b8-7c00-7000-8000-000000000001")
        observation = self.observation(
            measurement["id"], "0192f3b8-7c00-7000-8000-000000000002"
        )
        records = [
            self.item("Measurement", f"measurements/2026/10/{self.file_stem(measurement)}.yaml", measurement),
            self.item("MeasurementObservation", f"observations/2026/10/{self.file_stem(observation)}.yaml", observation),
        ]
        self.assertEqual(validate_local_records(records), [])

    def test_measurement_partition_uses_utc_not_local_offset(self):
        measurement = self.measurement(
            "0192f3b8-7c00-7000-8000-000000000003",
            when="2026-10-31T23:30:00-01:00",
        )
        item = self.item("Measurement", f"measurements/2026/11/{self.file_stem(measurement)}.yaml", measurement)
        self.assertEqual(validate_local_records([item]), [])

    def test_wrong_partition_is_rejected(self):
        measurement = self.measurement("0192f3b8-7c00-7000-8000-000000000004")
        item = self.item("Measurement", f"measurements/2026/09/{self.file_stem(measurement)}.yaml", measurement)
        self.assertTrue(any("UTC measurement_time" in error for error in validate_local_records([item])))

    def test_timezone_naive_timestamp_is_rejected(self):
        measurement = self.measurement(
            "0192f3b8-7c00-7000-8000-000000000005",
            when="2026-10-31T23:30:00",
        )
        item = self.item("Measurement", f"measurements/2026/10/{self.file_stem(measurement)}.yaml", measurement)
        self.assertTrue(any("explicit timezone" in error for error in validate_local_records([item])))

    def test_two_completed_measurements_cannot_share_logical_event(self):
        first = self.measurement("0192f3b8-7c00-7000-8000-000000000006")
        second = self.measurement("0192f3b8-7c00-7000-8000-000000000007")
        items = [
            self.item("Measurement", f"measurements/2026/10/{self.file_stem(first)}.yaml", first),
            self.item("Measurement", f"measurements/2026/10/{self.file_stem(second)}.yaml", second),
        ]
        self.assertTrue(any("already completed" in error for error in validate_local_records(items)))

    def test_measurement_occurrence_uuid_must_be_unique(self):
        first = self.measurement("0192f3b8-7c00-7000-8000-000000000008", logical_event="event-a")
        second = self.measurement("0192f3b8-7c00-7000-8000-000000000008", logical_event="event-b")
        items = [
            self.item("Measurement", f"measurements/2026/10/{self.file_stem(first)}.yaml", first),
            self.item("Measurement", f"measurements/2026/10/{self.file_stem(second)}.yaml", second),
        ]
        self.assertTrue(any("duplicate measurement_occurrence_id" in error for error in validate_local_records(items)))

    def test_observation_parent_must_exist(self):
        observation = self.observation(
            "dea:measurement-" + "0" * 64,
            "0192f3b8-7c00-7000-8000-000000000009",
        )
        item = self.item("MeasurementObservation", f"observations/2026/10/{self.file_stem(observation)}.yaml", observation)
        self.assertTrue(any("does not resolve to a local Measurement" in error for error in validate_local_records([item])))

    def test_corrected_observation_requires_existing_corrected_target_and_relation(self):
        measurement = self.measurement("0192f3b8-7c00-7000-8000-000000000010")
        original = self.observation(
            measurement["id"], "0192f3b8-7c00-7000-8000-000000000011"
        )
        corrected = self.observation(
            measurement["id"],
            "0192f3b8-7c00-7000-8000-000000000012",
            record_state="corrected",
            correction_reason="Source correction",
            corrects_observation_ref=original["id"],
            relationships=[{
                "source_id": "placeholder",
                "target_id": original["id"],
                "relationship_type": "corrects",
                "status": "active",
            }],
        )
        corrected["relationships"][0]["source_id"] = corrected["id"]
        items = [
            self.item("Measurement", f"measurements/2026/10/{self.file_stem(measurement)}.yaml", measurement),
            self.item("MeasurementObservation", f"observations/2026/10/{self.file_stem(original)}.yaml", original),
            self.item("MeasurementObservation", f"observations/2026/10/{self.file_stem(corrected)}.yaml", corrected),
        ]
        self.assertEqual(validate_local_records(items), [])

    def test_superseded_observation_requires_active_supersedes_link(self):
        measurement = self.measurement("0192f3b8-7c00-7000-8000-000000000013")
        old = self.observation(
            measurement["id"],
            "0192f3b8-7c00-7000-8000-000000000014",
            record_state="superseded",
            supersedes_observation_reason="New authoritative observation",
        )
        new = self.observation(
            measurement["id"],
            "0192f3b8-7c00-7000-8000-000000000015",
            relationships=[{
                "source_id": "placeholder",
                "target_id": old["id"],
                "relationship_type": "supersedes",
                "status": "active",
            }],
        )
        new["relationships"][0]["source_id"] = new["id"]
        items = [
            self.item("Measurement", f"measurements/2026/10/{self.file_stem(measurement)}.yaml", measurement),
            self.item("MeasurementObservation", f"observations/2026/10/{self.file_stem(old)}.yaml", old),
            self.item("MeasurementObservation", f"observations/2026/10/{self.file_stem(new)}.yaml", new),
        ]
        self.assertEqual(validate_local_records(items), [])

    def test_collection_scans_only_record_yaml(self):
        measurement = self.measurement("0192f3b8-7c00-7000-8000-000000000016")
        self.write(f"measurements/2026/10/{self.file_stem(measurement)}.yaml", measurement)
        (self.root / "measurements/README.md").write_text("Documentation", encoding="utf-8")
        records = collect_records(self.root)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].record_type, "Measurement")


if __name__ == "__main__":
    unittest.main()
