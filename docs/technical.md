# Technical notes

The [README](../README.md) is written for people who decide whether to run a pilot. This page is for people who want to check the method, re-run the numbers or read the code.

## Method and all metrics


The numbers are measured, not claimed. Every call is **synthetic**, generated so that the correct level of every item is known (see [ADR 0001](adr/0001-synthetic-calls-with-known-answers.md)). There are 180 calls in Polish from 12 sellers, 2.3 minutes on average.

- Calls 1-40 were used to tune the prompt in three rounds.
- In those rounds the model's disagreements also exposed bugs and weak phrases in the data generator. They were fixed for all 180 calls, so the test calls come from the same corrected phrase bank (51% of the seller lines spoken in test calls, 29% of the distinct lines, also appear word for word in calibration calls).
- The prompt, the scorecard and the data were then **frozen**.
- The 140 held-out calls (41-180) were scored once.

**Test set: 140 held-out calls**

| | Claude Sonnet 5.5 | Claude Haiku 5.5 | Keyword rules (no AI) |
| --- | ---: | ---: | ---: |
| Agreement on the 5 must-says (weighted kappa, 1.0 = perfect) | **0.962** | 0.907 | 0.801 |
| Agreement on all 14 items (weighted kappa) | **0.918** | 0.893 | 0.786 |
| Exact level, all items | **94%** | 91% | 82% |
| Red flags caught (recall) | **99%** (131 of 132) | 93% (123 of 132) | 82% (108 of 132) |
| Red flags that were real (precision) | **89%** | 80% | 76% |
| Objections found (F1) | **97%** | 95% | 93% |
| CRM fields extracted right | **95%** | 94% | 89% |
| Model cost per call | $0.032 | $0.0034 | no model |
| Time per call (median) | 15.5 s | 23.8 s | – |

**Other measurements**

- **Quotes.** 99.8% of the 1,855 quotes the model gave were found in the transcript.
- **Personal data.** In the scripts, all 132 planted values (PESEL, phones, emails, plates) were masked. Speech-to-text writes them differently: on the 10 voiced calls the first rules hid only 4 of 12 values (an ID number came out in words, emails lost the "@"). Rules for the spoken forms now hide 12 of 12, but they were written while looking at these same calls, so this is not an independent test.
- **Speech to text** ([ADR 0004](adr/0004-two-channel-audio-and-on-device-asr.md)). 10 test calls were voiced and transcribed on a laptop (Apple M4) with Whisper large-v3-turbo.
  - Word error rate: 7.1% on clean audio, 7.9% on an 8 kHz phone-quality copy.
  - Speed: about 4× faster than real time.
- **From audio to score.** The same 10 calls were scored from what speech-to-text heard instead of from the script.
  - 130 of 140 item levels came out the same. Agreement with the answer key: 97.1% from the script, 92.9% from audio.
  - 9 of the 10 differences were lower scores: here recognition errors made the reviewer stricter, not more lenient.
  - One call got a false red flag: "AC" heard as "OC" turned a correct sentence into "theft is covered by OC". This is why every red flag goes to a person who can play the recording.
- **Practice scorer.** In the 96 pre-scored practice conversations, the AI gave the designed level in 519 of 544 decision moments (95%). This includes one scenario label (16 decision moments) that was corrected after the scores were seen, because the rubric agreed with the AI.

**What the numbers mean.**

- **The keyword baseline is strong here.** Its rules were written while looking at the phrase bank, and synthetic calls are regular. On real calls the gap to the AI would be larger.
- **Most demo calls go to a person.** The share is 63% of test calls, because 59% of them really contain a missed must-say: the synthetic week was built to be full of mistakes. With a real team the share depends on how often red flags happen.
- **Sonnet or Haiku?** Haiku costs about a ninth as much, but it misses more red flags (93% caught against 99%) and raises more false ones. On the must-say item "no misleading statements" its agreement is 0.73, below even the keyword rules (0.93). For compliance checks Haiku is not good enough here; Sonnet is the default. Haiku's time per call was measured while another job ran in parallel, so it is not a fair speed comparison.
- **Cost** is what the Claude Code CLI reports for the tokens used: list prices with prompt caching (the runs themselves used a Claude subscription). Without caching the same tokens cost about $0.036 per call with Sonnet; `--brain api` counts it that way. Cost scales with call length: real calls are longer than 2.3 minutes.

<details>
<summary>Cost at the team's volume (calculator, not a measurement)</summary>

| Assumption | Value |
| --- | --- |
| Calls per week | 1,200 |
| Average call length | 2.3 min (as in the synthetic set; real calls are usually longer) |
| Model cost per call (measured, Sonnet 5.5, with prompt caching) | $0.032 |
| Speech-to-text API ($0.003/min, list price on 2026-12-01; two channels billed separately) | $0.014 per call |
| **Weekly processing cost** | **≈ $55** (1,200 × $0.046) |

Running speech-to-text on your own hardware removes the second line. This is processing cost only. It does not include hosting, integration work or the time people spend on the check queue.
</details>


## Pluggable AI model

**The AI model is pluggable** ([ADR 0002](adr/0002-pluggable-brain-with-replay.md)). It can be:

- the Anthropic API;
- the Claude Code CLI;
- **replay** of saved model outputs, which needs no key;
- a keyword baseline.

Everything after the model call is plain Python and the same for every option. So CI, the tests and the demo reproduce the published numbers without any key.


## Quick start


You need Python 3.11+. This takes about 2 minutes and needs no keys.

```bash
git clone https://github.com/barinov-web/sales-call-coach.git
cd sales-call-coach
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest -q                                   # unit tests, offline
scc score --brain replay --replay-from test-sonnet-5-5 --run replay-check --split test
scc eval --run replay-check --split test --min-kappa 0.6   # quality gate: fails below 0.6
scc build-site && python3 -m http.server -d site 8000       # demo at http://localhost:8000
```

**With a live model** (copy `.env.example` to `.env`):

```bash
pip install -e ".[api]"                     # Anthropic SDK; needs ANTHROPIC_API_KEY
scc score --brain api --model claude-sonnet-5-5 --only C0041,C0042 --run my-try
scc eval --run my-try

scc practice --scenario price-driver --brain api   # talk to the AI customer in the terminal
```

`--brain cli` uses a logged-in Claude Code instead of an API key.

**Other commands:**

| Command | What it does |
| --- | --- |
| `scc generate` | Rebuilds the 180 calls (seed 2026, identical output). |
| `scc voice` / `scc asr` | Voices the calls and measures speech-to-text (macOS). |
| `scc report` | Writes the weekly report. |
| `scc crm-sync` | Pushes results to the local CRM stub, or to HubSpot with `--target hubspot`. |
| `scc purge` | Deletes stored data that is past its retention period. |


## Repository map


```
config/          scorecard, coaching tips, practice scenarios, settings (privacy, retention, cost)
data/generator/  Polish phrase bank used by the generator
data/calls/      180 synthetic calls and the answer key (data/calls/truth.jsonl)
data/audio/      10 voiced calls (MP3), timelines and speech-to-text output
src/scc/         pipeline: synth, pii, brain, scoring, evals, crm, disputes, report, training, asr
results/         every model run (raw.jsonl: model outputs, reviews.jsonl: scores), eval reports, practice results
site/            static demo (GitHub Pages), built by `scc build-site`; audio is copied in from data/audio
video/           scripts that made the walkthrough video (narration, ElevenLabs voice, screen capture, ffmpeg)
docs/adr/        design decisions
tests/           offline unit tests
```


## Design decisions


1. [Synthetic calls with known answers, calibration/test split](adr/0001-synthetic-calls-with-known-answers.md)
2. [Pluggable AI model, replay by default](adr/0002-pluggable-brain-with-replay.md)
3. [Score content, not people; humans decide](adr/0003-human-in-the-loop-and-ai-act.md)
4. [Speaker separation by stereo channel; on-device speech-to-text](adr/0004-two-channel-audio-and-on-device-asr.md)
5. [CRM updates are idempotent and never overwrite a person](adr/0005-crm-writes-never-overwrite-people.md)
