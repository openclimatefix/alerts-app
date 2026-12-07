"""Check that the newest forecast has not changed a lot from the one before."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from alerting.checks.zigzag import newest_run
from alerting.config import CheckSettings
from alerting.models import CheckResult, Forecast
from alerting.ports import DataSource

type Revision = tuple[Forecast, Forecast]


def revisions(newest: Sequence[Forecast], before: Sequence[Forecast]) -> list[Revision]:
    """Match each newest value with the earlier value for the same time."""
    before_at = {f.time: f for f in before}
    return [(before_at[f.time], f) for f in newest if f.time in before_at]


def revision_pct(old: Forecast, new: Forecast) -> float:
    """Absolute change as % of capacity."""
    return abs(new.mw - old.mw) * 100 / new.capacity_mw


async def check_revisions(
    source: DataSource, settings: CheckSettings, now: datetime
) -> list[CheckResult]:
    """Fail when the newest forecast moved too far from the forecast made before it."""
    end = now + timedelta(hours=settings.revision_hours)
    forecast = await source.get_forecast(0, now, end)
    if not forecast:
        return [CheckResult("revision", False, "no forecast found for the next hours")]

    newest = newest_run(forecast)
    made_at = newest[0].made_at
    before = await source.get_forecast(0, now, end, made_before=made_at)
    pairs = revisions(newest, before)
    if not pairs:
        return [CheckResult("revision", False, "no earlier forecast for the same times")]

    old, new = max(pairs, key=lambda p: revision_pct(*p))
    pct = revision_pct(old, new)
    message = (
        f"biggest change {new.mw - old.mw:+.0f} MW ({pct:.1f}% of capacity, "
        f"limit {settings.revision_limit_pct:g}%) at {new.time:%Y-%m-%d %H:%M}. "
        f"Forecast made at {new.made_at:%Y-%m-%d %H:%M} says {new.mw:.0f} MW, "
        f"made at {old.made_at:%Y-%m-%d %H:%M} said {old.mw:.0f} MW."
    )
    return [CheckResult("revision", pct <= settings.revision_limit_pct, message)]
