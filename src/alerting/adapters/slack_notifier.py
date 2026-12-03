"""Send failed checks to a Slack channel through an incoming webhook."""

import asyncio
import json
import logging
from collections.abc import Sequence
from urllib.request import Request, urlopen

from alerting.models import CheckResult

log = logging.getLogger(__name__)

TIMEOUT_SECS = 10


def _escape(text: str) -> str:
    """Escape the characters Slack treats as control characters."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def slack_message(title: str, results: Sequence[CheckResult]) -> str | None:
    """The message for the failed checks, or None when every check passed."""
    failed = [result for result in results if not result.passed]
    if not failed:
        return None
    lines = [f":warning: *{_escape(title)}*: {len(failed)} of {len(results)} checks failed"]
    lines += [f"• *{_escape(result.name)}*: {_escape(result.message)}" for result in failed]
    return "\n".join(lines)


class SlackNotifier:
    """Posts one message per run, only when a check failed. A failed post raises an error."""

    def __init__(self, webhook_url: str, title: str) -> None:
        """Post to the webhook, starting each message with the title."""
        self.webhook_url = webhook_url
        self.title = title

    async def notify(self, results: Sequence[CheckResult]) -> None:
        """Post the failed checks, if there are any."""
        text = slack_message(self.title, results)
        if text is None:
            return
        await asyncio.to_thread(self._post, text)
        log.info("Sent the failed checks to Slack")

    def _post(self, text: str) -> None:
        # The config only allows https URLs
        request = Request(  # noqa: S310
            self.webhook_url,
            data=json.dumps({"text": text}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=TIMEOUT_SECS):  # noqa: S310
            pass
