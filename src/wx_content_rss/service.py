from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from itertools import islice
from zoneinfo import ZoneInfo

from .feeds import FeedClient
from .feishu import FeishuNotifier
from .models import AppConfig, Article, RunResult
from .state import ArticleState

logger = logging.getLogger(__name__)


def _chunks(items: Sequence[Article], size: int) -> Iterable[list[Article]]:
    iterator = iter(items)
    while chunk := list(islice(iterator, size)):
        yield chunk


def run_once(config: AppConfig, *, dry_run: bool = False, now: datetime | None = None) -> RunResult:
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    cutoff = current - timedelta(hours=config.max_age_hours)
    fetched_count = 0
    errors: list[str] = []
    candidates: list[Article] = []

    with FeedClient(config.request_timeout_seconds) as feed_client:
        for source in config.sources:
            try:
                articles = feed_client.fetch(source, fetched_at=current)
                fetched_count += len(articles)
                recent = [article for article in articles if article.published_at >= cutoff]
                candidates.extend(recent[: config.max_articles_per_source])
                logger.info(
                    "%s: 获取 %d 篇，时间窗口内 %d 篇", source.name, len(articles), len(recent)
                )
            except Exception as exc:  # 单个源失败不影响其他公众号
                message = f"{source.name}: {exc}"
                errors.append(message)
                logger.exception("采集失败：%s", source.name)

    candidates.sort(key=lambda article: article.published_at, reverse=True)
    with ArticleState(config.state_db) as state:
        unseen = state.unseen(candidates)
        if dry_run:
            for article in unseen:
                logger.info(
                    "[dry-run] %s | %s | %s", article.source_name, article.title, article.url
                )
            return RunResult(fetched=fetched_count, new=len(unseen), sent=0, errors=tuple(errors))

        sent = 0
        batches = list(_chunks(unseen, config.feishu.max_articles_per_message))
        local_now = current.astimezone(ZoneInfo(config.timezone))
        with FeishuNotifier(
            config.feishu, timeout_seconds=config.request_timeout_seconds
        ) as notifier:
            for number, batch in enumerate(batches, start=1):
                try:
                    notifier.send_articles(
                        batch,
                        batch_number=number,
                        batch_total=len(batches),
                        local_now=local_now,
                    )
                    state.mark_sent(batch, sent_at=current)
                    sent += len(batch)
                except Exception as exc:
                    errors.append(f"飞书消息 {number}/{len(batches)}: {exc}")
                    logger.exception("推送批次失败")
                    break

            if errors and config.feishu.notify_on_error:
                try:
                    notifier.send_errors(errors, local_now=local_now)
                except Exception:
                    logger.exception("异常通知发送失败")

        state.prune(config.state_retention_days, now=current)

    return RunResult(fetched=fetched_count, new=len(unseen), sent=sent, errors=tuple(errors))
