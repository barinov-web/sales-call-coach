"""Score one call: prompt -> model -> validated, evidence-checked result."""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from . import PACKAGE_DIR, RESULTS_DIR
from .brain import Brain, BrainError, Usage
from .pii import mask_call
from .scorecard import NA, load_scorecard, red_flags, total_score
from .synth import OBJECTION_TYPES

PROMPT_VERSION = "score-v3"
WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "level": {"type": "string", "enum": ["2", "1", "0", "na"]},
                    "evidence": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"turn": {"type": "integer"}, "quote": {"type": "string"}},
                            "required": ["turn", "quote"],
                            "additionalProperties": False,
                        },
                    },
                    "reason": {"type": "string"},
                },
                "required": ["id", "level", "evidence", "reason"],
                "additionalProperties": False,
            },
        },
        "objections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(OBJECTION_TYPES)},
                    "turn": {"type": "integer"},
                    "quote": {"type": "string"},
                },
                "required": ["type", "turn", "quote"],
                "additionalProperties": False,
            },
        },
        "crm": {
            "type": "object",
            "properties": {
                "product": {"type": "string", "enum": ["oc", "oc_ac", "home"]},
                "outcome": {"type": "string", "enum": ["sold", "follow_up", "lost"]},
                "premium_pln": {"type": ["integer", "null"]},
                "policy_start": {"type": ["string", "null"]},
                "callback_at": {"type": ["string", "null"]},
                "document_channel": {"type": ["string", "null"], "enum": ["email", "post", None]},
                "next_step": {"type": "string"},
            },
            "required": ["product", "outcome", "premium_pln", "policy_start", "callback_at",
                         "document_channel", "next_step"],
            "additionalProperties": False,
        },
        "summary": {"type": "string"},
    },
    "required": ["items", "objections", "crm", "summary"],
    "additionalProperties": False,
}


def system_prompt() -> str:
    template = (PACKAGE_DIR / "prompts" / "score_call.md").read_text(encoding="utf-8")
    return template.replace("{{SCORECARD}}", load_scorecard().as_prompt_text())


def fmt_ts(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"


def model_view(call: dict) -> dict:
    """The call as the model sees it: masked unless [privacy] mask_before_model = false."""
    from .settings import settings
    return mask_call(call)[0] if settings()["privacy"].get("mask_before_model", True) else call


def user_message(call: dict) -> str:
    """Metadata + numbered transcript. Personal data is masked before it leaves the machine."""
    masked = model_view(call)
    started = datetime.fromisoformat(call["started_at"])
    lines = [
        f"Call id: {call['call_id']}",
        f"Call date: {started.date().isoformat()} ({WEEKDAYS_EN[started.weekday()]}), {started.strftime('%H:%M')}",
        f"Direction: {call['direction']} ({'seller called the customer' if call['direction'] == 'outbound' else 'customer called the hotline'})",
        "",
        "Transcript (turn number, time, speaker):",
    ]
    for t in masked["turns"]:
        who = "SELLER" if t["speaker"] == "agent" else "CUSTOMER"
        lines.append(f"[{t['i']}] {fmt_ts(t['start'])} {who}: {t['text']}")
    return "\n".join(lines)


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def verify_evidence(turns: list[dict], turn_no: int, quote: str) -> tuple[bool, int | None]:
    """True if the quote really appears in the transcript. Fixes an off-by-one turn number."""
    q = _norm(quote)
    if not q:
        return False, None
    by_i = {t["i"]: t for t in turns}
    if turn_no in by_i and q in _norm(by_i[turn_no]["text"]):
        return True, turn_no
    for t in turns:
        if q in _norm(t["text"]):
            return True, t["i"]
    return False, None


MISSING_REASON = "missing in model output"  # the model's answer stopped before this item


def postprocess(call: dict, raw: dict, usage: Usage, brain_name: str, model: str) -> dict:
    """Validate the model output and turn it into the stored call review."""
    card = load_scorecard()
    turns = model_view(call)["turns"]
    by_i = {t["i"]: t for t in turns}
    items_by_id = {int(it["id"]): it for it in raw.get("items", [])}
    review_reasons: list[str] = []
    items = []
    levels: dict[int, int | str] = {}
    for spec in card.items:
        it = items_by_id.get(spec.id)
        if it is None:
            review_reasons.append(f"item {spec.id} {MISSING_REASON}")
            level: int | str = 0  # counted as not met; the call goes to a person
            it = {"evidence": [], "reason": MISSING_REASON}
        else:
            level = NA if it["level"] == "na" else int(it["level"])
        if level == NA and not spec.can_be_na:
            review_reasons.append(f"item {spec.id} marked n/a but always applies")
            level = 0
        evidence = []
        for ev in it.get("evidence", []):
            ok, fixed_turn = verify_evidence(turns, int(ev.get("turn", -1)), ev.get("quote", ""))
            t = by_i.get(fixed_turn) if ok else None
            evidence.append({
                "turn": fixed_turn if ok else ev.get("turn"),
                "quote": ev.get("quote", ""),
                "verified": ok,
                "start": t["start"] if t else None,
                "speaker": t["speaker"] if t else None,
            })
        # "met" needs proof, except for inverse items (item 9 is met when nothing misleading was said)
        if level == 2 and not spec.inverse and not any(e["verified"] for e in evidence):
            review_reasons.append(f"item {spec.id} scored 'met' without a verified quote")
        if evidence and not all(e["verified"] for e in evidence):
            review_reasons.append(f"item {spec.id} has a quote that is not in the transcript")
        levels[spec.id] = level
        items.append({"id": spec.id, "level": level, "evidence": evidence, "reason": it.get("reason", "")})

    objections = []
    for ob in raw.get("objections", []):
        ok, fixed_turn = verify_evidence(turns, int(ob.get("turn", -1)), ob.get("quote", ""))
        objections.append({**ob, "turn": fixed_turn if ok else ob.get("turn"), "verified": ok,
                           "start": by_i[fixed_turn]["start"] if ok else None})
    flags = red_flags(levels, card)
    if flags:
        review_reasons.append("red flag on mandatory item(s) " + ", ".join(map(str, flags)))
    return {
        "call_id": call["call_id"],
        "seller_id": call["seller"]["id"],
        "brain": brain_name,
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "scorecard_version": card.version,
        "levels": {str(k): v for k, v in levels.items()},
        "total": total_score(levels),
        "red_flags": flags,
        "items": items,
        "objections": objections,
        "crm": raw.get("crm", {}),
        "summary": raw.get("summary", ""),
        "needs_review": bool(review_reasons),
        "review_reasons": review_reasons,
        "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                  "cost_usd": round(usage.cost_usd, 6), "latency_s": round(usage.latency_s, 2)},
    }


def score_call(call: dict, brain: Brain, save_dir: Path | None = None, retries: int = 1) -> dict:
    """Run one call through a brain. Raw model output is saved so runs can be replayed."""
    if brain.name == "rules":
        from .rules import score_rules
        raw, usage = score_rules(call), Usage()
    else:
        last_err: Exception | None = None
        for _ in range(retries + 1):
            try:
                raw, usage = brain.complete_json(system_prompt(), user_message(call), SCHEMA, key=call["call_id"])
                break
            except (BrainError, json.JSONDecodeError) as e:
                last_err = e
        else:
            raise BrainError(f"{call['call_id']}: {last_err}")
    if save_dir is not None and brain.name not in ("replay",):
        save_dir.mkdir(parents=True, exist_ok=True)
        (save_dir / f"{call['call_id']}.json").write_text(
            json.dumps({"raw": raw, "usage": usage.__dict__}, ensure_ascii=False, indent=1), encoding="utf-8")
    return postprocess(call, raw, usage, getattr(brain, "source_brain", brain.name), brain.model)


def run_dir(name: str) -> Path:
    return RESULTS_DIR / "runs" / name
