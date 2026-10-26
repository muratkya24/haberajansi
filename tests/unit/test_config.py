import shutil
from pathlib import Path

import pytest
import yaml

from haberajansi import config

REAL = Path(__file__).resolve().parents[2] / "config"


@pytest.fixture
def cfg_dir(tmp_path):
    target = tmp_path / "config"
    shutil.copytree(REAL, target)
    return target


def _edit(path: Path, fn):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_real_files_load(cfg_dir):
    cfg = config.load(cfg_dir)
    assert len(cfg.sources) == 55
    assert sum(1 for s in cfg.sources if s.schedule == "daily") == 52
    assert cfg.settings.bulletin.time == "08:00"
    assert cfg.settings.fetch.reddit_min_interval_s == 65
    assert "openai" in cfg.settings.models_status.providers
    assert cfg.models.tasks["brief"] == "kaliteli"
    assert len(cfg.tags) == 28
    assert "MacBook Air M4" in cfg.profile


def test_duplicate_key(cfg_dir):
    _edit(cfg_dir / "sources.yaml", lambda d: d["sources"].append(dict(d["sources"][0])))
    with pytest.raises(config.ConfigError) as exc:
        config.load(cfg_dir)
    assert "sources.yaml" in str(exc.value) and "yinelenen" in str(exc.value) and "therundown" in str(exc.value)


def test_unknown_kind(cfg_dir):
    _edit(cfg_dir / "sources.yaml", lambda d: d["sources"][0].update(kind="twitter"))
    with pytest.raises(config.ConfigError) as exc:
        config.load(cfg_dir)
    text = str(exc.value)
    assert "sources.yaml" in text and "sources.0.kind" in text and "twitter" in text


def test_unknown_role(cfg_dir):
    _edit(cfg_dir / "models.yaml", lambda d: d["tasks"].update(brief="olmayan"))
    with pytest.raises(config.ConfigError) as exc:
        config.load(cfg_dir)
    assert "models.yaml" in str(exc.value) and "bilinmeyen rol" in str(exc.value) and "olmayan" in str(exc.value)


def test_unknown_field_is_reported(cfg_dir):
    _edit(cfg_dir / "settings.yaml", lambda d: d["bulletin"].update(must_cnt=4))
    with pytest.raises(config.ConfigError) as exc:
        config.load(cfg_dir)
    assert "bulletin.must_cnt" in str(exc.value) and "bilinmeyen alan" in str(exc.value)


def test_missing_file(tmp_path):
    with pytest.raises(config.ConfigError) as exc:
        config.load(tmp_path)
    assert "bulunamadı" in str(exc.value)


def test_secret_without_env_file(tmp_path, monkeypatch):
    monkeypatch.setenv("HABERAJANSI_HOME", str(tmp_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert config.secret("GEMINI_API_KEY") is None
    assert config.has_secret("GEMINI_API_KEY") is False


def test_secret_from_env_file(tmp_path, monkeypatch):
    monkeypatch.setenv("HABERAJANSI_HOME", str(tmp_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    (tmp_path / ".env").write_text("GEMINI_API_KEY=deneme-degeri\nOPENAI_API_KEY=\n", encoding="utf-8")
    assert config.secret("GEMINI_API_KEY") == "deneme-degeri"
    assert config.secret("OPENAI_API_KEY") is None
