import json

from scc.brain import Usage
from scc.rules import score_rules
from scc.scoring import SCHEMA, postprocess, user_message, verify_evidence


def test_prompt_is_masked_and_numbered(dataset):
    calls, truths = dataset
    sold = next(c for c in calls if truths[c["call_id"]]["pii"])
    msg = user_message(sold)
    assert "[0]" in msg and "SELLER:" in msg
    for v in truths[sold["call_id"]]["pii"]:
        assert v not in msg


def test_evidence_check_finds_fake_and_fixes_turn_numbers():
    turns = [{"i": 0, "text": "Dzień dobry, mówi Ola z TU Kalinowa."}, {"i": 1, "text": "Rozmowa jest nagrywana."}]
    assert verify_evidence(turns, 0, "mówi Ola z TU Kalinowa") == (True, 0)
    assert verify_evidence(turns, 0, "rozmowa jest nagrywana") == (True, 1)  # wrong turn number fixed
    assert verify_evidence(turns, 1, "ta cena jest tylko dziś") == (False, None)


def test_rules_output_matches_schema_and_postprocess(dataset):
    calls, _ = dataset
    raw = score_rules(calls[0])
    required = set(SCHEMA["required"])
    assert required <= set(raw)
    review = postprocess(calls[0], raw, Usage(), "rules", "keyword-rules")
    assert len(review["items"]) == 14
    assert 0 <= review["total"] <= 100


def test_unverified_quote_sends_call_to_a_person(dataset):
    calls, _ = dataset
    raw = score_rules(calls[0])
    raw["items"][0] = {"id": 1, "level": "2", "evidence": [{"turn": 0, "quote": "zdanie, którego nie było"}],
                       "reason": "invented"}
    review = postprocess(calls[0], raw, Usage(), "test", "test")
    assert review["needs_review"]
    assert any("not in the transcript" in r for r in review["review_reasons"])


def test_na_on_always_applicable_item_is_rejected(dataset):
    calls, _ = dataset
    raw = score_rules(calls[0])
    raw["items"][1]["level"] = "na"  # recording notice always applies
    review = postprocess(calls[0], raw, Usage(), "test", "test")
    assert review["levels"]["2"] == 0
    assert review["needs_review"]
