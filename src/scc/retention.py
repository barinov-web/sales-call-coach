"""Delete stored call data once its retention period is over (see config/settings.toml)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from .settings import settings

KINDS = {"audio": (".wav", ".mp3"), "transcript": (".transcript.json",), "scores": (".review.json",)}


def expired(path: Path, days: int, now: datetime) -> bool:
    mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return now - mtime > timedelta(days=days)


def purge(store: Path, now: datetime | None = None, dry_run: bool = False) -> list[Path]:
    """Remove files in `store` older than their kind's retention. Returns what was (or would be) removed."""
    now = now or datetime.now(timezone.utc)
    cfg = settings()["privacy"]
    removed = []
    for kind, suffixes in KINDS.items():
        days = cfg[f"retention_days_{kind}"]
        for p in store.rglob("*"):
            if p.is_file() and p.name.endswith(suffixes) and expired(p, days, now):
                removed.append(p)
                if not dry_run:
                    p.unlink()
    return removed
