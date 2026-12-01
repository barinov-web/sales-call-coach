"""Speech side: voice synthetic calls (TTS) and measure speech-to-text quality.

Pipeline measured here:
  1. TTS voices each turn: the built-in macOS Polish voice by default (free, local),
     or ElevenLabs when an API key is set. Seller and customer sound different.
  2. Turns are mixed into a 2-channel recording: seller left, customer right,
     like a call-centre recorder does. Speaker separation then comes from the
     channel, not from guessing (see docs/adr/0003-two-channel-audio.md).
  3. A "phone" copy is made: 8 kHz, 300-3400 Hz band, mu-law, like a real line.
  4. Whisper large-v3-turbo (mlx-whisper, on-device) transcribes each channel;
     segments are merged by time into a transcript.
  5. Word error rate (WER) against the text we voiced, and speed vs real time.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
import unicodedata
import urllib.request
from pathlib import Path

from . import DATA_DIR

AUDIO_DIR = DATA_DIR / "audio"
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
ELEVEN_MODEL = "eleven_multilingual_v2"
# ElevenLabs premade voices; the multilingual model speaks Polish with them.
VOICES = {
    ("agent", "f"): "EXAVITQu4vr4xnSDxMaL",     # Sarah
    ("agent", "m"): "onwK4e9ZLuTAKqWW03F9",     # Daniel
    ("customer", "f"): "XrExE9yKIg1WjnnlVkGX",  # Matilda
    ("customer", "m"): "nPczCjzI2devNBz1zQrb",  # Brian
}
FEMALE_FIRST = {"Anna", "Katarzyna", "Małgorzata", "Ewa", "Magdalena", "Monika", "Aleksandra", "Beata",
                "Dorota", "Justyna", "Marta", "Karolina", "Agnieszka", "Natalia", "Joanna", "Ewelina"}


def select_audio_calls(calls: list[dict], truths: dict, k: int = 10) -> list[str]:
    """Deterministic, mixed sample from the held-out test set: 4 sold, 3 follow-up, 3 lost,
    closest to the median length, one call per seller where possible."""
    test = [c for c in calls if int(c["call_id"][1:]) > 40]
    lengths = sorted(sum(len(t["text"]) for t in c["turns"]) for c in test)
    median = lengths[len(lengths) // 2]
    want = {"sold": 4, "follow_up": 3, "lost": 3}
    chosen, sellers = [], set()
    for c in sorted(test, key=lambda c: abs(sum(len(t["text"]) for t in c["turns"]) - median)):
        out = truths[c["call_id"]]["crm"]["outcome"]
        if want.get(out, 0) and c["seller"]["id"] not in sellers:
            chosen.append(c["call_id"])
            sellers.add(c["seller"]["id"])
            want[out] -= 1
        if len(chosen) == k:
            break
    return sorted(chosen)


def _gender(name: str) -> str:
    return "f" if name.split()[0] in FEMALE_FIRST else "m"


def tts(text: str, voice_id: str, api_key: str) -> bytes:
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_64",
        data=json.dumps({"text": text, "model_id": ELEVEN_MODEL, "language_code": "pl"}).encode(),
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


# macOS has one built-in Polish voice (Zosia). Different speakers get a pitch shift
# so the two sides of the call do not sound identical.
SAY_PITCH = {("agent", "f"): 1.0, ("agent", "m"): 0.80, ("customer", "f"): 1.07, ("customer", "m"): 0.76}


def say_tts(text: str, speaker: str, gender: str, out: Path) -> None:
    aiff = out.with_suffix(".aiff")
    subprocess.run(["say", "-v", "Zosia", "-r", "185", "-o", str(aiff), text], check=True)
    f = SAY_PITCH[(speaker, gender)]
    sr = 22050
    af = f"asetrate={int(sr * f)},aresample={sr},atempo={1 / f:.4f}" if f != 1.0 else "anull"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(aiff), "-af", af, "-b:a", "64k", str(out)],
                   check=True)
    aiff.unlink()


def _duration(path: Path) -> float:
    out = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def voice_call(call: dict, api_key: str | None, out_dir: Path = AUDIO_DIR, gap_s: float = 0.45,
               backend: str = "say") -> dict:
    """Synthesise every turn, then build the stereo recording and the phone-quality copy."""
    work = out_dir / "_parts" / call["call_id"]
    work.mkdir(parents=True, exist_ok=True)
    agent_g = _gender(call["seller"]["name"])
    cust_g = _gender(call["customer"]["name"])
    timeline, t, chars = [], 0.0, 0
    for turn in call["turns"]:
        part = work / f"{turn['i']:03d}.mp3"
        if not part.exists():
            g = agent_g if turn["speaker"] == "agent" else cust_g
            if backend == "elevenlabs":
                part.write_bytes(tts(turn["text"], VOICES[(turn["speaker"], g)], api_key or ""))
            else:
                say_tts(turn["text"], turn["speaker"], g, part)
            chars += len(turn["text"])
        d = _duration(part)
        timeline.append({"i": turn["i"], "speaker": turn["speaker"], "start": round(t, 2),
                         "end": round(t + d, 2), "text": turn["text"], "file": part.name})
        t += d + gap_s
    # mix: each turn placed at its start time on its own channel
    inputs, filters, labels = [], [], {"agent": [], "customer": []}
    for k, seg in enumerate(timeline):
        inputs += ["-i", str(work / seg["file"])]
        ms = int(seg["start"] * 1000)
        filters.append(f"[{k}:a]aformat=sample_rates=16000:channel_layouts=mono,adelay={ms}[s{k}]")
        labels[seg["speaker"]].append(f"[s{k}]")
    for ch in ("agent", "customer"):
        n = len(labels[ch])
        filters.append("".join(labels[ch]) + f"amix=inputs={n}:normalize=0:dropout_transition=0[{ch}]")
    filters.append("[agent][customer]join=inputs=2:channel_layout=stereo[out]")
    stereo = out_dir / f"{call['call_id']}.wav"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters),
                    "-map", "[out]", "-ar", "16000", str(stereo)], check=True)
    # listening copy for the web demo (small mp3, both voices mixed)
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(stereo), "-ac", "1", "-b:a", "48k",
                    str(out_dir / f"{call['call_id']}.mp3")], check=True)
    # phone-line copy: 8 kHz, telephone band, mu-law
    phone = out_dir / f"{call['call_id']}.phone.wav"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(stereo), "-af",
                    "highpass=f=300,lowpass=f=3400", "-ar", "8000", "-acodec", "pcm_mulaw", str(phone)], check=True)
    tts_name = ELEVEN_MODEL if backend == "elevenlabs" else "macOS say, voice Zosia (pl_PL), pitch-shifted per speaker"
    meta = {"call_id": call["call_id"], "duration_s": round(t, 1), "tts_model": tts_name,
            "chars": sum(len(x["text"]) for x in timeline), "timeline": timeline}
    (out_dir / f"{call['call_id']}.timeline.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    return meta


# ---------------------------------------------------------------- recognition

def split_channels(stereo: Path, tmp: Path) -> dict[str, Path]:
    tmp.mkdir(parents=True, exist_ok=True)
    out = {}
    for idx, ch in enumerate(("agent", "customer")):
        p = tmp / f"{stereo.stem}.{ch}.wav"
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(stereo), "-af", f"pan=mono|c0=c{idx}",
                        "-ar", "16000", str(p)], check=True)
        out[ch] = p
    return out


def transcribe_channels(stereo: Path, model: str, tmp: Path) -> tuple[list[dict], float]:
    """Run Whisper on each channel and merge the segments by start time."""
    import mlx_whisper  # optional dependency: pip install 'sales-call-coach[asr]'

    segs, t0 = [], time.monotonic()
    for speaker, path in split_channels(stereo, tmp).items():
        res = mlx_whisper.transcribe(str(path), path_or_hf_repo=model, language="pl",
                                     condition_on_previous_text=False, temperature=0.0)
        for s in res["segments"]:
            if s["text"].strip():
                segs.append({"speaker": speaker, "start": round(s["start"], 2), "end": round(s["end"], 2),
                             "text": s["text"].strip()})
    segs.sort(key=lambda s: s["start"])
    return segs, time.monotonic() - t0


def normalize_words(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).lower()
    text = re.sub(r"(\d)\s+(?=\d{3}\b)", r"\1", text)  # "1 240" -> "1240"
    text = re.sub(r"[^\w\s@.]", " ", text)
    text = re.sub(r"(?<!\w)\.|\.(?!\w)", " ", text)
    return text.split()


def wer(ref: list[str], hyp: list[str]) -> tuple[int, int]:
    """Levenshtein distance on words -> (errors, reference length)."""
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1], len(ref)


def speaker_text(items: list[dict], speaker: str) -> list[str]:
    return [w for x in items if x["speaker"] == speaker for w in normalize_words(x["text"])]
