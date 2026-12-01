# ADR 0001: Synthetic calls generated plan-first, with a calibration / test split

Status: accepted · 2026-12-01

## Context

To say how good an AI call reviewer is, every call needs a correct score per item. Real sales calls are
private (recordings of customers, personal data, insurance details) and labelling them takes a QA
specialist hours per call. A portfolio project cannot use real calls at all.

## Decision

Generate the calls. For every call the generator first draws a **plan**: the level (0 / 1 / 2 / n/a) of
each of the 14 scorecard items, the product, the outcome, the objections. Only then does it write Polish
text from a phrase bank, choosing phrases that are exactly that level. The plan is saved as the answer
key (`data/calls/truth.jsonl`).

Rules keep the text honest: a level-0 item may not leak a phrase from a higher level of another item
(the "forbid" set: e.g. no price mentioned when item 8 is 0), inbound calls have no "permission to
talk" item, a call without objections has item 10 = n/a, and so on.

The 180 calls are split once: **calls 1-40 for calibration** (prompt and scorecard wording may change
after looking at them), **calls 41-180 held out** (scored once, with the frozen prompt).

## Consequences

- Every metric (kappa per item, red-flag precision/recall, objection F1, CRM fields) is measured, not guessed.
- The calibration rounds found real bugs in the generator (labels that contradicted the text) and weak
  phrases. They were fixed for all 180 calls before the freeze, and the history is kept in
  `results/evals/calib-r*.json`. The test calls therefore share the corrected phrase bank with the
  calibration calls: they test the reviewer on new combinations, not on new wording.
- Synthetic calls are cleaner and more regular than real ones. Numbers here are an upper bound;
  a keyword baseline does well on them (kappa 0.80 on must-says), which would not hold on real calls.
- Anyone can rebuild the same 180 calls with `scc generate` (seed 2026).
