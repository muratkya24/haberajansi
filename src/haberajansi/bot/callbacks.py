"""Düğme basışları (docs/05 bölüm 5). Veri biçimi: "<önek>:<değişkenler>"."""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from haberajansi import log
from haberajansi.bot import render
from haberajansi.bot.context import BotContext

logger = log.get("bot")

# İşleyici: (bağlam, değişkenler, basılan mesajın kimliği) → bildirim metni.
Handler = Callable[[BotContext, list[str], int | None], Awaitable[str | None]]
HANDLERS: dict[str, Handler] = {}


def callback(prefix: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        HANDLERS[prefix] = handler
        return handler
    return register


async def handle(ctx: BotContext, data: str, callback_id: str, message_id: int | None) -> None:
    """Basışı işler ve kısa bildirimle yanıtlar. Bilinmeyen ya da bozuk veri çökertmez."""
    prefix, *args = data.split(":")
    handler = HANDLERS.get(prefix)
    notice: str | None = render.button_expired()
    if handler is not None:
        try:
            notice = await handler(ctx, args, message_id)
        except (ValueError, IndexError, LookupError):
            logger.info("geçersiz düğme verisi: %r", data[:64])
        except Exception:
            logger.exception("düğme işlenemedi: %r", data[:64])
            notice = render.button_failed()
    try:
        await ctx.messenger.answer_callback(callback_id, notice)
    except Exception:
        # Çok eski basışa yanıt verilemeyebilir; basış yine işlendi.
        logger.info("düğme yanıtı gönderilemedi")
