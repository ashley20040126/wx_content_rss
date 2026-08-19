from pathlib import Path

import pytest

from wx_content_rss.config import ConfigError, load_config


def test_load_config_resolves_state_relative_to_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FEISHU_WEBHOOK_URL", "https://open.feishu.cn/open-apis/bot/v2/hook/test")
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
sources:
  - id: demo
    name: Demo
    feed_url: https://example.com/rss.xml
""",
        encoding="utf-8",
    )
    config = load_config(config_path)
    assert config.sources[0].id == "demo"
    assert config.state_db == str((tmp_path / ".data/state.sqlite3").resolve())


def test_rejects_duplicate_source_id(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
sources:
  - {id: demo, name: A, feed_url: https://a.example/rss}
  - {id: demo, name: B, feed_url: https://b.example/rss}
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="重复"):
        load_config(config_path, require_webhook=False)
