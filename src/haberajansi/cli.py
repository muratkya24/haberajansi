"""Komut satırı. Alt komutlar Türkçe."""
from __future__ import annotations

import argparse
import asyncio
import sqlite3
from collections.abc import Sequence

from haberajansi import __version__
from haberajansi.config import Config, ConfigError

STATUS_LABELS = {"ok": "tamam", "not_modified": "değişmedi", "failed": "HATA", "skipped": "atlandı"}


def _bootstrap() -> tuple[Config, sqlite3.Connection]:
    """Ayarları yükler, günlüğü ve veritabanını hazırlar, kaynak listesini eşitler."""
    from haberajansi import config, db, log, timeutil
    from haberajansi.sources.sync import sync_sources

    cfg = config.get()
    timeutil.set_timezone(cfg.settings.timezone)
    log.setup_logging()
    conn = db.open_db()
    sync_sources(conn, cfg.sources)
    return cfg, conn


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    widths = [max(len(str(r[i])) for r in [headers, *rows]) for i in range(len(headers))]
    lines = ["  ".join(str(c).ljust(w) for c, w in zip(row, widths)).rstrip() for row in [headers, *rows]]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)


async def _sources_check(args: argparse.Namespace) -> int:
    from haberajansi import timeutil
    from haberajansi.pipeline.window import compute_window
    from haberajansi.sources.orchestrate import fetch_sources, select_sources

    cfg, conn = _bootstrap()
    try:
        sources = select_sources(conn, kind=args.tur, key=args.anahtar)
        if not sources:
            print("Süzgece uyan günlük kaynak yok.")
            return 1
        reddit = sum(1 for s in sources if s.kind == "reddit")
        note = f" Reddit kaynakları {cfg.settings.fetch.reddit_min_interval_s:.0f} sn arayla çekilir." if reddit > 1 else ""
        print(f"{len(sources)} kaynak çekiliyor, hiçbir şey kaydedilmiyor.{note}")
        report = await fetch_sources(conn, cfg, compute_window(conn, cfg.settings), sources=sources, save=False)
    finally:
        conn.close()
    rows = []
    for o in sorted(report.outcomes, key=lambda o: (o.succeeded, o.source.category, o.source.key)):
        newest = timeutil.to_local(o.newest).strftime("%d.%m %H:%M") if o.newest else "-"
        detail = STATUS_LABELS[o.status] + (f": {o.error}" if o.error else "")
        rows.append([o.source.key, o.source.kind, detail, str(o.item_count), newest, f"{o.duration_s:.1f} sn"])
    print(_table(["kaynak", "tür", "durum", "madde", "en yeni", "süre"], rows))
    ok = len(report.succeeded)
    print(f"\n{len(report.outcomes)} kaynağın {ok} tanesi tamam, {len(report.failed)} tanesi hatalı.")
    return 0


def _cmd_sources_check(args: argparse.Namespace) -> int:
    return asyncio.run(_sources_check(args))


def _cmd_sources_list(args: argparse.Namespace) -> int:
    from haberajansi import timeutil
    from haberajansi.db import repo_sources

    _, conn = _bootstrap()
    sources = repo_sources.list_sources(conn)
    conn.close()
    rows = []
    for s in sources:
        last_ok = timeutil.parse_iso(s.last_ok_at)
        rows.append([s.key, s.kind, s.category, s.schedule, s.status, f"{s.weight:.1f}",
                     timeutil.to_local(last_ok).strftime("%d.%m %H:%M") if last_ok else "-",
                     str(s.fail_streak_days) if s.fail_streak_days else ""])
    print(_table(["kaynak", "tür", "kategori", "sıklık", "durum", "ağırlık", "son başarılı", "bozuk gün"], rows))
    print(f"\n{len(sources)} kaynak.")
    return 0


def export_sources(conn: sqlite3.Connection) -> str:
    """Dosyada olmayan (keşifle ya da /kaynak_ekle ile eklenen) kaynaklar, sources.yaml biçiminde."""
    import yaml

    from haberajansi import timeutil
    from haberajansi.db import repo_sources

    extra = [s for s in repo_sources.list_sources(conn) if s.added_by != "seed"]
    head = (f"# haberajansi: sonradan eklenen kaynaklar ({timeutil.local_date().isoformat()}). {len(extra)} kaynak.\n"
            "# Kalıcı yapmak için satırları config/sources.yaml içindeki listeye ekleyebilirsin.\n")
    rows = []
    for s in extra:
        row = {"key": s.key, "name": s.name, "kind": s.kind, "category": s.category, "url": s.url}
        if s.lang != "en":
            row["lang"] = s.lang
        if s.weight != 1.0:
            row["weight"] = s.weight
        if s.options:
            row["options"] = s.options
        rows.append(row)
        head += f"# {s.key}: durum {s.status}, ekleyen {s.added_by}, {s.added_at[:10]}\n"
    return head + yaml.safe_dump({"sources": rows}, allow_unicode=True, sort_keys=False, width=120)


def _cmd_sources_export(args: argparse.Namespace) -> int:
    _, conn = _bootstrap()
    try:
        print(export_sources(conn), end="")
    finally:
        conn.close()
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    """Sorun bulsa da hata koduyla çıkmaz; bulduklarını yazar."""
    from haberajansi import log
    from haberajansi.llm import registry
    from haberajansi.tools import doctor

    log.setup_logging()
    if getattr(args, "sahte_model", False):
        registry.set_fake_mode(True)
    print(asyncio.run(doctor.run()))
    return 0


async def _bulletin(args: argparse.Namespace) -> int:
    from haberajansi.llm import registry
    from haberajansi.pipeline.run import run_daily

    from haberajansi.bot import render

    cfg, conn = _bootstrap()
    if args.sahte_model:
        registry.set_fake_mode(True)
    app = None
    try:
        messenger = None
        if not args.kuru:
            # Gerçek gönderim: belirteç ve eşleşmiş sahip gerekir.
            from haberajansi.bot import guard
            from haberajansi.bot.app import BotSetupError, build_application, require_token
            from haberajansi.bot.messenger import PTBMessenger

            from haberajansi.scheduler.lock import is_held

            if is_held():
                print(render.cli_running_use_telegram())
                return 1
            owner = guard.owner_chat_id(conn)
            try:
                token = require_token()
                if owner is None:
                    raise BotSetupError(render.cli_not_paired())
                app = build_application(token)
                await app.initialize()
            except BotSetupError as exc:
                print(exc)
                print(render.cli_dry_hint())
                return 1
            messenger = PTBMessenger(app.bot, owner, retry_after_max=cfg.settings.telegram.retry_after_max)
        print("Kaynaklar çekiliyor ve bülten hazırlanıyor. Reddit yüzünden birkaç dakika sürebilir.")
        bulletin = await run_daily(conn, cfg, dry_run=args.kuru, messenger=messenger, retry_failed=not args.kuru)
    finally:
        if app is not None:
            await app.shutdown()
        conn.close()
    stats = bulletin.stats
    if bulletin.error:
        print(f"Bülten hazırlanamadı ({bulletin.stage} aşamasında kaldı): {bulletin.error}")
        return 1
    print(f"{stats.get('sources_ok', 0)}/{stats.get('sources', 0)} kaynak çekildi, "
          f"{stats.get('items_scanned', 0)} madde tarandı, {stats.get('stories', 0)} haber.")
    if stats.get("model_unavailable"):
        print(f"Dil modeli kullanılamadı ({stats['model_unavailable']}); ham bülten hazırlandı.")
    else:
        print(f"Mutlaka oku: {stats.get('n_must', 0)}, göz at: {stats.get('n_skim', 0)}, "
              f"araçlar: {stats.get('n_tools', 0)}, geri kalan: {stats.get('n_rest', 0)}, "
              f"bülten sayısı: {stats.get('n_digest', 0)}, konu dışı: {stats.get('n_offtopic', 0)}.")
    for notice in bulletin.notices:
        print(f"Not: {notice}")
    if args.kuru:
        print(f"Önizleme: {stats.get('preview')}")
    elif bulletin.stage == "sent":
        print(f"Bülten Telegram'a gönderildi ({stats.get('messages', 0)} mesaj).")
    else:
        print(f"Bülten '{bulletin.stage}' aşamasında kaldı.")
        return 1
    return 0


async def _weekly(args: argparse.Namespace) -> int:
    from haberajansi.bot import render
    from haberajansi.llm import registry
    from haberajansi.weekly.run import run_weekly

    cfg, conn = _bootstrap()
    if args.sahte_model:
        registry.set_fake_mode(True)
    app = None
    try:
        messenger = None
        if not args.kuru:
            from haberajansi.bot import guard
            from haberajansi.bot.app import BotSetupError, build_application, require_token
            from haberajansi.bot.messenger import PTBMessenger
            from haberajansi.scheduler.lock import is_held

            if is_held():
                print(render.cli_running_use_telegram_weekly())
                return 1
            owner = guard.owner_chat_id(conn)
            try:
                token = require_token()
                if owner is None:
                    raise BotSetupError(render.cli_not_paired())
                app = build_application(token)
                await app.initialize()
            except BotSetupError as exc:
                print(exc)
                print(render.cli_dry_hint_weekly())
                return 1
            messenger = PTBMessenger(app.bot, owner, retry_after_max=cfg.settings.telegram.retry_after_max)
        print("Haftalık rapor hazırlanıyor.")
        bulletin = await run_weekly(conn, cfg, dry_run=args.kuru, messenger=messenger, retry_failed=not args.kuru)
    finally:
        if app is not None:
            await app.shutdown()
        conn.close()
    if bulletin.error:
        print(f"Rapor hazırlanamadı ({bulletin.stage} aşamasında kaldı): {bulletin.error}")
        return 1
    print(f"Dönem: {bulletin.period_key}, {bulletin.stats.get('messages', 0)} mesaj.")
    for notice in bulletin.notices:
        print(f"Not: {notice}")
    if args.kuru:
        print(f"Önizleme: {bulletin.stats.get('preview')}")
    elif bulletin.stage == "sent":
        print("Rapor Telegram'a gönderildi.")
    else:
        print(f"Rapor '{bulletin.stage}' aşamasında kaldı.")
        return 1
    return 0


def _cmd_weekly(args: argparse.Namespace) -> int:
    return asyncio.run(_weekly(args))


def _cmd_bulletin(args: argparse.Namespace) -> int:
    return asyncio.run(_bulletin(args))


async def _pair(args: argparse.Namespace) -> int:
    from haberajansi import timeutil
    from haberajansi.bot import guard, pairing, render
    from haberajansi.bot.app import BotOffline, BotSetupError, TelegramBot, require_token
    from haberajansi.scheduler.lock import is_held

    cfg, conn = _bootstrap()
    try:
        try:
            token = require_token()
        except BotSetupError as exc:
            print(exc)
            return 1
        if args.sifirla:
            pairing.reset(conn)
        elif guard.owner_chat_id(conn) is not None:
            print(render.cli_already_paired(guard.owner_name(conn) or "?"))
            return 0
        minutes = cfg.settings.telegram.pairing_minutes
        until = pairing.open_window(conn, minutes)
        # Bot süreci çalışıyorsa /start mesajını o işler; aynı belirteçle ikinci yoklama başlatılmaz.
        bot = None
        if not is_held():
            try:
                bot = TelegramBot(conn, cfg, token)
                await bot.start()
            except BotSetupError as exc:
                print(exc)
                return 1
            except BotOffline:
                print(render.cli_offline())
                return 1
        print(render.cli_pairing_started(minutes))
        try:
            while guard.owner_chat_id(conn) is None and timeutil.now() < until:
                await timeutil.sleep(1)
        finally:
            if bot is not None:
                await bot.stop()
        if guard.owner_chat_id(conn) is None:
            print(render.cli_pairing_timeout())
            return 1
        print(render.cli_paired(guard.owner_name(conn) or "?"))
        return 0
    finally:
        conn.close()


def _cmd_pair(args: argparse.Namespace) -> int:
    try:
        return asyncio.run(_pair(args))
    except KeyboardInterrupt:
        return 130


def _cmd_serve(args: argparse.Namespace) -> int:
    from haberajansi import prefs, service
    from haberajansi.bot import guard, render
    from haberajansi.bot.app import BotSetupError, require_token
    from haberajansi.llm import registry
    from haberajansi.scheduler.lock import InstanceLock

    cfg, conn = _bootstrap()
    lock = InstanceLock()
    try:
        if not lock.acquire():
            print(render.cli_already_running())
            return 1
        if args.sahte_model:
            registry.set_fake_mode(True)
        try:
            if not args.sahte_telegram:
                require_token()
            print(render.cli_serving(fake_telegram=args.sahte_telegram, fake_model=args.sahte_model,
                                     bulletin_time=prefs.bulletin_time(conn, cfg),
                                     paired=guard.owner_chat_id(conn) is not None), flush=True)
            code = asyncio.run(service.serve(conn, cfg, fake_telegram=args.sahte_telegram))
        except BotSetupError as exc:
            print(exc)
            return 1
        print(render.cli_stopped())
        return code
    finally:
        lock.release()
        conn.close()


def _not_yet(args: argparse.Namespace) -> int:
    print(f"'{args.command_label}' komutu henüz yok.")
    return 0


def _cmd_db_migrate(args: argparse.Namespace) -> int:
    from haberajansi import db, paths

    conn = db.connect()
    applied = db.migrate(conn)
    version = db.schema_version(conn)
    conn.close()
    if applied:
        print(f"Veritabanı güncellendi: {paths.db_path()} (şema sürümü {version})")
    else:
        print(f"Veritabanı güncel (şema sürümü {version}).")
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    from haberajansi.llm import registry
    from haberajansi.tools import compare_models

    cfg, conn = _bootstrap()
    if args.sahte_model:
        registry.set_fake_mode(True)
    roles = [name.strip() for name in args.roller.split(",") if name.strip()]
    try:
        if not compare_models.pick_stories(conn, 1):
            print("Karşılaştırılacak haber yok. Önce bir bülten hazırla: uv run haberajansi bulten --kuru --sahte-model")
            return 1
        print(f"{len(roles)} rol, en çok {args.adet} haber karşılaştırılıyor. Her haber için rol başına bir model çağrısı yapılır.")
        path = asyncio.run(compare_models.run(conn, cfg, roles, args.adet))
    except ValueError as exc:
        print(exc)
        return 1
    finally:
        conn.close()
    print(f"Rapor: {path}")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    """Son çalıştırmanın özeti (Telegram'daki /durum komutunun komut satırı karşılığı)."""
    from haberajansi import prefs, timeutil
    from haberajansi.bot import render
    from haberajansi.db import repo_bulletins
    from haberajansi.scheduler.lock import is_held

    cfg, conn = _bootstrap()
    try:
        print(f"haberajansi {__version__} · süreç {'çalışıyor' if is_held() else 'çalışmıyor'} · "
              f"bülten saati {prefs.bulletin_time(conn, cfg)}" + (" (duraklatılmış)" if prefs.is_paused(conn) else ""))
        for kind, label in (("daily", "Son bülten"), ("weekly", "Son haftalık rapor")):
            bulletin = repo_bulletins.latest(conn, kind)
            if bulletin is None:
                print(f"{label}: henüz yok")
                continue
            started = timeutil.to_local(timeutil.parse_iso(bulletin.started_at))
            stage = render.STAGE_LABELS.get(bulletin.stage, bulletin.stage)
            print(f"{label}: {bulletin.period_key}, {started:%d.%m.%Y %H:%M}, {stage}, "
                  f"{bulletin.stats.get('stories', 0)} haber, {bulletin.stats.get('messages', 0)} mesaj")
            if bulletin.error:
                print(f"  Hata: {bulletin.error}")
            for notice in bulletin.notices:
                print(f"  Not: {notice}")
    finally:
        conn.close()
    return 0


def _cmd_backup(args: argparse.Namespace) -> int:
    from haberajansi.tools import backup

    cfg, conn = _bootstrap()
    try:
        path = backup.run(conn, cfg)
    finally:
        conn.close()
    print(f"Yedek alındı: {path} ({path.stat().st_size / 1_000_000:.1f} MB). "
          f"Son {cfg.settings.backup.keep} yedek tutulur, şu an {len(backup.list_backups())} yedek var.")
    return 0


def _cmd_db_fts(args: argparse.Namespace) -> int:
    from haberajansi import db
    from haberajansi.qa import index

    _, conn = _bootstrap()
    try:
        with db.transaction(conn):
            count = index.rebuild(conn)
    finally:
        conn.close()
    print(f"Arama dizini yeniden kuruldu: {count} haber.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="haberajansi", description="Kişisel yapay zekâ haber bülteni (Telegram botu)."
    )
    parser.add_argument("--version", action="version", version=f"haberajansi {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="komut")

    def add(parent, name: str, help_text: str, label: str | None = None) -> argparse.ArgumentParser:
        p = parent.add_parser(name, help=help_text, description=help_text)
        p.set_defaults(func=_not_yet, command_label=label or name)
        return p

    p = add(sub, "calistir", "Botu ve zamanlayıcıyı başlatır (uzun ömürlü süreç).")
    p.set_defaults(func=_cmd_serve)
    p.add_argument("--sahte-telegram", action="store_true", help="Telegram yerine sahte gönderici kullan.")
    p.add_argument("--sahte-model", action="store_true", help="Dil modeli yerine sahte sağlayıcı kullan.")

    for name, text in (("bulten", "Günlük bülteni şimdi hazırlar."), ("haftalik", "Haftalık raporu şimdi hazırlar.")):
        p = add(sub, name, text)
        p.set_defaults(func=_cmd_bulletin if name == "bulten" else _cmd_weekly)
        p.add_argument("--kuru", action="store_true", help="Telegram'a gönderme, önizlemeyi out/ altına yaz.")
        p.add_argument("--sahte-model", action="store_true", help="Dil modeli yerine sahte sağlayıcı kullan.")

    sources = sub.add_parser("kaynaklar", help="Kaynak işlemleri.", description="Kaynak işlemleri.")
    sources.set_defaults(func=lambda a: (sources.print_help(), 0)[1])
    ssub = sources.add_subparsers(dest="subcommand", metavar="işlem")
    p = add(ssub, "kontrol", "Günlük kaynakları kaydetmeden çeker ve durum tablosu basar.", "kaynaklar kontrol")
    p.set_defaults(func=_cmd_sources_check)
    p.add_argument("--tur", help="Yalnızca bu türdeki kaynaklar (rss, reddit, hackernews, youtube, sitemap, hf_papers).")
    p.add_argument("--anahtar", help="Yalnızca bu anahtara sahip kaynak.")
    add(ssub, "liste", "Kayıtlı kaynakları listeler.", "kaynaklar liste").set_defaults(func=_cmd_sources_list)
    add(ssub, "disa-aktar", "Sonradan eklenen kaynakları YAML olarak yazar.",
        "kaynaklar disa-aktar").set_defaults(func=_cmd_sources_export)

    p = add(sub, "doktor", "Kurulumu denetler: ayarlar, veritabanı, anahtarlar, modeller, Telegram.")
    p.set_defaults(func=_cmd_doctor)
    p.add_argument("--sahte-model", action="store_true", help="Dil modeli yerine sahte sağlayıcı kullan.")
    p = add(sub, "eslestir", "Telegram sohbetini sahibi olarak eşleştirir.")
    p.set_defaults(func=_cmd_pair)
    p.add_argument("--sifirla", action="store_true", help="Kayıtlı sahibi sil ve yeniden eşleştir.")
    p = add(sub, "model-karsilastir", "Aynı haberleri farklı rollerin modellerine özetletir.")
    p.add_argument("--roller", default="kaliteli,hizli", help="Virgülle ayrılmış rol adları.")
    p.add_argument("--adet", type=int, default=10, help="Haber sayısı.")
    p.add_argument("--sahte-model", action="store_true", help="Dil modeli yerine sahte sağlayıcı kullan.")
    p.set_defaults(func=_cmd_compare)
    add(sub, "durum", "Son çalıştırmanın özetini gösterir.").set_defaults(func=_cmd_status)
    add(sub, "yedekle", "Veritabanını şimdi yedekler.").set_defaults(func=_cmd_backup)

    db = sub.add_parser("db", help="Veritabanı işlemleri.", description="Veritabanı işlemleri.")
    db.set_defaults(func=lambda a: (db.print_help(), 0)[1])
    dsub = db.add_subparsers(dest="subcommand", metavar="işlem")
    add(dsub, "goc", "Veritabanı şemasını günceller.", "db goc").set_defaults(func=_cmd_db_migrate)
    add(dsub, "fts-yenile", "Arama dizinini baştan kurar.", "db fts-yenile").set_defaults(func=_cmd_db_fts)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return int(args.func(args) or 0)
    except ConfigError as exc:
        print(exc)
        return 2
