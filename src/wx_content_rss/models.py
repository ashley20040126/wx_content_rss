from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True, slots=True)
class SourceConfig:
    id: str
    name: str
    feed_url: str
    enabled: bool = True
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class FeishuConfig:
    webhook_url: str
    secret: str = ""
    max_articles_per_message: int = 8
    notify_on_error: bool = True


@dataclass(frozen=True, slots=True)
class ScheduleConfig:
    time: str = "08:30"
    run_on_start: bool = False


@dataclass(frozen=True, slots=True)
class AppConfig:
    timezone: str
    max_age_hours: int
    max_articles_per_source: int
    request_timeout_seconds: float
    state_db: str
    state_retention_days: int
    schedule: ScheduleConfig
    feishu: FeishuConfig
    sources: tuple[SourceConfig, ...]


@dataclass(frozen=True, slots=True)
class Article:
    identity: str
    source_id: str
    source_name: str
    title: str
    url: str
    published_at: datetime
    summary: str = ""


@dataclass(frozen=True, slots=True)
class RunResult:
    fetched: int
    new: int
    sent: int
    errors: tuple[str, ...] = ()
