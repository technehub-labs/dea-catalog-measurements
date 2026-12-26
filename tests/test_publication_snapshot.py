import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.reference_resolver import ALLOWED_SUBJECT_TYPES

from scripts.publication_snapshot import artifact_hashes, evaluate_readiness, publish_snapshot


class PublicationReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for directory in ("indexes", "governance"):
            (self.root / directory).mkdir()
        (self.root / "CATALOG.yaml").write_text(yaml.safe_dump({"catalog": {"status": "draft", "version": "0.0.0"}}))
        (self.root / "indexes/catalogue-index.yaml").write_text(yaml.safe_dump({"index": {"counts": {"total": 0}}}))
        self.pins = {
            "authority": {
                "root_model": {"repository": "root/model", "commit": "a" * 40},
                "metamodel": {"repository": "root/meta", "commit": "b" * 40},
                "metric_catalogue": {"repository": "root/metrics", "commit": "c" * 40},
            },
            "subject_catalogues": [],
            "blocked_subject_types": [{"entity_type": name, "reason": "fixture"} for name in sorted(ALLOWED_SUBJECT_TYPES)],
        }
        (self.root / "reference-snapshots.yaml").write_text(yaml.safe_dump(self.pins))
        policy = {
            "publication": {"status": "not-approved"},
            "retention": {"status": "not-approved", "durations": None, "automatic_deletion": False},
            "controls": {
                "snapshot_publication_requires_all_gates": True,
                "snapshots_are_immutable": True,
                "overwrite_existing_snapshot": False,
                "deletion_enabled": False,
            },
        }
        (self.root / "governance/publication-policy.yaml").write_text(yaml.safe_dump(policy))

    def tearDown(self):
        self.temp.cleanup()

    def fake_fetch(self, repository, commit, path):
        if repository == "root/metrics":
            return yaml.safe_dump({"catalog": {"entities": []}})
        if repository == "root/model":
            entities = [{"entity_id": key, "status": "planned"} for key in (
                "dea:entity-measurement", "dea:entity-measurement-observation",
                "dea:entity-baseline", "dea:entity-performance-target")]
            return yaml.safe_dump({"allocation": {"entities": entities}})
        entities = [{"id": key, "lifecycle": "proposed"} for key in (
            "dea:Measurement", "dea:MeasurementObservation", "dea:Baseline", "dea:PerformanceTarget")]
        return yaml.safe_dump({"entities": entities})

    def test_current_state_is_blocked_for_all_known_gates(self):
        result = evaluate_readiness(self.root, self.fake_fetch)
        self.assertFalse(result["ready"])
        self.assertTrue(any("catalogue status" in item for item in result["blockers"]))
        self.assertTrue(any("runtime record" in item for item in result["blockers"]))
        self.assertTrue(any("subject types" in item for item in result["blockers"]))
        self.assertTrue(any("OpenDEAM allocation" in item for item in result["blockers"]))
        self.assertTrue(any("metamodel entity lifecycle" in item for item in result["blockers"]))
        self.assertTrue(any("retention policy" in item for item in result["blockers"]))
        self.assertFalse((self.root / "snapshots").exists())

    def test_publish_refuses_blocked_state_without_creating_snapshot(self):
        result = evaluate_readiness(self.root, self.fake_fetch)
        with self.assertRaises(RuntimeError):
            publish_snapshot(self.root, result)
        self.assertFalse((self.root / "snapshots").exists())

    def test_snapshot_hashes_include_record_and_schema_payloads(self):\n        record = self.root / "entities/baseline/example.yaml"\n        record.parent.mkdir(parents=True)\n        record.write_text("id: dea:baseline-example\\n", encoding="utf-8")\n        schema = self.root / "schemas/admission.json"\n        schema.parent.mkdir(parents=True)\n        schema.write_text("{\\\"type\\\": \\\"object\\\"}\\n", encoding="utf-8")\n        hashes = artifact_hashes(self.root)\n        self.assertIn("entities/baseline/example.yaml", hashes)\n        self.assertIn("schemas/admission.json", hashes)\n        self.assertEqual(len(hashes["entities/baseline/example.yaml"]), 64)\n\n    def test_automatic_deletion_cannot_be_enabled(self):
        policy = yaml.safe_load((self.root / "governance/publication-policy.yaml").read_text())
        policy["retention"]["automatic_deletion"] = True
        (self.root / "governance/publication-policy.yaml").write_text(yaml.safe_dump(policy))
        result = evaluate_readiness(self.root, self.fake_fetch)
        self.assertTrue(any("automatic deletion" in item for item in result["blockers"]))


if __name__ == "__main__":
    unittest.main()
