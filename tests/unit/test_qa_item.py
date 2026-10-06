"""Habere yanıtla soru (adım 13.2)."""
import json

import pytest

from haberajansi.bot.context import BotContext
from haberajansi.bot.messenger import keyboard_to_json
from haberajansi.bot import keyboards
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.qa import answer
from haberajansi.sources.sync import sync_sources
from tests.helpers import make_ctx
from tests.unit.test_qa_search import story

TEXT = "Yazının gövdesi. Modelin bağlam penceresi 1 milyon token olarak açıklandı. " * 20


@pytest.fixture
def sent(conn, cfg, clock, messenger, fake_llm):
    """Gönderilmiş bülten: bir mutlaka oku mesajı, bir göz at mesajı, bir görev mesajı."""
    sync_sources(conn, cfg.sources)
    run_ctx = make_ctx(conn, cfg, clock)
    must = story(conn, "New model", title_tr="Yeni model çıktı", one_liner="Bağlam penceresi büyüdü.", text=TEXT,
                 url="https://ornek.dev/model", brief={"ne_cikti": "Yeni model yayımlandı.", "neden_onemli": "Uzun belgeler sığıyor."})
    repo_stories.save_brief(conn, must, {"ne_cikti": "Yeni model yayımlandı.", "neden_onemli": "Uzun belgeler sığıyor."}, "ok")
    conn.execute("UPDATE stories SET community=? WHERE id=?", (json.dumps({"topluluk": "Deneyenler hızdan memnun."}), must))
    skim = [story(conn, "Other", title_tr="Başka haber", one_liner="Kuantalama üzerine."), story(conn, "Third", title_tr="Üçüncü")]
    task_story = story(conn, "Tool", title_tr="Araç haberi", text="Aracın kurulumu tek komutla yapılıyor. " * 40)
    task_id = conn.execute("INSERT INTO try_tasks(story_id, bulletin_id, created_at, payload) VALUES(?, ?, '2026-10-05T05:00:00Z', '{}')",
                           (task_story, run_ctx.bulletin.id)).lastrowid
    repo_bulletins.replace_entries(conn, run_ctx.bulletin.id, {"must": [must], "skim": skim, "rest": [task_story]})
    repo_bulletins.replace_messages(conn, run_ctx.bulletin.id, [
        {"section": "header", "body": "başlık"},
        {"section": "must", "body": "bir", "ref_id": must, "keyboard": keyboard_to_json(keyboards.must_keyboard(must, "https://e.dev/1"))},
        {"section": "skim", "body": "göz at"},
        {"section": "try", "body": "görev", "ref_id": task_id}])
    from haberajansi.bot import outbox
    for row, message_id in zip(repo_bulletins.messages(conn, run_ctx.bulletin.id), (500, 501, 502, 503)):
        repo_bulletins.mark_message_sent(conn, row["id"], message_id)
    outbox.finish(conn, run_ctx.bulletin)
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    return ctx, {"must": must, "skim": skim, "task": task_story}


async def test_reply_to_must_message_asks_about_that_story(sent, conn, messenger, fake_llm):
    ctx, ids = sent
    fake_llm.script("qa_item", {"yanit": "Yazıya göre bağlam penceresi 1 milyon token.", "metinde_var": True})
    await answer.handle_text(ctx, "  Bağlam penceresi ne kadar?  ", replied_to=501, message_id=900)
    call = fake_llm.calls_for("qa_item")[0].variables
    assert call["soru"] == "Bağlam penceresi ne kadar?" and call["baslik"] == "Yeni model çıktı"
    assert call["ozet"] == ("Bağlam penceresi büyüdü.\nYeni model yayımlandı.\nUzun belgeler sığıyor.\nDeneyenler hızdan memnun.")
    assert call["metin"].startswith("Yazının gövdesi.") and call["en_cok_karakter"] == "1200" and call["profil"]
    reply = messenger.sent[-1]
    assert reply.reply_to == 900                                           # kullanıcının mesajına yanıt olarak gider
    assert reply.text == ('Yazıya göre bağlam penceresi 1 milyon token.\n\n'
                          '<i>Haber: <a href="https://ornek.dev/model">Yeni model çıktı</a></i>')
    row = conn.execute("SELECT * FROM qa_log").fetchone()
    assert (row["kind"], row["question"], row["story_ids"]) == ("item", "Bağlam penceresi ne kadar?", f"[{ids['must']}]")
    assert fake_llm.calls_for("qa_archive") == []
    # Görev mesajına yanıt, görevin haberine bağlanır.
    await answer.handle_text(ctx, "Kurulum nasıl?", replied_to=503, message_id=901)
    assert fake_llm.calls_for("qa_item")[-1].variables["baslik"] == "Araç haberi" and messenger.sent[-1].reply_to == 901


async def test_reply_to_unbound_message_goes_to_archive(sent, conn, messenger, fake_llm):
    ctx, ids = sent
    for replied in (502, 500, 77777, None):                # göz at mesajı, başlık, bilinmeyen mesaj, yanıt değil
        await answer.handle_text(ctx, "kuantalama", replied_to=replied, message_id=910)
    assert fake_llm.calls_for("qa_item") == [] and len(fake_llm.calls_for("qa_archive")) == 4
    assert "[1] Başka haber (Simon Willison, 5 Ekim)" in fake_llm.calls_for("qa_archive")[0].variables["parcalar"]
    assert all(m.reply_to == 910 for m in messenger.sent)
    assert [r["kind"] for r in conn.execute("SELECT kind FROM qa_log")] == ["archive"] * 4


async def test_daily_limit_stops_model_calls(sent, conn, cfg, messenger, fake_llm, clock):
    ctx, ids = sent
    for n in range(cfg.settings.qa.max_per_day):
        await answer.handle_text(ctx, f"Soru {n}?", replied_to=501, message_id=1000 + n)
    assert len(fake_llm.calls_for("qa_item")) == 20 and answer.asked_today(conn) == 20
    await answer.handle_text(ctx, "Bir soru daha?", replied_to=501, message_id=2000)
    await answer.handle_text(ctx, "kuantalama", message_id=2001)
    assert len(fake_llm.calls_for("qa_item")) == 20 and fake_llm.calls_for("qa_archive") == []
    limit_text = "Bugünlük soru sınırına ulaştım (20). /ara ile arşivde arama yapabilirsin."
    assert [(m.text, m.reply_to) for m in messenger.sent[-2:]] == [(limit_text, 2000), (limit_text, 2001)]
    assert answer.asked_today(conn) == 20
    clock.advance(days=1)                                   # ertesi gün yeniden yanıtlar
    await answer.handle_text(ctx, "Yeni gün sorusu?", replied_to=501, message_id=2002)
    assert len(fake_llm.calls_for("qa_item")) == 21


async def test_model_failure_and_missing_text(sent, conn, messenger, fake_llm):
    ctx, ids = sent
    for _ in range(4):
        fake_llm.script("qa_item", LLMError("yanıt yok"))
    await answer.handle_text(ctx, "Soru?", replied_to=501, message_id=1)
    assert messenger.sent[-1].text == "Şu an yanıtlayamıyorum; dil modeline ulaşamadım. Biraz sonra yeniden dener misin?"
    assert conn.execute("SELECT answer FROM qa_log").fetchone()["answer"] is None
    # Metni okunmamış haberde bağlam tek satır ve akış özetidir; yanıt uzunsa cümle sonundan kesilir, HTML kaçırılır.
    conn.execute("UPDATE bulletin_messages SET ref_id=? WHERE message_id=501", (ids["skim"][1],))
    fake_llm.script("qa_item", {"yanit": "Yazıda bu bilgi yok. <b>etiket</b> " + "Uzun cümle. " * 200, "metinde_var": False})
    await answer.handle_text(ctx, "Ne diyor?", replied_to=501, message_id=2)
    assert fake_llm.calls_for("qa_item")[-1].variables["metin"] == "(haberin tam metni okunamadı)"
    body = messenger.sent[-1].text.split("\n\n<i>Haber:")[0]
    assert body.startswith("Yazıda bu bilgi yok. &lt;b&gt;etiket&lt;/b&gt; Uzun cümle.") and len(body) <= 1220 and body.endswith(".")
