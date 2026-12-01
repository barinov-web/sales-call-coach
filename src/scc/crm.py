"""CRM update after a call, HubSpot-compatible.

Rules the sync follows:
- Idempotent: syncing the same call twice changes nothing the second time.
- Never overwrite a person: the CRM remembers the last value the AI wrote for each
  property. If the current value differs from it (or a person filled the field
  before the AI ever did), the AI leaves it alone and logs a conflict.
- Property names follow HubSpot's deal object (dealstage, amount, closedate,
  hs_next_step) plus custom properties prefixed `scc_`.

`LocalCRM` is a JSON-file stand-in used by the demo and the tests.
`HubSpotCRM` talks to the HubSpot CRM v3 API with a private-app token; it is
covered by tests with a fake HTTP layer, not against a live portal.
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

STAGE = {"sold": "closedwon", "follow_up": "presentationscheduled", "lost": "closedlost"}
PRODUCT_LABEL = {"oc": "Car OC", "oc_ac": "Car OC+AC", "home": "Home"}
OWNER_KEY = "scc_ai_written"  # {property: last value written by the AI}
SYNCED_KEY = "scc_synced_calls"  # {call_id: payload hash}


def deal_properties(review: dict, call: dict) -> dict:
    """What the AI wants the deal to look like after this call."""
    crm = review.get("crm", {})
    props = {
        "dealstage": STAGE.get(crm.get("outcome", ""), None),
        "amount": crm.get("premium_pln"),
        "hs_next_step": crm.get("next_step") or None,
        "scc_product": PRODUCT_LABEL.get(crm.get("product", ""), None),
        "scc_callback_at": crm.get("callback_at"),
        "scc_policy_start": crm.get("policy_start"),
        "scc_document_channel": crm.get("document_channel"),
        "scc_objections": ";".join(sorted({o["type"] for o in review.get("objections", [])})) or None,
        "scc_last_call_id": call["call_id"],
        "scc_last_call_score": review.get("total"),
        "scc_red_flags": ";".join(map(str, review.get("red_flags", []))) or None,
    }
    if crm.get("outcome") == "sold":
        props["closedate"] = call["started_at"][:10]
    return {k: v for k, v in props.items() if v is not None}


@dataclass
class SyncResult:
    deal_id: str
    call_id: str
    written: dict = field(default_factory=dict)
    kept_human: dict = field(default_factory=dict)  # property -> (human value, AI value)
    noop: bool = False
    note_added: bool = False


class LocalCRM:
    """Deals and notes in one JSON file, shaped like HubSpot objects."""

    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"deals": {}, "notes": {}}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")

    def get_deal(self, deal_id: str) -> dict:
        return self.data["deals"].setdefault(deal_id, {"id": deal_id, "properties": {}})

    def update_deal(self, deal_id: str, props: dict) -> None:
        self.get_deal(deal_id)["properties"].update(props)

    def human_edit(self, deal_id: str, props: dict) -> None:
        """A salesperson or manager changes fields by hand (used in demo and tests)."""
        self.update_deal(deal_id, props)

    def add_note(self, deal_id: str, note_id: str, body: str) -> bool:
        if note_id in self.data["notes"]:
            return False
        self.data["notes"][note_id] = {"deal_id": deal_id, "body": body}
        return True


class HubSpotCRM:
    """Minimal HubSpot CRM v3 client (deals + notes)."""

    BASE = "https://api.hubapi.com"

    def __init__(self, token: str, opener=None):
        self.token = token
        self.opener = opener or urllib.request.urlopen

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            self.BASE + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        with self.opener(req) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}

    def get_deal(self, deal_id: str) -> dict:
        names = ",".join(["dealstage", "amount", "closedate", "hs_next_step", OWNER_KEY, SYNCED_KEY,
                          "scc_product", "scc_callback_at", "scc_policy_start", "scc_document_channel",
                          "scc_objections", "scc_last_call_id", "scc_last_call_score", "scc_red_flags"])
        d = self._call("GET", f"/crm/v3/objects/deals/{deal_id}?properties={names}")
        props = d.get("properties", {})
        for key in (OWNER_KEY, SYNCED_KEY):  # stored as JSON text properties
            if isinstance(props.get(key), str):
                props[key] = json.loads(props[key] or "{}")
        return {"id": deal_id, "properties": props}

    def update_deal(self, deal_id: str, props: dict) -> None:
        out = {k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in props.items()}
        self._call("PATCH", f"/crm/v3/objects/deals/{deal_id}", {"properties": out})

    def add_note(self, deal_id: str, note_id: str, body: str) -> bool:
        self._call("POST", "/crm/v3/objects/notes", {
            "properties": {"hs_note_body": body, "hs_timestamp": datetime.now(timezone.utc).isoformat()},
            "associations": [{"to": {"id": deal_id},
                              "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 214}]}],
        })
        return True


def _same(a, b) -> bool:
    return str(a) == str(b)


def sync_call(crm, review: dict, call: dict) -> SyncResult:
    deal_id = call["customer"]["deal_id"]
    deal = crm.get_deal(deal_id)
    props = deal["properties"]
    wanted = deal_properties(review, call)
    payload_hash = hashlib.sha256(json.dumps(wanted, sort_keys=True).encode()).hexdigest()[:16]
    synced = dict(props.get(SYNCED_KEY) or {})
    res = SyncResult(deal_id=deal_id, call_id=call["call_id"])
    if synced.get(call["call_id"]) == payload_hash:
        res.noop = True
        return res
    owner = dict(props.get(OWNER_KEY) or {})
    to_write = {}
    for key, value in wanted.items():
        current = props.get(key)
        if current in (None, ""):
            to_write[key] = value
        elif key in owner and _same(current, owner[key]):
            if not _same(current, value):
                to_write[key] = value
        elif _same(current, value):
            owner[key] = value  # same value already there: nothing to protect
        else:
            res.kept_human[key] = (current, value)
    for key, value in to_write.items():
        owner[key] = value
    synced[call["call_id"]] = payload_hash
    crm.update_deal(deal_id, {**to_write, OWNER_KEY: owner, SYNCED_KEY: synced})
    res.written = to_write
    note = (f"Call {call['call_id']} ({call['started_at'][:16].replace('T', ' ')}), score {review.get('total')}%. "
            f"{review.get('summary', '')}")
    res.note_added = crm.add_note(deal_id, f"note-{call['call_id']}", note)
    return res
