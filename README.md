# Sales Call Coach

**Every sales call reviewed against one scorecard, with a quote from the call behind each score. The results then go into the CRM, a coaching card for each seller and a weekly report for the manager.**

[![Live demo](https://img.shields.io/badge/Live_demo-open-1f5f5b?style=for-the-badge)](https://barinov-web.github.io/sales-call-coach/)
[![CI](https://github.com/barinov-web/sales-call-coach/actions/workflows/ci.yml/badge.svg)](https://github.com/barinov-web/sales-call-coach/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

[![Call review: transcript with audio on the left, scorecard with quotes on the right](docs/img/call.png)](https://barinov-web.github.io/sales-call-coach/#/call/C0065)

The demo opens in the browser and needs no install and no keys. It has five parts:

- a manager overview;
- 180 reviewed calls, 10 of them with audio;
- a coaching card per seller;
- a practice mode (scripted choices in the demo; a live AI customer runs in the terminal);
- a page with the quality numbers.

---

## The problem

Scenario: a phone sales team of 35 people at an insurer makes about 1,200 calls a week, selling car insurance (OC, OC+AC) and home insurance. A team lead has time to listen to only a few calls in 100. The rest stay unseen:

- **Legal must-says get missed.** Polish insurance distribution law requires a needs analysis (APK). The seller must also give a recording notice and the product documents (IPID and the policy terms, OWU), and must not mislead the customer.
- **Deals get lost.** Nobody sees why.
- **New sellers learn slowly.** Feedback comes from a handful of their calls.

The demo shows a sample from one week: 180 calls from 12 sellers.

## What it does

| Step | What happens |
| --- | --- |
| **Speech to text** | The seller and the customer are recorded on separate stereo channels. Each channel is transcribed on its own, so the system always knows who said what. |
| **Privacy** | Personal data is masked before the transcript is sent to a model: PESEL ID number, phone, email, IBAN, car plates, postcodes and the customer's name, also in the spoken forms speech-to-text writes ("81 775 882 252"). Retention periods per data type are set in `config/settings.toml`, and `scc purge` applies them to a file store. |
| **Scorecard** | The AI scores 14 items: 5 legal must-says and 9 sales skills. Each item gets *met*, *partly* or *not met*, plus a reason. The quote behind the level is checked in code against the transcript. |
| **Red flags** | A missed must-say (items 2, 4, 7, 9, 11) is a red flag. All red flags go to a person. So do calls where the AI's quotes do not check out, and a random 5% of the rest. |
| **CRM** | The deal is updated with HubSpot field names: stage, amount, next step, close date and the objections heard. A field a person edited by hand is never overwritten. Running the sync twice changes nothing. |
| **Coaching** | Each seller gets their two weakest items, a real example from their own calls, a phrase to try, and a practice scenario that trains that item. |
| **Weekly report** | Scores per item and per seller, the manual-check queue and the processing cost. |
| **Disputes** | A seller can dispute any item; a team lead decides. Every change goes to an append-only audit log. AI scores are never edited in place. |
| **Practice** | In the terminal (`scc practice`), sellers talk freely to an AI customer: a price comparer, a careful pensioner or a rushed young driver. The same scorecard scores the conversation. The web demo has no keys, so it offers a scripted version: choices at five moments, every path scored in advance by the same model. |

<details>
<summary>The 14 scorecard items</summary>

| # | Item | Must-say |
| --- | --- | :---: |
| 1 | Introduction and purpose | |
| 2 | Recording notice | ● |
| 3 | Reason we may call (outbound calls) | |
| 4 | Needs analysis (APK) before the offer | ● |
| 5 | Risks and exclusions check | |
| 6 | Offer matches the needs the customer named | |
| 7 | Objective product information, incl. at least one exclusion or limit | ● |
| 8 | Price, period and payment | |
| 9 | No misleading statements (fake deadlines, fake cover, "no exclusions") | ● |
| 10 | Objection handling | |
| 11 | Documents (IPID / OWU) before the decision, and how they are sent | ● |
| 12 | Seller status and pay | |
| 13 | Clear customer decision | |
| 14 | Next step and summary | |

Full levels and notes: [`config/scorecard.json`](config/scorecard.json).
</details>

## Results

The numbers are measured, not claimed. Every call is **synthetic**, generated so that the correct level of every item is known (see [ADR 0001](docs/adr/0001-synthetic-calls-with-known-answers.md)). There are 180 calls in Polish from 12 sellers, 2.3 minutes on average.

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
- **Speech to text** ([ADR 0004](docs/adr/0004-two-channel-audio-and-on-device-asr.md)). 10 test calls were voiced and transcribed on a laptop (Apple M4) with Whisper large-v3-turbo.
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

## How it works

```mermaid
flowchart LR
    A["Call recording<br/>stereo: seller | customer"] --> B["Speech to text<br/>per channel"]
    B --> C["Mask personal data"]
    C --> D["AI reviewer<br/>14 items, quote per item"]
    D --> E{"Checks in code<br/>quotes found?<br/>red flags?"}
    E -->|"red flag, unsure,<br/>5% random"| F["Manual-check queue"]
    F --> G["Disputes and overrides<br/>append-only audit log"]
    E --> H["CRM update<br/>idempotent, keeps human edits"]
    E --> I["Seller coaching card"]
    E --> J["Weekly manager report<br/>+ processing cost"]
    I --> K["Practice with an AI customer<br/>same scorecard"]
```

**The AI model is pluggable** ([ADR 0002](docs/adr/0002-pluggable-brain-with-replay.md)). It can be:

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

## Principles

[ADR 0003](docs/adr/0003-human-in-the-loop-and-ai-act.md) explains these rules.

- **Score what was said, never tone or emotion.** The EU AI Act bans emotion recognition at work. It also treats systems that evaluate workers as high-risk.
- **Every score shows its evidence.** Sellers see the quote and the moment in the call behind each level.
- **People decide.** Disputes go to a team lead. Corrections sit on top of the AI score and are logged; they never replace it.
- **When unsure on a must-say, choose the lower level.** A missed red flag costs more than an extra check.
- **Personal data is masked first,** and every data type has a retention period.

## Repository map

```
config/          scorecard, coaching tips, practice scenarios, settings (privacy, retention, cost)
data/generator/  Polish phrase bank used by the generator
data/calls/      180 synthetic calls and the answer key (data/calls/truth.jsonl)
data/audio/      10 voiced calls (MP3), timelines and speech-to-text output
src/scc/         pipeline: synth, pii, brain, scoring, evals, crm, disputes, report, training, asr
results/         every model run (raw outputs + reviews), eval reports, practice results
site/            static demo (GitHub Pages), built by `scc build-site`
docs/adr/        design decisions
tests/           offline unit tests
```

## Design decisions

1. [Synthetic calls with known answers, calibration/test split](docs/adr/0001-synthetic-calls-with-known-answers.md)
2. [Pluggable AI model, replay by default](docs/adr/0002-pluggable-brain-with-replay.md)
3. [Score content, not people; humans decide](docs/adr/0003-human-in-the-loop-and-ai-act.md)
4. [Speaker separation by stereo channel; on-device speech-to-text](docs/adr/0004-two-channel-audio-and-on-device-asr.md)
5. [CRM updates are idempotent and never overwrite a person](docs/adr/0005-crm-writes-never-overwrite-people.md)

## Limitations & next steps

- **Synthetic data.** The calls come from a phrase bank, so they are cleaner and more regular than real calls. The numbers above are an upper bound. A pilot on a few hundred real, labelled calls is the next step before any decision.
- **"Lost" vs "follow-up".** CRM outcome accuracy is 73%, the weakest field. In 37 calls the customer said no, but the seller promised to email the offer. The answer key calls that "lost"; the model calls it "follow-up". A real team would settle this in its CRM rules. The prompt was not changed after the test run.
- **Weakest items** are objection handling (kappa 0.74) and offer-matches-needs (0.82). Both need judgement about how well something was done, not only whether it was said.
- **Synthetic voices.** The audio comes from the built-in macOS Polish voice. Real phone speech is harder. The [Polish ASR Leaderboard](https://huggingface.co/blog/michaljunczyk/introducing-polish-asr-leaderboard) reports a median word error rate of about 32% on conversational speech.
- **Mono recordings** would need a speaker-separation model. The current setup assumes the phone system records two channels.
- **Partly met must-says are not red flags.** A red flag means *not met*. A call where the documents were promised only after the contract (item 11, partly) shows up in the seller's coaching card and the weekly report. It reaches a person only through the 5% random sample. A stricter team could route partly met must-says to the queue too; it would make the queue longer.
- **Personal data rules are patterns,** not a model. They catch IDs, phones, emails, IBANs, plates, postcodes and the customer's own name. Other people's names said in passing are not caught. An email heard without the "@" is caught only in the common forms (initial + surname, or a name with digits).
- **Not built yet:** production storage (`scc purge` works on a file store; a real deployment would apply the retention periods in its database), login and roles, a real HubSpot portal with the `scc_*` custom properties, a dashboard trend over many weeks, and monitoring for drift once the team's phrasing changes.

## How this was built

Built with AI coding agents (Claude Code). The agents wrote part of the code from my specs; I designed the logic and the scorecard, reviewed and corrected the code, and tested it.

The order of the work is in the [CHANGELOG](CHANGELOG.md) ("Calibration and test") and in `results/evals/calib-r*.json`. One example: in calibration round 1, the disagreements showed that the AI reviewer was right and the test data generator was wrong in three places. The generator was fixed before the prompt was frozen, and the held-out test ran only after that.

## About this project

**Demo scenario: fictional company, synthetic data.** "TU Kalinowa", its sellers and its customers are invented. Personal data in the calls is fake: ID numbers fail the PESEL checksum, phone numbers start with 999, emails use example.com. The project was made as a portfolio case study.

The scorecard follows Polish insurance distribution rules and the EU AI Act. **This is a learning project, not legal advice.**

[CHANGELOG](CHANGELOG.md) · [MIT License](LICENSE) · Author: [Dmytro Barinov](https://www.linkedin.com/in/dmytro-barinov-headpills)
