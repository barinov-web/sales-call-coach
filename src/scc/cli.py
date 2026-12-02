"""Command line: `scc <command>`. Run `scc --help` for the list."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import DATA_DIR, RESULTS_DIR

CALLS = DATA_DIR / "calls" / "calls.jsonl"
TRUTH = DATA_DIR / "calls" / "truth.jsonl"
CALIBRATION_CALLS = 40  # C0001-C0040 tune the prompt; C0041+ are the held-out test set


def in_split(call_id: str, split: str) -> bool:
    n = int(call_id[1:])
    return split == "all" or (split == "calib") == (n <= CALIBRATION_CALLS)


def load_dotenv(path: Path = Path(".env")) -> None:
    """Read KEY=value lines from .env into the environment (no extra dependency)."""
    if not path.exists():
        return
    for line in path.read_text("utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if v.strip():
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def _load_calls():
    from .synth import read_jsonl
    return read_jsonl(CALLS)


def cmd_generate(a):
    from .synth import generate, write_jsonl
    calls, truths = generate(n=a.n, seed=a.seed)
    write_jsonl(CALLS, calls)
    write_jsonl(TRUTH, truths)
    print(f"wrote {len(calls)} calls to {CALLS.relative_to(DATA_DIR.parent)} (seed {a.seed})")


def cmd_score(a):
    from .brain import make_brain
    from .scoring import run_dir, score_call
    calls = _load_calls()
    if a.limit:
        calls = calls[: a.limit]
    if a.only:
        wanted = set(a.only.split(","))
        calls = [c for c in calls if c["call_id"] in wanted]
    calls = [c for c in calls if in_split(c["call_id"], a.split)]
    if a.transcript != "text":  # score what speech-to-text heard instead of the script
        variant = a.transcript.removeprefix("asr-")
        voiced = []
        for c in calls:
            p = DATA_DIR / "audio" / f"{c['call_id']}.{variant}.asr.json"
            if p.exists():
                segs = json.loads(p.read_text("utf-8"))
                voiced.append({**c, "turns": [{"i": i, **s} for i, s in enumerate(segs)]})
        calls = voiced
    run = a.run or (a.brain if a.brain in ("rules",) else f"{a.brain}-{a.model or 'default'}")
    brain = make_brain(a.brain, a.model, run=a.replay_from or run)
    out_dir = run_dir(run)
    out_dir.mkdir(parents=True, exist_ok=True)
    reviews_path = out_dir / "reviews.jsonl"
    done = {}
    if reviews_path.exists() and not a.fresh:
        for line in reviews_path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["call_id"]] = r
    todo = [c for c in calls if c["call_id"] not in done]
    print(f"{run}: {len(done)} already scored, {len(todo)} to go", flush=True)
    t0 = time.time()
    errors = []

    def work(call):
        return score_call(call, brain, save_dir=out_dir)

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(work, c): c["call_id"] for c in todo}
        for k, fut in enumerate(as_completed(futs), 1):
            cid = futs[fut]
            try:
                done[cid] = fut.result()
            except Exception as e:  # keep going, report at the end
                errors.append((cid, str(e)[:200]))
            if k % 10 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)} ({time.time() - t0:.0f}s)", flush=True)
                with reviews_path.open("w", encoding="utf-8") as fh:
                    for cid2 in sorted(done):
                        fh.write(json.dumps(done[cid2], ensure_ascii=False) + "\n")
    with reviews_path.open("w", encoding="utf-8") as fh:
        for cid in sorted(done):
            fh.write(json.dumps(done[cid], ensure_ascii=False) + "\n")
    meta = {"run": run, "brain": brain.name, "model": brain.model, "n": len(done), "transcript": a.transcript}
    if brain.name != "replay":
        (out_dir / "run.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        from .brain import pack_raw
        pack_raw(out_dir)  # one raw.jsonl per run instead of a file per call
    for cid, err in errors:
        print("ERROR", cid, err, file=sys.stderr)
    print(f"done: {len(done)} reviews in {reviews_path.relative_to(RESULTS_DIR.parent)}; errors: {len(errors)}")
    return 1 if errors else 0


def cmd_eval(a):
    from .evals import evaluate
    from .synth import read_jsonl
    calls = _load_calls()
    truths = read_jsonl(TRUTH)
    reviews = [r for r in read_jsonl(RESULTS_DIR / "runs" / a.run / "reviews.jsonl") if in_split(r["call_id"], a.split)]
    ids = {r["call_id"] for r in reviews}
    res = evaluate([c for c in calls if c["call_id"] in ids], truths, reviews)
    res["run"] = a.run
    res["split"] = a.split
    name = a.run if a.split == "all" else f"{a.run}-{a.split}"
    out = RESULTS_DIR / "evals" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    s = res["summary"]
    print(f"{a.run}: n={res['n_calls']} item acc {s['item_accuracy']}% | kappa all {s['kappa_mean_all']} "
          f"| kappa mandatory {s['kappa_mean_mandatory']} (min {s['kappa_min_mandatory']})")
    print(f"  red flags P/R {res['red_flags']['precision']}/{res['red_flags']['recall']} | objections F1 "
          f"{res['objections']['f1']} | CRM fields {res['crm']['field_accuracy']}% | ranking "
          f"{res['ranking']['concordance']}% | quotes verified {res['evidence']['verified']}% | PII masked {res['pii']['masked']}%")
    print(f"  cost/call ${res['usage']['cost_per_call_usd']} | p50 {res['usage']['latency_p50_s']}s | to human {res['review']['routed_to_human']}%")
    for it in res["items"]:
        print(f"   {it['id']:>2} {it['name'][:34]:34} acc {it['accuracy']:5}  kappa {it['kappa']}  {it['confusion']}")
    if a.min_kappa is not None and s["kappa_min_mandatory"] < a.min_kappa:
        print(f"FAIL: minimum mandatory kappa {s['kappa_min_mandatory']} < {a.min_kappa}")
        return 1
    return 0


def cmd_voice(a):
    import os
    from .asr import AUDIO_DIR, select_audio_calls, voice_call
    from .synth import read_jsonl
    key = os.environ.get("ELEVENLABS_API_KEY")
    if a.backend == "elevenlabs" and not key:
        print("ELEVENLABS_API_KEY is not set (see .env.example)")
        return 1
    calls = {c["call_id"]: c for c in _load_calls()}
    truths = {t["call_id"]: t for t in read_jsonl(TRUTH)}
    ids = a.only.split(",") if a.only else select_audio_calls(list(calls.values()), truths, a.k)
    total = 0
    for cid in ids:
        meta = voice_call(calls[cid], key, backend=a.backend)
        total += meta["chars"]
        print(f"{cid}: {meta['duration_s']}s audio, {meta['chars']} characters", flush=True)
    (AUDIO_DIR / "selection.json").write_text(json.dumps(sorted(ids)), encoding="utf-8")
    print(f"voiced {len(ids)} calls, {total} characters")
    return 0


def _machine_name() -> str:
    import platform
    import subprocess
    try:
        cpu = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
        mem = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) // 2**30
        return f"{cpu}, {mem} GB"
    except (OSError, ValueError):
        return platform.machine()


def cmd_asr(a):
    import platform
    import shutil
    from .asr import AUDIO_DIR, speaker_text, transcribe_channels, wer
    ids = json.loads((AUDIO_DIR / "selection.json").read_text(encoding="utf-8"))
    tmp = AUDIO_DIR / "_tmp"
    rows = []
    for cid in ids:
        meta = json.loads((AUDIO_DIR / f"{cid}.timeline.json").read_text(encoding="utf-8"))
        ref = meta["timeline"]
        for variant, path in (("studio", AUDIO_DIR / f"{cid}.wav"), ("phone", AUDIO_DIR / f"{cid}.phone.wav")):
            segs, secs = transcribe_channels(path, a.model, tmp)
            row = {"call_id": cid, "variant": variant, "audio_s": meta["duration_s"], "asr_s": round(secs, 1),
                   "rtf": round(secs / meta["duration_s"], 3)}
            errs = n = 0
            for spk in ("agent", "customer"):
                e, k = wer(speaker_text(ref, spk), speaker_text(segs, spk))
                errs += e
                n += k
            row["errors"], row["words"], row["wer"] = errs, n, round(100 * errs / n, 1)
            rows.append(row)
            (AUDIO_DIR / f"{cid}.{variant}.asr.json").write_text(
                json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
            print(row, flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    summary = {}
    for variant in ("studio", "phone"):
        vr = [r for r in rows if r["variant"] == variant]
        summary[variant] = {
            "wer": round(100 * sum(r["errors"] for r in vr) / sum(r["words"] for r in vr), 1),
            "rtf": round(sum(r["asr_s"] for r in vr) / sum(r["audio_s"] for r in vr), 3),
            "audio_minutes": round(sum(r["audio_s"] for r in vr) / 60, 1),
        }
    out = {"model": a.model, "machine": _machine_name(),
           "calls": ids, "rows": rows, "summary": summary}
    (RESULTS_DIR / "evals").mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "evals" / "asr.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(summary))
    return 0


def cmd_practice_precompute(a):
    from .brain import make_brain
    from .scoring import score_call
    from .training import all_paths, build_call, expected_levels, load_scenario, precomputed_path, scenario_ids
    brain = make_brain(a.brain, a.model)
    for sid in (a.scenario.split(",") if a.scenario else scenario_ids()):
        sc = load_scenario(sid)
        out_path = precomputed_path(sid)
        raw_dir = out_path.parent / sid
        done = json.loads(out_path.read_text("utf-8"))["paths"] if out_path.exists() else {}
        todo = [p for p in all_paths(sc) if p not in done]
        print(f"{sid}: {len(todo)} paths to score", flush=True)

        def work(path):
            try:
                return path, score_call(build_call(sc, path), brain, save_dir=raw_dir)
            except Exception as e:  # keep the other paths; rerun to fill the gap
                print(f"  ERROR {sid} {path}: {str(e)[:160]}", file=sys.stderr, flush=True)
                return path, None

        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            for path, r in ex.map(work, todo):
                if r is None:
                    continue
                done[path] = {"levels": r["levels"], "total": r["total"], "red_flags": r["red_flags"],
                              "items": [{"id": it["id"], "level": it["level"], "reason": it["reason"],
                                         "evidence": [e for e in it["evidence"] if e["verified"]][:1]}
                                        for it in r["items"]],
                              "expected": expected_levels(sc, path), "usage": r["usage"]}
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({"scenario": sid, "model": brain.model, "paths": done},
                                       ensure_ascii=False, indent=1), encoding="utf-8")
        agree = total = 0
        for path, d in done.items():
            from .training import steps
            for step, choice in zip(steps(sc), path):
                for item in step["items"]:
                    total += 1
                    agree += d["levels"][str(item)] == d["expected"][str(item)]
        print(f"  decision items scored as designed: {agree}/{total}")
    return 0


def cmd_practice(a):
    from .brain import make_brain
    from .scoring import score_call
    from .training import customer_reply, load_scenario, scenario_ids
    if not a.scenario:
        print("scenarios:", ", ".join(scenario_ids()))
        return 0
    sc = load_scenario(a.scenario)
    brain = make_brain(a.brain, a.model)
    print(f"{sc['title_en']} - {sc['persona']['summary_en']}")
    print("You are the seller. Type your line and press Enter. Type /end to finish and get your score.\n")
    history, t = [], 0.0
    if sc["direction"] == "inbound":
        line, _ = customer_reply(brain, sc, [{"speaker": "agent", "text": "(telefon dzwoni, sprzedawca odbiera)"}])
    else:
        line = None
    while True:
        if line:
            print(f"CUSTOMER: {line}")
            history.append({"speaker": "customer", "text": line})
        said = input("YOU: ").strip()
        if said == "/end":
            break
        history.append({"speaker": "agent", "text": said})
        line, end = customer_reply(brain, sc, history)
        if end:
            print(f"CUSTOMER: {line}")
            history.append({"speaker": "customer", "text": line})
            break
    turns = []
    for i, h in enumerate(history):
        d = len(h["text"].split()) / 2.4 + 0.3
        turns.append({"i": i, "speaker": h["speaker"], "start": round(t, 1), "end": round(t + d, 1), "text": h["text"]})
        t += d + 0.5
    call = {"call_id": f"P-{a.scenario}", "started_at": "2026-11-27T10:00:00+01:00", "direction": sc["direction"],
            "seller": {"id": "TRAINEE", "name": "You", "team": "Practice"},
            "customer": {"name": sc["persona"]["name"], "deal_id": None}, "duration_s": t, "turns": turns}
    r = score_call(call, brain)
    print(f"\nScore {r['total']}%  red flags: {r['red_flags'] or 'none'}")
    for it in r["items"]:
        print(f"  {it['id']:>2}. level {it['level']}: {it['reason']}")
    return 0


def cmd_report(a):
    from .report import report_markdown, weekly_report
    from .settings import settings
    from .synth import read_jsonl
    calls = _load_calls()
    by_id = {}
    for run in a.run.split(","):  # later runs win; default = the frozen setup on all 180 calls
        for r in read_jsonl(RESULTS_DIR / "runs" / run / "reviews.jsonl"):
            by_id[r["call_id"]] = r
    reviews = [by_id[k] for k in sorted(by_id)]
    rep = weekly_report(calls, reviews, settings()["cost"]["asr_usd_per_minute"], week=a.week,
                        asr_channels=settings()["cost"]["asr_channels"], sample_share=settings()["review"]["random_sample_share"])
    out = RESULTS_DIR / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"weekly-{a.week}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / f"weekly-{a.week}.md").write_text(report_markdown(rep), encoding="utf-8")
    print(report_markdown(rep)[:1500])
    return 0


def cmd_crm_sync(a):
    from .crm import HubSpotCRM, LocalCRM, sync_call
    from .synth import read_jsonl
    calls = {c["call_id"]: c for c in _load_calls()}
    reviews = read_jsonl(RESULTS_DIR / "runs" / a.run / "reviews.jsonl")
    if a.target == "hubspot":
        token = os.environ.get("HUBSPOT_TOKEN")
        if not token:
            print("HUBSPOT_TOKEN is not set (see .env.example)")
            return 2
        crm = HubSpotCRM(token)
    else:
        crm = LocalCRM(Path(a.store))
    written = kept = noop = 0
    for r in reviews:
        res = sync_call(crm, r, calls[r["call_id"]])
        written += len(res.written)
        kept += len(res.kept_human)
        noop += res.noop
    if hasattr(crm, "save"):
        crm.save()
    print(f"{len(reviews)} calls -> {written} fields written, {kept} human values kept, {noop} already in sync")
    return 0


def cmd_purge(a):
    from .retention import purge
    removed = purge(Path(a.store), dry_run=not a.yes)
    for p in removed:
        print(("deleted " if a.yes else "would delete ") + str(p))
    print(f"{len(removed)} file(s) past their retention period" + ("" if a.yes else " (dry run, add --yes to delete)"))
    return 0


def cmd_build_site(a):
    from .site_build import build
    print(build())
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="scc", description="sales-call-coach command line")
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate", help="build the synthetic test set")
    g.add_argument("--n", type=int, default=180)
    g.add_argument("--seed", type=int, default=2026)
    g.set_defaults(fn=cmd_generate)
    s = sub.add_parser("score", help="score calls with a brain: rules | cli | api | replay")
    s.add_argument("--brain", default="replay")
    s.add_argument("--model", default=None)
    s.add_argument("--run", default=None, help="name of the results folder")
    s.add_argument("--replay-from", default=None)
    s.add_argument("--limit", type=int, default=0)
    s.add_argument("--only", default="")
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--fresh", action="store_true")
    s.add_argument("--split", default="all", choices=["all", "calib", "test"])
    s.add_argument("--transcript", default="text", choices=["text", "asr-phone", "asr-studio"],
                   help="asr-phone = score the speech-to-text output of the voiced calls")
    s.set_defaults(fn=cmd_score)
    e = sub.add_parser("eval", help="compare a run with the correct answers")
    e.add_argument("--run", required=True)
    e.add_argument("--min-kappa", type=float, default=None)
    e.add_argument("--split", default="all", choices=["all", "calib", "test"],
                   help="calib = calls 1-40 used for tuning, test = held-out calls 41+")
    e.set_defaults(fn=cmd_eval)
    v = sub.add_parser("voice", help="voice selected calls (macOS Polish voice, or ElevenLabs with a key)")
    v.add_argument("--k", type=int, default=10)
    v.add_argument("--only", default="")
    v.add_argument("--backend", default="say", choices=["say", "elevenlabs"])
    v.set_defaults(fn=cmd_voice)
    r = sub.add_parser("asr", help="transcribe voiced calls with Whisper and measure WER")
    r.add_argument("--model", default="mlx-community/whisper-large-v3-turbo")
    r.set_defaults(fn=cmd_asr)
    pp = sub.add_parser("practice-precompute", help="score every path of the demo practice scenarios")
    pp.add_argument("--scenario", default="")
    pp.add_argument("--brain", default="cli")
    pp.add_argument("--model", default="claude-sonnet-5-5")
    pp.add_argument("--workers", type=int, default=4)
    pp.set_defaults(fn=cmd_practice_precompute)
    pr = sub.add_parser("practice", help="talk to an AI customer in the terminal, then get scored")
    pr.add_argument("--scenario", default="")
    pr.add_argument("--brain", default="cli")
    pr.add_argument("--model", default="claude-sonnet-5-5")
    pr.set_defaults(fn=cmd_practice)
    rp = sub.add_parser("report", help="weekly manager report from a run")
    rp.add_argument("--run", default="calib-r3-sonnet,test-sonnet-5-5", help="one run or a comma-separated list")
    rp.add_argument("--week", default="2026-W48")
    rp.set_defaults(fn=cmd_report)
    cs = sub.add_parser("crm-sync", help="push call results into the local HubSpot-shaped CRM")
    cs.add_argument("--run", default="test-sonnet-5-5")
    cs.add_argument("--store", default="work/crm.json")
    cs.add_argument("--target", default="local", choices=["local", "hubspot"],
                    help="hubspot = real portal via HUBSPOT_TOKEN; deal ids must exist there")
    cs.set_defaults(fn=cmd_crm_sync)
    pg = sub.add_parser("purge", help="delete stored audio/transcripts/scores past their retention period")
    pg.add_argument("--store", default="work/store")
    pg.add_argument("--yes", action="store_true", help="really delete (default is a dry run)")
    pg.set_defaults(fn=cmd_purge)
    bs = sub.add_parser("build-site", help="build the static demo in site/ from saved results (no keys)")
    bs.set_defaults(fn=cmd_build_site)
    a = ap.parse_args(argv)
    load_dotenv()
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
