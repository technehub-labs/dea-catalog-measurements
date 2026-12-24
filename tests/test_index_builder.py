import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.catalogue_integrity import CatalogueRecord
from scripts.build_indexes import check_outputs, render_outputs, write_outputs


class DeterministicIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "schemas").mkdir()
        project_schemas = Path(__file__).resolve().parents[1] / "schemas"
        for name in (
            "catalogue-index.schema.json",
            "partition-index.schema.json",
            "governance-index.schema.json",
            "root-index.schema.json",
        ):
            (self.root / "schemas" / name).write_text(
                (project_schemas / name).read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        (self.root / "catalogue-metadata.yaml").write_text(
            (Path(__file__).resolve().parents[1] / "catalogue-metadata.yaml").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (self.root / "reference-snapshots.yaml").write_text(
            "authority:\n  root_model:\n    version: v0.9.4\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp.cleanup()

    def measurement(self, suffix, period_time):
        record_id = "dea:measurement-" + suffix * 64
        return {
            "id": record_id,
            "type": "Measurement",
            "applies_metric": "dea:metric-api-availability@1.1.0",
            "measures_subject": "actors:actor-customer-dsay5c",
            "logical_measurement_event": "event-" + suffix,
            "measurement_occurrence_id": "0192f3b8-7c00-7000-8000-000000000001",
            "measurement_time": period_time,
            "measurement_status": "completed",
            "version": "1.0.0",
            "lifecycle_status": "active",
            "last_modified": "2026-12-24",
        }

    def item(self, record_type, relative, record):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
        return CatalogueRecord(record_type, path, record)

    def render(self, records):
        return render_outputs(self.root, records, last_modified=lambda _root, _item: "2026-12-24")

    def test_empty_catalogue_has_deterministic_root_and_governance_indexes(self):
        outputs = self.render([])
        catalog = yaml.safe_load(outputs["CATALOG.yaml"])["catalog"]
        root_index = yaml.safe_load(outputs["indexes/catalogue-index.yaml"])["index"]
        governance = yaml.safe_load(outputs["indexes/governance.yaml"])["index"]
        self.assertEqual(catalog["counts"]["entities"], 0)
        self.assertEqual(root_index["counts"]["total"], 0)
        self.assertEqual(governance["counts"], {"baselines": 0, "performance_targets": 0})
        write_outputs(self.root, outputs)
        self.assertEqual(check_outputs(self.root, outputs), [])

    def test_measurements_are_partitioned_by_utc_month(self):
        first = self.measurement("a", "2026-10-31T23:30:00-01:00")
        second = self.measurement("b", "2026-10-15T12:00:00Z")
        first_item = self.item("Measurement", "measurements/2026/11/dea-measurement-" + "a" * 64 + ".yaml", first)
        second_item = self.item("Measurement", "measurements/2026/10/dea-measurement-" + "b" * 64 + ".yaml", second)
        outputs = self.render([second_item, first_item])
        november = yaml.safe_load(outputs["indexes/measurements/2026/11.yaml"])["index"]
        october = yaml.safe_load(outputs["indexes/measurements/2026/10.yaml"])["index"]
        self.assertEqual(november["period"], "2026-11")
        self.assertEqual(november["count"], 1)
        self.assertEqual(october["period"], "2026-10")
        self.assertEqual(october["count"], 1)

    def test_output_is_independent_of_input_record_order(self):
        first = self.measurement("c", "2026-10-01T00:00:00Z")
        second = self.measurement("d", "2026-10-02T00:00:00Z")
        first_item = self.item("Measurement", "measurements/2026/10/dea-measurement-" + "c" * 64 + ".yaml", first)
        second_item = self.item("Measurement", "measurements/2026/10/dea-measurement-" + "d" * 64 + ".yaml", second)
        self.assertEqual(self.render([first_item, second_item]), self.render([second_item, first_item]))

    def test_check_detects_stale_and_missing_outputs(self):
        outputs = self.render([])
        self.assertTrue(any("missing generated file" in error for error in check_outputs(self.root, outputs)))
        write_outputs(self.root, outputs)
        self.assertEqual(check_outputs(self.root, outputs), [])
        (self.root / "indexes/governance.yaml").write_text("stale: true\n", encoding="utf-8")
        self.assertTrue(any("stale generated file" in error for error in check_outputs(self.root, outputs)))

    def test_write_removes_stale_generated_index_shards(self):
        outputs = self.render([])
        stale = self.root / "indexes/measurements/2025/01.yaml"
        stale.parent.mkdir(parents=True)
        stale.write_text("stale: true\n", encoding="utf-8")
        write_outputs(self.root, outputs)
        self.assertFalse(stale.exists())


if __name__ == "__main__":
    unittest.main()
