"""Pure helpers for usage history and growth rates (no HA imports, easy to test)."""

from __future__ import annotations

DAY = 86400

Sample = list[float]  # [unix_ts, bytes_used]


def add_sample(
    samples: list[Sample], now: float, used: int, interval: float, keep_days: float
) -> None:
    """Append a sample if the last one is older than `interval`, then prune."""
    if not samples or now - samples[-1][0] >= interval:
        samples.append([now, used])
    cutoff = now - keep_days * DAY
    while samples and samples[0][0] < cutoff:
        samples.pop(0)


def growth_per_day(
    samples: list[Sample], now: float, used: int, days: float
) -> float | None:
    """Average growth in bytes/day over (roughly) the last `days` days.

    Uses the newest sample that is at least `days` old as baseline, so the
    result only becomes available once enough history exists.
    """
    threshold = now - days * DAY
    baseline = None
    for ts, size in samples:
        if ts <= threshold:
            baseline = (ts, size)
        else:
            break
    if baseline is None:
        return None
    ts, size = baseline
    elapsed = now - ts
    if elapsed <= 0:
        return None
    return (used - size) / elapsed * DAY
