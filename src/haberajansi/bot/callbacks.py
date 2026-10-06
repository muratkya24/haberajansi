"""Düğme basışları (docs/05 bölüm 5). Veri biçimi: "<önek>:<değişkenler>"."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from haberajansi import log
from haberajansi.bot import keyboards, outbox, render
from haberajansi.bot.context import BotContext
from haberajansi.bot.messenger import Keyboard, keyboard_from_json
from haberajansi.db import repo_bulletins, repo_state
from haberajansi.personalization import feedback, tags

logger = log.get("bot")


@dataclass
class Press:
    """Tek bir düğme basışı."""
    ctx: BotContext
    callback_id: str
    message_id: int | None            # düğmenin durduğu mesaj
    keyboard: Keyboard | None = None  # o mesajın şu anki klavyesi (Telegram bildirirse)
    answered: bool = False

    async def answer(self, text: str | None = None) -> None:
        """Bildirim yanıtı; en çok bir kez. Çok eski basışa yanıt verilemezse basış yine işlenmiş sayılır."""
        if self.answered:
            return
        self.answered = True
        try:
            await self.ctx.messenger.answer_callback(self.callback_id, text)
        except Exception as exc:
            logger.info("düğme yanıtı gönderilemedi: %s", type(exc).__name__)


# İşleyici: (basış, değişkenler) → bildirim metni.
Handler = Callable[[Press, list[str]], Awaitable[str | None]]
HANDLERS: dict[str, Handler] = {}


def callback(prefix: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        HANDLERS[prefix] = handler
        return handler
    return register


async def handle(ctx: BotContext, data: str, callback_id: str, message_id: int | None,
                 keyboard: Keyboard | None = None) -> None:
    """Basışı işler ve kısa bildirimle yanıtlar. Bilinmeyen ya da bozuk veri çökertmez."""
    press = Press(ctx, callback_id, message_id, keyboard)
    prefix, *args = data.split(":")
    handler = HANDLERS.get(prefix)
    notice: str | None = render.button_expired()
    if handler is not None:
        try:
            notice = await handler(press, args)
        except (ValueError, IndexError, LookupError):
            logger.info("geçersiz düğme verisi: %r", data[:64])
        except Exception:
            logger.exception("düğme işlenemedi: %r", data[:64])
            notice = render.button_failed()
    await press.answer(notice)


def _current_keyboard(press: Press) -> Keyboard | None:
    """Basılan mesajın klavyesi: Telegram bildirdiyse o, yoksa gönderim kuyruğundaki kayıt."""
    if press.keyboard:
        return press.keyboard
    if press.message_id is None:
        return None
    row = repo_bulletins.message_by_telegram_id(press.ctx.conn, press.message_id)
    return keyboard_from_json(row["keyboard"]) if row else None


def current_state(ctx: BotContext, keyboard: Keyboard | None) -> Keyboard | None:
    """Klavyeyi veritabanındaki güncel okundu, oy ve izlendi durumuyla yeniden çizer."""
    if not keyboard:
        return keyboard
    from haberajansi.weekly import learning_path

    stories: set[int] = set()
    items: set[int] = set()
    steps: dict[int, list[int]] = {}
    for row in keyboard:
        for button in row:
            prefix, *args = (button.callback_data or "").split(":")
            if prefix in ("r", "v") and args and args[0].isdigit():
                stories.add(int(args[0]))
            elif prefix == "w" and args and args[0].isdigit():
                items.add(int(args[0]))
            elif prefix == "lp" and args and args[0].isdigit() and int(args[0]) not in steps:
                path = learning_path.get(ctx.conn, int(args[0]))
                steps[int(args[0])] = learning_path.payload_of(path).get("done", []) if path else []
    return keyboards.restate(keyboard, read=repo_state.read_ids(ctx.conn, stories),
                             votes=repo_state.votes(ctx.conn, stories), watched=repo_state.watched_ids(ctx.conn, items),
                             steps=steps)


async def redraw(press: Press) -> None:
    """Basılan mesajın klavyesini güncel durumla yeniden çizer. Çizilemezse basış yine geçerlidir."""
    keyboard = _current_keyboard(press)
    if not keyboard or press.message_id is None:
        return
    try:
        await press.ctx.messenger.edit_keyboard(press.message_id, current_state(press.ctx, keyboard))
    except Exception as exc:
        logger.info("klavye yeniden çizilemedi: %s", type(exc).__name__)


@callback("r")
async def _read(press: Press, args: list[str]) -> str:
    read = repo_state.toggle_read(press.ctx.conn, int(args[0]))
    await redraw(press)
    return render.notice_read(read)


@callback("v")
async def _vote(press: Press, args: list[str]) -> str:
    story_id = int(args[0])
    previous, new = repo_state.set_vote(press.ctx.conn, story_id, int(args[1]))
    feedback.apply_vote(press.ctx.conn, press.ctx.cfg, story_id, previous, new)
    await redraw(press)
    return render.notice_vote(new)


@callback("w")
async def _watched(press: Press, args: list[str]) -> str:
    from haberajansi.pipeline import video

    watched = video.toggle_watched(press.ctx.conn, int(args[0]))
    await redraw(press)
    return render.notice_watched(watched)


async def _show_list(press: Press, kind: str, args: list[str]) -> str:
    from haberajansi.pipeline import compose

    ctx = press.ctx
    bulletin_id, page = int(args[0]), int(args[1])
    if repo_bulletins.get(ctx.conn, bulletin_id) is None:
        raise LookupError(f"bülten yok: {bulletin_id}")
    sections = repo_bulletins.entries(ctx.conn, bulletin_id)
    ids = compose.remaining_ids(sections) if kind == "all" else sections.get("offtopic", [])
    views = compose.story_views(ctx.conn, ids)
    pages = render.list_pages(compose.grouped(views), ctx.cfg.settings.bulletin.rest_page_size)
    if not pages:
        return render.list_empty(kind)
    page = min(max(page, 1), len(pages))
    text = render.list_message(kind, len(views), pages[page - 1], page, len(pages))
    keyboard = keyboards.pager_keyboard(kind, bulletin_id, page, len(pages))
    # Bülten mesajındaki düğme yeni bir liste mesajı açar; listenin kendi düğmeleri o mesajı düzenler.
    opener = press.message_id is None or repo_bulletins.message_by_telegram_id(ctx.conn, press.message_id) is not None
    if opener:
        await ctx.messenger.send(text, keyboard)
    else:
        await ctx.messenger.edit_text(press.message_id, text, keyboard)
    return render.notice_page(page, len(pages))


@callback("all")
async def _all(press: Press, args: list[str]) -> str:
    return await _show_list(press, "all", args)


@callback("off")
async def _offtopic(press: Press, args: list[str]) -> str:
    return await _show_list(press, "off", args)


@callback("t")
async def _try(press: Press, args: list[str]) -> str:
    """Yaptım / Geç: durum yazılır, klavye kaldırılır ve sonuç mesajın altına eklenir."""
    from haberajansi.pipeline import tryit

    ctx = press.ctx
    if args[1] not in tryit.STATUS_BY_CODE:
        raise ValueError(args[1])
    task, done = tryit.decide(ctx.conn, int(args[0]), args[1])
    text = f"{render.try_message(tryit.view(ctx.conn, task))}\n\n{render.try_result(done)}"
    if task["bulletin_id"] is not None:
        repo_bulletins.update_message(ctx.conn, task["bulletin_id"], "try", task["id"], body=text, keyboard=None)
    if press.message_id is not None:
        try:
            await ctx.messenger.edit_text(press.message_id, text, None)
        except Exception as exc:
            logger.info("görev mesajı düzenlenemedi: %s", type(exc).__name__)
    return render.notice_try(done)


@callback("lp")
async def _learning_step(press: Press, args: list[str]) -> str:
    """Öğrenme yolu adımını aç-kapa yapar. Kapanmış yolun düğmesi geçersizdir."""
    from haberajansi.weekly import learning_path

    _, done = learning_path.toggle_step(press.ctx.conn, int(args[0]), int(args[1]))
    await redraw(press)
    return render.notice_step(done)


async def _close(press: Press, text: str) -> None:
    """Karar düğmesinden sonra: klavye kalkar, sonuç mesajın altına yazılır; yeniden gönderim de böyle gider."""
    if press.message_id is None:
        return
    repo_bulletins.close_message(press.ctx.conn, press.message_id, text)
    try:
        await press.ctx.messenger.edit_text(press.message_id, text, None)
    except Exception as exc:
        logger.info("karar mesajı düzenlenemedi: %s", type(exc).__name__)


@callback("c")
async def _candidate(press: Press, args: list[str]) -> str:
    """Ekle / Geç / Bir daha sorma (docs/01 Ö10). Kaynak yalnızca bu düğmeyle, kullanıcı onayıyla eklenir."""
    from haberajansi.weekly import discovery

    ctx = press.ctx
    row, result = discovery.decide_candidate(ctx.conn, ctx.cfg, int(args[0]), args[1])
    view = discovery.candidate_view(row)
    await _close(press, f"{render.candidate_message(**view)}\n\n{result}")
    return render.notice_decided()


@callback("s")
async def _source(press: Press, args: list[str]) -> str:
    """Kalıcı yap / Çıkar (deneme) ve Duraklat / Kalsın (sessiz kaynak)."""
    from haberajansi.weekly import discovery

    ctx = press.ctx
    source, result = discovery.decide_source(ctx.conn, ctx.cfg, int(args[0]), args[1])
    stored = repo_bulletins.message_by_telegram_id(ctx.conn, press.message_id) if press.message_id is not None else None
    body = stored["body"] if stored else f"<b>{render.esc(source.name)}</b>"
    await _close(press, f"{body}\n\n{result}")
    return render.notice_decided()


async def _redraw_tags(press: Press) -> None:
    from haberajansi.bot import commands

    if press.message_id is None:
        return
    try:
        await press.ctx.messenger.edit_text(press.message_id, *commands.tags_view(press.ctx))
    except Exception as exc:
        logger.info("etiket ekranı yeniden çizilemedi: %s", type(exc).__name__)


@callback("tag")
async def _tag(press: Press, args: list[str]) -> str:
    on = tags.toggle_focus(press.ctx.conn, press.ctx.cfg, args[0])
    await _redraw_tags(press)
    return render.notice_tag(on)


@callback("tagadd")
async def _tag_add(press: Press, args: list[str]) -> str:
    added = tags.add_suggested(press.ctx.conn, press.ctx.cfg, args[0])
    await _redraw_tags(press)
    return render.notice_tag_added(added.label)


@callback("resend")
async def _resend(press: Press, args: list[str]) -> str | None:
    ctx = press.ctx
    bulletin = repo_bulletins.get(ctx.conn, int(args[0]))
    if bulletin is None or bulletin.dry_run or bulletin.stage != "sent":
        raise LookupError("gönderilmiş bülten yok")
    await press.answer(render.notice_resending())       # gönderim uzun sürer, bildirim önce gider
    sent = await outbox.resend(ctx.conn, ctx.cfg, bulletin, ctx.messenger,
                               restate=lambda keyboard: current_state(ctx, keyboard))
    logger.info("bülten %s yeniden gönderildi (%s mesaj)", bulletin.id, sent)
    return None
