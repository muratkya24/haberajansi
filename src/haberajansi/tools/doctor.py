"""doktor: kurulum denetimi (docs/01 D6, adım 14.3). Sorun bulsa da hata fırlatmaz; bulduklarını yazar.

Gizli değerler hiçbir zaman yazdırılmaz; yalnızca var olup olmadıkları söylenir.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from haberajansi import config as config_mod
from haberajansi import db, paths, prefs, timeutil
from haberajansi.config import Config, ConfigError
from haberajansi.llm import registry
from haberajansi.llm.base import LLMError, LLMRequest, RateLimited, Transient

OK, MISSING, INFO = "tamam", "EKSİK", "bilgi"
LAUNCHD_LABEL = "com.haberajansi.bot"
TELEGRAM_ENV = "TELEGRAM_BOT_TOKEN"
OPTIONAL_KEYS = {"ARTIFICIAL_ANALYSIS_API_KEY": "isteğe bağlı; haftalık rapordaki zekâ endeksi bölümü için"}


@dataclass
class RoleCheck:
    role: str
    provider: str
    model: str
    ok: bool
    detail: str


async def check_role(cfg: Config, name: str) -> RoleCheck:
    """Anahtar var mı (değeri basılmaz), varsa küçük bir deneme çağrısı ve model adının listede olup olmadığı."""
    role = registry.resolve_role(cfg, name)
    spec = role.spec
    if role.provider_type == "fake":
        return RoleCheck(name, spec.provider, spec.model, True, "sahte sağlayıcı, anahtar gerekmez")
    provider = cfg.models.providers[spec.provider]
    if provider.api_key_env and not config_mod.secret(provider.api_key_env):
        return RoleCheck(name, spec.provider, spec.model, False,
                         f"anahtar yok: .env dosyasına {provider.api_key_env}= satırını ekle")
    try:
        client = registry.get_client(cfg, role)
        await client.complete(LLMRequest(system="Kısa yanıt ver.", user="Yalnızca 'tamam' yaz.",
                                         max_output_tokens=50, reasoning=spec.reasoning))
    except Transient as exc:
        return RoleCheck(name, spec.provider, spec.model, False,
                         f"geçici hata (sunucu yoğun olabilir), biraz sonra yeniden dene: {exc}")
    except RateLimited as exc:
        kind = "günlük kota dolu" if exc.daily else "hız sınırı"
        return RoleCheck(name, spec.provider, spec.model, False, f"{kind}: {exc}")
    except LLMError as exc:
        return RoleCheck(name, spec.provider, spec.model, False, f"deneme çağrısı başarısız: {exc}")
    detail = "tamam, deneme çağrısı yanıt verdi"
    try:
        models = await client.list_models()
    except LLMError:
        models = []
    if models and spec.model not in models:
        detail += f"; uyarı: '{spec.model}' sağlayıcının model listesinde görünmüyor"
    return RoleCheck(name, spec.provider, spec.model, True, detail)


async def check_models(cfg: Config) -> list[RoleCheck]:
    return [await check_role(cfg, name) for name in cfg.models.roles]


def format_models(checks: list[RoleCheck], *, fake: bool) -> str:
    lines = ["Modeller" + (" (sahte kip açık: bütün roller sahte sağlayıcıyı kullanıyor)" if fake else "")]
    width = max(len(c.role) for c in checks)
    for c in checks:
        mark = "tamam" if c.ok else "EKSİK"
        lines.append(f"  {c.role.ljust(width)}  {c.provider} / {c.model}  [{mark}] {c.detail}")
    missing = sorted({c.detail.split(" dosyasına ")[1].split("=")[0] for c in checks if "anahtar yok" in c.detail})
    if missing:
        lines.append(f"  Eksik anahtar: {', '.join(missing)}. Anahtarı sohbete yazma, .env dosyasına kendin koy.")
        lines.append("  Anahtar olmadan denemek için: --sahte-model ya da HABERAJANSI_FAKE_LLM=1")
    return "\n".join(lines)


# --- bölümler: her biri (başlık, satırlar) döndürür; satır: (durum, metin) ---

Line = tuple[str, str]


def _mb(size: int) -> str:
    return f"{size / 1_000_000:.1f} MB".replace(".", ",")


def _dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.is_dir() else 0


def check_config() -> tuple[Config | None, list[Line]]:
    try:
        cfg = config_mod.get()
    except ConfigError as exc:
        return None, [(MISSING, str(exc).replace("\n", " "))]
    prompts = sorted(p.name for p in paths.prompts_dir().glob("*.md")) if paths.prompts_dir().is_dir() else []
    missing = [f"{task}.md" for task in config_mod.TASKS if f"{task}.md" not in prompts]
    lines = [(OK, f"config/: {len(cfg.sources)} kaynak, {len(cfg.models.roles)} rol, {len(cfg.tags)} etiket; "
                  f"saat dilimi {cfg.settings.timezone}"),
             (MISSING, f"prompts/: eksik istem dosyaları: {', '.join(missing)}") if missing else
             (OK, f"prompts/: {len(prompts)} istem dosyası")]
    if not cfg.profile:
        lines.append((MISSING, "config/profile.md boş; özetler sana göre yazılamaz"))
    return cfg, lines


def check_database() -> tuple[sqlite3.Connection | None, list[Line]]:
    latest = max((int(f.name[:3]) for f in db.MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql")), default=0)
    try:
        conn = db.open_db()
        version = db.schema_version(conn)
        integrity = conn.execute("PRAGMA quick_check").fetchone()[0]
    except (sqlite3.Error, OSError) as exc:
        return None, [(MISSING, f"veritabanı açılamadı: {exc}")]
    lines = [(OK if version == latest else MISSING, f"{paths.db_path()}: şema sürümü {version} (güncel sürüm {latest})"),
             (OK if integrity == "ok" else MISSING, f"bütünlük denetimi: {integrity}")]
    return conn, lines


def check_sources(conn: sqlite3.Connection, cfg: Config) -> list[Line]:
    from haberajansi.sources import health

    counts = {r["status"]: r["n"] for r in conn.execute("SELECT status, COUNT(*) AS n FROM sources GROUP BY status")}
    labels = (("active", "ana"), ("trial", "deneme"), ("paused", "duraklatılmış"), ("removed", "çıkarılmış"))
    summary = ", ".join(f"{counts[key]} {label}" for key, label in labels if counts.get(key))
    lines = [(OK if counts else MISSING, f"kayıtlı kaynak: {summary or 'yok'}")]
    last = conn.execute("SELECT MAX(last_ok_at) FROM sources").fetchone()[0]
    moment = timeutil.parse_iso(last)
    lines.append((INFO, f"son başarılı çekim: {timeutil.to_local(moment):%d.%m.%Y %H:%M}" if moment else
                  "henüz hiç kaynak çekilmedi"))
    broken = health.broken_sources(conn, cfg.settings.health.notice_fail_days)
    lines += [(MISSING, f"bozuk: {b.name} ({b.days} gündür; {b.error or 'neden bilinmiyor'})") for b in broken]
    if not broken:
        lines.append((OK, "bozuk kaynak yok"))
    return lines


def check_keys(cfg: Config) -> list[Line]:
    """Anahtarların varlığı. Değerler okunur ama yazdırılmaz."""
    used = {cfg.models.providers[role.provider].api_key_env: role.provider for role in cfg.models.roles.values()
            if cfg.models.providers[role.provider].api_key_env}
    lines = [(OK if config_mod.has_secret(TELEGRAM_ENV) else MISSING,
              f"{TELEGRAM_ENV}: {'var' if config_mod.has_secret(TELEGRAM_ENV) else 'yok (BotFather belirteci)'}")]
    for env, provider in sorted(used.items()):
        present = config_mod.has_secret(env)
        lines.append((OK if present else MISSING, f"{env}: {'var' if present else 'yok'} ({provider} sağlayıcısı)"))
    for env, note in OPTIONAL_KEYS.items():
        lines.append((OK if config_mod.has_secret(env) else INFO, f"{env}: {'var' if config_mod.has_secret(env) else 'yok'} ({note})"))
    if any(status == MISSING for status, _ in lines):
        lines.append((INFO, "Anahtarları sohbete yazma; .env dosyasına kendin koy."))
    return lines


async def check_telegram(cfg: Config) -> list[Line]:
    """Belirteç varsa getMe ile bağlantı denenir. Belirteç ve hata ayrıntısı yazdırılmaz."""
    token = config_mod.secret(TELEGRAM_ENV)
    if not token:
        return [(MISSING, f"belirteç yok: .env dosyasına {TELEGRAM_ENV}= satırını ekle (docs/07 bölüm 5.1)")]
    from telegram.error import InvalidToken, TelegramError

    from haberajansi.bot.app import BotSetupError, build_application

    try:
        app = build_application(token)
        await app.initialize()
    except (InvalidToken, BotSetupError):
        return [(MISSING, "belirteç kabul edilmedi; BotFather'dan aldığın değeri denetle")]
    except TelegramError as exc:
        return [(MISSING, f"Telegram'a ulaşılamadı ({type(exc).__name__}); internet bağlantısını denetle")]
    try:
        return [(OK, f"bağlantı kuruldu: @{app.bot.username}")]
    finally:
        await app.shutdown()


def check_owner(conn: sqlite3.Connection) -> list[Line]:
    from haberajansi.bot import guard

    if guard.owner_chat_id(conn) is None:
        return [(MISSING, "sahip eşleşmedi: uv run haberajansi eslestir")]
    return [(OK, f"sahip eşleşmiş: {guard.owner_name(conn) or '?'}")]


def launchd_plist() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"


def launchd_loaded() -> bool:
    try:
        result = subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{LAUNCHD_LABEL}"], capture_output=True,
                                timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def check_process() -> list[Line]:
    from haberajansi.scheduler.lock import is_held

    running = is_held()
    lines = [(OK if running else INFO, "süreç çalışıyor" if running else
              "süreç şu an çalışmıyor (başlatmak için: uv run haberajansi calistir)")]
    installed, loaded = launchd_plist().is_file(), launchd_loaded()
    if installed and loaded:
        lines.append((OK, "launchd görevi yüklü; oturum açılınca kendiliğinden başlar"))
    elif installed:
        lines.append((MISSING, "launchd dosyası var ama görev yüklü değil: scripts/install_launchd.sh"))
    else:
        lines.append((INFO, "launchd görevi kurulu değil (isteğe bağlı: scripts/install_launchd.sh)"))
    return lines


def check_data() -> list[Line]:
    from haberajansi.tools import backup

    db_file = paths.db_path()
    backups = backup.list_backups()
    newest = f", en yenisi {backups[-1].name}" if backups else ""
    return [(INFO, f"veritabanı: {_mb(db_file.stat().st_size) if db_file.is_file() else 'yok'}"),
            (INFO, f"yedekler: {len(backups)} dosya, {_mb(sum(b.stat().st_size for b in backups))}{newest}"),
            (INFO, f"günlükler: {_mb(_dir_size(paths.logs_dir()))} · data/ toplam {_mb(_dir_size(paths.data_dir()))}")]


def check_schedule(conn: sqlite3.Connection, cfg: Config) -> list[Line]:
    """Sıradaki bülten ve haftalık rapor zamanı (süreç o saatte açıksa; değilse açıldığı ilk dakikada)."""
    from haberajansi.db import repo_bulletins
    from haberajansi.weekly import run as weekly_run

    now = timeutil.local_now()
    when = prefs.bulletin_time(conn, cfg)
    hour, minute = timeutil.parse_hhmm(when) or (8, 0)
    today = repo_bulletins.find(conn, "daily", now.date().isoformat(), dry_run=False)
    slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if today is not None and today.stage == "sent" or (today is not None and today.stage == repo_bulletins.FAILED):
        slot += timedelta(days=1)
    daily = (f"sıradaki bülten: {timeutil.format_date_tr(slot)} {when}" if slot > now else
             "bugünün bülteninin saati geçti; süreç çalışınca ilk dakikada hazırlanır")
    last = timeutil.to_local(weekly_run.last_slot(conn, cfg))
    weekly_time = prefs.weekly_time(conn, cfg)
    if weekly_run.due(conn, cfg):
        weekly = "haftalık raporun vadesi geldi; süreç çalışınca hazırlanır"
    else:
        weekly = f"sıradaki haftalık rapor: {timeutil.format_date_tr(last + timedelta(days=7))} {weekly_time}"
    lines = [(INFO, daily), (INFO, weekly)]
    if prefs.is_paused(conn):
        lines.insert(0, (MISSING, "otomatik bültenler duraklatılmış (/devam ile sürdürülür)"))
    return lines


def format_section(title: str, lines: list[Line]) -> str:
    return "\n".join([title, *(f"  [{status}] {text}" for status, text in lines)])


async def run(cfg: Config | None = None) -> str:
    """Bütün denetimleri sırayla çalıştırır ve Türkçe raporu döndürür. Hiçbir durumda hata fırlatmaz."""
    sections: list[str] = []
    loaded, lines = check_config()
    sections.append(format_section("Ayar dosyaları", lines))
    cfg = cfg or loaded
    if cfg is None:
        sections.append("Ayarlar yüklenemediği için kalan denetimler yapılamadı.")
        return "\n\n".join(sections)
    timeutil.set_timezone(cfg.settings.timezone)
    conn, lines = check_database()
    sections.append(format_section("Veritabanı", lines))
    if conn is not None:
        from haberajansi.sources.sync import sync_sources

        _guard(lambda: sync_sources(conn, cfg.sources) and [])
        sections.append(format_section("Kaynaklar", _guard(lambda: check_sources(conn, cfg))))
    sections.append(format_section("Anahtarlar", _guard(lambda: check_keys(cfg))))
    try:
        sections.append(format_models(await check_models(cfg), fake=registry.fake_mode()))
    except Exception as exc:  # doktor hiçbir bölüm yüzünden düşmez
        sections.append(format_section("Modeller", [(MISSING, f"denetlenemedi: {type(exc).__name__}")]))
    try:
        telegram = await check_telegram(cfg)
    except Exception as exc:
        telegram = [(MISSING, f"denetlenemedi: {type(exc).__name__}")]
    if conn is not None:
        telegram += _guard(lambda: check_owner(conn))
    sections.append(format_section("Telegram", telegram))
    sections.append(format_section("Süreç", _guard(check_process)))
    sections.append(format_section("Veri", _guard(check_data)))
    if conn is not None:
        sections.append(format_section("Zamanlama", _guard(lambda: check_schedule(conn, cfg))))
        conn.close()
    return "\n\n".join(sections)


def _guard(check) -> list[Line]:
    try:
        return check()
    except Exception as exc:
        return [(MISSING, f"denetlenemedi: {type(exc).__name__}: {exc}")]
