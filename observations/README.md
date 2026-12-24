# Measurement observations

Store each MeasurementObservation at `observations/YYYY/MM/<record-id-with-colon-replaced-by-hyphen>.yaml`, partitioned by timezone-aware `observed_at` converted to UTC.

- `produced_by` must resolve to a Measurement in this catalogue.
- Each observation occurrence has a unique UUIDv7 `observation_occurrence_id`.
- Corrections use `record_state: corrected`, a `correction_reason`, `corrects_observation_ref`, and an active `dea:corrects` relationship to an existing observation of the same Measurement.
- Supersession uses `record_state: superseded`, a `supersedes_observation_reason`, and an active `dea:supersedes` relationship to an existing observation of the same Measurement.
- Original observations remain present; correction and supersession never overwrite history.

No MeasurementObservation records are currently admitted.
