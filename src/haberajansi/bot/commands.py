"""Komutlar (docs/05 bölüm 6). İşleyiciler yalnızca BotContext tanır."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from haberajansi import log, prefs
from haberajansi.bot import guard, pairing, render
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_misc

logger = log.get("bot")

Handler = Callable[[BotContext, str], Awaitable[None]]


@dataclass(frozen=True)
class Command:
    name: str
    description: str          # botun menüsünde ve /yardim çıktısında görünür
    handler: Handler


COMMANDS: dict[str, Command] = {}


def command(name: str, description: str) -> Callable[[Handler], Handler]:
    def register(handler: Handler) -> Handler:
        COMMANDS[name] = Command(name, description, handler)
        return handler
    return register


def menu() -> list[tuple[str, str]]:
    """setMyCommands için (ad, açıklama) listesi, kayıt sırasıyla."""
    return [(c.name, c.description) for c in COMMANDS.values()]


async def dispatch(ctx: BotContext, name: str, args: str = "") -> None:
    """Sahibin yazdığı komutu çalıştırır. Sahiplik denetimini çağıran yapar."""
    entry = COMMANDS.get(name)
    if entry is None:
        await ctx.messenger.send(render.unknown_command())
        return
    repo_misc.add_event(ctx.conn, "command", data={"name": name})
    await entry.handler(ctx, args.strip())


async def handle_start(ctx: BotContext, chat_id: int, name: str) -> None:
    """/start: eşleştirme, sahibe karşılama, başkasına sessizlik. ctx.messenger yazan sohbete gönderir."""
    owner = guard.owner_chat_id(ctx.conn)
    if owner is None:
        if pairing.try_pair(ctx.conn, chat_id, name):
            await ctx.messenger.send(render.welcome_paired(name, prefs.bulletin_time(ctx.conn, ctx.cfg)))
        else:
            await ctx.messenger.send(render.pair_first())
        return
    if owner != chat_id:
        guard.check(ctx.conn, chat_id, "/start")
        return
    await dispatch(ctx, "start")


@command("start", "Karşılama ve kısa özet")
async def _start(ctx: BotContext, args: str) -> None:
    await ctx.messenger.send(render.welcome_back(prefs.bulletin_time(ctx.conn, ctx.cfg),
                                                 paused=prefs.is_paused(ctx.conn)))
