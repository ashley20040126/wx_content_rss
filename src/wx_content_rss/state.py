from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Self

from .models import Article


class ArticleState:
    def __init__(self, path: str) -> None:
        db_path = Path(path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(db_path)
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sent_articles (
                identity TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                published_at TEXT NOT NULL,
                sent_at TEXT NOT NULL
            )
            """
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def unseen(self, articles: Iterable[Article]) -> list[Article]:
        result: list[Article] = []
        for article in articles:
            row = self._connection.execute(
                "SELECT 1 FROM sent_articles WHERE identity = ?", (article.identity,)
            ).fetchone()
            if row is None:
                result.append(article)
        return result

    def mark_sent(self, articles: Iterable[Article], *, sent_at: datetime | None = None) -> None:
        now = (sent_at or datetime.now(UTC)).isoformat()
        rows = [
            (
                article.identity,
                article.source_id,
                article.title,
                article.url,
                article.published_at.isoformat(),
                now,
            )
            for article in articles
        ]
        with self._connection:
            self._connection.executemany(
                """
                INSERT OR IGNORE INTO sent_articles
                (identity, source_id, title, url, published_at, sent_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def prune(self, retention_days: int, *, now: datetime | None = None) -> int:
        cutoff = ((now or datetime.now(UTC)) - timedelta(days=retention_days)).isoformat()
        with self._connection:
            cursor = self._connection.execute(
                "DELETE FROM sent_articles WHERE sent_at < ?", (cutoff,)
            )
        return cursor.rowcount
