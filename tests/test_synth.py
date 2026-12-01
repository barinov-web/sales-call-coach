import re

from scc.synth import SLOT_RE, generate


def test_same_seed_same_calls():
    a, _ = generate(n=10, seed=5)
    b, _ = generate(n=10, seed=5)
    assert a == b


def test_no_unfilled_slots_and_both_speakers(dataset):
    calls, _ = dataset
    for c in calls:
        assert {t["speaker"] for t in c["turns"]} == {"agent", "customer"}
        for t in c["turns"]:
            assert not SLOT_RE.search(t["text"]), t["text"]
            assert t["end"] > t["start"]


def test_labels_follow_the_rules(dataset):
    calls, truths = dataset
    for c in calls:
        lv = truths[c["call_id"]]["levels"]
        assert (lv["3"] == "na") == (c["direction"] == "inbound")
        assert (lv["13"] == "na") == (truths[c["call_id"]]["crm"]["outcome"] != "sold")
        assert (lv["10"] == "na") == (not truths[c["call_id"]]["objections"])


def test_planted_defects_are_really_in_the_text(dataset):
    """Spot-check that labels match the words: a call with item 2 met says why it records."""
    calls, truths = dataset
    for c in calls:
        agent_text = " ".join(t["text"] for t in c["turns"] if t["speaker"] == "agent")
        if truths[c["call_id"]]["levels"]["2"] == 2:
            assert re.search(r"nagryw", agent_text)
        if truths[c["call_id"]]["levels"]["8"] == 0:
            assert truths[c["call_id"]]["crm"]["premium_pln"] is None
            assert not re.search(r"(składk\w*|kosztuje|cena|zapłaci)[^.?]*\d zł", agent_text), "price leaked"
        if truths[c["call_id"]]["levels"]["11"] == 0:
            assert not re.search(r"OWU|IPID|kart[ęa] produktu", agent_text)


def test_realistic_mix(dataset):
    _, truths = dataset
    outcomes = {t["crm"]["outcome"] for t in truths.values()}
    assert outcomes == {"sold", "follow_up", "lost"}
