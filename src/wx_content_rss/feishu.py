from __future__ import annotations

import base64
import hashlib
import hmac
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Self

import httpx

from .models import Article, FeishuConfig


class FeishuError(RuntimeError):
    pass


def make_signature(timestamp: int, secret: str) -> str:
    key = f"{timestamp}\n{secret}".encode()
    digest = hmac.new(key, digestmod=hashlib.sha256).digest()
    return base64.b64encode(digest).decode("utf-8")


def _escape_markdown(text: str) -> str:
    return text.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def build_article_card(
    articles: Sequence[Article], *, batch_number: int, batch_total: int, local_now: datetime
) -> dict[str, object]:
    elements: list[dict[str, object]] = []
    current_source = ""
    for article in articles:
        if article.source_name != current_source:
            if elements:
                elements.append({"tag": "hr"})
            elements.append(
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**{_escape_markdown(article.source_name)}**",
                    },
                }
            )
            current_source = article.source_name
        published = article.published_at.astimezone(local_now.tzinfo).strftime("%m-%d %H:%M")
        summary = f"\n{_escape_markdown(article.summary)}" if article.summary else ""
        content = (
            f"[{_escape_markdown(article.title)}]({article.url}){summary}"
            f"\n<font color='grey'>{published}</font>"
        )
        elements.append({"tag": "div", "text": {"tag": "lark_md", "content": content}})

    suffix = f" · {batch_number}/{batch_total}" if batch_total > 1 else ""
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True, "enable_forward": True},
            "header": {
                "template": "blue",
                "title": {
                    "tag": "plain_text",
                    "content": f"微信公众号每日资讯 · {local_now:%Y-%m-%d}{suffix}",
                },
            },
            "elements": elements,
        },
    }


def build_error_card(errors: Sequence[str], *, local_now: datetime) -> dict[str, object]:
    details = "\n".join(f"- {_escape_markdown(error)}" for error in errors)
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "template": "red",
                "title": {"tag": "plain_text", "content": "微信公众号采集异常"},
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**{local_now:%Y-%m-%d %H:%M}**\n{details}",
                    },
                }
            ],
        },
    }


class FeishuNotifier:
    def __init__(
        self,
        config: FeishuConfig,
        *,
        timeout_seconds: float = 20,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._client = httpx.Client(timeout=timeout_seconds)
        self._sleep = sleep

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def send_articles(
        self,
        articles: Sequence[Article],
        *,
        batch_number: int,
        batch_total: int,
        local_now: datetime,
    ) -> None:
        self._send(
            build_article_card(
                articles,
                batch_number=batch_number,
                batch_total=batch_total,
                local_now=local_now,
            )
        )

    def send_errors(self, errors: Sequence[str], *, local_now: datetime) -> None:
        self._send(build_error_card(errors, local_now=local_now))

    def _send(self, payload: dict[str, object]) -> None:
        if self._config.secret:
            timestamp = int(time.time())
            payload = {
                **payload,
                "timestamp": str(timestamp),
                "sign": make_signature(timestamp, self._config.secret),
            }

        last_error = ""
        for attempt in range(3):
            try:
                response = self._client.post(self._config.webhook_url, json=payload)
                response.raise_for_status()
                body = response.json()
                code = body.get("code", body.get("StatusCode", -1))
                if code == 0:
                    return
                last_error = str(body.get("msg", body.get("StatusMessage", body)))
            except (httpx.HTTPError, ValueError) as exc:
                last_error = str(exc)
            if attempt < 2:
                self._sleep(2**attempt)
        raise FeishuError(f"飞书推送失败: {last_error}")
