"""Build the static demo (site/) from saved results. No keys and no network needed."""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
from pathlib import Path

from . import CONFIG_DIR, DATA_DIR, RESULTS_DIR, SITE_DIR
from .crm import LocalCRM, deal_properties, sync_call
from .disputes import ReviewDesk
from .evals import compare_transcripts, pii_asr_metric
from .pii import mask_call
from .report import weekly_report
from .scorecard import load_scorecard
from .settings import settings
from .synth import COMPANY, read_jsonl
from .training import all_paths, load_scenario, precomputed_path, scenario_ids, steps

PRODUCTION_RUNS = ("calib-r3-sonnet", "test-sonnet-5-5")  # same frozen setup, all 180 calls
MODEL_RUNS = {"test-sonnet-5-5": "Claude Sonnet 5.5", "test-haiku-5-5": "Claude Haiku 5.5", "rules": "Keyword rules (no AI)"}


def _audio_duration(cid: str) -> float | None:
    p = DATA_DIR / "audio" / f"{cid}.timeline.json"
    return json.loads(p.read_text("utf-8"))["duration_s"] if p.exists() else None


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _demo_human_actions(reviews: dict, calls: dict, folder: Path) -> ReviewDesk:
    """Two example disputes and one manager correction, so the review flow is visible in the demo."""
    ticks = iter(f"2026-11-28T{h:02d}:{m:02d}:00+00:00" for h, m in
                 [(9, 12), (9, 40), (10, 5), (10, 31), (11, 2), (11, 20), (12, 0), (12, 30)])
    desk = ReviewDesk(folder, clock=lambda: next(ticks))
    # pick calls deterministically: first call where the AI and a careful human could disagree
    ordered = sorted(reviews.values(), key=lambda r: r["call_id"])
    a = next(r for r in ordered if r["levels"]["14"] == 1)
    b = next(r for r in ordered if r["levels"]["9"] == 0 and r["call_id"] != a["call_id"])
    c = next(r for r in ordered if r["levels"]["6"] == 1 and r["call_id"] not in (a["call_id"], b["call_id"]))
    d1 = desk.open_dispute(a, 14, a["seller_id"], "I set a call-back time at the end of the call, see the last minute.")
    desk.decide(d1.id, "Team lead", accept=False, review=a,
                comment="The call-back is there, but there is no recap of the offer. Level 1 stays.")
    d2 = desk.open_dispute(b, 9, b["seller_id"], "I only said prices may change, I did not set a deadline.")
    desk.decide(d2.id, "Team lead", accept=False, review=b,
                comment="Listened to the recording: the quote is accurate. The red flag stays.")
    desk.override(c, 6, 2, "QA reviewer", "Weekly random sample: the seller linked the offer to the customer's commute. Raised to 2.")
    return desk


def build(site: Path = SITE_DIR) -> dict:
    card = load_scorecard()
    data_dir = site / "data"
    if data_dir.exists():
        shutil.rmtree(data_dir)
    calls = {c["call_id"]: c for c in read_jsonl(DATA_DIR / "calls" / "calls.jsonl")}
    reviews = {}
    for run in PRODUCTION_RUNS:
        for r in read_jsonl(RESULTS_DIR / "runs" / run / "reviews.jsonl"):
            reviews[r["call_id"]] = r
    voiced = json.loads((DATA_DIR / "audio" / "selection.json").read_text("utf-8"))
    translations = {}
    tpath = DATA_DIR / "calls" / "translations_en.json"
    if tpath.exists():
        translations = json.loads(tpath.read_text("utf-8"))

    # human review layer (demo examples) and CRM sync with one simulated manual edit
    tmp = Path(tempfile.mkdtemp())
    desk = _demo_human_actions(reviews, calls, tmp / "desk")
    crm = LocalCRM(tmp / "crm.json")
    edited_call = next(r for r in sorted(reviews.values(), key=lambda r: r["call_id"])
                       if r["crm"].get("outcome") == "follow_up" and r["call_id"] in voiced)
    sync = {}
    for cid in sorted(reviews):
        call = calls[cid]
        if cid == edited_call["call_id"]:
            crm.human_edit(call["customer"]["deal_id"], {"hs_next_step": "Customer asked for a call in January (set by team lead)"})
        sync[cid] = sync_call(crm, reviews[cid], call)
    log = desk.log()

    effective = {cid: desk.effective(r) for cid, r in reviews.items()}
    rep = weekly_report(list(calls.values()), list(effective.values()),
                        settings()["cost"]["asr_usd_per_minute"], week="2026-W48 (23-27 Nov)",
                        asr_channels=settings()["cost"]["asr_channels"],
                        sample_share=settings()["review"]["random_sample_share"])
    index = []
    for cid in sorted(effective):
        c, r = calls[cid], effective[cid]
        crm_out = r["crm"]
        index.append({"id": cid, "at": c["started_at"][:16], "seller": c["seller"]["id"], "team": c["seller"]["team"],
                      "dir": c["direction"], "dur": round(_audio_duration(cid) or c["duration_s"]), "product": crm_out.get("product"),
                      "outcome": crm_out.get("outcome"), "total": r["total"], "flags": r["red_flags"],
                      "review": r["needs_review"], "voiced": cid in voiced, "en": cid in translations})
        masked, _ = mask_call(c)
        duration = c["duration_s"]
        if cid in voiced:  # use the real audio timing so clicks on quotes land on the right second
            r = copy.deepcopy(r)
            tl = json.loads((DATA_DIR / "audio" / f"{cid}.timeline.json").read_text("utf-8"))
            start = {t["i"]: t["start"] for t in tl["timeline"]}
            for t in masked["turns"]:
                t["start"] = start.get(t["i"], t["start"])
            for ev in [e for it in r["items"] for e in it["evidence"]] + r["objections"]:
                if ev.get("turn") in start:
                    ev["start"] = start[ev["turn"]]
            duration = tl["duration_s"]
        s = sync[cid]
        _write(data_dir / "calls" / f"{cid}.json", {
            "id": cid, "at": c["started_at"], "direction": c["direction"], "seller": c["seller"],
            "duration": duration, "turns": masked["turns"], "en": translations.get(cid),
            "audio": f"audio/{cid}.mp3" if cid in voiced else None,
            "review": r, "ai_levels": reviews[cid]["levels"],
            "crm": {"deal_id": s.deal_id, "proposed": deal_properties(reviews[cid], c), "written": s.written,
                    "kept_human": {k: list(v) for k, v in s.kept_human.items()}},
            "audit": [e for e in log if e.get("call_id") == cid],
            "disputes": [d.__dict__ for d in desk.disputes.values() if d.call_id == cid],
        })
    shutil.rmtree(tmp, ignore_errors=True)

    # quality page: frozen setup on the held-out test set
    quality = {"runs": {}, "calibration": [], "asr": None}
    for run, label in MODEL_RUNS.items():
        p = RESULTS_DIR / "evals" / f"{run}.json"
        if p.exists():
            if run == "rules":  # baseline numbers on the same 140 test calls
                p = RESULTS_DIR / "evals" / "rules-test.json"
            ev = json.loads(p.read_text("utf-8"))
            quality["runs"][run] = {"label": label, **ev}
    for run in ("calib-r1-sonnet", "calib-r2-sonnet", "calib-r3-sonnet"):
        p = RESULTS_DIR / "evals" / f"{run}.json"
        if p.exists():
            ev = json.loads(p.read_text("utf-8"))
            meta = json.loads((RESULTS_DIR / "runs" / run / "run.json").read_text("utf-8"))
            quality["calibration"].append({"run": run, "summary": ev["summary"], "data": meta.get("data_version"),
                                           "prompt": meta.get("prompt_version"), "items": ev["items"]})
    asr = RESULTS_DIR / "evals" / "asr.json"
    if asr.exists():
        quality["asr"] = json.loads(asr.read_text("utf-8"))
    truth_by_id = {t["call_id"]: t for t in read_jsonl(DATA_DIR / "calls" / "truth.jsonl")}
    pa = pii_asr_metric(list(calls.values()), truth_by_id, DATA_DIR / "audio")
    quality["pii_asr"] = {"values": pa["values"], "masked": pa["masked"]}
    asr_run = RESULTS_DIR / "runs" / "asr-phone-sonnet-5-5" / "reviews.jsonl"
    if asr_run.exists():
        quality["asr_scoring"] = compare_transcripts(read_jsonl(asr_run), list(reviews.values()),
                                                     read_jsonl(DATA_DIR / "calls" / "truth.jsonl"))
    practice = []
    for sid in scenario_ids():
        sc = load_scenario(sid)
        pre = precomputed_path(sid)
        if not pre.exists():
            continue
        res = json.loads(pre.read_text("utf-8"))
        agree = total = 0
        for path, d in res["paths"].items():
            for step, _ in zip(steps(sc), path):
                for item in step["items"]:
                    total += 1
                    agree += d["levels"][str(item)] == d["expected"][str(item)]
        practice.append({"id": sid, "title": sc["title_en"], "summary": sc["persona"]["summary_en"],
                         "focus": sc["focus_items"], "paths": len(res["paths"]), "agree": agree, "decisions": total})
        _write(data_dir / "practice" / f"{sid}.json", {"scenario": sc, "model": res["model"], "paths": res["paths"]})
        assert len(res["paths"]) == len(all_paths(sc))

    meta = {
        "company": COMPANY, "week": rep["week"],
        "scorecard": [{"id": i.id, "name": i.name, "name_pl": i.name_pl, "mandatory": i.mandatory,
                       "levels": i.levels, "applies": i.applies, "note": i.note} for i in card.items],
        "coaching": json.loads((CONFIG_DIR / "coaching.json").read_text("utf-8")),
        "practice": practice,
    }
    _write(data_dir / "meta.json", meta)
    _write(data_dir / "report.json", rep)
    _write(data_dir / "calls.json", index)
    _write(data_dir / "quality.json", quality)
    audio_out = site / "audio"
    audio_out.mkdir(parents=True, exist_ok=True)
    for cid in voiced:
        shutil.copy2(DATA_DIR / "audio" / f"{cid}.mp3", audio_out / f"{cid}.mp3")
    return {"calls": len(index), "voiced": len(voiced), "practice": len(practice)}
