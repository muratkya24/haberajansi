"""Öğrenme yolu: üretim, gönderim, düğmeler ve /ogren (adım 12.1 ve 12.2)."""
import json

import pytest

from haberajansi import timeutil
from haberajansi.bot import callbacks, commands
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_state, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.personalization import tags
from haberajansi.sources.sync import sync_sources
from haberajansi.weekly import learning_path
from haberajansi.weekly import run as weekly_run
from tests.helpers import add_item
from tests.unit.test_scheduler import at, owner  # noqa: F401
from tests.unit.test_weekly_sections import daily, story

PROJECT = {"baslik": "Küçük bir RAG denemesi", "amac": "Kendi notlarında arama yapan bir örnek kurmak.", "sure_dk": 45,
           "adimlar": ["Notlarını bir klasöre topla.", "Parçalara böl ve dizinle.", "Üç soru sor ve sonucu değerlendir."],
           "cikti": "Notlarında arama yapan çalışan bir örnek."}


@pytest.fixture
def week(conn, cfg, clock, fake_llm, owner, monkeypatch, messenger):  # noqa: F811
    sync_sources(conn, cfg.sources)
    monkeypatch.setattr(weekly_run, "SECTION_ORDER", ("learning",))
    at(clock, 9, 8, 30)
    return BotContext(conn=conn, cfg=cfg, messenger=messenger)


def video(conn, n, *, score, minutes=24):
    item = add_item(conn, "yt-aiengineer", f"Video {n}", f"https://www.youtube.com/watch?v=vid{n:08d}", kind="video",
                    video_id=f"vid{n:08d}", duration_s=minutes * 60)
    sid = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone())
    repo_stories.save_triage(conn, sid, status="ok", is_tech=True, relevance=7, category="uygulama", tags=["ajanlar"],
                             title_tr=f"Video {n}", one_liner_tr="video", actionable=False, fake=False)
    repo_stories.save_score(conn, sid, 0, score, {})
    return sid


def answer(article, second, kind="video", **extra):
    return {"tema": "RAG'de parçalama", "neden": "Odağın RAG ve bu hafta iki iyi yazı çıktı.",
            "yazi": {"id": article, "neden": "Temel kavramları anlatıyor."},
            "video": {"id": second, "tur": kind, "neden": "Uygulamalı gösteriyor."}, "proje": PROJECT, **extra}


def reset_weekly(conn):
    """Aynı haftanın raporunu yeniden hazırlayabilmek için kaydını siler."""
    for row in conn.execute("SELECT id FROM bulletins WHERE kind='weekly'").fetchall():
        repo_bulletins.delete(conn, row["id"])
    conn.execute("DELETE FROM llm_calls")


async def report(week, clock, day=11):
    at(clock, day, 10, 5)
    before = len(week.messenger.sent)
    result = await weekly_run.run_weekly(week.conn, week.cfg, messenger=week.messenger)
    assert result.stage == "sent", result.error
    return result, week.messenger.sent[before:]


async def test_path_uses_candidate_ids_and_links_from_archive(week, conn, cfg, clock, fake_llm):
    articles = [story(conn, n, score=30 - n, tags=("rag",)) for n in range(18)]
    release = story(conn, 50, score=99)
    conn.execute("UPDATE stories SET kind='release' WHERE id=?", (release,))
    conn.execute("UPDATE items SET content_text=? WHERE story_id=?", ("kelime " * 1600, articles[0]))
    videos = [video(conn, n, score=20 - n) for n in range(10)]
    daily(conn, {"must": articles[:3], "skim": articles[3:10], "rest": [*articles[10:], release, *videos]})
    repo_state.toggle_read(conn, articles[0])
    repo_state.toggle_read(conn, videos[0])
    repo_state.set_vote(conn, articles[0], 1)
    repo_state.set_vote(conn, articles[1], -1)                          # olumsuz oy dağılıma girmez
    tags.toggle_focus(conn, cfg, "rag")
    fake_llm.script("learning_path", answer(articles[0], videos[1]))
    result, (header, message) = await report(week, clock)
    assert result.notices == []
    call = fake_llm.calls_for("learning_path")[0].variables
    offered = json.loads(call["aday_yazilar_json"])
    assert [a["id"] for a in offered] == articles[:15] and release not in [a["id"] for a in offered]
    assert offered[0] == {"id": articles[0], "baslik": "Haber 0", "etiketler": ["rag"], "dk": 8}
    assert [v["id"] for v in json.loads(call["aday_videolar_json"])] == videos[:8]
    assert json.loads(call["aday_videolar_json"])[0]["dk"] == 24
    assert call["odak"] == "rag" and call["etiket_dagilimi"] == "rag (2), ajanlar (1)" and call["bitmemis"] == "yok"
    assert message.text == (
        "<b>Gelecek haftanın öğrenme yolu</b>\n<b>Tema: RAG'de parçalama</b>\nOdağın RAG ve bu hafta iki iyi yazı çıktı.\n\n"
        '1. Oku: <a href="https://ornek.dev/0">Haber 0</a> · 8 dk\n   Temel kavramları anlatıyor.\n'
        '2. İzle: <a href="https://www.youtube.com/watch?v=vid00000001">Video 1</a> · 24 dk\n   Uygulamalı gösteriyor.\n'
        "3. Yap: <b>Küçük bir RAG denemesi</b> · 45 dk\n   Kendi notlarında arama yapan bir örnek kurmak.\n"
        "   a. Notlarını bir klasöre topla.\n   b. Parçalara böl ve dizinle.\n   c. Üç soru sor ve sonucu değerlendir.\n"
        "   Ortaya çıkacak: Notlarında arama yapan çalışan bir örnek.")
    path = learning_path.active(conn)
    assert path["week_key"] == result.period_key == "2026-W41"
    assert [(b.text, b.callback_data) for b in message.keyboard[0]] == [
        ("1 tamam", f"lp:{path['id']}:1"), ("2 tamam", f"lp:{path['id']}:2"), ("3 tamam", f"lp:{path['id']}:3")]


async def test_unknown_ids_skip_the_section_with_a_note(week, conn, clock, fake_llm):
    articles = [story(conn, n, score=30 - n) for n in range(3)]
    videos = [video(conn, 1, score=5)]
    daily(conn, {"must": articles, "rest": videos})
    for bad in (answer(9999, videos[0]), answer(articles[0], articles[1]),            # tur=video ama kimlik yazı
                answer(articles[0], videos[0], kind="yazi")):                          # tur=yazi ama kimlik video
        reset_weekly(conn)
        fake_llm.script("learning_path", bad)
        result, sent = await report(week, clock)
        assert result.notices == ["Öğrenme yolu bölümü hazırlanamadı."] and len(sent) == 1
        assert "<i>Not: Öğrenme yolu bölümü hazırlanamadı.</i>" in sent[0].text
    assert learning_path.active(conn) is None
    # Model yanıt vermezse de bölüm atlanır ve not düşülür.
    reset_weekly(conn)
    for _ in range(4):
        fake_llm.script("learning_path", LLMError("yanıt yok"))
    result, sent = await report(week, clock)
    assert result.notices == ["Öğrenme yolu bölümü hazırlanamadı."] and len(sent) == 1


async def test_second_article_is_accepted_when_no_video_fits(week, conn, clock, fake_llm):
    articles = [story(conn, n, score=30 - n) for n in range(3)]
    daily(conn, {"must": articles})
    fake_llm.script("learning_path", answer(articles[0], articles[0], kind="yazi"))      # aynı yazı iki kez olmaz
    result, sent = await report(week, clock)
    assert result.notices == ["Öğrenme yolu bölümü hazırlanamadı."]
    reset_weekly(conn)
    fake_llm.script("learning_path", answer(articles[0], articles[2], kind="yazi"))
    result, (_, message) = await report(week, clock)
    assert result.notices == [] and json.loads(fake_llm.calls_for("learning_path")[-1].variables["aday_videolar_json"]) == []
    assert '2. Oku: <a href="https://ornek.dev/2">Haber 2</a>\n' in message.text and "İzle:" not in message.text
    # Sahte modelin varsayılan yanıtı da video yokken ikinci yazıyı seçer.
    reset_weekly(conn)
    result, (_, message) = await report(week, clock)
    assert result.notices == [] and '2. Oku: <a href="https://ornek.dev/1">' in message.text


async def test_week_without_material_explains(week, clock, fake_llm):
    result, (_, message) = await report(week, clock)
    assert message.text.startswith("<b>Gelecek haftanın öğrenme yolu</b>\nBu hafta bültenlerde yol kuracak yazı çıkmadı")
    assert fake_llm.calls_for("learning_path") == [] and message.keyboard is None and result.notices == []


async def test_step_buttons_toggle_and_new_path_closes_the_old_one(week, conn, clock, fake_llm, messenger):
    await commands.dispatch(week, "ogren")
    assert messenger.sent[-1].text == "Henüz öğrenme yolu yok. Haftalık raporla birlikte gelir; hemen hazırlamak için /hafta."
    articles = [story(conn, n, score=30 - n) for n in range(4)]
    videos = [video(conn, 1, score=5)]
    daily(conn, {"must": articles, "rest": videos})
    fake_llm.script("learning_path", answer(articles[0], videos[0]))
    _, (_, first) = await report(week, clock)
    old = learning_path.active(conn)

    async def press(message, data):
        await callbacks.handle(week, data, "cb", message.message_id, message.keyboard)
        return messenger.answers[-1][1]

    assert await press(first, f"lp:{old['id']}:2") == "Tamamlandı"
    assert [b.text for b in first.keyboard[0]] == ["1 tamam", "2 tamam ✓", "3 tamam"]
    assert await press(first, f"lp:{old['id']}:3") == "Tamamlandı"
    assert await press(first, f"lp:{old['id']}:3") == "Geri alındı"              # ikinci basış geri alır
    assert [b.text for b in first.keyboard[0]] == ["1 tamam", "2 tamam ✓", "3 tamam"]
    assert learning_path.payload_of(learning_path.get(conn, old["id"]))["done"] == [2]
    events = [json.loads(r["data"]) for r in conn.execute("SELECT data FROM events WHERE type='path_step_done' ORDER BY id")]
    assert events == [{"step": 2, "done": True}, {"step": 3, "done": True}, {"step": 3, "done": False}]
    assert await press(first, f"lp:{old['id']}:7") == "Bu düğme artık geçerli değil."
    # /ogren aynı yolu güncel adım durumuyla gösterir; oradaki düğme de aynı yolu değiştirir.
    await commands.dispatch(week, "ogren")
    shown = messenger.sent[-1]
    assert shown.text == first.text and [b.text for b in shown.keyboard[0]] == ["1 tamam", "2 tamam ✓", "3 tamam"]
    # Yeniden gönderimde rapordaki klavye güncel durumla çizilir.
    stored = repo_bulletins.message_by_telegram_id(conn, first.message_id)
    from haberajansi.bot.messenger import keyboard_from_json
    restated = callbacks.current_state(week, keyboard_from_json(stored["keyboard"]))
    assert [b.text for b in restated[0]] == ["1 tamam", "2 tamam ✓", "3 tamam"]
    # Sonraki hafta: bitmemiş adımlar isteme girer, yeni yol gelince eskisi kapanır.
    at(clock, 14, 8, 30)
    more = [story(conn, n, score=40 - n) for n in range(10, 13)]
    daily(conn, {"must": more})
    fake_llm.script("learning_path", answer(more[0], more[1], kind="yazi", tema="Ajanlarda araç kullanımı"))
    _, (_, second) = await report(week, clock, day=18)
    assert fake_llm.calls_for("learning_path")[-1].variables["bitmemis"] == "Oku: Haber 0; Yap: Küçük bir RAG denemesi"
    new = learning_path.active(conn)
    assert new["id"] != old["id"] and learning_path.get(conn, old["id"])["status"] == "closed"
    assert "Tema: Ajanlarda araç kullanımı" in second.text
    assert await press(first, f"lp:{old['id']}:1") == "Bu düğme artık geçerli değil."
    assert learning_path.payload_of(learning_path.get(conn, old["id"]))["done"] == [2]
    assert await press(second, f"lp:{new['id']}:1") == "Tamamlandı"
    await commands.dispatch(week, "ogren")
    assert "Tema: Ajanlarda araç kullanımı" in messenger.sent[-1].text
    assert [b.text for b in messenger.sent[-1].keyboard[0]] == ["1 tamam ✓", "2 tamam", "3 tamam"]


async def test_dry_run_does_not_replace_the_saved_path(week, conn, cfg, clock, fake_llm):
    articles = [story(conn, n, score=30 - n) for n in range(3)]
    daily(conn, {"must": articles})
    at(clock, 11, 10, 5)
    result = await weekly_run.run_weekly(conn, cfg, dry_run=True)
    messages = repo_bulletins.messages(conn, result.id)
    assert [m["section"] for m in messages] == ["header", "learning"] and "Tema: [sahte] Haftanın teması" in messages[1]["body"]
    assert learning_path.active(conn) is None and '"lp:0:1"' in messages[1]["keyboard"]
    await commands.dispatch(week, "ogren")
    assert week.messenger.sent[-1].text.startswith("Henüz öğrenme yolu yok.")
    assert timeutil.week_key() == result.period_key
