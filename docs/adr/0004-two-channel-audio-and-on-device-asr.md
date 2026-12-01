# ADR 0004: Speaker separation by stereo channel; on-device speech-to-text

Status: accepted · 2026-12-01

## Context

The scorecard needs to know who said what: "the seller asked about the budget" is not the same as
"the customer mentioned the budget". Guessing speakers from a mixed mono recording (diarization) adds
errors on short phone turns. Call-centre telephony (PBX recorders, cloud contact centres) can usually
record each side on its own channel.

## Decision

- Recordings are stereo: seller on the left channel, customer on the right. Each channel is transcribed
  separately and the words are merged by time. No diarization model.
- Speech-to-text runs on-device with Whisper large-v3-turbo (MLX on Apple Silicon). Word error rate is
  measured on 10 voiced test calls, on the clean file and on a phone-quality copy (8 kHz, mu-law).
- The 10 calls are voiced with the built-in macOS Polish voice (two pitches for the two speakers).
  A paid TTS service was planned but was not available during the build; the `voice` command supports
  ElevenLabs with a key.

## Consequences

- Speaker attribution is exact by construction, as long as the telephony records two channels.
- Mono recordings would need a diarization step; that is listed under next steps.
- Synthetic speech is easier than real phone speech, so the measured error rate is optimistic.
- The per-minute cost of a hosted speech-to-text API is configurable in `config/settings.toml` and is
  used for the cost line in the weekly report.
