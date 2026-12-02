"""Seller coaching cards and the weekly manager report."""

from __future__ import annotations

import json
import random
import statistics
from collections import defaultdict

from . import CONFIG_DIR
from .scoring import MISSING_REASON
from .scorecard import NA, load_scorecard

MIN_CALLS_FOR_PATTERN = 3


def coaching_library() -> dict:
    return json.loads((CONFIG_DIR / "coaching.json").read_text(encoding="utf-8"))


def _met_rate(reviews: list[dict], item: int) -> tuple[float | None, int]:
    vals = [r["levels"][str(item)] for r in reviews if r["levels"][str(item)] != NA]
    if not vals:
        return None, 0
    return sum(int(v) for v in vals) / (2 * len(vals)), len(vals)


def seller_card(seller: dict, reviews: list[dict]) -> dict:
    """What one seller should keep doing and what to practise next, with real quotes."""
    card = load_scorecard()
    lib = coaching_library()
    rates = []
    for spec in card.items:
        rate, n = _met_rate(reviews, spec.id)
        if rate is not None and n >= MIN_CALLS_FOR_PATTERN:
            rates.append((rate, spec, n))
    rates.sort(key=lambda x: (x[0], not x[1].mandatory))
    weak = [x for x in rates if x[0] < 0.75][:2]
    strong = sorted([x for x in rates if x[0] >= 0.9], key=lambda x: -x[0])[:3]
    focus = []
    for rate, spec, n in weak:
        example = None
        # a real example: prefer one with a checked quote; never an item the model did not score
        candidates = [r for r in reviews if r["levels"][str(spec.id)] in (0, 1)
                      and r["items"][spec.id - 1]["reason"] != MISSING_REASON]
        candidates.sort(key=lambda r: not any(e["verified"] for e in r["items"][spec.id - 1]["evidence"]))
        for r in candidates[:1]:
            it = r["items"][spec.id - 1]
            quote = next((e for e in it["evidence"] if e["verified"]), None)
            example = {"call_id": r["call_id"], "level": r["levels"][str(spec.id)], "reason": it["reason"],
                       "quote": quote["quote"] if quote else None, "start": quote["start"] if quote else None}
        tip = lib[str(spec.id)]
        focus.append({"item": spec.id, "name": spec.name, "mandatory": spec.mandatory,
                      "met_rate": round(100 * rate), "calls": n, "example": example,
                      "tip_en": tip["tip_en"], "tip_pl": tip["tip_pl"], "say_pl": tip["say_pl"], "say_en": tip.get("say_en", ""),
                      "scenario": tip["scenario"]})
    return {
        "seller": seller,
        "calls": len(reviews),
        "avg_score": round(statistics.mean(r["total"] for r in reviews), 1) if reviews else None,
        "red_flag_calls": sum(1 for r in reviews if r["red_flags"]),
        "strengths": [{"item": s.id, "name": s.name, "met_rate": round(100 * rate)} for rate, s, _ in strong],
        "focus": focus,
        "recommended_scenario": focus[0]["scenario"] if focus else None,
    }


def manual_check_sample(reviews: list[dict], share: float = 0.05, seed: int = 7) -> list[dict]:
    """Calls a person should listen to this week:
    every red flag, every call the system marked uncertain, plus a random 5% of the rest
    (the random part keeps an honest check on calls the AI thinks are fine)."""
    out, rest = [], []
    for r in reviews:
        if r["red_flags"]:
            out.append({"call_id": r["call_id"], "why": "red flag on " + ", ".join(f"#{i}" for i in r["red_flags"])})
        elif r["needs_review"]:
            out.append({"call_id": r["call_id"], "why": "uncertain: " + "; ".join(r["review_reasons"][:2])})
        else:
            rest.append(r)
    k = max(1, round(share * len(rest))) if rest else 0
    for r in random.Random(seed).sample(rest, k):
        out.append({"call_id": r["call_id"], "why": "random quality sample"})
    return out


def weekly_report(calls: list[dict], reviews: list[dict], asr_cost_per_min: float, week: str,
                  asr_channels: int = 2, sample_share: float = 0.05) -> dict:
    card = load_scorecard()
    by_id = {c["call_id"]: c for c in calls}
    by_seller = defaultdict(list)
    for r in reviews:
        by_seller[r["seller_id"]].append(r)
    sellers = {c["seller"]["id"]: c["seller"] for c in calls}
    teams = defaultdict(list)
    for sid, rs in by_seller.items():
        teams[sellers[sid]["team"]] += rs
    items = []
    for spec in card.items:
        rate, n = _met_rate(reviews, spec.id)
        zeros = sum(1 for r in reviews if r["levels"][str(spec.id)] == 0)
        items.append({"id": spec.id, "name": spec.name, "mandatory": spec.mandatory,
                      "met_rate": round(100 * rate) if rate is not None else None, "applicable": n,
                      "not_met": zeros})
    minutes = sum(by_id[r["call_id"]]["duration_s"] for r in reviews) / 60
    llm_cost = sum(r["usage"]["cost_usd"] for r in reviews)
    asr_cost = minutes * asr_channels * asr_cost_per_min  # each stereo channel is transcribed on its own
    queue = manual_check_sample(reviews, share=sample_share)
    return {
        "week": week,
        "calls": len(reviews),
        "minutes": round(minutes, 1),
        "avg_score": round(statistics.mean(r["total"] for r in reviews), 1),
        "calls_with_red_flag": sum(1 for r in reviews if r["red_flags"]),
        "teams": {t: {"calls": len(rs), "avg_score": round(statistics.mean(r["total"] for r in rs), 1),
                      "red_flag_calls": sum(1 for r in rs if r["red_flags"])} for t, rs in sorted(teams.items())},
        "items": items,
        "sellers": [seller_card(sellers[sid], rs) for sid, rs in sorted(by_seller.items())],
        "manual_check": queue,
        "cost": {"llm_usd": round(llm_cost, 2), "asr_usd": round(asr_cost, 2),
                 "total_usd": round(llm_cost + asr_cost, 2),
                 "per_call_usd": round((llm_cost + asr_cost) / len(reviews), 4)},
    }


def report_markdown(rep: dict) -> str:
    lines = [f"# Weekly call review - {rep['week']}", "",
             f"{rep['calls']} calls, {rep['minutes']} minutes. Average score {rep['avg_score']}%. "
             f"Calls with a red flag: {rep['calls_with_red_flag']}.", "",
             "## Scorecard items (share of points)", "", "| # | Item | Met | Not met (calls) |", "|---|---|---|---|"]
    for it in rep["items"]:
        mark = " (mandatory)" if it["mandatory"] else ""
        lines.append(f"| {it['id']} | {it['name']}{mark} | {it['met_rate']}% | {it['not_met']} |")
    lines += ["", "## Sellers", "", "| Seller | Team | Calls | Avg | Practise next |", "|---|---|---|---|---|"]
    for s in rep["sellers"]:
        f = ", ".join(f"#{x['item']} {x['name']} ({x['met_rate']}%)" for x in s["focus"]) or "-"
        lines.append(f"| {s['seller']['name']} | {s['seller']['team']} | {s['calls']} | {s['avg_score']}% | {f} |")
    lines += ["", f"## Calls to check by a person ({len(rep['manual_check'])})", ""]
    lines += [f"- {q['call_id']}: {q['why']}" for q in rep["manual_check"]]
    c = rep["cost"]
    lines += ["", "## Processing cost", "",
              f"Model ${c['llm_usd']} + speech-to-text ${c['asr_usd']} = ${c['total_usd']} (${c['per_call_usd']} per call)."]
    return "\n".join(lines) + "\n"
