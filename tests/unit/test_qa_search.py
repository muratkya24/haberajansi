"""Arama dizini ve /ara (adım 13.1)."""
import pytest

from haberajansi import cli
from haberajansi.bot import commands, outbox
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.qa import index, search
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx


def story(conn, title, *, title_tr=None, one_liner="", text=None, source="simonwillison", brief=None, url=None):
    item = add_item(conn, source, title, url, text=text)
    sid = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone())
    repo_stories.save_triage(conn, sid, status="ok", is_tech=True, relevance=6, category="model", tags=["rag"],
                             title_tr=title_tr or title, one_liner_tr=one_liner, actionable=False, fake=False)
    if brief:
        repo_stories.save_brief(conn, sid, brief, "ok")
    return sid


def send(conn, cfg, clock, sections):
    """Haberleri gerçek bir bültende gönderilmiş sayar (dizine bu anda girerler)."""
    ctx = make_ctx(conn, cfg, clock)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, sections)
    outbox.finish(conn, ctx.bulletin)
    return ctx.bulletin


@pytest.fixture
def archive(conn, cfg, clock, messenger):
    sync_sources(conn, cfg.sources)
    long_text = "Giriş paragrafı. " * 120 + "Bu bölümde yerel modeller için kuantalama ayarları anlatılıyor. " + "Kapanış. " * 120
    ids = {
        "zeka": story(conn, "Artificial intelligence index", title_tr="Yapay zekâ endeksi yayımlandı",
                      one_liner="Endeks bu yıl ajanlara ayrı bölüm ayırdı.", url="https://ornek.dev/zeka"),
        "title": story(conn, "Ollama 1.0 released", title_tr="Ollama 1.0 çıktı", one_liner="Yerel çalıştırma kolaylaştı."),
        "body": story(conn, "Weekly notes", title_tr="Haftalık notlar", one_liner="Karışık notlar.",
                      text="Bu hafta Ollama ile üç deneme yaptım. " * 60),
        "brief": story(conn, "A tool", title_tr="Bir araç", brief={"ne_cikti": "Kuyruklama için yeni bir zamanlayıcı çıktı.",
                                                                    "neden_onemli": "Toplu işlerde işine yarar.", "minutes": 4}),
        "deep": story(conn, "Long read", title_tr="Uzun yazı", text=long_text, source="openai-news"),
        "offtopic": story(conn, "Football results", title_tr="Maç sonuçları", one_liner="Konu dışı bir haber."),
    }
    unsent = story(conn, "Ollama draft", title_tr="Ollama taslağı (gönderilmedi)")
    send(conn, cfg, clock, {"must": [ids["zeka"], ids["title"]], "skim": [ids["body"], ids["brief"]],
                            "rest": [ids["deep"]], "offtopic": [ids["offtopic"]]})
    ids["unsent"] = unsent
    return ids


def found(conn, query, limit=10):
    return [hit.story_id for hit in search.search(conn, query, limit)]


def test_diacritics_are_ignored(archive, conn):
    assert found(conn, "zeka") == [archive["zeka"]] == found(conn, "ZEKÂ")
    assert found(conn, "kuantalama") == [archive["deep"]] and found(conn, "kuyruklama") == [archive["brief"]]
    hit = search.search(conn, "zekâ")[0]
    assert (hit.title, hit.url, hit.source) == ("Yapay zekâ endeksi yayımlandı", "https://ornek.dev/zeka", "Simon Willison")
    assert hit.date.strftime("%Y-%m-%d") == "2026-10-05" and hit.one_liner.startswith("Endeks bu yıl")
    assert "kuantalama ayarları" in search.search(conn, "kuantalama")[0].snippet


def test_title_match_ranks_above_body_match(archive, conn):
    assert found(conn, "ollama") == [archive["title"], archive["body"]]           # başlıkta geçen üstte, gönderilmeyen yok
    assert found(conn, "ollama deneme") == [archive["body"], archive["title"]]    # iki sözcüğü de içeren önce
    assert found(conn, "ollama", limit=1) == [archive["title"]]
    # Ek almış sözcük kökten bulunur; soru sözcükleri eşleşmeyi bozmaz; konu dışı haber de arşivdedir.
    assert found(conn, "model") == [archive["deep"]] and found(conn, "Ollama'da ne var?") == found(conn, "ollama")
    assert found(conn, "maç") == [archive["offtopic"]]


def test_hostile_queries_do_not_crash(archive, conn):
    for query in ('"', '""', 'ollama"', '"ollama', "*", "ollama*", "-ollama", "ollama -notlar", "ol-la-ma", "NEAR(a b)",
                  "title:ollama", "ollama AND", "OR", "(", "ollama)", "a^2", "col:* {x}", "'; DROP TABLE stories;--",
                  "  ", "?!.,", "ve ile bir"):
        search.search(conn, query)
    assert found(conn, 'ollama"') == found(conn, "ollama*") == found(conn, "-ollama") == found(conn, "ollama")
    assert found(conn, "title:ollama")[0] == archive["title"] and found(conn, '"') == [] and found(conn, "?!") == []
    assert search.match_expression('ollama "1.0" -x*') == '"ollama"* "1" "0" "x"'
    assert search.match_expression("rag nedir", any_word=True) == '"rag"*' and search.match_expression("   ") is None
    assert conn.execute("SELECT COUNT(*) FROM stories").fetchone()[0] == 7


def test_index_follows_changes_and_rebuild(archive, conn, cfg, clock, project, capsys):
    assert not index.indexed(conn, archive["unsent"]) and conn.execute("SELECT COUNT(*) FROM stories_fts").fetchone()[0] == 6
    # Özet değişince dizin güncellenir; birleşen haberin satırı kalan habere geçer.
    repo_stories.save_brief(conn, archive["title"], {"ne_cikti": "Sürüm notlarında vektör araması da var."}, "ok")
    assert found(conn, "vektör") == []
    index.update(conn, archive["title"])
    assert found(conn, "vektör") == [archive["title"]]
    repo_stories.merge(conn, archive["title"], archive["body"])
    assert found(conn, "deneme") == [archive["title"]] and not index.indexed(conn, archive["body"])
    conn.execute("DELETE FROM stories_fts")
    assert found(conn, "ollama") == []
    conn.close()
    assert cli.main(["db", "fts-yenile"]) == 0
    assert "Arama dizini yeniden kuruldu: 5 haber." in capsys.readouterr().out


async def test_search_command(archive, conn, cfg, messenger):
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    await commands.dispatch(ctx, "ara", "ollama")
    assert messenger.sent[-1].text == (
        '<b>Arşivde "ollama"</b> (2 sonuç)\n'
        f'1. <a href="{search.search(conn, "ollama")[0].url}">Ollama 1.0 çıktı</a> <i>Simon Willison · 5 Ekim</i>\n'
        "   Yerel çalıştırma kolaylaştı.\n"
        f'2. <a href="{search.search(conn, "ollama")[1].url}">Haftalık notlar</a> <i>Simon Willison · 5 Ekim</i>\n'
        "   Karışık notlar.")
    await commands.dispatch(ctx, "ara", "<b>yok</b>")
    assert messenger.sent[-1].text == 'Arşivde "&lt;b&gt;yok&lt;/b&gt;" için sonuç bulamadım.'
    await commands.dispatch(ctx, "ara")
    assert messenger.sent[-1].text.startswith("Kullanım: /ara &lt;kelime&gt;")
