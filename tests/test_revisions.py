import asyncio
from datetime import timedelta

from alerting.checks.revisions import check_revisions, revision_pct, revisions
from alerting.models import CheckResult, Forecast
from tests.helpers import START, FakeSource, forecasts, settings

EARLIER = START - timedelta(hours=1)
LATER = START - timedelta(minutes=30)


def check(runs: list[Forecast]) -> list[CheckResult]:
    return asyncio.run(check_revisions(FakeSource({0: runs}), settings(), START))


def test_revisions_match_the_same_times() -> None:
    old = forecasts([100.0, 200.0], made_at=EARLIER)
    new = forecasts([150.0], start=START + timedelta(minutes=30), made_at=LATER)
    assert revisions(new, old) == [(old[1], new[0])]


def test_revision_pct_is_of_capacity() -> None:
    [old] = forecasts([100.0], made_at=EARLIER)
    [new] = forecasts([50.0], made_at=LATER)
    assert revision_pct(old, new) == 5.0


def test_small_revision_passes() -> None:
    old = forecasts([100.0, 200.0, 300.0], made_at=EARLIER)
    new = forecasts([110.0, 220.0, 290.0], made_at=LATER)
    [result] = check(old + new)
    assert result.passed


def test_big_revision_fails() -> None:
    old = forecasts([100.0, 500.0, 300.0], made_at=EARLIER)
    new = forecasts([100.0, 300.0, 300.0], made_at=LATER)
    [result] = check(old + new)
    assert not result.passed
    assert "biggest change -200 MW (20.0% of capacity, limit 5%)" in result.message
    assert "says 300 MW, made at 2026-05-31 23:00 said 500 MW" in result.message


def test_only_one_run_fails() -> None:
    [result] = check(forecasts([100.0, 200.0], made_at=LATER))
    assert not result.passed
    assert "no earlier forecast" in result.message


def test_no_forecast_fails() -> None:
    [result] = check([])
    assert not result.passed
    assert "no forecast found" in result.message


def test_asks_for_the_next_hours() -> None:
    source = FakeSource()
    asyncio.run(check_revisions(source, settings(revision_hours=12), START))
    assert source.requests == [(0, START, START + timedelta(hours=12))]
