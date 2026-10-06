import pytest

from haberajansi.bot import callbacks, commands, render
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_misc
from haberajansi.personalization import tags


@pytest.fixture
def ctx(conn, cfg, clock, messenger):
    return BotContext(conn=conn, cfg=cfg, messenger=messenger)


def _suggest(conn, name, times):
    for _ in range(times):
        repo_misc.add_event(conn, "tag_suggestion", data={"tag": name})


def _texts(keyboard):
    return [b.text for row in keyboard for b in row]


def test_slug():
    assert tags.slug("  Bilgi Çıkarımı ") == "bilgi-cikarimi"
    assert tags.slug("IŞIK/İzleme") == "isik-izleme"
    assert len(tags.slug("x" * 90)) == 40 and tags.slug("!!") == ""


async def test_screen_lists_dictionary_and_toggles_by_word(ctx, conn, cfg, messenger):
    await commands.dispatch(ctx, "etiket")
    screen = messenger.sent[-1]
    assert "seçili etiket yok" in screen.text and len(_texts(screen.keyboard)) == len(cfg.tags)
    assert all(len(b.callback_data.encode()) <= 64 for row in screen.keyboard for b in row)
    await commands.dispatch(ctx, "etiket", "docker")              # ad içinde geçen sözcük
    assert tags.focus_tags(conn) == ["dagitim"] and "odağa alındı" in messenger.sent[-1].text
    await commands.dispatch(ctx, "etiket", "#RAG")
    assert tags.focus_tags(conn) == ["rag", "dagitim"]            # sözlük sırası
    await commands.dispatch(ctx, "etiket", "docker")
    assert tags.focus_tags(conn) == ["rag"] and "odaktan çıkarıldı" in messenger.sent[-1].text
    await commands.dispatch(ctx, "etiket", "model")               # yerel-model, acik-model, kapali-model...
    assert "birden çok etikete uyuyor" in messenger.sent[-1].text and tags.focus_tags(conn) == ["rag"]
    await commands.dispatch(ctx, "etiket", "olmayan")
    assert messenger.sent[-1].text == render.tag_unknown("olmayan")
    events = conn.execute("SELECT data FROM events WHERE type='tag_toggle' ORDER BY id").fetchall()
    assert [e[0] for e in events][-1] == '{"tag": "dagitim", "on": false}' and len(events) == 3


async def test_button_toggles_and_redraws_same_message(ctx, conn, messenger):
    await commands.dispatch(ctx, "etiket")
    screen = messenger.sent[-1]
    await callbacks.handle(ctx, "tag:rag", "cb1", screen.message_id)
    assert tags.focus_tags(conn) == ["rag"] and messenger.answers[-1] == ("cb1", "Odağa alındı")
    assert "Odak: #rag" in screen.text and "RAG ✓" in _texts(screen.keyboard) and len(messenger.sent) == 1
    await callbacks.handle(ctx, "tag:rag", "cb2", screen.message_id)
    assert tags.focus_tags(conn) == [] and "RAG" in _texts(screen.keyboard)
    await callbacks.handle(ctx, "tag:yok-boyle", "cb3", screen.message_id)
    assert messenger.answers[-1] == ("cb3", render.button_expired())


async def test_suggestion_appears_after_five_and_can_be_added(ctx, conn, cfg, messenger):
    _suggest(conn, "Bilgi Çıkarımı", 4)
    _suggest(conn, "rag", 9)                                      # sözlükte olan öneri sayılmaz
    assert tags.suggestions(conn, cfg) == []
    await callbacks.handle(ctx, "tagadd:bilgi-cikarimi", "cb0", None)
    assert messenger.answers[-1] == ("cb0", render.button_expired())      # henüz öneri değil, eklenemez
    _suggest(conn, "bilgi çıkarımı", 1)                           # yazımı farklı, aynı anahtar
    assert tags.suggestions(conn, cfg) == [("bilgi-cikarimi", "Bilgi Çıkarımı", 5)]
    await commands.dispatch(ctx, "etiket")
    screen = messenger.sent[-1]
    assert "Bilgi Çıkarımı (5 haberde geçti)" in screen.text
    assert _texts(screen.keyboard)[-1] == "Ekle: Bilgi Çıkarımı"
    await callbacks.handle(ctx, "tagadd:bilgi-cikarimi", "cb1", screen.message_id)
    assert messenger.answers[-1] == ("cb1", "Sözlüğe eklendi: Bilgi Çıkarımı")
    known = {t.key: t.label for t in tags.dictionary(conn, cfg)}
    assert known["bilgi-cikarimi"] == "Bilgi Çıkarımı" and tags.suggestions(conn, cfg) == []
    assert "Önerilen yeni etiketler" not in screen.text and "Bilgi Çıkarımı" in _texts(screen.keyboard)
    assert "- bilgi-cikarimi: Bilgi Çıkarımı" in tags.prompt_lines(tags.dictionary(conn, cfg))
    await callbacks.handle(ctx, "tag:bilgi-cikarimi", "cb2", screen.message_id)   # eklenen etiket odağa alınabilir
    assert tags.focus_tags(conn) == ["bilgi-cikarimi"]
