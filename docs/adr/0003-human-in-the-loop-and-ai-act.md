# ADR 0003: Score content, not people; humans decide

Status: accepted · 2026-12-01

## Context

Scoring employees' calls with AI touches the EU AI Act: systems used to evaluate workers' performance
are high-risk (Annex III, point 4), and emotion recognition at work is prohibited (Article 5(1)(f)).
Polish insurance distribution rules make some items legal must-says (needs analysis, product documents,
no misleading claims). Sellers also need to trust the score, or coaching will not work.

## Decision

- The scorecard only asks **what was said**: questions asked, information given, claims made. No item
  scores tone, energy, confidence or emotion, and the prompt forbids it.
- Every item level must come with a **quote** from the transcript and the turn it came from. The quote is
  checked against the transcript in code; an invented or missing quote sends the call to a person.
- On the five mandatory items the prompt says "when unsure, choose the lower level". This trades
  precision for recall: a missed red flag is worse than an extra look by a person.
- Calls go to a **manual-check queue**: all red flags, all uncertain calls, plus a random 5% of the rest
  (so the AI's "clean" calls are also audited).
- Sellers see their quotes and can **dispute** any item. A team lead decides. Every dispute and every
  manual change goes to an append-only audit log; AI scores are never edited in place.
- Only *not met* on a must-say is a red flag. *Partly met* goes to the seller's coaching card and the
  weekly report, not to the queue, so the queue stays small enough to be read. A stricter team can change
  that; the trade-off is a longer queue.
- Personal data is masked before the transcript is sent to the model, including the spoken forms
  speech-to-text writes; retention per data type is set in `config/settings.toml`.

## Consequences

- On synthetic data with many planted defects, most calls go to the check queue. With real data the share
  depends on the team; the queue is the cost of the conservative setting and is shown in the report.
- This is a design for a learning project, not legal advice. A real deployment needs a DPIA, works-council
  or employee consultation, and the AI Act obligations for high-risk deployers.
