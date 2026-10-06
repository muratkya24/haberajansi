"""Ortak test araçları: geçici proje kökü, veritabanı, sahte saat, sahte Messenger."""
from __future__ import annotations

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from haberajansi import config, db, timeutil
from haberajansi.bot.messenger import FakeMessenger
from haberajansi.llm import registry as llm_registry
from haberajansi.llm import usage as llm_usage

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tests" / "fixtures"


class FakeClock:
    """Sabitlenebilir saat. Beklemeler gerçekleşmez, süreleri kaydedilir ve saat ilerler."""

    def __init__(self, start: datetime) -> None:
        self.current = start
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self.current

    def set(self, value: datetime) -> None:
        self.current = value.astimezone(UTC)

    def advance(self, **kwargs: float) -> None:
        self.current += timedelta(**kwargs)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.current += timedelta(seconds=seconds)


@pytest.fixture
def clock():
    """Varsayılan an: 5 Ekim 2026 Pazartesi 08:30 İstanbul (05:30 UTC)."""
    fake = FakeClock(datetime(2026, 10, 5, 5, 30, tzinfo=UTC))
    timeutil.set_clock(fake.now)
    timeutil.set_sleeper(fake.sleep)
    yield fake
    timeutil.set_clock(None)
    timeutil.set_sleeper(None)


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Ayar dosyalarının kopyasını taşıyan geçici proje kökü. Gerçek data/ klasörüne dokunulmaz."""
    root = tmp_path / "proje"
    root.mkdir()
    shutil.copytree(REPO / "config", root / "config")
    # Model seçimi canlıda değişebilir; testler sabit bir kopyaya dayanır.
    shutil.copy(REPO / "tests" / "fixtures" / "models.yaml", root / "config" / "models.yaml")
    if (REPO / "prompts").is_dir():
        shutil.copytree(REPO / "prompts", root / "prompts")
    monkeypatch.setenv("HABERAJANSI_HOME", str(root))
    for name in ("TELEGRAM_BOT_TOKEN", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
                 "DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "ARTIFICIAL_ANALYSIS_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("HABERAJANSI_FAKE_LLM", raising=False)
    config.reset_cache()
    llm_registry.reset()
    llm_usage.reset()
    yield root
    config.reset_cache()
    llm_registry.reset()
    llm_usage.reset()


@pytest.fixture
def cfg(project):
    return config.get()


@pytest.fixture
def conn(project):
    connection = db.open_db()
    yield connection
    connection.close()


@pytest.fixture
def fake_llm(project):
    """Bütün rolleri sahte sağlayıcıya çevirir; kota ve hız sınırı uygulanmaz."""
    llm_registry.set_fake_mode(True)
    return llm_registry.fake_client()


@pytest.fixture
def messenger():
    return FakeMessenger()


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def no_transcript_network():
    """Testler YouTube'a çıkmaz: altyazı çekicisi varsayılan olarak "altyazı yok" der."""
    from haberajansi.pipeline import video

    def missing(video_id, languages):
        raise video.TranscriptMissing("test")

    video.set_fetcher(missing)
    yield
    video.set_fetcher(None)


@pytest.fixture(autouse=True)
def no_source_network(request, monkeypatch):
    """Testler ağa çıkmaz: taşıyıcısı verilmemiş HttpClient her isteğe 404 alır (live testleri hariç)."""
    if request.node.get_closest_marker("live"):
        return
    import httpx

    from haberajansi.sources.http import HttpClient

    original = HttpClient.__init__

    def init(self, settings, *, transport=None, **kwargs):
        original(self, settings, transport=transport or httpx.MockTransport(lambda r: httpx.Response(404)), **kwargs)

    monkeypatch.setattr(HttpClient, "__init__", init)
