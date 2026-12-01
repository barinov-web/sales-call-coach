from datetime import datetime, timedelta, timezone

import pytest

from scc.brain import Usage
from scc.disputes import ReviewDesk
from scc.report import manual_check_sample, seller_card, weekly_report
from scc.retention import purge
from scc.rules import score_rules
from scc.scoring import postprocess


@pytest.fixture()
def reviews(dataset):
    calls, _ = dataset
    return calls, [postprocess(c, score_rules(c), Usage(), "rules", "rules") for c in calls]


def test_dispute_flow_with_audit_log(tmp_path, reviews):
    calls, rs = reviews
    r = rs[0]
    desk = ReviewDesk(tmp_path)
    with pytest.raises(PermissionError):
        desk.open_dispute(r, 2, "S99", "not my call")
    d = desk.open_dispute(r, 2, r["seller_id"], "I said the call is recorded at 00:12")
    desk.decide(d.id, "manager-1", accept=True, comment="Confirmed on the recording", new_level=2, review=r)
    eff = desk.effective(r)
    assert eff["levels"]["2"] == 2 and eff["human_corrected"] == [2]
    actions = [e["action"] for e in desk.log()]
    assert actions == ["dispute_opened", "score_changed", "dispute_accepted"]
    with pytest.raises(ValueError):
        desk.decide(d.id, "manager-1", accept=False, comment="again")
    # state survives a restart
    assert ReviewDesk(tmp_path).effective(r)["levels"]["2"] == 2


def test_override_needs_a_reason(tmp_path, reviews):
    _, rs = reviews
    with pytest.raises(ValueError):
        ReviewDesk(tmp_path).override(rs[0], 7, 1, "manager-1", " ")


def test_manual_check_includes_all_red_flags_and_a_random_sample(reviews):
    _, rs = reviews
    queue = manual_check_sample(rs)
    flagged = {r["call_id"] for r in rs if r["red_flags"]}
    assert flagged <= {q["call_id"] for q in queue}
    if len(flagged) < len(rs):
        assert any(q["why"] == "random quality sample" for q in queue)


def test_seller_card_and_weekly_report(reviews):
    calls, rs = reviews
    sid = rs[0]["seller_id"]
    mine = [r for r in rs if r["seller_id"] == sid]
    card = seller_card({"id": sid, "name": "x", "team": "t"}, mine)
    assert card["calls"] == len(mine)
    for f in card["focus"]:
        assert f["scenario"] and f["tip_en"]
    rep = weekly_report(calls, rs, asr_cost_per_min=0.003, week="2026-W48")
    assert rep["calls"] == len(rs) and len(rep["items"]) == 14
    assert rep["cost"]["asr_usd"] > 0


def test_retention_purge(tmp_path):
    import os
    old = tmp_path / "C1.wav"
    new = tmp_path / "C2.wav"
    for p in (old, new):
        p.write_bytes(b"x")
    past = (datetime.now(timezone.utc) - timedelta(days=200)).timestamp()
    os.utime(old, (past, past))
    removed = purge(tmp_path)
    assert removed == [old] and not old.exists() and new.exists()
