# ADR 0002: One scoring pipeline, pluggable "brains", replay by default

Status: accepted · 2026-12-01

## Context

The same scoring code has to run in three situations:

1. In production, against a paid model API.
2. During development, on the author's Claude subscription (no API bill for hundreds of test calls).
3. In CI, in the demo and on a reviewer's laptop, with **no keys at all**.

## Decision

`scc.brain` defines one small interface: take a system prompt, a user message and a JSON schema,
return structured output plus token usage. Four implementations:

| Brain | Use |
| --- | --- |
| `api` | Anthropic SDK, structured output via JSON schema. Production path. |
| `cli` | Claude Code CLI (`claude -p --json-schema …`), no tools, no session. Used for all runs in this repo. |
| `replay` | Reads the raw outputs saved by an earlier run (`results/runs/<run>/raw.jsonl`, one line per call). Default. |
| `rules` | Keyword baseline, no model. Shows what AI adds over simple rules. |

Everything after the model call (quote verification, red flags, routing to a person, CRM sync, reports)
is plain Python and identical for every brain.

## Consequences

- `scc score --brain replay` reproduces the published numbers byte for byte without a key; CI does this.
- Every run records token usage and cost: the `cli` brain stores what Claude Code reports (list prices
  with prompt caching), the `api` brain computes list prices without caching. Both are comparable across
  models even when the run itself used a subscription.
- Swapping the model (Sonnet → Haiku) is one flag; the comparison is in `results/evals/test-*.json`.
