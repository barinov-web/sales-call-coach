# ADR 0005: CRM updates are idempotent and never overwrite a person

Status: accepted · 2026-12-01

## Context

After each call the deal in the CRM should get the product, outcome, premium, next step and close date.
Two things break trust in automatic CRM updates: duplicates when a job runs twice, and a robot
overwriting what a team lead typed by hand.

## Decision

- Properties follow HubSpot's deal model (`dealstage`, `amount`, `closedate`, `hs_next_step`, plus
  custom `scc_*` properties). `HubSpotCRM` talks to the v3 API; `LocalCRM` is a JSON file with the same
  interface, used in tests and the demo.
- The sync records which properties it wrote (`scc_ai_written`). Before writing, it compares the current
  value with what it wrote last time: if a person changed it since, the person's value is kept and the
  conflict is reported.
- Each call id is stored in `scc_synced_calls`; the note for a call has a fixed id. Running the sync again
  writes nothing.

## Consequences

- Safe to re-run after a failure or a re-score.
- Tests cover: first write, second run is a no-op, manual edit is kept.
- A real portal needs the custom `scc_*` properties created once (listed in the README).
