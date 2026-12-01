"""Read config/settings.toml."""

from __future__ import annotations

import tomllib
from functools import lru_cache

from . import CONFIG_DIR


@lru_cache(maxsize=1)
def settings() -> dict:
    with (CONFIG_DIR / "settings.toml").open("rb") as fh:
        return tomllib.load(fh)
