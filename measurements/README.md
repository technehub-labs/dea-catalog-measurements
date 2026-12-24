# Measurement records

Measurements are immutable execution records. Store each record at `measurements/YYYY/MM/<record-id-with-colon-replaced-by-hyphen>.yaml`, where `YYYY/MM` is derived from the record's timezone-aware `measurement_time` after conversion to UTC.

- The filename stem must equal the record's deterministic `id`.
- Each execution attempt has a unique UUIDv7 `measurement_occurrence_id`.
- Metric references must pin an exact semantic version.
- Subject references must resolve against an eligible, owner-controlled catalogue snapshot.
- Two completed records may not claim the same non-null `logical_measurement_event`.

No Measurement records are currently admitted. The directory convention is established for the later admission tranche.
