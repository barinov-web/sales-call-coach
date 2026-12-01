"""Practice mode: the seller talks to an AI customer and is scored with the same scorecard.

Two ways to run it:
- live (`scc practice`): a model plays the customer from a persona file; the seller types.
  At the end the conversation is scored exactly like a real call.
- demo (web page, no keys): each scenario is a script with 5 decision points and two
  options each. All 32 paths per scenario were scored offline by the real scorer
  (`scc practice-precompute`), so the page shows genuine scores, not hand-written ones.
"""

from __future__ import annotations

import itertools
import json
import random
from pathlib import Path

from . import CONFIG_DIR, PACKAGE_DIR, RESULTS_DIR
from .brain import Brain
from .synth import timeline

TRAINING_DIR = CONFIG_DIR / "training"
STARTED_AT = "2026-11-27T10:00:00+01:00"


def scenario_ids() -> list[str]:
    return sorted(p.stem for p in TRAINING_DIR.glob("*.json"))


def load_scenario(sid: str) -> dict:
    return json.loads((TRAINING_DIR / f"{sid}.json").read_text(encoding="utf-8"))


def steps(sc: dict) -> list[dict]:
    return [el for el in sc["script"] if "step" in el]


def all_paths(sc: dict) -> list[str]:
    return ["".join(p) for p in itertools.product(*[[o["id"] for o in s["options"]] for s in steps(sc)])]


def expected_levels(sc: dict, path: str) -> dict[str, int | str]:
    out = dict(sc.get("fixed_levels", {}))
    for step, choice in zip(steps(sc), path):
        opt = next(o for o in step["options"] if o["id"] == choice)
        out.update(opt["expected"])
    return {str(k): v for k, v in out.items()}


def build_call(sc: dict, path: str) -> dict:
    """Turn one path through the script into a call record the scorer understands."""
    turns = []
    choices = iter(path)
    for el in sc["script"]:
        if "step" in el:
            c = next(choices)
            opt = next(o for o in el["options"] if o["id"] == c)
            turns += opt["turns"]
        else:
            turns.append(el)

    class T:  # minimal shape expected by synth.timeline
        def __init__(self, s, t):
            self.speaker = "agent" if s == "A" else "customer"
            self.text = t

    tl = timeline([T(t["s"], t["t"]) for t in turns], random.Random(sum(map(ord, sc["id"] + path))))
    return {
        "call_id": f"T-{sc['id']}-{path}",
        "started_at": STARTED_AT,
        "direction": sc["direction"],
        "seller": {"id": "TRAINEE", "name": "Ola Nowicka", "team": "Practice"},
        "customer": {"name": sc["persona"]["name"], "deal_id": None},
        "duration_s": tl[-1]["end"],
        "turns": tl,
    }


def customer_system_prompt(sc: dict) -> str:
    template = (PACKAGE_DIR / "prompts" / "customer.md").read_text(encoding="utf-8")
    p = sc["persona"]
    return (template.replace("{{NAME}}", p["name"]).replace("{{SUMMARY}}", p["summary_pl"])
            .replace("{{FACTS}}", "\n".join(f"- {f}" for f in p["facts_pl"]))
            .replace("{{STYLE}}", p["style_pl"])
            .replace("{{OBJECTIONS}}", ", ".join(p.get("objections", [])) or "none"))


REPLY_SCHEMA = {
    "type": "object",
    "properties": {"reply": {"type": "string"}, "end_call": {"type": "boolean"}},
    "required": ["reply", "end_call"],
    "additionalProperties": False,
}


def customer_reply(brain: Brain, sc: dict, history: list[dict]) -> tuple[str, bool]:
    convo = "\n".join(f"{'SPRZEDAWCA' if t['speaker'] == 'agent' else 'TY (KLIENT)'}: {t['text']}" for t in history)
    data, _ = brain.complete_json(customer_system_prompt(sc), f"Rozmowa do tej pory:\n{convo}\n\nTwoja kolej.",
                                  REPLY_SCHEMA)
    return data["reply"].strip(), bool(data["end_call"])


def precomputed_path(sid: str) -> Path:
    return RESULTS_DIR / "practice" / f"{sid}.json"
