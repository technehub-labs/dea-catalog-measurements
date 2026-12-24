import unittest

import yaml
from pathlib import Path

from scripts.reference_resolver import (
    ReferenceResolutionError,
    SnapshotReferenceResolver,
    validate_record_references,
)


class ReferenceResolverTests(unittest.TestCase):
    def setUp(self):
        self.pins = yaml.safe_load(Path("reference-snapshots.yaml").read_text(encoding="utf-8"))
        self.repo_metric = "technehub-labs/dea-catalog-metrics"
        self.repo_actor = "technehub-labs/dea-catalog-actors"
        self.metric_id = "dea:metric-api-availability"
        self.actor_id = "actors:actor-customer-123abc"
        self.files = {
            (self.repo_metric, "a" * 40, "CATALOG.yaml"): yaml.safe_dump({
                "catalog": {"entities": [{
                    "id": self.metric_id,
                    "lifecycle_status": "admitted",
                    "path": "entities/metric.yaml",
                }]}
            }),
            (self.repo_metric, "a" * 40, "entities/metric.yaml"): yaml.safe_dump({
                "id": self.metric_id,
                "type": "Metric",
                "version": "1.2.0",
                "lifecycle_status": "admitted",
            }),
            (self.repo_actor, "b" * 40, "CATALOG.yaml"): yaml.safe_dump({
                "catalog": {"entities": [{
                    "id": self.actor_id,
                    "state": "canonical",
                    "lifecycle_status": "active",
                    "path": "entities/actor.yaml",
                }]}
            }),
            (self.repo_actor, "b" * 40, "entities/actor.yaml"): yaml.safe_dump({
                "id": self.actor_id,
                "type": "Actor",
                "version": "1.0.0",
                "lifecycle_status": "active",
            }),
        }
        self.pins["authority"]["metric_catalogue"] = {
            "repository": self.repo_metric, "commit": "a" * 40,
            "entity_type": "PerformanceMetric",
        }
        actor_pin = next(x for x in self.pins["subject_catalogues"] if x["entity_type"] == "Actor")
        actor_pin["repository"] = self.repo_actor
        actor_pin["commit"] = "b" * 40
        for pin in self.pins["subject_catalogues"]:
            if pin["entity_type"] != "Actor":
                self.files[(pin["repository"], pin["commit"], "CATALOG.yaml")] = yaml.safe_dump(
                    {"catalog": {"entities": []}}
                )

        def fetch_text(repository, commit, path):
            key = (repository, commit, path)
            if key not in self.files:
                raise AssertionError(f"unexpected snapshot fetch: {key}")
            return self.files[key]

        self.resolver = SnapshotReferenceResolver(self.pins, fetch_text=fetch_text)

    def test_resolves_exact_metric_version_and_actor_subject(self):
        metric = self.resolver.resolve_metric(self.metric_id + "@1.2.0")
        actor = self.resolver.resolve_subject(self.actor_id)
        self.assertEqual(metric["version"], "1.2.0")
        self.assertEqual(actor["entity_type"], "Actor")
        self.assertEqual(actor["repository"], self.repo_actor)

    def test_measurement_reference_pair_resolves(self):
        record = {
            "applies_metric": self.metric_id + "@1.2.0",
            "measures_subject": self.actor_id,
        }
        result = validate_record_references("Measurement", record, self.resolver)
        self.assertEqual([x["entity_type"] for x in result], ["PerformanceMetric", "Actor"])

    def test_wrong_metric_version_is_rejected(self):
        with self.assertRaises(ReferenceResolutionError):
            self.resolver.resolve_metric(self.metric_id + "@1.1.0")

    def test_floating_metric_reference_is_rejected(self):
        with self.assertRaises(ReferenceResolutionError):
            self.resolver.resolve_metric(self.metric_id)

    def test_unknown_subject_fails_closed(self):
        with self.assertRaises(ReferenceResolutionError):
            self.resolver.resolve_subject("actors:actor-not-in-pinned-index")

    def test_noncanonical_subject_is_rejected(self):
        entry = self.files[(self.repo_actor, "b" * 40, "CATALOG.yaml")]
        payload = yaml.safe_load(entry)
        payload["catalog"]["entities"][0]["state"] = "candidate"
        self.files[(self.repo_actor, "b" * 40, "CATALOG.yaml")] = yaml.safe_dump(payload)
        self.resolver._indexes.clear()
        with self.assertRaises(ReferenceResolutionError):
            self.resolver.resolve_subject(self.actor_id)

    def test_duplicate_subject_ids_across_catalogues_are_rejected(self):
        other = next(x for x in self.pins["subject_catalogues"] if x["entity_type"] == "Role")
        self.files[(other["repository"], other["commit"], "CATALOG.yaml")] = yaml.safe_dump({
            "catalog": {"entities": [{
                "id": self.actor_id, "state": "canonical",
                "lifecycle_status": "active", "path": "entities/actor.yaml",
            }]}
        })
        self.files[(other["repository"], other["commit"], "entities/actor.yaml")] = yaml.safe_dump({
            "id": self.actor_id, "type": "Role", "version": "1.0.0",
            "lifecycle_status": "active",
        })
        with self.assertRaises(ReferenceResolutionError):
            self.resolver.resolve_subject(self.actor_id)

    def test_manifest_accounts_for_all_18_eligible_subject_types(self):
        declared = {x["entity_type"] for x in self.pins["subject_catalogues"]}
        declared |= {x["entity_type"] for x in self.pins["blocked_subject_types"]}
        self.assertEqual(len(declared), 18)


if __name__ == "__main__":
    unittest.main()
