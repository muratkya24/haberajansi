"""Komutlar (docs/05 bölüm 6). İşleyiciler yalnızca BotContext tanır."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from haberajansi import __version__, log, prefs, timeutil
from haberajansi.bot import guard, keyboards, pairing, render
from haberajansi.bot.context import BotContext
from haberajansi.db import repo_bulletins, repo_misc, repo_state
from haberajansi.llm import health, usage
from haberajansi.personalization import profile, tags
from haberajansi.pipeline import run as pipeline_run
from haberajansi.sources import health as source_health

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


@command("yardim", "Komut listesi")
async def _help(ctx: BotContext, args: str) -> None:
    await ctx.messenger.send(render.help_text(menu()))


def _todays_bulletin(ctx: BotContext) -> repo_bulletins.Bulletin | None:
    return repo_bulletins.find(ctx.conn, "daily", timeutil.local_date().isoformat(), dry_run=False)


def _local(text: str | None):
    moment = timeutil.parse_iso(text)
    return timeutil.to_local(moment) if moment else None


@command("bugun", "Bugünün durumu: bülten, okunanlar, seri")
async def _today(ctx: BotContext, args: str) -> None:
    conn = ctx.conn
    bulletin = _todays_bulletin(ctx)
    state = "pending"
    must = skim = video = task = None
    if bulletin is not None:
        state = ("sent" if bulletin.stage == "sent" else "failed" if bulletin.stage == repo_bulletins.FAILED
                 else "running" if pipeline_run.is_running() else "pending")
    if bulletin is not None and bulletin.stage == "sent":
        from haberajansi.weekly import karne

        progress = karne.bulletin_progress(conn, bulletin.id)
        must, skim, video, task = progress["must"], progress["skim"], progress["video"], progress["task"]
    await ctx.messenger.send(render.today_status(
        timeutil.local_now(), bulletin_time=prefs.bulletin_time(conn, ctx.cfg), is_paused=prefs.is_paused(conn),
        state=state, sent_at=_local(bulletin.sent_at) if bulletin else None, must=must, skim=skim, video=video,
        task=task, streak=repo_state.read_streak(conn)))


@command("bulten", "Bülteni şimdi hazırla")
async def _bulletin(ctx: BotContext, args: str) -> None:
    if pipeline_run.is_running():
        await ctx.messenger.send(render.bulletin_busy())
        return
    bulletin = _todays_bulletin(ctx)
    if bulletin is not None and bulletin.stage == "sent":
        await ctx.messenger.send(render.bulletin_already_sent(_local(bulletin.sent_at)),
                                 keyboards.resend_keyboard(bulletin.id))
        return
    if ctx.start_bulletin is None:
        await ctx.messenger.send(render.bulletin_unavailable())
        return
    await ctx.messenger.send(render.bulletin_preparing() if ctx.start_bulletin() else render.bulletin_busy())


@command("hafta", "Haftalık raporu şimdi hazırla")
async def _weekly(ctx: BotContext, args: str) -> None:
    from haberajansi.weekly import run as weekly_run

    if pipeline_run.is_running():
        await ctx.messenger.send(render.bulletin_busy())
        return
    existing = weekly_run.plan(ctx.conn, ctx.cfg).existing
    if existing is not None and existing.stage == "sent":
        await ctx.messenger.send(render.weekly_already_sent(_local(existing.sent_at)),
                                 keyboards.resend_keyboard(existing.id))
        return
    if ctx.start_weekly is None:
        await ctx.messenger.send(render.bulletin_unavailable())
        return
    await ctx.messenger.send(render.weekly_preparing() if ctx.start_weekly() else render.bulletin_busy())


@command("kaynaklar", "Kaynak listesi: ana kaynaklar ve yeni çıkanlar")
async def _sources(ctx: BotContext, args: str) -> None:
    from haberajansi.weekly import discovery

    await ctx.messenger.send(render.sources_screen(**discovery.sources_overview(ctx.conn, ctx.cfg)))


@command("kaynak_ekle", "Kaynak ekle: /kaynak_ekle <adres> (site, akış, YouTube, Reddit, GitHub)")
async def _source_add(ctx: BotContext, args: str) -> None:
    from haberajansi.sources import autodiscover
    from haberajansi.sources.http import HttpClient, HttpError
    from haberajansi.weekly import discovery

    if not args:
        await ctx.messenger.send(render.source_add_usage())
        return
    http = ctx.http or HttpClient(ctx.cfg.settings.fetch)
    try:
        resolved = await autodiscover.resolve(http, args.split()[0])
    except autodiscover.NoFeed as exc:
        await ctx.messenger.send(render.source_add_failed(str(exc)))
        return
    except HttpError as exc:
        await ctx.messenger.send(render.source_add_offline(exc.reason))
        return
    finally:
        if ctx.http is None:
            await http.aclose()
    source, outcome = discovery.add_by_address(ctx.conn, ctx.cfg, resolved)
    repo_misc.add_event(ctx.conn, "source_decision", ref_type="source", ref_id=source.id, data={"decision": outcome})
    await ctx.messenger.send(render.source_add_result(
        source.name, source.kind, outcome, trial_days=ctx.cfg.settings.discovery.trial_days,
        release=bool(source.options.get("release"))))


@command("ogren", "Güncel öğrenme yolu ve adım durumu")
async def _learn(ctx: BotContext, args: str) -> None:
    from haberajansi.weekly import learning_path

    row = learning_path.active(ctx.conn)
    if row is None:
        await ctx.messenger.send(render.learning_none())
        return
    await ctx.messenger.send(*learning_path.screen(ctx.conn, row))


@command("modeller", "Son model durumu: yeni modeller, fiyat değişiklikleri")
async def _models(ctx: BotContext, args: str) -> None:
    from haberajansi.weekly import models_status

    text = models_status.status_text(ctx.conn, ctx.cfg.settings.models_status)
    await ctx.messenger.send(text or render.models_unavailable())


@command("saat", "Bülten saati: /saat 08:30 · haftalık rapor: /saat hafta pazar 10:00")
async def _time(ctx: BotContext, args: str) -> None:
    if not args:
        await ctx.messenger.send(render.time_usage(prefs.bulletin_time(ctx.conn, ctx.cfg),
                                                   prefs.weekly_day(ctx.conn, ctx.cfg),
                                                   prefs.weekly_time(ctx.conn, ctx.cfg)))
        return
    words = args.split()
    if words[0].lower() in ("hafta", "haftalik", "haftalık"):
        # /saat hafta pazar 10:00: haftalık raporun günü ve saati.
        day = timeutil.parse_weekday_tr(words[1]) if len(words) == 3 else None
        when = timeutil.parse_hhmm(words[2]) if len(words) == 3 else None
        if day is None or when is None:
            await ctx.messenger.send(render.weekly_time_invalid())
            return
        value = f"{when[0]:02d}:{when[1]:02d}"
        prefs.set_weekly_schedule(ctx.conn, day, value)
        await ctx.messenger.send(render.weekly_time_changed(day, value))
        return
    parsed = timeutil.parse_hhmm(args)
    if parsed is None:
        await ctx.messenger.send(render.time_invalid())
        return
    value = f"{parsed[0]:02d}:{parsed[1]:02d}"
    prefs.set_bulletin_time(ctx.conn, value)
    await ctx.messenger.send(render.time_changed(value))


@command("hatirlatma", "Akşam hatırlatması: /hatirlatma 20:30 ya da /hatirlatma kapat")
async def _reminder(ctx: BotContext, args: str) -> None:
    if not args:
        await ctx.messenger.send(render.reminder_status(prefs.reminder_time(ctx.conn, ctx.cfg)))
        return
    if args.lower() in ("kapat", "kapalı", "kapali"):
        prefs.set_reminder_time(ctx.conn, None)
        await ctx.messenger.send(render.reminder_off())
        return
    parsed = timeutil.parse_hhmm(args)
    if parsed is None:
        await ctx.messenger.send(render.reminder_invalid())
        return
    value = f"{parsed[0]:02d}:{parsed[1]:02d}"
    prefs.set_reminder_time(ctx.conn, value)
    await ctx.messenger.send(render.reminder_set(value))


@command("dur", "Otomatik bültenleri duraklat")
async def _pause(ctx: BotContext, args: str) -> None:
    prefs.set_paused(ctx.conn, True)
    await ctx.messenger.send(render.paused())


@command("devam", "Otomatik bültenleri sürdür")
async def _resume(ctx: BotContext, args: str) -> None:
    prefs.set_paused(ctx.conn, False)
    await ctx.messenger.send(render.resumed(prefs.bulletin_time(ctx.conn, ctx.cfg)))


@command("ara", "Arşivde arama: /ara <kelime> (model kullanmaz)")
async def _search(ctx: BotContext, args: str) -> None:
    from haberajansi.qa import search

    if not args:
        await ctx.messenger.send(render.search_usage())
        return
    hits = search.search(ctx.conn, args, ctx.cfg.settings.qa.search_results)
    await ctx.messenger.send(render.search_results(args, hits) if hits else render.search_empty(args))


@command("sor", "Arşivden yanıt: /sor <soru> (kaynak numaralarıyla)")
async def _ask(ctx: BotContext, args: str) -> None:
    from haberajansi.qa import answer

    if not args:
        await ctx.messenger.send(render.qa_usage())
        return
    await answer.answer_archive(ctx, args, ctx.incoming_id)


@command("profil", "Profili göster ya da değiştir: /profil <metin>")
async def _profile(ctx: BotContext, args: str) -> None:
    if not args:
        await ctx.messenger.send(render.profile_show(profile.profile_text(ctx.conn, ctx.cfg)))
        return
    limit = ctx.cfg.settings.telegram.profile_max_chars
    if len(args) > limit:
        await ctx.messenger.send(render.profile_too_long(limit))
        return
    profile.set_profile_text(ctx.conn, args)
    await ctx.messenger.send(render.profile_changed())


def tags_view(ctx: BotContext) -> tuple[str, keyboards.Keyboard]:
    """/etiket ekranının metni ve klavyesi; düğme basışından sonra aynı mesaj bununla yeniden çizilir."""
    focus = set(tags.focus_tags(ctx.conn))
    rows = [(t.key, t.label, t.key in focus) for t in tags.dictionary(ctx.conn, ctx.cfg)]
    suggested = tags.suggestions(ctx.conn, ctx.cfg)
    return (render.tags_screen(rows, suggested),
            keyboards.tags_keyboard(rows, [(key, name) for key, name, _ in suggested]))


@command("etiket", "Odak etiketleri: /etiket ya da /etiket rag")
async def _tags(ctx: BotContext, args: str) -> None:
    if not args:
        await ctx.messenger.send(*tags_view(ctx))
        return
    matches = tags.find(ctx.conn, ctx.cfg, args)
    if not matches:
        await ctx.messenger.send(render.tag_unknown(args))
    elif len(matches) > 1:
        await ctx.messenger.send(render.tag_ambiguous(args, [t.key for t in matches]))
    else:
        on = tags.toggle_focus(ctx.conn, ctx.cfg, matches[0].key)
        await ctx.messenger.send(render.tag_toggled(matches[0].key, matches[0].label, on))


def model_health_lines(ctx: BotContext) -> list[str]:
    """Son günlerin rol başına model sağlığı (llm_calls tablosundan)."""
    days = ctx.cfg.models.limits.upgrade_hint_window_days
    return render.model_health([vars(row) for row in health.week_summary(ctx.conn, ctx.cfg, days)], days=days)


@command("durum", "Son çalıştırma, modeller, bozuk kaynaklar")
async def _status(ctx: BotContext, args: str) -> None:
    conn, cfg = ctx.conn, ctx.cfg
    bulletin = repo_bulletins.latest(conn)
    last = None
    if bulletin is not None:
        started = timeutil.parse_iso(bulletin.started_at)
        last = {"date": timeutil.to_local(started), "stage": bulletin.stage, "sent_at": _local(bulletin.sent_at),
                "error": bulletin.error, "items": bulletin.stats.get("items_scanned", 0),
                "stories": bulletin.stats.get("stories", 0), "messages": bulletin.stats.get("messages", 0),
                "notices": bulletin.notices}
    broken = source_health.broken_sources(conn, cfg.settings.health.notice_fail_days)
    await ctx.messenger.send(render.status_report(
        version=__version__, bulletin_time=prefs.bulletin_time(conn, cfg), is_paused=prefs.is_paused(conn),
        running=pipeline_run.is_running(), last=last,
        roles=[(name, spec.model) for name, spec in cfg.models.roles.items()],
        broken=[(b.name, b.days) for b in broken], health_lines=model_health_lines(ctx)))


@command("maliyet", "Bu ayın model kullanımı ve günün sınırları")
async def _cost(ctx: BotContext, args: str) -> None:
    conn, cfg = ctx.conn, ctx.cfg
    limits = cfg.models.limits
    summary = usage.month_summary(conn, cfg)
    today = usage.today_usage(conn)
    roles = [{"role": r.role, "model": r.model, "requests": r.requests, "input_tokens": r.input_tokens,
              "output_tokens": r.output_tokens, "list_usd": r.list_usd, "list_tl": r.list_usd * summary.usd_try}
             for r in summary.roles]
    await ctx.messenger.send(render.cost_report(
        timeutil.local_now(), roles=roles, list_usd=summary.list_usd, list_tl=summary.list_tl,
        paid_tl=summary.paid_tl, budget_tl=limits.monthly_budget_tl,
        today={"requests": (today.requests, limits.daily_requests),
               "input": (today.input_tokens, limits.daily_input_tokens),
               "output": (today.output_tokens, limits.daily_output_tokens)},
        health_lines=[*model_health_lines(ctx), render.upgrade_estimate_line(
            health.upgrade_estimate_tl(conn, cfg), limits.monthly_budget_tl)]))
