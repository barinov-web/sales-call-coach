# Sales Call Coach

**Every sales call reviewed against one scorecard, with a quote from the call behind each score. The results then go into the CRM, a coaching card for each seller and a weekly report for the manager.**

[![Live demo](https://img.shields.io/badge/Live_demo-open-1f5f5b?style=for-the-badge)](https://barinov-web.github.io/sales-call-coach/)
[![CI](https://github.com/barinov-web/sales-call-coach/actions/workflows/ci.yml/badge.svg)](https://github.com/barinov-web/sales-call-coach/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776ab)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

https://github.com/user-attachments/assets/c0c05839-993f-4c60-949c-18d17289582d

*A walkthrough of the demo (under 2 minutes), with subtitles. The voice-over is generated with ElevenLabs. If it does not play here, [open the video](https://barinov-web.github.io/sales-call-coach/video/walkthrough.mp4).*

## In short

- **Problem.** A team lead can listen to only a few calls in 100. Missed legal must-says and the reasons deals are lost stay unseen.
- **What changes.** Every call is checked against the same 14-item scorecard, and each score shows the quote from the call behind it. Missed must-says go to a person. The CRM deal is updated without overwriting what people typed. Each seller gets a coaching card.
- **Measured on 140 synthetic test calls.** The AI caught 131 of 132 missed legal must-says. It gave the same score as the answer key on 94% of scorecard items. Simple keyword rules caught 108 of 132.
- **Cost.** About 4.6 cents per call for the AI model and speech-to-text. For 1,200 calls a week, about $55. Processing only, without hosting and integration.
- **What a pilot needs.** Call recordings with the seller and the customer on separate channels, a few hundred real calls scored by a team lead, and a test CRM account. Then compare the AI with the team lead and decide.
- **Limits.** The calls are synthetic, so these numbers are an upper bound. Details are in [Limitations](#limitations--next-steps).

[![Call review: transcript with audio on the left, scorecard with quotes on the right](docs/img/call.png)](https://barinov-web.github.io/sales-call-coach/#/call/C0065)

The demo opens in the browser and needs no install, no account and no API key. It has five parts:

- a manager overview;
- 180 reviewed calls, 10 of them with audio;
- a coaching card per seller;
- a practice mode (scripted choices in the demo; a live AI customer runs in the terminal);
- a page with the quality numbers.

---

## The problem

Scenario: a phone sales team of 35 people at an insurer makes about 1,200 calls a week, selling car insurance (OC, the compulsory third-party cover, and AC, cover for damage to or theft of your own car) and home insurance. A team lead has time to listen to only a few calls in 100. The rest stay unseen:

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
| **Disputes** | A seller can dispute any item; a team lead decides. Every change is written to an audit log, where entries are only added and never changed. AI scores are never edited in place. |
| **Practice** | In the terminal (`scc practice`), sellers talk freely to an AI customer: a price comparer, a careful pensioner or a rushed young driver. The same scorecard scores the conversation. The web demo runs without an API key, so it offers a scripted version: choices at five moments, every path scored in advance by the same model. |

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

Measured on 140 calls that the AI never saw while its instructions were tuned (calls 1-40 were used for tuning). Every call is synthetic and comes with an answer key, so each score can be checked. The test calls reuse phrasing from the tuning calls, which is one more reason to treat the numbers as an upper bound. Method, all metrics and the overlap details: [technical notes](docs/technical.md#method-and-all-metrics).

| | Claude Sonnet 5.5 (larger model) | Claude Haiku 5.5 (smaller, cheaper model) | Keyword rules (no AI) |
| --- | ---: | ---: | ---: |
| Missed legal must-says caught | **131 of 132** | 123 of 132 | 108 of 132 |
| Red flags that were real | **89%** | 80% | 76% |
| Same score as the answer key, all 14 items | **94%** | 91% | 82% |
| CRM fields filled in correctly | **95%** | 94% | 89% |
| Model cost per call | $0.032 | $0.0034 | no model |
| Time per call (median) | 15.5 s | 23.8 s* | – |

\* Haiku was timed while another job ran on the same machine, so this is not a fair speed comparison.

- **Every red flag goes to a person.** About 1 flag in 9 is a false alarm, and a team lead clears it by playing that moment of the recording.
- **Sonnet, not Haiku, for compliance.** Haiku costs about a ninth as much, but it misses more must-says and raises more false alarms.
- **Evidence checks out.** 99.8% of the quotes the AI gave were found word for word in the call.
- **Real audio.** 10 calls were voiced and transcribed on a laptop. About 7-8 words in 100 were misheard. Scored from audio instead of the script, 130 of 140 item scores stayed the same. One call got a false red flag: "AC" heard as "OC".
- **Personal data.** All 132 fake ID numbers, phones, emails and car plates in the scripts were masked. Speech-to-text writes some of them differently, so extra rules were added for spoken forms; [details](docs/technical.md#method-and-all-metrics).
- **The manual-check queue is long in the demo** (63% of test calls), because the synthetic week was deliberately filled with mistakes: by the answer key, 59% of the test calls miss a must-say.

<details>
<summary>Cost at the team's volume (calculator, not a measurement)</summary>

| Assumption | Value |
| --- | --- |
| Calls per week | 1,200 |
| Average call length | 2.3 min (as in the synthetic set; real calls are usually longer) |
| Model cost per call (measured, Sonnet 5.5, with prompt caching: repeated instructions are billed at a lower rate) | $0.032 |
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
    F --> G["Disputes and overrides<br/>audit log"]
    E --> H["CRM update<br/>safe to re-run, keeps human edits"]
    E --> I["Seller coaching card"]
    E --> J["Weekly manager report<br/>+ processing cost"]
    I --> K["Practice with an AI customer<br/>same scorecard"]
```

The AI model can be swapped: the Anthropic API, Claude Code, or a replay of saved results that needs no key. Everything after the model call is plain code and the same for every option. [Technical notes](docs/technical.md#pluggable-ai-model).

## Principles

[ADR 0003](docs/adr/0003-human-in-the-loop-and-ai-act.md) explains these rules.

- **Score what was said, never tone or emotion.** The EU AI Act bans emotion recognition at work. It also treats systems that evaluate workers as high-risk.
- **Every score shows its evidence.** Sellers see the quote and the moment in the call behind each level.
- **People decide.** Disputes go to a team lead. Corrections sit on top of the AI score and are logged; they never replace it.
- **When unsure on a must-say, choose the lower level.** A missed red flag costs more than an extra check.
- **Personal data is masked first,** and every data type has a retention period.

## Limitations & next steps

- **Synthetic data.** The calls come from a phrase bank, so they are cleaner and more regular than real calls. The numbers above are an upper bound. A pilot on a few hundred real, labelled calls is the next step before any decision.
- **"Lost" vs "follow-up".** CRM outcome accuracy is 73%, the weakest field. In 37 calls the customer said no, but the seller promised to email the offer. The answer key calls that "lost"; the model calls it "follow-up". A real team would settle this in its CRM rules. The prompt was not changed after the test run.
- **Weakest items** are objection handling and offer-matches-needs (agreement 0.74 and 0.82 on a scale where 1.0 is perfect). Both need judgement about how well something was done, not only whether it was said.
- **Synthetic voices.** The audio comes from the built-in macOS Polish voice. Real phone speech is harder. The [Polish ASR Leaderboard](https://huggingface.co/blog/michaljunczyk/introducing-polish-asr-leaderboard) reports a median word error rate of about 32% on conversational speech.
- **Mono recordings** would need a speaker-separation model. The current setup assumes the phone system records two channels.
- **Incomplete AI answers.** In 1 of the 140 test calls (C0112) the model's answer skipped items 11-14. Skipped items count as *not met*, so a correct call got a false red flag and went to a person. This is included in the numbers above.
- **Partly met must-says are not red flags.** A red flag means *not met*. A call where the documents were promised only after the contract (item 11, partly) shows up in the seller's coaching card and the weekly report. It reaches a person only through the 5% random sample. A stricter team could route partly met must-says to the queue too; it would make the queue longer.
- **Personal data rules are patterns,** not a model. They catch IDs, phones, emails, IBANs, plates, postcodes and the customer's own name. Other people's names said in passing are not caught. An email heard without the "@" is caught only in the common forms (initial + surname, or a name with digits).
- **Not built yet:** production storage (`scc purge` works on a file store; a real deployment would apply the retention periods in its database), login and roles, a connection to a real HubSpot account, a dashboard trend over many weeks, and a check that quality stays the same when the team starts to speak differently.

## Run it yourself

It runs on a laptop in about 2 minutes, with no account or API key: it re-scores the test calls from saved results and rebuilds the demo. Steps, commands and the repository map are in the [technical notes](docs/technical.md#quick-start).

## How this was built

Built with AI coding agents (Claude Code). The agents wrote part of the code from my specs; I designed the logic and the scorecard, reviewed and corrected the code, and tested it.

The order of the work is in the [CHANGELOG](CHANGELOG.md) ("Calibration and test") and in `results/evals/calib-r*.json`. One example: in calibration round 1, the disagreements showed that the AI reviewer was right and the test data generator was wrong in three places. The generator was fixed before the prompt was frozen, and the held-out test ran only after that.

## About this project

**Demo scenario: fictional company, synthetic data.** "TU Kalinowa", its sellers and its customers are invented. Personal data in the calls is fake: ID numbers fail the PESEL checksum, phone numbers start with 999, emails use example.com. The project was made as a portfolio case study.

The scorecard follows Polish insurance distribution rules and the EU AI Act. **This is a learning project, not legal advice.**

[CHANGELOG](CHANGELOG.md) · [MIT License](LICENSE) · Author: [Dmytro Barinov](https://www.linkedin.com/in/dmytro-barinov-headpills)
