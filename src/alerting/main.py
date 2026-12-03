"""Entrypoint: run the checks on recent forecasts and observations."""

import asyncio
import logging
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from alerting.adapters.data_platform import open_data_platform
from alerting.adapters.log_notifier import LogNotifier
from alerting.adapters.slack_notifier import SlackNotifier
from alerting.checks import CHECKS
from alerting.config import (
    CheckSettings,
    load_check_settings,
    load_data_platform_settings,
    load_slack_webhook_url,
)
from alerting.models import CheckResult
from alerting.ports import DataSource, Notifier

log = logging.getLogger(__name__)


async def run(
    source: DataSource, notifiers: Sequence[Notifier], settings: CheckSettings, now: datetime
) -> list[CheckResult]:
    """Apply every check and send the results to each notifier."""
    per_check = await asyncio.gather(*(check(source, settings, now) for check in CHECKS))
    results = [result for check_results in per_check for result in check_results]
    for notifier in notifiers:
        await notifier.notify(results)
    return results


async def run_against_data_platform() -> None:
    """Wire up the real adapters and do one run."""
    data_platform_settings = load_data_platform_settings()
    check_settings = load_check_settings()
    webhook_url = load_slack_webhook_url()

    notifiers: list[Notifier] = [LogNotifier()]
    if webhook_url:
        title = (
            f"{data_platform_settings.country_code} solar forecast, "
            f"{data_platform_settings.forecaster_name}"
        )
        notifiers.append(SlackNotifier(webhook_url, title))
    else:
        log.warning("SLACK_WEBHOOK_URL is not set, so the results are only logged")

    async with open_data_platform(data_platform_settings) as source:
        await run(source, notifiers, check_settings, datetime.now(UTC))


def main() -> None:
    """Run the checks. Failed checks are sent on; the exit code is 1 only if the run fails."""
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    asyncio.run(run_against_data_platform())
