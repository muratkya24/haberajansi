"""Doktor ve model karşılaştırma (adım 14.3)."""
import pytest

from haberajansi import cli
from haberajansi.bot import pairing
from haberajansi.config import ProviderSpec
from haberajansi.llm.base import LLMError
from haberajansi.sources.sync import sync_sources
from haberajansi.tools import backup, compare_models, doctor
from tests.unit.test_qa_search import story
from tests.unit.test_scheduler import at

SECTIONS = ["Ayar dosyaları", "Veritabanı", "Kaynaklar", "Anahtarlar", "Modeller", "Telegram", "Süreç", "Veri", "Zamanlama"]
ORDERED = ["Ayar dosyaları\n", "Veritabanı\n", "Kaynaklar\n", "Anahtarlar\n", "Modeller", "Telegram\n", "Süreç\n", "Veri\n", "Zamanlama\n"]


@pytest.fixture(autouse=True)
def no_launchctl(monkeypatch, tmp_path):
    """Testler gerçek launchd durumuna bakmaz."""
    monkeypatch.setattr(doctor, "launchd_loaded", lambda: False)
    monkeypatch.setattr(doctor, "launchd_plist", lambda: tmp_path / "yok.plist")


def test_doctor_without_keys_prints_every_section(project, clock, capsys):
    assert cli.main(["doktor"]) == 0
    out = capsys.readouterr().out
    positions = [("\n" + out).index(f"\n{title}") for title in ORDERED]
    assert positions == sorted(positions)
    assert "[tamam] config/: 50 kaynak" in out and "şema sürümü 4 (güncel sürüm 4)" in out
    assert "[tamam] kayıtlı kaynak: 50 ana" in out and "henüz hiç kaynak çekilmedi" in out and "bozuk kaynak yok" in out
    assert "[EKSİK] TELEGRAM_BOT_TOKEN: yok" in out and "[EKSİK] GEMINI_API_KEY: yok (gemini sağlayıcısı)" in out
    assert "[bilgi] ARTIFICIAL_ANALYSIS_API_KEY: yok (isteğe bağlı" in out
    assert "[EKSİK] belirteç yok" in out and "[EKSİK] sahip eşleşmedi: uv run haberajansi eslestir" in out
    assert "süreç şu an çalışmıyor" in out and "launchd görevi kurulu değil" in out
    assert "yedekler: 0 dosya" in out and "bugünün bülteninin saati geçti" in out
    assert "sıradaki haftalık rapor: 11 Ekim Pazar 10:00" in out


async def test_doctor_with_setup_reports_ok_and_never_prints_secrets(conn, cfg, clock, monkeypatch):
    sync_sources(conn, cfg.sources)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:cok-gizli-belirtec")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-cok-gizli-anahtar")
    pairing.open_window(conn, 10)
    pairing.try_pair(conn, 111, "Murat")
    conn.execute("UPDATE sources SET fail_streak_days=4, last_error='HTTP 404' WHERE key='openai-news'")
    conn.execute("UPDATE sources SET last_ok_at='2026-10-05T05:00:00Z' WHERE key='simonwillison'")
    backup.run(conn, cfg)
    at(clock, 5, 7, 0)

    async def telegram(cfg):
        return [(doctor.OK, "bağlantı kuruldu: @deneme_bot")]

    async def models(cfg):
        raise LLMError("beklenmeyen")

    monkeypatch.setattr(doctor, "check_telegram", telegram)
    monkeypatch.setattr(doctor, "check_models", models)
    monkeypatch.setattr(doctor, "launchd_loaded", lambda: True)
    plist = doctor.launchd_plist().parent / "var.plist"
    plist.write_text("x")
    monkeypatch.setattr(doctor, "launchd_plist", lambda: plist)
    out = await doctor.run()
    assert "cok-gizli" not in out and "AIza" not in out
    assert "[tamam] TELEGRAM_BOT_TOKEN: var" in out and "[tamam] GEMINI_API_KEY: var" in out
    assert "[EKSİK] bozuk: OpenAI (4 gündür; HTTP 404)" in out and "son başarılı çekim: 05.10.2026 08:00" in out
    assert "[EKSİK] denetlenemedi: LLMError" in out                      # bir bölümün hatası diğerlerini durdurmaz
    assert "bağlantı kuruldu: @deneme_bot" in out and "[tamam] sahip eşleşmiş: Murat" in out
    assert "launchd görevi yüklü" in out and "yedekler: 1 dosya" in out
    assert "sıradaki bülten: 5 Ekim Pazartesi 08:00" in out


def test_doctor_reports_broken_config(project, capsys):
    (project / "config" / "settings.yaml").write_text("bulletin:\n  bilinmeyen: 1\n")
    assert cli.main(["doktor"]) == 0
    out = capsys.readouterr().out
    assert "[EKSİK] settings.yaml dosyasında hata" in out and "kalan denetimler yapılamadı" in out


async def test_compare_writes_side_by_side_report(conn, cfg, clock, fake_llm, project):
    sync_sources(conn, cfg.sources)
    for n in range(4):
        story(conn, f"Read story {n}", text=f"Yazının metni {n}. " * 200, url=f"https://ornek.dev/k{n}")
    story(conn, "Headline only | pipe")
    fake_llm.script("brief", {"ne_cikti": "Birinci rolün özeti.", "neden_onemli": "Önemli | çünkü.", "dikkat": None,
                              "terimler": [], "guven": "tam"})
    for _ in range(2):
        fake_llm.script("brief", LLMError("model yanıt vermedi"))
    path = await compare_models.run(conn, cfg, ["kaliteli", "hizli", "yedek"], 3)
    text = path.read_text(encoding="utf-8")
    assert path.parent == project / "out" and path.name == "model-karsilastirma-20261005-0830.md"
    assert "3 haber, 3 rol (sahte model kipi" in text and text.count("\n## ") == 4
    assert "| Alan | kaliteli | hizli | yedek |" in text and "## 1. Read story 3" in text
    assert "| Ne çıktı | Birinci rolün özeti. | yanıt alınamadı: model yanıt vermedi |" in text
    assert "Önemli \\| çünkü." in text and "https://ornek.dev/k3 · okuma durumu: tam" in text
    rows = [line for line in text.splitlines() if line.startswith(("| kaliteli |", "| hizli |", "| yedek |"))]
    assert len(rows) == 3 and rows[0].split(" | ")[2:4] == ["3", "0"] and rows[1].split(" | ")[2:4] == ["3", "1"]
    assert int(rows[0].split(" | ")[4]) > 500                                # girdi token'ı sayıldı
    # Metni okunmuş haber yetmezse başlığı olanlarla tamamlanır; bilinmeyen rol anlaşılır hata verir.
    assert len(compare_models.pick_stories(conn, 10)) == 5
    with pytest.raises(ValueError, match="Bilinmeyen rol: yok"):
        await compare_models.compare(conn, cfg, ["yok"], 1)


async def test_compare_counts_list_price(conn, cfg, clock, project):
    sync_sources(conn, cfg.sources)
    story(conn, "Read story", text="Metin. " * 400)
    cfg.models.providers["deneme"] = ProviderSpec(type="fake")
    for role in cfg.models.roles.values():
        role.provider, role.rpm = "deneme", 6000
    result = await compare_models.compare(conn, cfg, ["kaliteli", "hizli"], 1)
    quality, fast = result.totals
    assert quality.input_tokens == fast.input_tokens > 0 and quality.list_usd > fast.list_usd > 0
    assert conn.execute("SELECT COUNT(*) FROM llm_calls WHERE task='brief'").fetchone()[0] == 2    # kullanım kaydedildi


def test_compare_command(project, clock, capsys):
    assert cli.main(["model-karsilastir", "--sahte-model"]) == 1
    assert "Karşılaştırılacak haber yok" in capsys.readouterr().out


def test_status_command(project, clock, capsys):
    assert cli.main(["durum"]) == 0
    out = capsys.readouterr().out
    assert "süreç çalışmıyor · bülten saati 08:00" in out and "Son bülten: henüz yok" in out
    assert "Son haftalık rapor: henüz yok" in out
