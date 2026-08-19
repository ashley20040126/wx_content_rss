from __future__ import annotations

import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from .models import AppConfig, FeishuConfig, ScheduleConfig, SourceConfig


class ConfigError(ValueError):
    pass


_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand_env(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in os.environ:
            raise ConfigError(f"环境变量 {name} 未设置")
        return os.environ[name]

    return _ENV_PATTERN.sub(replace, value)


def _positive_int(value: object, field: str, default: int) -> int:
    number = int(default if value is None else value)
    if number <= 0:
        raise ConfigError(f"{field} 必须大于 0")
    return number


def load_config(path: str | Path, *, require_webhook: bool = True) -> AppConfig:
    config_path = Path(path)
    if not config_path.exists():
        raise ConfigError(f"配置文件不存在: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    app = raw.get("app") or {}
    schedule_raw = raw.get("schedule") or {}
    feishu_raw = raw.get("feishu") or {}

    timezone = str(app.get("timezone", "Asia/Shanghai"))
    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"未知时区: {timezone}") from exc

    schedule_time = str(schedule_raw.get("time", "08:30"))
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", schedule_time):
        raise ConfigError("schedule.time 必须是 HH:MM 格式")

    webhook_env = str(feishu_raw.get("webhook_url_env", "FEISHU_WEBHOOK_URL"))
    secret_env = str(feishu_raw.get("secret_env", "FEISHU_SECRET"))
    webhook_url = os.getenv(webhook_env, "").strip()
    secret = os.getenv(secret_env, "").strip()
    if require_webhook and not webhook_url:
        raise ConfigError(f"环境变量 {webhook_env} 未设置")
    if webhook_url and not webhook_url.startswith("https://open.feishu.cn/open-apis/bot/v2/hook/"):
        raise ConfigError("飞书 Webhook 地址格式不正确")

    sources: list[SourceConfig] = []
    source_ids: set[str] = set()
    for index, item in enumerate(raw.get("sources") or [], start=1):
        if not isinstance(item, dict):
            raise ConfigError(f"sources[{index}] 必须是对象")
        source_id = str(item.get("id", "")).strip()
        name = str(item.get("name", "")).strip()
        feed_url = _expand_env(str(item.get("feed_url", "")).strip())
        if not source_id or not name or not feed_url:
            raise ConfigError(f"sources[{index}] 缺少 id、name 或 feed_url")
        if source_id in source_ids:
            raise ConfigError(f"公众号 id 重复: {source_id}")
        if not feed_url.startswith(("https://", "http://")):
            raise ConfigError(f"{name} 的 feed_url 必须是 HTTP(S) 地址")
        headers = {
            str(key): _expand_env(str(value)) for key, value in (item.get("headers") or {}).items()
        }
        sources.append(
            SourceConfig(
                id=source_id,
                name=name,
                feed_url=feed_url,
                enabled=bool(item.get("enabled", True)),
                headers=headers,
            )
        )
        source_ids.add(source_id)

    enabled_sources = tuple(source for source in sources if source.enabled)
    if not enabled_sources:
        raise ConfigError("至少需要启用一个公众号数据源")

    state_db = Path(str(app.get("state_db", ".data/state.sqlite3")))
    if not state_db.is_absolute():
        state_db = (config_path.parent / state_db).resolve()

    return AppConfig(
        timezone=timezone,
        max_age_hours=_positive_int(app.get("max_age_hours"), "app.max_age_hours", 36),
        max_articles_per_source=_positive_int(
            app.get("max_articles_per_source"), "app.max_articles_per_source", 8
        ),
        request_timeout_seconds=float(app.get("request_timeout_seconds", 20)),
        state_db=str(state_db),
        state_retention_days=_positive_int(
            app.get("state_retention_days"), "app.state_retention_days", 90
        ),
        schedule=ScheduleConfig(
            time=schedule_time,
            run_on_start=bool(schedule_raw.get("run_on_start", False)),
        ),
        feishu=FeishuConfig(
            webhook_url=webhook_url,
            secret=secret,
            max_articles_per_message=_positive_int(
                feishu_raw.get("max_articles_per_message"),
                "feishu.max_articles_per_message",
                8,
            ),
            notify_on_error=bool(feishu_raw.get("notify_on_error", True)),
        ),
        sources=enabled_sources,
    )
