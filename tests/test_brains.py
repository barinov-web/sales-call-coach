import json
import subprocess
import types

import pytest

from scc import brain as brain_mod
from scc.brain import BrainError, ClaudeCodeBrain, ReplayBrain


def test_cli_brain_reads_structured_output(monkeypatch):
    out = {"is_error": False, "structured_output": {"ok": True}, "total_cost_usd": 0.0123,
           "usage": {"input_tokens": 100, "cache_read_input_tokens": 50, "output_tokens": 20}}
    calls = {}

    def fake_run(cmd, input, capture_output, text, timeout):
        calls["cmd"] = cmd
        return types.SimpleNamespace(stdout=json.dumps(out), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    data, usage = ClaudeCodeBrain("claude-sonnet-5-5", binary="claude").complete_json("sys", "user", {"type": "object"})
    assert data == {"ok": True}
    assert usage.input_tokens == 150 and usage.cost_usd == 0.0123
    assert "--json-schema" in calls["cmd"] and "--tools" in calls["cmd"]


def test_cli_brain_raises_on_error(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: types.SimpleNamespace(
        stdout=json.dumps({"is_error": True, "result": "auth failed"}), stderr=""))
    with pytest.raises(BrainError):
        ClaudeCodeBrain(binary="claude").complete_json("s", "u", {})


def test_api_brain_sends_schema_and_counts_cost(monkeypatch):
    sent = {}

    class FakeMessages:
        def create(self, **kw):
            sent.update(kw)
            return types.SimpleNamespace(
                stop_reason="end_turn",
                content=[types.SimpleNamespace(type="text", text='{"ok": 1}')],
                usage=types.SimpleNamespace(input_tokens=1000, output_tokens=200,
                                            cache_read_input_tokens=0, cache_creation_input_tokens=0))

    fake = types.SimpleNamespace(Anthropic=lambda: types.SimpleNamespace(messages=FakeMessages()))
    monkeypatch.setitem(__import__("sys").modules, "anthropic", fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    b = brain_mod.AnthropicBrain("claude-sonnet-5-5")
    data, usage = b.complete_json("sys", "user", {"type": "object"})
    assert data == {"ok": 1}
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["model"] == "claude-sonnet-5-5"
    assert usage.cost_usd == pytest.approx(1000 / 1e6 * 2 + 200 / 1e6 * 10)


def test_replay_brain(tmp_path):
    run = tmp_path / "r"
    run.mkdir()
    (run / "C0001.json").write_text(json.dumps({"raw": {"a": 1}, "usage": {"cost_usd": 0.01}}))
    data, usage = ReplayBrain("r", base=tmp_path).complete_json("s", "u", {}, key="C0001")
    assert data == {"a": 1} and usage.cost_usd == 0.01
    with pytest.raises(BrainError):
        ReplayBrain("r", base=tmp_path).complete_json("s", "u", {}, key="C9999")


def test_pack_raw_keeps_replay_identical(tmp_path):
    from scc.brain import pack_raw
    run = tmp_path / "r"
    run.mkdir()
    for cid, cost in (("C0002", 0.02), ("C0001", 0.01)):
        (run / f"{cid}.json").write_text(json.dumps({"raw": {"id": cid}, "usage": {"cost_usd": cost}}))
    assert pack_raw(run) == 2
    assert not list(run.glob("C*.json"))
    lines = (run / "raw.jsonl").read_text().splitlines()
    assert [json.loads(x)["call_id"] for x in lines] == ["C0001", "C0002"]
    data, usage = ReplayBrain("r", base=tmp_path).complete_json("s", "u", {}, key="C0002")
    assert data == {"id": "C0002"} and usage.cost_usd == 0.02
    assert pack_raw(run) == 0  # nothing left to pack
