import json

from scc.brain import Usage
from scc.crm import HubSpotCRM, LocalCRM, sync_call
from scc.rules import score_rules
from scc.scoring import postprocess


def _review(call):
    return postprocess(call, score_rules(call), Usage(), "rules", "rules")


def test_sync_is_idempotent(tmp_path, dataset):
    calls, _ = dataset
    call = calls[0]
    crm = LocalCRM(tmp_path / "crm.json")
    first = sync_call(crm, _review(call), call)
    assert first.written and not first.noop and first.note_added
    second = sync_call(crm, _review(call), call)
    assert second.noop
    assert len(crm.data["notes"]) == 1


def test_human_edit_is_never_overwritten(tmp_path, dataset):
    calls, _ = dataset
    call = calls[0]
    crm = LocalCRM(tmp_path / "crm.json")
    review = _review(call)
    sync_call(crm, review, call)
    deal = call["customer"]["deal_id"]
    crm.human_edit(deal, {"hs_next_step": "Manager: call after the holidays"})
    review2 = json.loads(json.dumps(review))
    review2["crm"]["next_step"] = "AI: send offer today"
    review2["summary"] = "changed"  # different payload -> not a no-op
    res = sync_call(crm, review2, call)
    assert "hs_next_step" in res.kept_human
    assert crm.get_deal(deal)["properties"]["hs_next_step"] == "Manager: call after the holidays"


def test_field_filled_by_person_before_ai_is_kept(tmp_path, dataset):
    calls, _ = dataset
    call = calls[1]
    crm = LocalCRM(tmp_path / "crm.json")
    crm.human_edit(call["customer"]["deal_id"], {"amount": 999})
    review = _review(call)
    review["crm"]["premium_pln"] = 1500
    res = sync_call(crm, review, call)
    assert res.kept_human.get("amount") == (999, 1500)


def test_hubspot_client_sends_v3_requests():
    seen = []

    class Resp:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(self.body).encode()

    def opener(req):
        seen.append((req.get_method(), req.full_url, json.loads(req.data) if req.data else None))
        return Resp({"properties": {"amount": "1200", "scc_ai_written": "{}"}})

    hs = HubSpotCRM("pat-test", opener=opener)
    deal = hs.get_deal("123")
    hs.update_deal("123", {"amount": 1300, "scc_ai_written": {"amount": 1300}})
    assert deal["properties"]["scc_ai_written"] == {}
    method, url, body = seen[1]
    assert method == "PATCH" and url.endswith("/crm/v3/objects/deals/123")
    assert body["properties"]["scc_ai_written"] == '{"amount": 1300}'
