"""Load the scorecard and answer simple questions about it."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import CONFIG_DIR

LEVELS = (0, 1, 2)
NA = "na"


@dataclass(frozen=True)
class Item:
    id: int
    key: str
    name: str
    name_pl: str
    mandatory: bool
    group: str
    applies: str
    levels: dict
    inverse: bool = False
    note: str = ""

    @property
    def can_be_na(self) -> bool:
        return self.applies != "always"


@dataclass(frozen=True)
class Scorecard:
    version: str
    items: tuple[Item, ...]

    def item(self, item_id: int) -> Item:
        for it in self.items:
            if it.id == item_id:
                return it
        raise KeyError(item_id)

    @property
    def mandatory_ids(self) -> tuple[int, ...]:
        return tuple(it.id for it in self.items if it.mandatory)

    def as_prompt_text(self) -> str:
        """Human-readable rubric used inside the LLM prompt."""
        lines = []
        for it in self.items:
            tag = " [MANDATORY]" if it.mandatory else ""
            lines.append(f"{it.id}. {it.name} / {it.name_pl}{tag}")
            if it.applies != "always":
                lines.append(f"   Applies: {it.applies}.")
            for lvl in ("2", "1", "0"):
                lines.append(f"   {lvl} = {it.levels[lvl]}")
            if it.note:
                lines.append(f"   Note: {it.note}")
        return "\n".join(lines)


@lru_cache(maxsize=4)
def load_scorecard(path: str | None = None) -> Scorecard:
    p = Path(path) if path else CONFIG_DIR / "scorecard.json"
    raw = json.loads(p.read_text(encoding="utf-8"))
    items = tuple(
        Item(
            id=i["id"],
            key=i["key"],
            name=i["name"],
            name_pl=i["name_pl"],
            mandatory=i["mandatory"],
            group=i["group"],
            applies=i["applies"],
            levels=i["levels"],
            inverse=i.get("inverse", False),
            note=i.get("note", ""),
        )
        for i in raw["items"]
    )
    return Scorecard(version=raw["version"], items=items)


def total_score(levels: dict[int, int | str]) -> float:
    """Share of possible points, 0..100, ignoring not-applicable items."""
    got = 0
    possible = 0
    for value in levels.values():
        if value == NA or value is None:
            continue
        got += int(value)
        possible += 2
    return round(100 * got / possible, 1) if possible else 0.0


def red_flags(levels: dict[int, int | str], card: Scorecard | None = None) -> list[int]:
    card = card or load_scorecard()
    return [i for i in card.mandatory_ids if levels.get(i) == 0]
