from __future__ import annotations

import hashlib
import html
import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from time import struct_time
from typing import Self
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import httpx

from .models import Article, SourceConfig


class FeedError(RuntimeError):
    pass


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def clean_text(value: str, limit: int = 180) -> str:
    parser = _TextExtractor()
    parser.feed(html.unescape(value or ""))
    text = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return url.strip()
    tracking = {
        "from",
        "scene",
        "subscene",
        "clicktime",
        "enterid",
        "ascene",
        "devicetype",
        "version",
        "lang",
        "nettype",
        "exportkey",
        "pass_ticket",
        "wx_header",
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
    }
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in tracking
    ]
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), "")
    )


def _entry_datetime(entry: object, fallback: datetime) -> datetime:
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        parsed: struct_time | None = getattr(entry, key, None)
        if parsed:
            return datetime(*parsed[:6], tzinfo=UTC)
    return fallback


def parse_feed(content: bytes, source: SourceConfig, *, fetched_at: datetime) -> list[Article]:
    parsed = feedparser.parse(content)
    if parsed.bozo and not parsed.entries:
        raise FeedError(f"RSS 解析失败: {parsed.bozo_exception}")

    articles: list[Article] = []
    for entry in parsed.entries:
        title = clean_text(str(entry.get("title", "")), limit=240)
        url = canonicalize_url(str(entry.get("link", "")))
        if not title or not url:
            continue
        guid = str(entry.get("id") or entry.get("guid") or url)
        identity = hashlib.sha256(f"{source.id}\0{guid}".encode()).hexdigest()
        summary = clean_text(str(entry.get("summary") or entry.get("description") or ""))
        articles.append(
            Article(
                identity=identity,
                source_id=source.id,
                source_name=source.name,
                title=title,
                url=url,
                published_at=_entry_datetime(entry, fetched_at),
                summary=summary,
            )
        )
    articles.sort(key=lambda article: article.published_at, reverse=True)
    return articles


class FeedClient:
    def __init__(self, timeout_seconds: float, user_agent: str = "wx-content-rss/0.1") -> None:
        self._client = httpx.Client(
            timeout=timeout_seconds,
            follow_redirects=True,
            headers={
                "User-Agent": user_agent,
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def fetch(self, source: SourceConfig, *, fetched_at: datetime | None = None) -> list[Article]:
        try:
            response = self._client.get(source.feed_url, headers=source.headers)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise FeedError(f"请求失败: {exc}") from exc
        return parse_feed(response.content, source, fetched_at=fetched_at or datetime.now(UTC))
