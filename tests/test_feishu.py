import base64
import hashlib
import hmac
from datetime import UTC, datetime

from wx_content_rss.feishu import build_article_card, make_signature
from wx_content_rss.models import Article


def test_signature_matches_feishu_algorithm() -> None:
    timestamp = 1_700_000_000
    secret = "secret"
    expected = base64.b64encode(
        hmac.new(f"{timestamp}\n{secret}".encode(), digestmod=hashlib.sha256).digest()
    ).decode()
    assert make_signature(timestamp, secret) == expected


def test_card_contains_clickable_article() -> None:
    article = Article(
        "id",
        "source",
        "Account",
        "Title",
        "https://example.com/article",
        datetime.now(UTC),
        "Summary",
    )
    payload = build_article_card(
        [article], batch_number=1, batch_total=1, local_now=datetime(2026, 8, 19, tzinfo=UTC)
    )
    assert payload["msg_type"] == "interactive"
    assert "https://example.com/article" in str(payload)
