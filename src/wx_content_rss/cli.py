from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

from apscheduler.schedulers.blocking import BlockingScheduler
from dotenv import load_dotenv

from .config import ConfigError, load_config
from .service import run_once

logger = logging.getLogger(__name__)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="采集微信公众号 RSS 并推送到飞书")
    parser.add_argument(
        "--config",
        default=os.getenv("WX_RSS_CONFIG", "config.yaml"),
        help="配置文件路径（默认 config.yaml）",
    )
    parser.add_argument("--verbose", action="store_true", help="输出调试日志")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="立即运行一次")
    run_parser.add_argument("--dry-run", action="store_true", help="只打印新文章，不推送和写入状态")
    subparsers.add_parser("check", help="检查配置")
    subparsers.add_parser("schedule", help="按配置时间常驻运行")
    return parser


def _execute(config_path: str) -> int:
    config = load_config(config_path)
    result = run_once(config)
    logger.info(
        "运行完成：获取 %d 篇，新文章 %d 篇，成功推送 %d 篇，错误 %d 个",
        result.fetched,
        result.new,
        result.sent,
        len(result.errors),
    )
    return 1 if result.errors else 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    load_dotenv(Path(args.config).resolve().parent / ".env")
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    try:
        if args.command == "check":
            config = load_config(args.config, require_webhook=False)
            logger.info("配置有效：%d 个公众号，时区 %s", len(config.sources), config.timezone)
            return 0
        if args.command == "run":
            config = load_config(args.config, require_webhook=not args.dry_run)
            result = run_once(config, dry_run=args.dry_run)
            logger.info(
                "运行完成：获取 %d 篇，新文章 %d 篇，成功推送 %d 篇，错误 %d 个",
                result.fetched,
                result.new,
                result.sent,
                len(result.errors),
            )
            return 1 if result.errors else 0

        config = load_config(args.config)
        hour, minute = (int(part) for part in config.schedule.time.split(":"))
        scheduler = BlockingScheduler(timezone=config.timezone)
        scheduler.add_job(
            _execute,
            "cron",
            hour=hour,
            minute=minute,
            args=[args.config],
            id="daily-wx-content-rss",
            coalesce=True,
            max_instances=1,
            misfire_grace_time=3600,
        )
        if config.schedule.run_on_start:
            _execute(args.config)
        logger.info("调度器已启动：每天 %s（%s）", config.schedule.time, config.timezone)
        scheduler.start()
        return 0
    except (ConfigError, ValueError) as exc:
        logger.error("配置错误：%s", exc)
        return 2
    except KeyboardInterrupt:
        logger.info("已停止")
        return 0
