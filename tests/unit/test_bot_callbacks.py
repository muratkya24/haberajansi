import re

import pytest

from haberajansi.bot import callbacks, keyboards, outbox, render
from haberajansi.bot.context import BotContext
from haberajansi.bot.messenger import FakeMessenger, keyboard_to_json
from haberajansi.db import repo_bulletins, repo_state, repo_stories
from haberajansi.sources.sync import sync_sources
from tests.helpers import add_item, make_ctx


def _story(conn, n, **fields):
    item = add_item(conn, "simonwillison", f"Haber {n}")
    story = repo_stories.create(conn, conn.execute("SELECT * FROM items WHERE id=?", (item,)).fetchone())
    repo_stories.save_triage(conn, story, status="ok", is_tech=fields.get("is_tech", True), relevance=5,
                             category=fields.get("category", "model"), tags=[], title_tr=f"Haber {n}",
                             one_liner_tr="satır", actionable=False, fake=False)
    return story


@pytest.fixture
def sent(conn, cfg, clock, messenger):
    """Gönderilmiş bir bülten: 1 mutlaka oku, 2 göz at, 60 geri kalan, 3 konu dışı."""
    sync_sources(conn, cfg.sources)
    run_ctx = make_ctx(conn, cfg, clock, messenger=messenger)
    must, skim = _story(conn, 1), [_story(conn, 2), _story(conn, 3)]
    rest = [_story(conn, n, category="yazilim" if n % 2 else "yapay_zeka") for n in range(10, 70)]
    off = [_story(conn, n, is_tech=False) for n in range(80, 83)]
    bulletin = run_ctx.bulletin
    repo_bulletins.replace_entries(conn, bulletin.id, {"must": [must], "skim": skim, "rest": rest, "offtopic": off})
    repo_bulletins.replace_messages(conn, bulletin.id, [
        {"section": "must", "body": "bir", "ref_id": must,
         "keyboard": keyboard_to_json(keyboards.must_keyboard(must, "https://e.dev/1"))},
        {"section": "skim", "body": "göz at",
         "keyboard": keyboard_to_json(keyboards.skim_keyboard([(2, skim[0], False), (3, skim[1], False)]))},
        {"section": "closing", "body": "kapanış",
         "keyboard": keyboard_to_json(keyboards.closing_keyboard(bulletin.id, rest=60, offtopic=3))}])
    repo_bulletins.set_stage(conn, bulletin, "sent")
    for row in repo_bulletins.messages(conn, bulletin.id):
        repo_bulletins.mark_message_sent(conn, row["id"], messenger._next_id + row["seq"])
    ids = [r["message_id"] for r in repo_bulletins.messages(conn, bulletin.id)]
    for mid, row in zip(ids, repo_bulletins.messages(conn, bulletin.id)):
        messenger.sent.append(type("M", (), {"message_id": mid, "text": row["body"], "keyboard": None, "reply_to": None})())
    messenger._next_id += 10
    ctx = BotContext(conn=conn, cfg=cfg, messenger=messenger)
    return ctx, bulletin, {"must": must, "skim": skim, "rest": rest, "off": off, "ids": ids}


def _events(conn, kind):
    return conn.execute("SELECT * FROM events WHERE type=? ORDER BY id", (kind,)).fetchall()


async def test_read_toggles_back_on_second_press(sent, conn, messenger):
    ctx, _, s = sent
    must_msg = s["ids"][0]
    await callbacks.handle(ctx, f"r:{s['must']}", "cb1", must_msg)
    assert repo_state.read_ids(conn, [s["must"]]) == {s["must"]}
    kind, message_id, _, keyboard = messenger.edits[-1]
    assert (kind, message_id) == ("keyboard", must_msg) and [b.text for b in keyboard[1]] == ["Okundu ✓", "👍", "👎"]
    await callbacks.handle(ctx, f"r:{s['must']}", "cb2", must_msg)
    assert repo_state.read_ids(conn, [s["must"]]) == set()
    assert [b.text for b in messenger.edits[-1][3][1]] == ["Okudum", "👍", "👎"]
    assert messenger.answers == [("cb1", "Okundu"), ("cb2", "Geri alındı")]
    assert len(_events(conn, "read")) == 1 and len(_events(conn, "unread")) == 1
    await callbacks.handle(ctx, f"r:{s['skim'][1]}", "cb3", s["ids"][1])           # numaralı düğme
    assert [b.text for b in messenger.edits[-1][3][0]] == ["2", "3 ✓"]


async def test_vote_transitions(sent, conn, messenger):
    ctx, _, s = sent
    story, message = s["must"], s["ids"][0]
    seen = []
    for data in (f"v:{story}:1", f"v:{story}:-1", f"v:{story}:-1"):
        await callbacks.handle(ctx, data, "cb", message)
        seen.append((repo_state.votes(conn, [story]).get(story, 0), [b.text for b in messenger.edits[-1][3][1]][1:]))
    assert seen == [(1, ["👍 ✓", "👎"]), (-1, ["👍", "👎 ✓"]), (0, ["👍", "👎"])]
    assert [a[1] for a in messenger.answers] == ["Oy kaydedildi", "Oy kaydedildi", "Geri alındı"]
    assert [(e["ref_id"], e["data"]) for e in _events(conn, "vote")][-1] == (story, '{"vote": 0, "previous": -1}')
    # Olumsuz oy haberi listeden çıkarmaz.
    assert repo_bulletins.entries(conn, sent[1].id)["must"] == [story]


async def test_pages_cover_list_exactly_once(sent, conn, messenger):
    ctx, bulletin, s = sent
    before = len(messenger.sent)
    await callbacks.handle(ctx, f"all:{bulletin.id}:1", "cb1", s["ids"][2])      # kapanıştaki düğme: yeni mesaj
    assert len(messenger.sent) == before + 1
    listing = messenger.sent[-1]
    assert [b.text for b in listing.keyboard[0]] == ["1/3", "Sonraki ▶"]
    texts = [listing.text]
    for page in (2, 3):
        await callbacks.handle(ctx, f"all:{bulletin.id}:{page}", f"cb{page}", listing.message_id)   # sayfa: düzenleme
        texts.append(listing.text)
    assert len(messenger.sent) == before + 1 and [e[0] for e in messenger.edits] == ["text", "text"]
    assert [b.text for b in listing.keyboard[0]] == ["◀ Önceki", "3/3"]
    urls = [u for text in texts for u in re.findall(r'href="([^"]+)"', text)]
    assert [len(re.findall("•", t)) for t in texts] == [25, 25, 10]
    assert len(urls) == len(set(urls)) == 60                                       # hiçbir haber iki sayfada değil
    assert "<b>🤖 Yapay zekâ</b>" in texts[0] and "<b>💻 Yazılım</b>" in texts[2] and "sayfa 2/3" in texts[1]
    assert messenger.answers[-1] == ("cb3", "Sayfa 3/3")
    await callbacks.handle(ctx, f"all:{bulletin.id}:99", "cb", listing.message_id)   # sınır dışı sayfa: son sayfa
    assert "sayfa 3/3" in listing.text
    await callbacks.handle(ctx, f"off:{bulletin.id}:1", "cb", s["ids"][2])
    assert messenger.sent[-1].text.startswith("<b>Konu dışı sayılanlar</b> (3)") and messenger.sent[-1].keyboard is None


async def test_unknown_and_broken_data_do_not_crash(sent, conn, messenger):
    ctx, bulletin, s = sent
    for data in ("", "zzz", "r", "r:abc", "r:999999", "v:1", f"v:{s['must']}:5", "all:1", "all:999:1", "resend:999",
                 "lp:1:2", "💥:1"):
        await callbacks.handle(ctx, data, "cb", s["ids"][0])
    assert [a[1] for a in messenger.answers] == [render.button_expired()] * 12
    assert messenger.edits == [] and conn.execute("SELECT COUNT(*) FROM story_state").fetchone()[0] == 0


class _StaleMessenger(FakeMessenger):
    async def answer_callback(self, callback_id, text=None):
        raise RuntimeError("Query is too old and response timeout expired")

    async def edit_keyboard(self, message_id, keyboard):
        raise RuntimeError("Message to edit not found")


async def test_very_old_press_is_still_processed(sent, conn, cfg):
    _, _, s = sent
    ctx = BotContext(conn=conn, cfg=cfg, messenger=_StaleMessenger())
    await callbacks.handle(ctx, f"r:{s['must']}", "eski", s["ids"][0])
    assert repo_state.read_ids(conn, [s["must"]]) == {s["must"]}


async def test_keyboard_from_telegram_is_preferred(sent, conn, messenger):
    ctx, _, s = sent
    live = keyboards.skim_keyboard([(4, s["skim"][0], False)])                 # kayıtlı klavyeden farklı numara
    messenger.sent.append(type("M", (), {"message_id": 999, "text": "eski", "keyboard": live, "reply_to": None})())
    await callbacks.handle(ctx, f"r:{s['skim'][0]}", "cb", 999, live)
    assert [b.text for b in messenger.edits[-1][3][0]] == ["4 ✓"]


async def test_resend_uses_current_state_and_new_ids(sent, conn, cfg, messenger, clock):
    ctx, bulletin, s = sent
    await callbacks.handle(ctx, f"r:{s['must']}", "cb1", s["ids"][0])
    before = len(messenger.sent)
    await callbacks.handle(ctx, f"resend:{bulletin.id}", "cb2", None)
    again = messenger.sent[before:]
    assert [m.text for m in again] == ["bir", "göz at", "kapanış"] and clock.sleeps == [1.0, 1.0]
    assert [b.text for b in again[0].keyboard[1]] == ["Okundu ✓", "👍", "👎"]
    assert [r["message_id"] for r in repo_bulletins.messages(conn, bulletin.id)] == [m.message_id for m in again]
    assert messenger.answers[-1] == ("cb2", "Yeniden gönderiyorum")
    assert len(_events(conn, "bulletin_resent")) == 1 and len(_events(conn, "bulletin_sent")) == 0
    assert outbox.resend is not None
