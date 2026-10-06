"""Model durumu: iki kayıtlı kopyayla (adım 10.4)."""
import copy
import json

import httpx
import pytest

from haberajansi import timeutil
from haberajansi.bot import commands, render
from haberajansi.bot.context import BotContext
from haberajansi.sources import artificial_analysis, openrouter
from haberajansi.sources.http import HttpClient
from haberajansi.sources.sync import sync_sources
from haberajansi.weekly import models_status
from haberajansi.weekly import run as weekly_run
from tests.conftest import fixture_text
from tests.unit.test_scheduler import at, owner  # noqa: F401

RECORDED = json.loads(fixture_text("openrouter_models.json"))


def model(model_id, *, prompt="0.000001", completion="0.000002", created=0, context=128000):
    return {"id": model_id, "name": model_id, "created": created, "context_length": context,
            "pricing": {"prompt": prompt, "completion": completion}}


def second_copy(now):
    """Kayıtlı listeden bir hafta sonrası: iki yeni model, iki fiyat değişimi, bir kaldırılan."""
    data = copy.deepcopy(RECORDED)["data"]
    by_id = {m["id"]: m for m in data}
    by_id["anthropic/claude-sonnet-5.5"]["pricing"]["prompt"] = "0.000001"          # girdi $2.00 → $1.00
    by_id["anthropic/claude-opus-5.5"]["pricing"]["completion"] = str(
        float(by_id["anthropic/claude-opus-5.5"]["pricing"]["completion"]) * 1.04)   # yüzde 4: eşiğin altında
    removed = next(m for m in data if m["id"].startswith("google/") and ":" not in m["id"])
    data = [m for m in data if m["id"].split(":")[0] != removed["id"]]
    recent = int(now.timestamp()) - 3600
    data += [model("openai/gpt-yeni", prompt="0.0000003", completion="0.0000025", created=recent, context=1000000),
             model("openai/gpt-yeni:free", prompt="0", completion="0", created=recent, context=1000000),
             model("kucuk-saglayici/model-x", created=recent),                       # büyük sağlayıcı değil
             model("mistralai/eski-eklenen", created=recent - 30 * 86400)]             # listeye yeni girmiş ama 30 günlük
    return {"data": data}, removed["id"]


@pytest.fixture
def web(conn, cfg, clock, owner, monkeypatch):  # noqa: F811
    """Sahte HTTP: OpenRouter ve Artificial Analysis yanıtları değiştirilebilir; istekler kaydedilir."""
    sync_sources(conn, cfg.sources)
    monkeypatch.setattr(weekly_run, "SECTION_ORDER", ("models",))
    state = {"openrouter": RECORDED, "aa": None, "requests": []}

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        if request.url.host == "openrouter.ai":
            return httpx.Response(200, json=state["openrouter"])
        if request.url.host == "artificialanalysis.ai":
            if request.headers.get("x-api-key") != "test-anahtari" or state["aa"] is None:
                return httpx.Response(401)
            return httpx.Response(200, json=state["aa"])
        return httpx.Response(404)

    state["http"] = lambda: HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler))
    return state


async def report(conn, cfg, web, messenger):
    async with web["http"]() as http:
        return await weekly_run.run_weekly(conn, cfg, messenger=messenger, http=http)


def test_parse_recorded_list():
    models = openrouter.parse(RECORDED)
    assert len(models) == 120 and set(models[0]) == {"id", "name", "created", "context_length", "prompt", "completion"}
    sonnet = next(m for m in models if m["id"] == "anthropic/claude-sonnet-5.5")
    assert (sonnet["prompt"], sonnet["completion"], sonnet["context_length"]) == (0.000002, 0.00001, 1000000)
    with pytest.raises(Exception):
        openrouter.parse({"hata": "yok"})


def test_compare_two_copies(cfg, clock):
    now = timeutil.now()
    current, removed = second_copy(now)
    status = models_status.compare(openrouter.parse(RECORDED), openrouter.parse(current), cfg.settings.models_status, now)
    new_ids = [m.id for m in status.new]
    assert new_ids[0] == "openai/gpt-yeni" and status.new[0].variants == [":free"]    # çeşit ana modelle tek satırda
    assert "kucuk-saglayici/model-x" not in new_ids and "mistralai/eski-eklenen" not in new_ids
    assert len(new_ids) <= cfg.settings.models_status.max_new
    assert [(c.id, c.prompt, c.completion) for c in status.changes] == [
        ("anthropic/claude-sonnet-5.5", (0.000002, 0.000001), None)]                  # yüzde 4'lük değişim listelenmez
    assert status.removed == [removed]
    text = render.models_message(status.new, status.changes, status.removed)
    assert ('• <a href="https://openrouter.ai/openai/gpt-yeni">openai/gpt-yeni</a> · girdi $0.30, çıktı $2.50 / 1M · '
            'bağlam 1M · ayrıca :free') in text
    assert "• anthropic/claude-sonnet-5.5 · girdi $2.00 → $1.00" in text
    assert f"Kaldırılanlar: {removed}" in text and text.endswith("<i>Veri: OpenRouter</i>")
    assert "Zekâ endeksi" not in text


def test_exact_ten_percent_counts_and_free_becoming_paid(cfg, clock):
    before = [model("openai/a", prompt="0.000001"), model("openai/b", prompt="0", completion="0"),
              model("openai/c", prompt="0.000001")]
    after = [model("openai/a", prompt="0.0000011"), model("openai/b", prompt="0.000001", completion="0"),
             model("openai/c", prompt="0.00000109")]
    status = models_status.compare(openrouter.parse({"data": before}), openrouter.parse({"data": after}),
                                   cfg.settings.models_status)
    assert [c.id for c in status.changes] == ["openai/b", "openai/a"] and status.new == [] and status.removed == []


async def test_weekly_report_shows_changes_then_single_line_when_nothing_changed(web, conn, cfg, clock, messenger):
    at(clock, 11, 10, 5)
    first = await report(conn, cfg, web, messenger)
    assert first.notices == [] and len(models_status.last_snapshots(conn, "openrouter")) == 1
    text = messenger.sent[-1].text
    assert text.startswith("<b>Model durumu</b>\nYeni modeller:\n") and "Fiyatı değişenler" not in text   # ilk kopya
    assert text.count("•") <= 8 and "<i>Veri: OpenRouter, 11 Ekim</i>" in text
    at(clock, 18, 10, 5)
    web["openrouter"], removed = second_copy(timeutil.now())
    await report(conn, cfg, web, messenger)
    text = messenger.sent[-1].text
    assert "openai/gpt-yeni" in text and "girdi $2.00 → $1.00" in text and f"Kaldırılanlar: {removed}" in text
    at(clock, 25, 10, 5)                                              # üçüncü hafta: liste aynı, yeniler 14 günü doldurmadı
    stale = copy.deepcopy(web["openrouter"])
    for m in stale["data"]:
        m["created"] = 1
    web["openrouter"] = stale
    await report(conn, cfg, web, messenger)
    at(clock, 31, 12)
    await commands.dispatch(BotContext(conn=conn, cfg=cfg, messenger=messenger), "modeller")
    assert messenger.sent[-1].text == ("<b>Model durumu</b>\nBu hafta büyük sağlayıcılarda yeni model ya da fiyat "
                                       "değişikliği yok.\n<i>Veri: OpenRouter, 25 Ekim</i>")
    assert not [r for r in web["requests"] if r.url.host == "artificialanalysis.ai"]   # anahtar yok: istek de yok


async def test_fetch_failure_drops_only_this_section(web, conn, cfg, clock, messenger):
    at(clock, 11, 10, 5)
    web["openrouter"] = {"beklenmeyen": True}
    result = await report(conn, cfg, web, messenger)
    assert result.stage == "sent" and result.notices == ["Model durumu bölümü hazırlanamadı."]
    assert len(messenger.sent) == 1 and models_status.last_snapshots(conn, "openrouter") == []
    await commands.dispatch(BotContext(conn=conn, cfg=cfg, messenger=messenger), "modeller")
    assert messenger.sent[-1].text == render.models_unavailable()


def aa_page(rows, has_more=False):
    return {"tier": "free", "pagination": {"page": 1, "has_more": has_more},
            "data": [{"id": name, "name": name, "model_creator": {"name": creator},
                      "evaluations": {"artificial_analysis_intelligence_index": index}} for name, creator, index in rows]}


async def test_artificial_analysis_section_only_with_key(web, conn, cfg, clock, messenger, monkeypatch):
    rows = [(f"Model {n}", "Sağlayıcı", 70 - n) for n in range(12)] + [("Endekssiz", "X", None)]
    web["aa"] = aa_page(rows)
    at(clock, 11, 10, 5)
    await report(conn, cfg, web, messenger)
    assert "Zekâ endeksi" not in messenger.sent[-1].text              # anahtar yok: bölüm sessizce atlanır
    monkeypatch.setenv("ARTIFICIAL_ANALYSIS_API_KEY", "test-anahtari")
    at(clock, 18, 10, 5)
    await report(conn, cfg, web, messenger)
    text = messenger.sent[-1].text
    assert "<b>Zekâ endeksinde ilk 10</b>\n1. Model 0 · Sağlayıcı · 70,0\n" in text
    assert text.endswith("10. Model 9 · Sağlayıcı · 61,0\n<i>Veri: Artificial Analysis</i>") and "Endekssiz" not in text
    request = next(r for r in web["requests"] if r.url.host == "artificialanalysis.ai")
    assert request.url.path == "/api/v2/language/models/free" and "test-anahtari" not in str(request.url)
    web["aa"] = aa_page([("Model 3", "Sağlayıcı", 99), *rows[:12]][:13])           # Model 3 birinci oldu
    web["aa"]["data"] = [r for i, r in enumerate(web["aa"]["data"]) if not (r["name"] == "Model 3" and i > 0)]
    at(clock, 25, 10, 5)
    await report(conn, cfg, web, messenger)
    text = messenger.sent[-1].text
    assert "1. Model 3 · Sağlayıcı · 99,0 <i>(geçen hafta 4.)</i>" in text
    assert "2. Model 0 · Sağlayıcı · 70,0 <i>(geçen hafta 1.)</i>" in text and "5. Model 4 · Sağlayıcı · 66,0\n" in text
    monkeypatch.delenv("ARTIFICIAL_ANALYSIS_API_KEY")                  # anahtar kaldırılınca bölüm de kalkar
    await commands.dispatch(BotContext(conn=conn, cfg=cfg, messenger=messenger), "modeller")
    assert "Zekâ endeksi" not in messenger.sent[-1].text


async def test_artificial_analysis_error_keeps_openrouter_part(web, conn, cfg, clock, messenger, monkeypatch):
    monkeypatch.setenv("ARTIFICIAL_ANALYSIS_API_KEY", "yanlis")
    at(clock, 11, 10, 5)
    result = await report(conn, cfg, web, messenger)
    assert result.notices == [] and messenger.sent[-1].text.startswith("<b>Model durumu</b>")
    assert "Zekâ endeksi" not in messenger.sent[-1].text


def test_aa_parse_and_formats():
    assert artificial_analysis.parse(aa_page([("A", "B", 55.5), ("C", "D", None)])) == [
        {"name": "A", "creator": "B", "index": 55.5}]
    assert [render.usd_per_million(v) for v in (0.0000003, 0.00000025, 0.00000005, 0.0000001, 0.000000075, 0.000015,
                                                0, None)] == ["$0.30", "$0.25", "$0.05", "$0.10", "$0.075", "$15.00",
                                                              "$0.00", "?"]
    assert [render.context_size(v) for v in (1000000, 262144, 128000, 2000000, None)] == ["1M", "262K", "128K", "2M", None]
