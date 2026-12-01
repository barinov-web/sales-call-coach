"""Command line: `scc <command>`. Run `scc --help` for the list."""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import DATA_DIR, RESULTS_DIR

CALLS = DATA_DIR / "calls" / "calls.jsonl"
TRUTH = DATA_DIR / "calls" / "truth.jsonl"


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
    meta = {"run": run, "brain": brain.name, "model": brain.model, "n": len(done)}
    if brain.name != "replay":
        (out_dir / "run.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    for cid, err in errors:
        print("ERROR", cid, err, file=sys.stderr)
    print(f"done: {len(done)} reviews in {reviews_path.relative_to(RESULTS_DIR.parent)}; errors: {len(errors)}")
    return 1 if errors else 0


def cmd_eval(a):
    from .evals import evaluate
    from .synth import read_jsonl
    calls = _load_calls()
    truths = read_jsonl(TRUTH)
    reviews = read_jsonl(RESULTS_DIR / "runs" / a.run / "reviews.jsonl")
    ids = {r["call_id"] for r in reviews}
    res = evaluate([c for c in calls if c["call_id"] in ids], truths, reviews)
    res["run"] = a.run
    out = RESULTS_DIR / "evals" / f"{a.run}.json"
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
    s.set_defaults(fn=cmd_score)
    e = sub.add_parser("eval", help="compare a run with the correct answers")
    e.add_argument("--run", required=True)
    e.add_argument("--min-kappa", type=float, default=None)
    e.set_defaults(fn=cmd_eval)
    a = ap.parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
