import hashlib

import pytest

from haberajansi.bot import callbacks, render
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_stories
from haberajansi.llm.base import LLMError
from haberajansi.pipeline import brief, cluster, compose, tryit
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx, story_of

FULL = "Kurulum için ollama pull komutu kullanılır. " * 40
NOT_SUITABLE = {"uygun": False, "baslik": None, "sure_dk": None, "gereksinimler": None, "adimlar": None,
                "beklenen_sonuc": None, "ogrenilen": None}


@pytest.fixture
def ctx(conn, cfg, clock, fake_llm):
    sync_sources(conn, cfg.sources)
    return make_ctx(conn, cfg, clock)


def add_story(ctx, n, *, score, actionable=True, category="arac"):
    item = add_item(ctx.conn, "simonwillison", hashlib.sha1(f"b{n}".encode()).hexdigest(), text=FULL)
    cluster.attach_items(ctx)
    story = story_of(ctx.conn, item)
    repo_stories.save_triage(ctx.conn, story, status="ok", is_tech=True, relevance=8, category=category, tags=[],
                             title_tr=f"Haber {n}", one_liner_tr="Tek cümle.", actionable=actionable, fake=False)
    repo_stories.save_score(ctx.conn, story, 0, score, {})
    return story


def _tasks(conn):
    return conn.execute("SELECT * FROM try_tasks ORDER BY id").fetchall()


async def test_candidate_follows_the_rule(ctx, conn, fake_llm):
    not_actionable = add_story(ctx, 1, score=15, actionable=False)
    wrong_category = add_story(ctx, 2, score=14, category="sektor")
    lower = add_story(ctx, 3, score=9, category="model")
    best = add_story(ctx, 4, score=12, category="uygulama")
    in_rest = add_story(ctx, 5, score=20)
    assert tryit.pick_candidate(conn, [not_actionable, wrong_category, lower, best])["id"] == best
    assert tryit.pick_candidate(conn, [not_actionable, wrong_category]) is None
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": [not_actionable, wrong_category],
                                                           "skim": [lower, best], "rest": [in_rest]})
    task_id = await tryit.make_task(ctx)
    task = _tasks(conn)[0]
    assert (task["id"], task["story_id"], task["bulletin_id"], task["status"]) == (task_id, best, ctx.bulletin.id, "offered")
    call = fake_llm.calls_for("try")[0]
    assert "ollama pull" in call.variables["metin"] and "MacBook Air" in call.variables["profil"]
    assert await tryit.make_task(ctx) == task_id and len(fake_llm.calls_for("try")) == 1     # günde en çok bir görev


async def test_no_candidate_means_no_call(ctx, conn, fake_llm):
    story = add_story(ctx, 1, score=10, actionable=False)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": [story]})
    assert await tryit.make_task(ctx) is None and fake_llm.calls_for("try") == [] and _tasks(conn) == []


async def test_unsuitable_or_failed_gives_no_message(ctx, conn, cfg, fake_llm):
    story = add_story(ctx, 1, score=10)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": [story]})
    for _ in range(3):
        fake_llm.script("try", LLMError("yanıt yok"))
    await brief.step_enrich(ctx)
    assert _tasks(conn) == [] and repo_stories.get(conn, story)["brief_status"] == "ok"    # diğer işler sürer
    fake_llm.script("try", NOT_SUITABLE)
    await brief.step_enrich(ctx)
    assert _tasks(conn) == []
    assert "try" not in [m["section"] for m in compose.build_messages(conn, cfg, ctx.bulletin)]
    await brief.step_enrich(ctx)                                   # "uygun değil" yanıtı o gün yeniden sorulmaz
    assert len(fake_llm.calls_for("try")) == 4 and _tasks(conn) == []


async def test_message_and_decision_buttons(ctx, conn, cfg, fake_llm, messenger):
    story = add_story(ctx, 1, score=10)
    release = add_item(conn, "ollama-releases", "Ollama 0.14.2", kind="release")
    cluster.attach_items(ctx)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"must": [story], "tools": [story_of(conn, release)]})
    fake_llm.script("try", {"uygun": True, "baslik": "Modeli çalıştır", "sure_dk": 15, "gereksinimler": ["Ollama"],
                            "adimlar": [{"metin": "Modeli indir.", "kod": "ollama pull x"}],
                            "beklenen_sonuc": "Model yanıt verir.", "ogrenilen": "Yerel model çalıştırma."})
    await brief.step_enrich(ctx)
    messages = compose.build_messages(conn, cfg, ctx.bulletin)
    assert [m["section"] for m in messages] == ["header", "must", "try", "tools"]
    task = _tasks(conn)[0]
    message = messages[2]
    assert message["ref_id"] == task["id"] and f"t:{task['id']}:d" in message["keyboard"]
    assert "🧪 <b>BUNU DENE</b> · <i>15 dk</i>" in message["body"] and "<code>ollama pull x</code>" in message["body"]
    assert "İlgili haber: Haber 1" in message["body"] and render.TRY_WARNING in message["body"]
    repo_bulletins.replace_messages(conn, ctx.bulletin.id, messages)
    bot = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    sent = await messenger.send(message["body"], None)
    await callbacks.handle(bot, f"t:{task['id']}:x", "cb0", sent)                 # bozuk karar kodu
    assert messenger.answers[-1] == ("cb0", render.button_expired()) and _tasks(conn)[0]["status"] == "offered"
    await callbacks.handle(bot, f"t:{task['id']}:d", "cb1", sent)
    done = _tasks(conn)[0]
    assert done["status"] == "done" and done["decided_at"] and messenger.answers[-1] == ("cb1", "Yapıldı olarak işaretlendi")
    kind, message_id, text, keyboard = messenger.edits[-1]
    assert (kind, message_id, keyboard) == ("text", sent, None) and text.endswith("<i>Yapıldı olarak işaretlendi.</i>")
    assert text.startswith(message["body"])
    assert conn.execute("SELECT COUNT(*) FROM events WHERE type='try_done' AND ref_id=?", (task["id"],)).fetchone()[0] == 1
    stored = [m for m in repo_bulletins.messages(conn, ctx.bulletin.id) if m["section"] == "try"][0]
    assert stored["keyboard"] is None and stored["body"] == text                    # yeniden gönderim de düğmesiz
    await callbacks.handle(bot, f"t:{task['id']}:s", "cb2", sent)                 # karar verilmiş görev değişmez
    assert messenger.answers[-1] == ("cb2", render.button_expired()) and _tasks(conn)[0]["status"] == "done"


async def test_skip_button(ctx, conn, cfg, fake_llm, messenger):
    story = add_story(ctx, 1, score=10)
    repo_bulletins.replace_entries(conn, ctx.bulletin.id, {"skim": [story]})
    task_id = await tryit.make_task(ctx)
    bot = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    sent = await messenger.send("görev", None)
    await callbacks.handle(bot, f"t:{task_id}:s", "cb", sent)
    assert _tasks(conn)[0]["status"] == "skipped" and messenger.sent[-1].text.endswith("<i>Geçildi.</i>")
    assert messenger.sent[-1].keyboard is None
    assert conn.execute("SELECT COUNT(*) FROM events WHERE type='try_skipped'").fetchone()[0] == 1
