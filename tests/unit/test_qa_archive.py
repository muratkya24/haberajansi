"""/sor ve arşivden yanıt (adım 13.3)."""
import pytest

from haberajansi.bot import commands
from haberajansi.bot.context import BotContext
from haberajansi.llm.base import LLMError
from haberajansi.qa import answer
from tests.unit.test_qa_search import archive  # noqa: F401


@pytest.fixture
def ctx(archive, conn, cfg, messenger, fake_llm):  # noqa: F811
    context = BotContext(conn=conn, cfg=cfg, messenger=messenger, incoming_id=77)
    context.ids = archive
    return context


async def test_no_results_means_no_model_call(ctx, conn, messenger, fake_llm):
    await commands.dispatch(ctx, "sor", "kuantum bilgisayarlarda hata düzeltme")
    assert messenger.sent[-1].text == "Arşivde bu konuda bir şey bulamadım. Farklı sözcüklerle /ara deneyebilirsin."
    assert messenger.sent[-1].reply_to == 77 and fake_llm.calls == []
    assert conn.execute("SELECT COUNT(*) FROM qa_log").fetchone()[0] == 0          # sınırdan da düşmez
    await commands.dispatch(ctx, "sor")
    assert messenger.sent[-1].text.startswith("Kullanım: /sor &lt;soru&gt;")


async def test_numbers_link_to_real_stories_and_unknown_numbers_are_dropped(ctx, conn, messenger, fake_llm):
    fake_llm.script("qa_archive", {"yanit": "Ollama 1.0 yerel çalıştırmayı kolaylaştırdı [1]. Denemelerde sorun çıkmadı [2] [9]. "
                                            "<i>etiket</i> [0]", "kaynaklar": [2, 7, 1]})
    await commands.dispatch(ctx, "sor", "Ollama'da ne değişti?")
    call = fake_llm.calls_for("qa_archive")[0].variables
    assert call["soru"] == "Ollama'da ne değişti?" and call["en_cok_karakter"] == "1200"
    assert call["parcalar"].startswith("[1] Ollama 1.0 çıktı (Simon Willison, 5 Ekim)\nYerel çalıştırma kolaylaştı.")
    assert "\n\n[2] Haftalık notlar (Simon Willison, 5 Ekim)\nKarışık notlar.\n" in call["parcalar"]
    assert "Bu hafta Ollama ile üç deneme yaptım." in call["parcalar"]             # metinden eşleşen parça
    hits = {h.story_id: h for h in __import__("haberajansi.qa.search", fromlist=["x"]).search(conn, "ollama")}
    reply = messenger.sent[-1]
    assert reply.reply_to == 77 and reply.text == (
        "Ollama 1.0 yerel çalıştırmayı kolaylaştırdı [1]. Denemelerde sorun çıkmadı [2]. &lt;i&gt;etiket&lt;/i&gt;\n\n"
        "<b>Kaynaklar</b>\n"
        f'[1] <a href="{hits[ctx.ids["title"]].url}">Ollama 1.0 çıktı</a>\n'
        f'[2] <a href="{hits[ctx.ids["body"]].url}">Haftalık notlar</a>')
    row = conn.execute("SELECT * FROM qa_log").fetchone()
    assert row["kind"] == "archive" and row["story_ids"] == f"[{ctx.ids['title']}, {ctx.ids['body']}]"
    assert "[9]" not in row["answer"] and "[0]" not in row["answer"]
    # Parçalar soruyu yanıtlamıyorsa kaynak listesi boş kalır.
    fake_llm.script("qa_archive", {"yanit": "Arşivde bu sorunun yanıtını bulamadım.", "kaynaklar": []})
    await commands.dispatch(ctx, "sor", "ollama lisansı")
    assert messenger.sent[-1].text == "Arşivde bu sorunun yanıtını bulamadım."
    assert answer.cited("Bir [3], iki [1] [1], üç [12].", [2, 5], 3) == ("Bir [3], iki [1] [1], üç.", [1, 2, 3])


async def test_free_text_is_an_archive_question(ctx, messenger, fake_llm):
    await answer.handle_text(ctx, "ollama ile neler yapıldı", message_id=55)
    assert len(fake_llm.calls_for("qa_archive")) == 1 and fake_llm.calls_for("qa_item") == []
    assert messenger.sent[-1].reply_to == 55 and "<b>Kaynaklar</b>" in messenger.sent[-1].text
    before = len(messenger.sent)
    await answer.handle_text(ctx, "   ", message_id=56)                  # boş metin yanıtsız kalır
    assert len(messenger.sent) == before


async def test_model_failure_lists_search_results(ctx, conn, messenger, fake_llm):
    for _ in range(4):
        fake_llm.script("qa_archive", LLMError("yanıt yok"))
    await commands.dispatch(ctx, "sor", "ollama")
    lines = messenger.sent[-1].text.splitlines()
    assert lines[0] == "Şu an yanıt yazamıyorum (dil modeline ulaşamadım). Arşivde bulduklarım:"
    assert "Ollama 1.0 çıktı</a>" in lines[1] and "Haftalık notlar</a>" in lines[3]
    assert conn.execute("SELECT answer FROM qa_log").fetchone()["answer"] is None
