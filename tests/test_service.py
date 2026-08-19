from datetime import UTC, datetime
from pathlib import Path
from typing import Self

import pytest

from wx_content_rss import service
from wx_content_rss.models import (
    AppConfig,
    Article,
    FeishuConfig,
    ScheduleConfig,
    SourceConfig,
)


def _config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        timezone="Asia/Shanghai",
        max_age_hours=36,
        max_articles_per_source=8,
        request_timeout_seconds=1,
        state_db=str(tmp_path / "state.sqlite3"),
        state_retention_days=90,
        schedule=ScheduleConfig(),
        feishu=FeishuConfig("https://open.feishu.cn/open-apis/bot/v2/hook/test"),
        sources=(SourceConfig("source", "Account", "https://example.com/rss"),),
    )


class FakeFeedClient:
    def __init__(self, *_: object, **__: object) -> None:
        pass

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def fetch(self, source: SourceConfig, *, fetched_at: datetime) -> list[Article]:
        return [
            Article(
                "article-1",
                source.id,
                source.name,
                "Title",
                "https://example.com/article",
                fetched_at,
            )
        ]


class SuccessfulNotifier:
    calls = 0

    def __init__(self, *_: object, **__: object) -> None:
        pass

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def send_articles(self, *_: object, **__: object) -> None:
        type(self).calls += 1

    def send_errors(self, *_: object, **__: object) -> None:
        pass


class FailingNotifier(SuccessfulNotifier):
    def send_articles(self, *_: object, **__: object) -> None:
        raise RuntimeError("not accepted")

    def send_errors(self, *_: object, **__: object) -> None:
        raise RuntimeError("still failing")


def test_successful_push_is_deduplicated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "FeedClient", FakeFeedClient)
    monkeypatch.setattr(service, "FeishuNotifier", SuccessfulNotifier)
    SuccessfulNotifier.calls = 0
    config = _config(tmp_path)
    now = datetime(2026, 8, 19, tzinfo=UTC)

    first = service.run_once(config, now=now)
    second = service.run_once(config, now=now)

    assert (first.new, first.sent) == (1, 1)
    assert (second.new, second.sent) == (0, 0)
    assert SuccessfulNotifier.calls == 1


def test_failed_push_is_not_marked_as_sent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "FeedClient", FakeFeedClient)
    monkeypatch.setattr(service, "FeishuNotifier", FailingNotifier)
    config = _config(tmp_path)
    now = datetime(2026, 8, 19, tzinfo=UTC)

    first = service.run_once(config, now=now)
    second = service.run_once(config, now=now)

    assert (first.new, first.sent, len(first.errors)) == (1, 0, 1)
    assert (second.new, second.sent, len(second.errors)) == (1, 0, 1)
