# Changelog

All notable changes to this project. Dates are when the change was made.

## [1.1.0] - 2026-12-02

Presentation for business readers; no change to the measured numbers.

### Added
- A walkthrough video (under 2 minutes) with subtitles (voice-over generated with ElevenLabs) in the README and
  on the demo's About page; the scripts that made it are in `video/`.

### Changed
- README starts with a short business summary (problem, change, measured result, cost, what a pilot needs).
  Method, all metrics, commands and the repository map moved to [docs/technical.md](docs/technical.md).
- Model outputs are stored as one `raw.jsonl` per run instead of one file per call (713 → 130 files in
  `results/`). Replay reads the new file; the saved model outputs are unchanged, and replaying the frozen runs gives byte-identical reviews.
- The demo audio is stored once, in `data/audio`; the Pages workflow copies it into the site.
- Demo layout: on a call page the transcript and player stay in view while the scorecard scrolls; in practice
  the score card stays beside the conversation.

### Fixed
- Coaching cards never use an item the model did not score as a "real example", and prefer examples with
  a checked quote. In one test call (C0112) the model's answer skipped items 11-14; the demo now says
  "not scored" for those items instead of showing the internal reason, and the README lists it under
  limitations.
- The demo overview explains why the manual-check queue is long in the synthetic week.

## [1.0.0] - 2026-12-01

First public version.

### Added
- 14-item scorecard (5 legal must-says, 9 sales skills) with levels met / partly / not met / n/a.
- Synthetic data generator: 180 Polish calls from 12 sellers, plan first, then text, with an answer key
  (`scc generate`, seed 2026).
- Scoring pipeline with a pluggable AI model: Anthropic API, Claude Code CLI, replay of saved outputs,
  keyword baseline. Quotes are checked against the transcript in code.
- Evals: weighted kappa per item, red-flag precision/recall, objection F1, CRM field accuracy, pairwise
  ranking, quote verification, personal-data masking; `scc eval --min-kappa` as a quality gate.
- Personal-data masking (PESEL, phone, email, IBAN, plates, postcodes, customer name) and retention
  settings with `scc purge`.
- HubSpot-shaped CRM sync that is idempotent and keeps values a person edited by hand.
- Disputes and manager overrides with an append-only audit log.
- Seller coaching cards and a weekly manager report with a manual-check queue and processing cost.
- Practice mode: an AI customer in the terminal (`scc practice`) and three scripted scenarios with all
  96 paths pre-scored for the demo.
- 10 voiced calls (two stereo channels), on-device speech-to-text and word error rate measurement;
  the same calls scored from the speech-to-text output.
- Static demo for GitHub Pages (`scc build-site`), CI with a quality gate, five ADRs.

### Calibration and test (in order)
- Calibration round 1 (calls 1-40): the AI reviewer's disagreements exposed three generator bugs
  (labels that contradicted the text). Generator fixed; rubric clarified for items 4, 6, 10 and 14
  (scorecard 1.1, prompt score-v2).
- Round 2: remaining disagreements were mostly weak reference phrases (offer fit, objection answers,
  one closing without a recap). "Choose the lower level when unsure" limited to must-say items.
- Round 3 on the regenerated data (v3): prompt `score-v3` and scorecard 1.2 frozen.
- Held-out test (calls 41-180) scored once with Claude Sonnet 5.5 and Claude Haiku 5.5.

### Fixed
- Item 9 (no misleading statements) is met when nothing misleading was said, so it needs no quote.
  The rule that sent "met without a quote" to a person had flagged most calls for no reason.
  Fixed in code; scores did not change, only the routing.
- Practice scenario "careful pensioner": the label of one option for item 13 said "not met", but the
  rubric defines "assumed yes + weak agreement" as "partly". The label was corrected; the AI scores
  were not re-run.
- Personal-data masking on speech-to-text output: Whisper writes an ID number as digit groups or in
  words and drops the "@" from emails. The first rules hid 4 of 12 planted values in the voiced calls;
  rules for spoken forms now hide 12 of 12 (written while looking at these calls). Masking of the
  scripted calls did not change. The 10 voiced calls were re-scored from audio after the fix.
- The keyword baseline was re-run on the final data (its stored run was from an earlier data version).
- Speech-to-text cost counts both stereo channels; `random_sample_share`, `mask_before_model` and the
  default model name in `config/settings.toml` are now read by the code.
- Spoken IBANs (seven digit groups) are masked; website addresses such as "kalinowa.pl" are no longer
  mistaken for emails. Masking of the stored calls and the voiced calls did not change.
- `scc report` covers the same 180 calls as the demo (calibration and test runs of the frozen setup).
