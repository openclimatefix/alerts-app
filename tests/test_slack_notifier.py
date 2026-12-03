import asyncio
import json
from types import TracebackType
from urllib.error import URLError
from urllib.request import Request

import pytest

from alerting.adapters import slack_notifier
from alerting.adapters.slack_notifier import SlackNotifier, slack_message
from alerting.models import CheckResult

URL = "https://hooks.example.com/test"
PASSED = CheckResult("zigzag", True, "fine")
FAILED = CheckResult("big_error_60min", False, "biggest error 900 MW")


class FakeResponse:
    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None


def fake_urlopen(monkeypatch: pytest.MonkeyPatch) -> list[Request]:
    """Replace urlopen and return the requests it is sent."""
    sent: list[Request] = []

    def urlopen(request: Request, **_: object) -> FakeResponse:
        sent.append(request)
        return FakeResponse()

    monkeypatch.setattr(slack_notifier, "urlopen", urlopen)
    return sent


def test_message_lists_only_failed_checks() -> None:
    assert slack_message("GB solar", [PASSED, FAILED]) == (
        ":warning: *GB solar*: 1 of 2 checks failed\n• *big_error_60min*: biggest error 900 MW"
    )


def test_message_escapes_slack_control_characters() -> None:
    failed = CheckResult("a<b", False, "error > 10% & capacity <= 0")
    assert slack_message("GB & NL", [failed]) == (
        ":warning: *GB &amp; NL*: 1 of 1 checks failed\n"
        "• *a&lt;b*: error &gt; 10% &amp; capacity &lt;= 0"
    )


def test_no_message_when_every_check_passed() -> None:
    assert slack_message("GB solar", [PASSED]) is None


def test_posts_the_message_as_json(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = fake_urlopen(monkeypatch)
    asyncio.run(SlackNotifier(URL, "GB solar").notify([PASSED, FAILED]))
    assert len(sent) == 1
    assert sent[0].full_url == URL
    assert (
        sent[0].data == json.dumps({"text": slack_message("GB solar", [PASSED, FAILED])}).encode()
    )


def test_posts_nothing_when_every_check_passed(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = fake_urlopen(monkeypatch)
    asyncio.run(SlackNotifier(URL, "GB solar").notify([PASSED]))
    assert sent == []


def test_failed_post_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(*_: object, **__: object) -> FakeResponse:
        raise URLError("no route")

    monkeypatch.setattr(slack_notifier, "urlopen", urlopen)
    with pytest.raises(URLError):
        asyncio.run(SlackNotifier(URL, "GB solar").notify([FAILED]))
