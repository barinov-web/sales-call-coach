"""Model adapters ("brains").

All adapters answer the same question - "here is a system prompt, a user message and
a JSON schema, give me JSON back" - and report usage (tokens, cost, latency).

- AnthropicBrain: Anthropic Messages API via the official SDK (your own API key).
- ClaudeCodeBrain: the Claude Code CLI in print mode (uses your Claude login).
- ReplayBrain: returns saved results from results/runs/<run>/raw.jsonl; no network, no key.
  This is what the live demo, the tests and CI use.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import RESULTS_DIR

# USD per 1M tokens (input, output). Source: Anthropic pricing, checked 2026-12-01.
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}
CLI_ALIASES = {"claude-sonnet-5-5": "sonnet", "claude-haiku-5-5": "haiku", "claude-opus-5-5": "opus"}


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_s: float = 0.0
    extra: dict = field(default_factory=dict)


class BrainError(RuntimeError):
    pass


class Brain:
    name = "base"
    model = ""

    def complete_json(self, system: str, user: str, schema: dict, key: str | None = None) -> tuple[dict, Usage]:
        raise NotImplementedError


def _cost(model: str, inp: int, out: int) -> float:
    pin, pout = PRICES.get(model, (0.0, 0.0))
    return round(inp / 1e6 * pin + out / 1e6 * pout, 6)


class AnthropicBrain(Brain):
    name = "anthropic-api"

    def __init__(self, model: str = "claude-sonnet-5-5", effort: str = "low", max_tokens: int = 16000):
        try:
            import anthropic  # noqa: F401
        except ImportError as e:  # pragma: no cover - depends on environment
            raise BrainError("pip install 'sales-call-coach[api]' to use the Anthropic API adapter") from e
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise BrainError("ANTHROPIC_API_KEY is not set (see .env.example)")
        import anthropic

        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens

    def complete_json(self, system, user, schema, key=None):
        t0 = time.monotonic()
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
        )
        if resp.stop_reason == "refusal":
            raise BrainError("model refused the request")
        text = next(b.text for b in resp.content if b.type == "text")
        u = resp.usage
        inp = u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
        usage = Usage(inp, u.output_tokens, _cost(self.model, inp, u.output_tokens), time.monotonic() - t0)
        return json.loads(text), usage


class ClaudeCodeBrain(Brain):
    """Runs `claude -p` with tools off and our own system prompt.

    The CLI reports the API-equivalent cost of each call (`total_cost_usd`),
    which is what we record; on a Claude subscription nothing is billed per call.
    """

    name = "claude-code-cli"

    def __init__(self, model: str = "claude-sonnet-5-5", timeout_s: int = 300, binary: str | None = None):
        self.model = model
        self.timeout_s = timeout_s
        self.binary = binary or shutil.which("claude") or "claude"

    def complete_json(self, system, user, schema, key=None):
        cmd = [
            self.binary, "-p",
            "--model", CLI_ALIASES.get(self.model, self.model),
            "--system-prompt", system,
            "--tools", "",
            "--output-format", "json",
            "--json-schema", json.dumps(schema),
            "--no-session-persistence",
            "--strict-mcp-config",
        ]
        t0 = time.monotonic()
        proc = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=self.timeout_s)
        latency = time.monotonic() - t0
        try:
            out = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise BrainError(f"CLI returned non-JSON: {proc.stdout[:300]} {proc.stderr[:300]}") from e
        if out.get("is_error"):
            raise BrainError(f"CLI error: {out.get('result')}")
        data = out.get("structured_output")
        if data is None:
            data = _parse_json_text(out.get("result", ""))
        usage_raw = out.get("usage", {})
        inp = (usage_raw.get("input_tokens", 0) + usage_raw.get("cache_read_input_tokens", 0)
               + usage_raw.get("cache_creation_input_tokens", 0))
        usage = Usage(inp, usage_raw.get("output_tokens", 0), float(out.get("total_cost_usd") or 0.0), latency,
                      {"models": list((out.get("modelUsage") or {}).keys())})
        return data, usage


def _parse_json_text(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise BrainError(f"no JSON object in model output: {text[:200]}")
    return json.loads(text[start:end + 1])


RAW_FILE = "raw.jsonl"  # one line per call: {"call_id", "raw", "usage"}


def load_raw(run_dir: Path) -> dict[str, dict]:
    """Saved model outputs of a run: raw.jsonl, plus any per-call files not packed yet."""
    saved: dict[str, dict] = {}
    packed = run_dir / RAW_FILE
    if packed.exists():
        for line in packed.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                saved[rec.pop("call_id")] = rec
    for p in sorted(run_dir.glob("C*.json")):
        saved[p.stem] = json.loads(p.read_text(encoding="utf-8"))
    return saved


def pack_raw(run_dir: Path) -> int:
    """Merge per-call output files into raw.jsonl (sorted by call id) and remove them."""
    singles = sorted(run_dir.glob("C*.json"))
    if not singles:
        return 0
    saved = load_raw(run_dir)
    with (run_dir / RAW_FILE).open("w", encoding="utf-8") as fh:
        for cid in sorted(saved):
            fh.write(json.dumps({"call_id": cid, **saved[cid]}, ensure_ascii=False) + "\n")
    for p in singles:
        p.unlink()
    return len(singles)


class ReplayBrain(Brain):
    """Serves results saved by an earlier real run. `key` is the file name (call id)."""

    name = "replay"

    def __init__(self, run: str, base: Path | None = None):
        self.dir = (base or RESULTS_DIR / "runs") / run
        meta = self.dir / "run.json"
        self.meta = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
        self.model = self.meta.get("model", "replay")
        self.source_brain = self.meta.get("brain", "replay")  # replayed reviews look like the original run
        self.saved = load_raw(self.dir)

    def complete_json(self, system, user, schema, key=None):
        if key is None:
            raise BrainError("ReplayBrain needs a key (call id)")
        saved = self.saved.get(key)
        if saved is None:
            raise BrainError(f"no saved result for {key} in {self.dir}")
        u = saved.get("usage", {})
        return saved["raw"], Usage(u.get("input_tokens", 0), u.get("output_tokens", 0),
                                   u.get("cost_usd", 0.0), u.get("latency_s", 0.0))


class RulesBrain(Brain):
    """Marker for the keyword baseline (see rules.py); it never calls a model."""

    name = "rules"
    model = "keyword-rules"


def make_brain(kind: str, model: str | None = None, run: str | None = None) -> Brain:
    kind = kind.lower()
    if model is None and kind in ("api", "anthropic", "cli", "claude-code"):
        from .settings import settings
        model = settings().get("model", {}).get("name", "claude-sonnet-5-5")
    if kind == "rules":
        return RulesBrain()
    if kind in ("api", "anthropic"):
        return AnthropicBrain(model or "claude-sonnet-5-5")
    if kind in ("cli", "claude-code"):
        return ClaudeCodeBrain(model or "claude-sonnet-5-5")
    if kind == "replay":
        return ReplayBrain(run or "sonnet-5-5")
    raise ValueError(f"unknown brain: {kind}")
