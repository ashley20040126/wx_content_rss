from datetime import UTC, datetime

from wx_content_rss.feeds import canonicalize_url, parse_feed
from wx_content_rss.models import SourceConfig

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Demo</title><link>https://example.com</link>
<description>Demo</description><item><guid>article-1</guid><title>New Article</title>
<link>https://mp.weixin.qq.com/s/abc?scene=1&amp;utm_source=test</link>
<description><![CDATA[<p>Hello <b>world</b></p>]]></description>
<pubDate>Tue, 18 Aug 2026 01:00:00 +0000</pubDate></item></channel></rss>"""


def test_parse_feed_normalizes_article() -> None:
    source = SourceConfig("demo", "Demo Account", "https://example.com/rss")
    articles = parse_feed(RSS, source, fetched_at=datetime(2026, 8, 19, tzinfo=UTC))
    assert len(articles) == 1
    assert articles[0].title == "New Article"
    assert articles[0].summary == "Hello world"
    assert articles[0].url == "https://mp.weixin.qq.com/s/abc"
    assert articles[0].published_at == datetime(2026, 8, 18, 1, tzinfo=UTC)


def test_canonicalize_url_keeps_wechat_article_identity() -> None:
    url = "https://mp.weixin.qq.com/s?__biz=abc&mid=1&idx=2&sn=xyz&scene=1#wechat_redirect"
    assert canonicalize_url(url) == "https://mp.weixin.qq.com/s?__biz=abc&mid=1&idx=2&sn=xyz"
