"""Metrics: how well a run agrees with the known correct answers of the test set."""

from __future__ import annotations

import statistics
from collections import Counter

from .pii import mask
from .scorecard import NA, load_scorecard

CRM_FIELDS = ("product", "outcome", "premium_pln", "policy_start", "callback_at", "document_channel")


def weighted_kappa(a: list[int], b: list[int], k: int = 3, weights: str = "quadratic") -> float | None:
    """Cohen's weighted kappa for ordinal labels 0..k-1."""
    n = len(a)
    if n == 0:
        return None
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[x][y] += 1
    ra = [sum(obs[i]) for i in range(k)]
    rb = [sum(obs[i][j] for i in range(k)) for j in range(k)]

    def w(i, j):
        d = abs(i - j) / (k - 1)
        return d * d if weights == "quadratic" else d

    num = sum(w(i, j) * obs[i][j] for i in range(k) for j in range(k))
    den = sum(w(i, j) * ra[i] * rb[j] / n for i in range(k) for j in range(k))
    if den == 0:
        return 1.0 if num == 0 else 0.0
    return 1 - num / den


def _pct(x: float) -> float:
    return round(100 * x, 1)


def item_metrics(truths: dict, preds: dict) -> list[dict]:
    card = load_scorecard()
    out = []
    for spec in card.items:
        key = str(spec.id)
        pairs = [(truths[c]["levels"][key], preds[c]["levels"][key]) for c in preds if c in truths]
        exact = sum(1 for t, p in pairs if t == p) / len(pairs)
        ordinal = [(t, p) for t, p in pairs if t != NA and p != NA]
        kappa = weighted_kappa([t for t, _ in ordinal], [p for _, p in ordinal]) if ordinal else None
        na_pairs = [(t == NA, p == NA) for t, p in pairs]
        na_agree = sum(1 for t, p in na_pairs if t == p) / len(na_pairs)
        out.append({
            "id": spec.id, "name": spec.name, "mandatory": spec.mandatory,
            "accuracy": _pct(exact), "kappa": round(kappa, 3) if kappa is not None else None,
            "n_scored": len(ordinal), "na_agreement": _pct(na_agree),
            "confusion": dict(Counter(f"{t}->{p}" for t, p in pairs if t != p).most_common(4)),
        })
    return out


def red_flag_metrics(truths: dict, preds: dict) -> dict:
    card = load_scorecard()
    tp = fp = fn = 0
    for c in preds:
        for i in card.mandatory_ids:
            t = truths[c]["levels"][str(i)] == 0
            p = preds[c]["levels"][str(i)] == 0
            tp += t and p
            fp += (not t) and p
            fn += t and (not p)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": _pct(prec), "recall": _pct(rec), "tp": tp, "fp": fp, "fn": fn}


def objection_metrics(truths: dict, preds: dict) -> dict:
    tp = fp = fn = 0
    for c in preds:
        t = set(truths[c]["objections"])
        p = {o["type"] for o in preds[c]["objections"]}
        tp += len(t & p)
        fp += len(p - t)
        fn += len(t - p)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"precision": _pct(prec), "recall": _pct(rec), "f1": _pct(f1), "tp": tp, "fp": fp, "fn": fn}


def _same(field: str, t, p) -> bool:
    if t is None or p in (None, ""):
        return t is None and p in (None, "")
    if field == "premium_pln":
        try:
            return int(p) == int(t)
        except (TypeError, ValueError):
            return False
    if field == "callback_at":
        return str(p)[:16] == str(t)[:16]
    return str(p) == str(t)


def crm_metrics(truths: dict, preds: dict) -> dict:
    per_field = {}
    all_ok = 0
    for f in CRM_FIELDS:
        ok = sum(1 for c in preds if _same(f, truths[c]["crm"][f], preds[c]["crm"].get(f)))
        per_field[f] = _pct(ok / len(preds))
    for c in preds:
        all_ok += all(_same(f, truths[c]["crm"][f], preds[c]["crm"].get(f)) for f in CRM_FIELDS)
    fields_total = sum(per_field.values()) / len(per_field)
    return {"field_accuracy": round(fields_total, 1), "per_field": per_field,
            "calls_all_fields_right": _pct(all_ok / len(preds))}


def ranking_metric(truths: dict, preds: dict) -> dict:
    """Pairs of calls whose true quality clearly differs: does the AI order them the same way?"""
    from .scorecard import total_score

    ids = list(preds)
    t_tot = {c: total_score({int(k): v for k, v in truths[c]["levels"].items()}) for c in ids}
    p_tot = {c: preds[c]["total"] for c in ids}
    agree = total = 0
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if abs(t_tot[a] - t_tot[b]) < 10:
                continue
            total += 1
            if (t_tot[a] - t_tot[b]) * (p_tot[a] - p_tot[b]) > 0:
                agree += 1
            elif p_tot[a] == p_tot[b]:
                agree += 0.5
    return {"pairs": total, "concordance": _pct(agree / total) if total else None}


def evidence_metric(preds: dict) -> dict:
    n = ok = 0
    for p in preds.values():
        for it in p["items"]:
            for e in it["evidence"]:
                n += 1
                ok += e["verified"]
    return {"quotes": n, "verified": _pct(ok / n) if n else None}


def pii_metric(calls: list[dict], truths: dict) -> dict:
    n = caught = 0
    for call in calls:
        values = truths[call["call_id"]]["pii"]
        text = " ".join(t["text"] for t in call["turns"])
        masked, _ = mask(text, [call["customer"]["name"]])
        for v in values:
            n += 1
            caught += v not in masked
    return {"pii_values": n, "masked": _pct(caught / n) if n else None}


def usage_metric(preds: dict, calls: list[dict] | None = None) -> dict:
    costs = [p["usage"]["cost_usd"] for p in preds.values()]
    lat = sorted(p["usage"]["latency_s"] for p in preds.values())
    out = {
        "cost_per_call_usd": round(statistics.mean(costs), 5) if costs else 0,
        "latency_p50_s": round(statistics.median(lat), 1) if lat else 0,
        "latency_p95_s": round(lat[int(0.95 * (len(lat) - 1))], 1) if lat else 0,
        "input_tokens_mean": round(statistics.mean(p["usage"]["input_tokens"] for p in preds.values())),
        "output_tokens_mean": round(statistics.mean(p["usage"]["output_tokens"] for p in preds.values())),
    }
    if calls:
        mins = statistics.mean(c["duration_s"] for c in calls) / 60
        out["cost_per_call_minute_usd"] = round(out["cost_per_call_usd"] / mins, 5) if mins else None
    return out


def review_metric(preds: dict) -> dict:
    n = len(preds)
    flagged = sum(1 for p in preds.values() if p["needs_review"])
    return {"routed_to_human": _pct(flagged / n) if n else 0}


def evaluate(calls: list[dict], truths_list: list[dict], preds_list: list[dict]) -> dict:
    truths = {t["call_id"]: t for t in truths_list}
    preds = {p["call_id"]: p for p in preds_list}
    items = item_metrics(truths, preds)
    mand = [i for i in items if i["mandatory"]]
    kappas = [i["kappa"] for i in items if i["kappa"] is not None]
    return {
        "n_calls": len(preds),
        "summary": {
            "item_accuracy": round(statistics.mean(i["accuracy"] for i in items), 1),
            "kappa_mean_all": round(statistics.mean(kappas), 3),
            "kappa_mean_mandatory": round(statistics.mean(i["kappa"] for i in mand), 3),
            "kappa_min_mandatory": round(min(i["kappa"] for i in mand), 3),
        },
        "items": items,
        "red_flags": red_flag_metrics(truths, preds),
        "objections": objection_metrics(truths, preds),
        "crm": crm_metrics(truths, preds),
        "ranking": ranking_metric(truths, preds),
        "evidence": evidence_metric(preds),
        "pii": pii_metric(calls, truths),
        "review": review_metric(preds),
        "usage": usage_metric(preds, calls),
    }


def compare_transcripts(asr_reviews: list[dict], text_reviews: list[dict], truths_list: list[dict]) -> dict:
    """Same calls scored twice: from the clean script and from what speech-to-text heard."""
    truths = {t["call_id"]: t for t in truths_list}
    text = {r["call_id"]: r for r in text_reviews}
    rows, same = [], 0
    match_asr = match_text = n = 0
    for r in sorted(asr_reviews, key=lambda r: r["call_id"]):
        cid, t = r["call_id"], text[r["call_id"]]
        for k, lv in r["levels"].items():
            n += 1
            same += lv == t["levels"][k]
            match_asr += lv == truths[cid]["levels"][k]
            match_text += t["levels"][k] == truths[cid]["levels"][k]
            if lv != t["levels"][k]:
                item = next(i for i in r["items"] if str(i["id"]) == k)
                rows.append({"call_id": cid, "item": int(k), "text_level": t["levels"][k], "asr_level": lv,
                             "truth": truths[cid]["levels"][k], "reason": item["reason"]})
    def ordv(x):
        return -1 if x == "na" else x
    return {
        "calls": len(asr_reviews), "items": n, "same_level": same,
        "exact_vs_key_text": round(100 * match_text / n, 1), "exact_vs_key_asr": round(100 * match_asr / n, 1),
        "downgrades": sum(ordv(d["asr_level"]) < ordv(d["text_level"]) for d in rows),
        "red_flags_same": sum(sorted(r["red_flags"]) == sorted(text[r["call_id"]]["red_flags"]) for r in asr_reviews),
        "differences": rows,
    }


def pii_asr_metric(calls: list[dict], truths: dict, audio_dir) -> dict:
    """Masking on what speech-to-text heard. For every planted value, find the speech-to-text segment
    at the moment the scripted turn with that value was spoken (same speaker, closest start time in the
    audio timeline), mask it, and check that nothing of the value is left: no digit group for numbers,
    no name part for e-mails, no characters of the plate."""
    import json
    import re
    rows = []
    for call in calls:
        cid = call["call_id"]
        asr_p = audio_dir / f"{cid}.phone.asr.json"
        tl_p = audio_dir / f"{cid}.timeline.json"
        if not asr_p.exists() or not tl_p.exists():
            continue
        segs = json.loads(asr_p.read_text("utf-8"))
        span = {t["i"]: (t["start"], t["end"]) for t in json.loads(tl_p.read_text("utf-8"))["timeline"]}
        for v in truths[cid]["pii"]:
            turn = next((t for t in call["turns"] if v in t["text"]), None)
            if turn is None or turn["i"] not in span:
                continue
            a, b = span[turn["i"]]
            heard = [s for s in segs if s["speaker"] == turn["speaker"] and s["end"] > a - 0.5 and s["start"] < b + 0.5]
            if not heard:
                continue
            seg = {"text": " ".join(s["text"] for s in heard)}
            masked, _ = mask(seg["text"], [call["customer"]["name"]])
            if "@" in v:
                local = re.sub(r"\W", "", v.split("@")[0].split(".")[-1]).lower()
                left = local[:5] in re.sub(r"\W", "", masked).lower()
            elif re.fullmatch(r"[\d ]+", v):
                left = bool(re.search(r"\d{2}", masked))
            else:
                left = re.sub(r"\W", "", v)[-4:] in re.sub(r"\W", "", masked)
            rows.append({"call_id": cid, "heard": seg["text"], "masked": masked, "ok": not left})
    ok = sum(r["ok"] for r in rows)
    return {"values": len(rows), "masked": ok, "rows": rows}
