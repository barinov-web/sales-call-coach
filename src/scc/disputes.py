"""Human in the loop: a seller disputes a score, a manager decides; every change is logged.

The AI score is never edited in place. Overrides sit on top of it, and the
effective score = AI levels + accepted overrides. The audit log is append-only.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .scorecard import NA, red_flags, total_score


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Dispute:
    id: str
    call_id: str
    item_id: int
    opened_by: str
    comment: str
    status: str = "open"  # open | accepted | rejected
    decided_by: str | None = None
    decision_comment: str | None = None
    new_level: int | str | None = None


class ReviewDesk:
    def __init__(self, folder: Path, clock=None):
        self.clock = clock or _now
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.log_path = folder / "audit_log.jsonl"
        self.state_path = folder / "desk.json"
        state = json.loads(self.state_path.read_text("utf-8")) if self.state_path.exists() else {}
        self.disputes = {d["id"]: Dispute(**d) for d in state.get("disputes", [])}
        self.overrides: dict[str, dict[str, int | str]] = state.get("overrides", {})

    # -------------------------------------------------------------- storage
    def _save(self):
        self.state_path.write_text(json.dumps({
            "disputes": [asdict(d) for d in self.disputes.values()],
            "overrides": self.overrides,
        }, ensure_ascii=False, indent=1), encoding="utf-8")

    def _log(self, actor: str, action: str, **details):
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": self.clock(), "actor": actor, "action": action, **details}, ensure_ascii=False) + "\n")

    def log(self) -> list[dict]:
        if not self.log_path.exists():
            return []
        return [json.loads(x) for x in self.log_path.read_text("utf-8").splitlines() if x.strip()]

    # -------------------------------------------------------------- actions
    def open_dispute(self, review: dict, item_id: int, seller_id: str, comment: str) -> Dispute:
        if seller_id != review["seller_id"]:
            raise PermissionError("only the seller of this call can dispute its score")
        did = f"D{len(self.disputes) + 1:04d}"
        d = Dispute(id=did, call_id=review["call_id"], item_id=item_id, opened_by=seller_id, comment=comment)
        self.disputes[did] = d
        self._log(seller_id, "dispute_opened", dispute=did, call_id=d.call_id, item=item_id,
                  ai_level=review["levels"][str(item_id)], comment=comment)
        self._save()
        return d

    def decide(self, dispute_id: str, manager: str, accept: bool, comment: str,
               new_level: int | str | None = None, review: dict | None = None) -> Dispute:
        d = self.disputes[dispute_id]
        if d.status != "open":
            raise ValueError(f"dispute {dispute_id} is already {d.status}")
        if accept and new_level is None:
            raise ValueError("accepting a dispute needs the corrected level")
        d.status = "accepted" if accept else "rejected"
        d.decided_by, d.decision_comment, d.new_level = manager, comment, new_level
        if accept:
            self._set(d.call_id, d.item_id, new_level, manager, f"dispute {dispute_id}: {comment}", review)
        self._log(manager, "dispute_" + d.status, dispute=dispute_id, call_id=d.call_id, item=d.item_id,
                  new_level=new_level, comment=comment)
        self._save()
        return d

    def override(self, review: dict, item_id: int, level: int | str, manager: str, reason: str) -> None:
        """A manager corrects a score directly (e.g. from the manual-check sample)."""
        if not reason.strip():
            raise ValueError("an override needs a reason")
        self._set(review["call_id"], item_id, level, manager, reason, review)
        self._save()

    def _set(self, call_id, item_id, level, manager, reason, review):
        before = self.overrides.get(call_id, {}).get(str(item_id))
        if before is None and review is not None:
            before = review["levels"][str(item_id)]
        self.overrides.setdefault(call_id, {})[str(item_id)] = level
        self._log(manager, "score_changed", call_id=call_id, item=item_id, before=before, after=level, reason=reason)

    # -------------------------------------------------------------- reading
    def effective(self, review: dict) -> dict:
        """The review as people should see it now: AI levels with human corrections applied."""
        levels = dict(review["levels"])
        levels.update(self.overrides.get(review["call_id"], {}))
        as_int = {int(k): (NA if v == NA else int(v)) for k, v in levels.items()}
        return {**review, "levels": levels, "total": total_score(as_int), "red_flags": red_flags(as_int),
                "human_corrected": sorted(int(k) for k in self.overrides.get(review["call_id"], {}))}
