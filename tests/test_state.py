from datetime import UTC, datetime
from pathlib import Path

from wx_content_rss.models import Article
from wx_content_rss.state import ArticleState


def test_state_marks_articles_only_after_send(tmp_path: Path) -> None:
    article = Article(
        "id-1", "source", "Source", "Title", "https://example.com/1", datetime.now(UTC)
    )
    with ArticleState(str(tmp_path / "state.sqlite3")) as state:
        assert state.unseen([article]) == [article]
        state.mark_sent([article])
        assert state.unseen([article]) == []
