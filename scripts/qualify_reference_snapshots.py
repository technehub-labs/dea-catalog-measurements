"""Qualify pinned upstream CATALOG.yaml snapshots for measurement references."""
from __future__ import annotations

import argparse
from pathlib import Path
import yaml

from scripts.reference_resolver import SnapshotReferenceResolver


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="reference-snapshots.yaml")
    args = parser.parse_args()
    payload = yaml.safe_load(Path(args.manifest).read_text(encoding="utf-8"))
    resolver = SnapshotReferenceResolver(payload)
    counts = resolver.qualify_pinned_catalogues()
    for repository, count in sorted(counts.items()):
        print(f"PASS {repository}: {count} indexed entities")
    blocked = payload.get("blocked_subject_types", [])
    print(f"BLOCKED subject types: {len(blocked)} (fail-closed; see {args.manifest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
