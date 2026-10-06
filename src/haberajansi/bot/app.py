"""PTB kurulumu ve işleyicilerin bağlanması. Telegram güncellemesini BotContext'li işleyicilere çevirir."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

from haberajansi import config as config_mod
from haberajansi import log
from haberajansi.bot import commands, guard, render
from haberajansi.bot.context import BotContext
from haberajansi.bot.messenger import Button, Keyboard, PTBMessenger
from haberajansi.config import Config

logger = log.get("bot")

TOKEN_ENV = "TELEGRAM_BOT_TOKEN"
ALLOWED_UPDATES = ["message", "callback_query"]
POLL_TIMEOUT_S = 10


class BotSetupError(Exception):
    """Bot başlatılamadı. İleti Türkçedir ve belirteci içermez."""


class BotOffline(Exception):
    """Açılışta Telegram'a ulaşılamadı; biraz sonra yeniden denenebilir."""


def require_token() -> str:
    token = config_mod.secret(TOKEN_ENV)
    if not token:
        raise BotSetupError(render.token_missing())
    return token


def build_application(token: str, *, base_url: str | None = None) -> Any:
    """HTML biçimi ve kapalı bağlantı önizlemesi varsayılan olan PTB uygulaması."""
    from telegram import LinkPreviewOptions
    from telegram.constants import ParseMode
    from telegram.error import InvalidToken
    from telegram.ext import ApplicationBuilder, Defaults

    builder = ApplicationBuilder().token(token).defaults(Defaults(
        parse_mode=ParseMode.HTML, link_preview_options=LinkPreviewOptions(is_disabled=True)))
    if base_url:
        builder = builder.base_url(base_url)
    try:
        return builder.build()
    except InvalidToken:
        raise BotSetupError(render.token_invalid()) from None


def split_command(text: str) -> tuple[str, str]:
    """"/saat@bot 08:30" → ("saat", "08:30")."""
    head, _, rest = text.strip().partition(" ")
    return head.lstrip("/").split("@")[0].lower(), rest.strip()


class TelegramBot:
    def __init__(self, conn: sqlite3.Connection, cfg: Config, token: str, *, base_url: str | None = None,
                 start_bulletin: Callable[[], bool] | None = None,
                 start_weekly: Callable[[], bool] | None = None) -> None:
        from telegram.ext import CallbackQueryHandler, MessageHandler, filters

        self.conn = conn
        self.cfg = cfg
        self.start_bulletin = start_bulletin
        self.start_weekly = start_weekly
        self.app = build_application(token, base_url=base_url)
        self.app.add_handler(MessageHandler(filters.COMMAND, self._on_command))
        self.app.add_handler(CallbackQueryHandler(self._on_callback))
        self.app.add_handler(MessageHandler(filters.ALL, self._on_message))
        self.app.add_error_handler(self._on_error)

    # --- bağlam ---

    def messenger(self, chat_id: int | None = None) -> PTBMessenger:
        """Verilen sohbete, verilmezse sahibe gönderen Messenger."""
        target = chat_id if chat_id is not None else guard.owner_chat_id(self.conn)
        if target is None:
            raise BotSetupError("Sahip eşleştirilmemiş: önce uv run haberajansi eslestir çalıştır.")
        return PTBMessenger(self.app.bot, target, retry_after_max=self.cfg.settings.telegram.retry_after_max)

    def context(self, chat_id: int, incoming_id: int | None = None) -> BotContext:
        return BotContext(conn=self.conn, cfg=self.cfg, messenger=self.messenger(chat_id),
                          start_bulletin=self.start_bulletin, start_weekly=self.start_weekly, incoming_id=incoming_id)

    # --- yaşam döngüsü ---

    async def start(self) -> None:
        from telegram.error import InvalidToken, NetworkError, TelegramError

        try:
            await self.app.initialize()            # getMe çağırır
        except InvalidToken:
            raise BotSetupError(render.token_invalid()) from None
        except NetworkError as exc:
            raise BotOffline(type(exc).__name__) from None
        try:
            await self.app.bot.set_my_commands(commands.menu())
        except TelegramError as exc:
            logger.warning("komut menüsü kaydedilemedi: %s", type(exc).__name__)
        await self.app.start()
        # Uykudayken basılan düğmeler uyanınca işlenmeli: bekleyen güncellemeler atılmaz.
        await self.app.updater.start_polling(timeout=POLL_TIMEOUT_S, allowed_updates=ALLOWED_UPDATES,
                                             drop_pending_updates=False)

    async def stop(self) -> None:
        if self.app.updater is not None and self.app.updater.running:
            await self.app.updater.stop()
        if self.app.running:
            await self.app.stop()
        await self.app.shutdown()

    # --- işleyiciler ---

    async def _on_command(self, update: Any, context: Any) -> None:
        message, chat = update.effective_message, update.effective_chat
        if message is None or chat is None or not message.text:
            return
        name, args = split_command(message.text)
        ctx = self.context(chat.id, message.message_id)
        if name == "start":
            user = update.effective_user
            await commands.handle_start(ctx, chat.id, (user.full_name if user else None) or "sen")
            return
        if guard.check(self.conn, chat.id, f"/{name}"):
            await commands.dispatch(ctx, name, args)

    async def _on_callback(self, update: Any, context: Any) -> None:
        from haberajansi.bot import callbacks

        query, chat = update.callback_query, update.effective_chat
        if query is None or chat is None or not guard.check(self.conn, chat.id, "düğme"):
            return
        message_id = query.message.message_id if query.message is not None else None
        await callbacks.handle(self.context(chat.id), query.data or "", query.id, message_id,
                               _keyboard_of(query.message))

    async def _on_message(self, update: Any, context: Any) -> None:
        message, chat = update.effective_message, update.effective_chat
        if message is None or chat is None or not guard.check(self.conn, chat.id, "mesaj"):
            return
        ctx = self.context(chat.id, message.message_id)
        if not message.text:
            await ctx.messenger.send(render.text_only())      # fotoğraf, ses, dosya, çıkartma
            return
        from haberajansi.qa import answer

        # Bülten mesajına yanıt o haberin sorusudur; diğer düz metin arşiv sorusudur (docs/05 bölüm 7).
        replied = message.reply_to_message.message_id if message.reply_to_message is not None else None
        await answer.handle_text(ctx, message.text, replied_to=replied, message_id=message.message_id)

    async def _on_error(self, update: Any, context: Any) -> None:
        # Hata metninde istek adresi (belirteç) geçebilir; yalnızca türü yazılır.
        error = context.error
        logger.error("Telegram işleyicisinde hata: %s", type(error).__name__,
                     exc_info=error if not _network(error) else None)
        chat = getattr(update, "effective_chat", None)
        if chat is not None and guard.is_owner(self.conn, chat.id) and not _network(error):
            try:
                await self.messenger(chat.id).send(render.internal_error())
            except Exception:
                logger.warning("hata mesajı gönderilemedi")


def _keyboard_of(message: Any) -> Keyboard | None:
    """Telegram'ın bildirdiği güncel klavye. Tanımadığımız düğme türü varsa None."""
    markup = getattr(message, "reply_markup", None)
    if markup is None:
        return None
    try:
        return [[Button(b.text, callback_data=b.callback_data, url=b.url) for b in row]
                for row in markup.inline_keyboard]
    except ValueError:
        return None


def _network(error: BaseException | None) -> bool:
    from telegram.error import NetworkError
    return isinstance(error, NetworkError)
