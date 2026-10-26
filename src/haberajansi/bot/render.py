"""Kullanıcıya görünen bütün metin şablonları. Başka modül Telegram metni üretmez."""
from __future__ import annotations

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from haberajansi import timeutil
from haberajansi.llm.schemas import normalize_category


def esc(text: object) -> str:
    """Dinamik metni HTML olarak kaçırır (&, <, >)."""
    return html.escape(str(text), quote=False)


def notice_sources_failed_now(count: int) -> str:
    """Bu çalıştırmada çekilemeyen kaynak sayısı (docs/01 D3)."""
    return f"Bugün {count} kaynak çekilemedi, bülten eldekilerle hazırlandı."


def notice_sources_broken(names: Sequence[str], days: int) -> str:
    """Günlerdir yanıt vermeyen kaynaklar (docs/05 bölüm 3.1)."""
    listed = ", ".join(names)
    return f"{len(names)} kaynak {days} gündür yanıt vermiyor ({listed})."


def bulletin_failed(reason: str) -> str:
    """Bülten üç kez hazırlanamadığında gönderilen tek mesaj (docs/05 bölüm 8)."""
    return f"Bugünkü bülteni hazırlayamadım: {esc(reason)}. /bulten ile yeniden deneyebilirsin."


def weekly_failed(reason: str) -> str:
    return f"Haftalık raporu hazırlayamadım: {esc(reason)}. /hafta ile yeniden deneyebilirsin."


# --- Eşleştirme ve genel yanıtlar (docs/05 bölüm 2 ve 6) ---

def pair_first() -> str:
    return "Önce bilgisayarında eslestir komutunu çalıştır: <code>uv run haberajansi eslestir</code>"


def welcome_paired(name: str, bulletin_time: str) -> str:
    return (f"Merhaba {esc(name)}, eşleştik. Bundan sonra yalnızca sana yanıt veririm.\n"
            f"Bülten her gün saat {esc(bulletin_time)} için planlı; bot bilgisayarında çalışırken gelir. "
            "Hemen görmek için /bulten yaz.\nKomutların listesi: /yardim")


def welcome_back(bulletin_time: str, *, paused: bool = False) -> str:
    state = ("Otomatik bültenler duraklatılmış, sürdürmek için /devam." if paused
             else f"Bülten her gün saat {esc(bulletin_time)} için planlı.")
    return f"<b>haberajansi</b> çalışıyor. {state}\nKomutların listesi: /yardim"


def unknown_command() -> str:
    return "Bu komutu tanımıyorum. Komutların listesi: /yardim"


def text_only() -> str:
    return "Şimdilik yalnızca yazı okuyabiliyorum."


def internal_error() -> str:
    return "Bir şey ters gitti, isteğini tamamlayamadım. Ayrıntı günlük dosyasında."


def notice_read(read: bool) -> str:
    return "Okundu" if read else "Geri alındı"


def notice_vote(vote: int) -> str:
    return "Oy kaydedildi" if vote else "Geri alındı"


def notice_page(page: int, pages: int) -> str:
    return f"Sayfa {page}/{pages}" if pages > 1 else "Liste aşağıda"


def notice_resending() -> str:
    return "Yeniden gönderiyorum"


def button_expired() -> str:
    return "Bu düğme artık geçerli değil."


def button_failed() -> str:
    return "İşlem yapılamadı."


def token_missing() -> str:
    """Komut satırı iletisi: belirteç yokken."""
    return ("Telegram belirteci yok. BotFather'dan aldığın belirteci .env dosyasına kendin yaz: "
            "TELEGRAM_BOT_TOKEN=... (belirteci sohbete ya da başka bir yere yapıştırma).")


def token_invalid() -> str:
    return "Telegram belirteci kabul edilmedi. .env dosyasındaki TELEGRAM_BOT_TOKEN değerini denetle."


# --- Komut yanıtları (docs/05 bölüm 6) ---

STAGE_LABELS = {"created": "başladı", "fetched": "kaynaklar çekildi", "digested": "bültenler ayıklandı",
                "clustered": "haberler birleştirildi", "triaged": "değerlendirildi", "ranked": "sıralandı",
                "enriched": "özetler yazıldı", "composed": "mesajlar hazır", "sending": "gönderiliyor",
                "sent": "gönderildi", "failed": "hazırlanamadı"}


def num(value: float, digits: int = 0) -> str:
    """Türkçe sayı biçimi: binlik ayracı nokta, ondalık ayracı virgül."""
    text = f"{value:,.{digits}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def help_text(commands: Sequence[tuple[str, str]]) -> str:
    lines = [f"/{name} · {esc(description)}" for name, description in commands]
    return ("<b>Komutlar</b>\n" + "\n".join(lines) +
            "\n\nHaber mesajlarının altındaki düğmelerle okundu işaretleyebilir ve oy verebilirsin. "
            "Oylar haberleri gizlemez, yalnızca sırasını değiştirir.")


def bulletin_preparing() -> str:
    return "Hazırlıyorum... Kaynakları gezmem birkaç dakika sürebilir."


def bulletin_busy() -> str:
    return "Zaten hazırlanıyor."


def bulletin_unavailable() -> str:
    return "Bülteni şu an başlatamıyorum: bot süreci hat çalıştıracak biçimde açılmamış."


def bulletin_already_sent(sent_at: datetime | None) -> str:
    when = f" ({sent_at:%H:%M})" if sent_at else ""
    return f"Bugünün bülteni gönderildi{when}. Yeniden göndereyim mi?"


def time_usage(current: str, weekly_day: str | None = None, weekly_time: str | None = None) -> str:
    lines = [f"Bülten saati: {esc(current)}. Değiştirmek için: <code>/saat 08:30</code>"]
    if weekly_day and weekly_time:
        lines.append(f"Haftalık rapor: {timeutil.weekday_tr(weekly_day)} {esc(weekly_time)}. "
                     "Değiştirmek için: <code>/saat hafta pazar 10:00</code>")
    return "\n".join(lines)


def time_invalid() -> str:
    return "Saati SS:DD biçiminde yaz, örnek: <code>/saat 08:30</code> (00:00 ile 23:59 arası)."


def weekly_time_invalid() -> str:
    return ("Günü ve saati şöyle yaz: <code>/saat hafta pazar 10:00</code>. Gün: pazartesi, salı, çarşamba, "
            "perşembe, cuma, cumartesi ya da pazar; saat 00:00 ile 23:59 arası.")


def weekly_time_changed(day: str, value: str) -> str:
    return f"Haftalık rapor artık {timeutil.weekday_tr(day)} günü saat {esc(value)} için planlı."


def time_changed(value: str) -> str:
    return f"Bülten saati {esc(value)} oldu."


def paused() -> str:
    return "Otomatik bültenler duraklatıldı. Sürdürmek için /devam, elle istemek için /bulten."


def resumed(bulletin_time: str) -> str:
    return f"Otomatik bültenler açık. Bülten saati: {esc(bulletin_time)}."


_POSSESSIVE = {1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}
_TEN_POSSESSIVE = {1: "u", 2: "si", 3: "u", 4: "ı", 5: "si", 6: "ı", 7: "i", 8: "i", 9: "ı"}


def _possessive(number: int) -> str:
    """Sayının iyelik eki: 2 → si (ikisi), 3 → ü (üçü), 10 → u (onu)."""
    if number % 10:
        return _POSSESSIVE[number % 10]
    return _TEN_POSSESSIVE.get(number // 10 % 10, "ü")


def reminder(unread: int, total: int) -> str:
    """Akşam hatırlatması (docs/05 bölüm 8): okunmamış "mutlaka oku" haberleri."""
    if unread >= total:
        return f"Bugünün {total} haberi seni bekliyor."
    return f"Bugünün {total} haberinden {unread}'{_possessive(unread)} seni bekliyor."


def reminder_status(current: str | None) -> str:
    state = f"açık, saat {esc(current)}" if current else "kapalı"
    return (f"Akşam hatırlatması {state}. Açmak için: <code>/hatirlatma 20:30</code>, "
            "kapatmak için: <code>/hatirlatma kapat</code>")


def reminder_set(value: str) -> str:
    return (f"Akşam hatırlatması açık: saat {esc(value)}. O gün okunmamış \"mutlaka oku\" haberin varsa "
            "tek bir mesaj yazarım.")


def reminder_off() -> str:
    return "Akşam hatırlatması kapatıldı."


def reminder_invalid() -> str:
    return "Saati SS:DD biçiminde yaz, örnek: <code>/hatirlatma 20:30</code>. Kapatmak için: <code>/hatirlatma kapat</code>"


def profile_show(text: str) -> str:
    return (f"<b>Profilin</b>\n{esc(text) if text else '<i>Profil boş.</i>'}\n\n"
            "Değiştirmek için: <code>/profil yeni metin</code>. Özetler ve sıralama bu metne göre yapılır.")


def profile_changed() -> str:
    return "Profil güncellendi. Sonraki bültenden itibaren kullanılır."


def profile_too_long(limit: int) -> str:
    return f"Profil en çok {num(limit)} karakter olabilir."


def tags_screen(tags: Sequence[tuple[str, str, bool]], suggestions: Sequence[tuple[str, str, int]] = ()) -> str:
    """/etiket ekranı. tags: (anahtar, ad, açık mı). suggestions: (anahtar, ad, kaç kez önerildi)."""
    focus = [f"#{esc(key)}" for key, _, on in tags if on]
    lines = ["<b>Odak etiketleri</b>",
             "Odak: " + (" ".join(focus) if focus else "seçili etiket yok"),
             "Açtığın etiketi taşıyan haberler öne çıkar; hiçbir haber gizlenmez. "
             "Düğmeye basarak ya da <code>/etiket rag</code> yazarak aç-kapa yapabilirsin."]
    if suggestions:
        lines += ["", "Önerilen yeni etiketler:"]
        lines += [f"• {esc(name)} ({count} haberde geçti)" for _, name, count in suggestions]
    return "\n".join(lines)


def tag_toggled(key: str, label: str, on: bool) -> str:
    state = "odağa alındı" if on else "odaktan çıkarıldı"
    return f"#{esc(key)} ({esc(label)}) {state}. Sonraki bültenden itibaren geçerli."


def tag_unknown(query: str) -> str:
    return f"\"{esc(query)}\" diye bir etiket bulamadım. Sözlük için /etiket yaz."


def tag_ambiguous(query: str, keys: Sequence[str]) -> str:
    return f"\"{esc(query)}\" birden çok etikete uyuyor: {', '.join('#' + esc(k) for k in keys)}. Anahtarını yaz."


def notice_tag(on: bool) -> str:
    return "Odağa alındı" if on else "Odaktan çıkarıldı"


def notice_tag_added(label: str) -> str:
    return f"Sözlüğe eklendi: {label}"


def today_status(now: datetime, *, bulletin_time: str, is_paused: bool, state: str, sent_at: datetime | None = None,
                 must: tuple[int, int] | None = None, skim: tuple[int, int] | None = None,
                 video: bool | None = None, task: str | None = None, streak: int = 0) -> str:
    """/bugun. state: sent, running, pending. video: None yok, True izlendi. task: None yok, offered, done, skipped."""
    when = f" ({sent_at:%H:%M})" if sent_at else ""
    status = {"sent": f"gönderildi{when}", "running": "hazırlanıyor",
              "pending": "henüz gönderilmedi", "failed": "hazırlanamadı, /bulten ile yeniden dene"}[state]
    lines = [f"<b>Bugün · {timeutil.format_date_tr(now)}</b>",
             f"Bülten saati: {esc(bulletin_time)}" + (" (otomatik bülten duraklatılmış)" if is_paused else ""),
             f"Bülten: {status}"]
    if must is not None:
        lines.append(f"Mutlaka oku: {must[0]} / {must[1]} okundu")
    if skim is not None:
        lines.append(f"Göz at: {skim[0]} / {skim[1]} okundu")
    if state == "sent":
        lines.append("Video: " + ("yok" if video is None else "izlendi" if video else "izlenmedi"))
        lines.append("Görev: " + {None: "yok", "offered": "bekliyor", "done": "yapıldı", "skipped": "geçildi"}[task])
    lines.append(f"Seri: {streak} gün")
    return "\n".join(lines)


def status_report(*, version: str, bulletin_time: str, is_paused: bool, running: bool,
                  last: dict[str, Any] | None, roles: Sequence[tuple[str, str]],
                  broken: Sequence[tuple[str, int]], health_lines: Sequence[str] = ()) -> str:
    """/durum. last: {date, stage, sent_at, error, items, stories, messages, notices}."""
    lines = ["<b>Durum</b>", f"Sürüm: {esc(version)}"]
    if last is None:
        lines.append("Son bülten: henüz yok")
    else:
        stage = STAGE_LABELS.get(last["stage"], last["stage"])
        detail = f"{timeutil.format_date_tr(last['date'], weekday=False)}, {stage}"
        if last.get("sent_at"):
            detail += f" {last['sent_at']:%H:%M}"
        detail += f" · {last.get('items', 0)} madde, {last.get('stories', 0)} haber, {last.get('messages', 0)} mesaj"
        lines.append(f"Son bülten: {detail}")
        if last.get("error"):
            lines.append(f"<i>Hata: {esc(last['error'])}</i>")
        lines += [f"<i>Not: {esc(n)}</i>" for n in last.get("notices", [])]
    if running:
        lines.append("Şu an bir bülten hazırlanıyor.")
    lines.append("Otomatik bülten: " + ("duraklatılmış" if is_paused else f"açık, saat {esc(bulletin_time)}"))
    lines += ["", "<b>Modeller</b>", *(f"• {esc(role)}: {esc(model)}" for role, model in roles)]
    lines += ["", *health_lines, ""] if health_lines else [""]
    if broken:
        lines.append("Bozuk kaynaklar: " + ", ".join(f"{esc(name)} ({days} gün)" for name, days in broken))
    else:
        lines.append("Bozuk kaynak yok.")
    return "\n".join(lines)


def cost_report(month: datetime, *, roles: Sequence[dict[str, Any]], list_usd: float, list_tl: float,
                paid_tl: float, budget_tl: float, today: dict[str, tuple[int, int]],
                health_lines: Sequence[str] = ()) -> str:
    """/maliyet. roles: {role, model, requests, input_tokens, output_tokens, list_usd, list_tl}.
    today: {"requests": (kullanılan, sınır), "input": ..., "output": ...}."""
    lines = [f"<b>Maliyet · {timeutil.MONTHS_TR[month.month - 1]} {month.year}</b>"]
    if not roles:
        lines.append("Bu ay henüz model çağrısı yok.")
    for r in roles:
        lines.append(f"• {esc(r['role'])} ({esc(r['model'])}): {num(r['requests'])} istek, "
                     f"{num(r['input_tokens'])} girdi ve {num(r['output_tokens'])} çıktı token'ı · "
                     f"liste ${num(r['list_usd'], 2)} ({num(r['list_tl'], 2)} TL)")
    lines += [f"Liste fiyatı karşılığı: ${num(list_usd, 2)} ({num(list_tl, 2)} TL)",
              f"Fiilen ödenen: {num(paid_tl, 2)} TL (bütçe {num(budget_tl)} TL)", "",
              "<b>Bugünün sınırları</b>",
              f"İstek: {num(today['requests'][0])} / {num(today['requests'][1])}",
              f"Girdi token'ı: {num(today['input'][0])} / {num(today['input'][1])}",
              f"Çıktı token'ı: {num(today['output'][0])} / {num(today['output'][1])}", ""]
    lines += health_lines
    return "\n".join(lines)


# --- Model notları ve uyarıları (docs/04 bölüm 5.1, docs/05 bölüm 3.1 ve 8) ---

TASK_LABELS = {"digest_extract": "Bülten ayıklama", "cluster": "Haber birleştirme", "triage": "Ön değerlendirme",
               "skim_refine": "Göz at satırlarının iyileştirmesi", "brief": "Ayrıntılı özet",
               "community": "Topluluk özeti", "try": "Bunu dene görevi", "video": "Video özeti",
               "weekly_summary": "Haftanın özeti", "learning_path": "Öğrenme yolu",
               "candidate_note": "Kaynak önerisi açıklaması", "trending_pick": "Yükselen depolar",
               "qa_item": "Soru yanıtı", "qa_archive": "Arşiv yanıtı"}
_UNIT_SUFFIX = {1: "de", 2: "de", 3: "te", 4: "te", 5: "te", 6: "da", 7: "de", 8: "de", 9: "da"}
_TEN_SUFFIX = {1: "da", 2: "de", 3: "da", 4: "ta", 5: "de", 6: "ta", 7: "te", 8: "de", 9: "da"}
_OF_SUFFIX = {1: "inde", 2: "sinde", 3: "ünde", 4: "ünde", 5: "inde", 6: "sında", 7: "sinde", 8: "inde", 9: "unda"}


def _locative(number: int) -> str:
    """Sayının bulunma eki: 14 → te (on dörtte), 30 → da (otuzda)."""
    if number % 10:
        return _UNIT_SUFFIX[number % 10]
    return _TEN_SUFFIX.get(number // 10 % 10, "da")


def at_time(moment: datetime) -> str:
    """"08:14'te", "08:00'de": ek, saatin okunuşuna göre seçilir."""
    spoken = moment.minute or moment.hour
    return f"{moment:%H:%M}'{_locative(spoken)}"


def model_notes(fallbacks: dict[str, int], quota_models: Sequence[str], unanswered_tasks: Sequence[str],
                *, budget: bool = False, skipped: Sequence[str] = ()) -> list[str]:
    """Bülten başlığına girecek model notları (docs/01 D3)."""
    notes = []
    if fallbacks:
        total = sum(fallbacks.values())
        notes.append(f"Bugün {total} iş yedek modelle yapıldı ({', '.join(fallbacks)}).")
    for task in dict.fromkeys(unanswered_tasks):
        notes.append(f"{TASK_LABELS.get(task, task)} yazılamadı: modeller yanıt vermedi.")
    for model in quota_models:
        notes.append(f"{model} günlük kotası doldu, bugün kısa.")
    if budget:
        notes.append("Günlük model sınırı doldu, bugün kısa.")
    if skipped:
        notes.append(f"Günlük model sınırına yaklaşıldı; şunlar atlandı: {', '.join(skipped)}.")
    return notes


OPTIONAL_LABELS = {"skim_refine": "göz at iyileştirmesi", "community": "topluluk özeti", "try": "bunu dene",
                   "video": "günün videosu"}


def alert_quota(model: str, at: datetime, calls: int, fallback_model: str | None, *,
                backup_only: bool = False) -> str:
    rest = ("Bu model yalnızca yedek; işler asıl modellerle sürüyor." if backup_only
            else f"Kalan işler {esc(fallback_model)} ile sürüyor." if fallback_model
            else "Bugün kalan özetler yazılamayacak.")
    return f"{esc(model)} günlük kotası {at_time(at)} doldu (bugün {num(calls)} çağrı). {rest}"


def alert_chain(task: str, role: str, reason: str) -> str:
    short = cut_sentence(reason, 120) if reason else "neden bilinmiyor"
    return (f"{TASK_LABELS.get(task, esc(task))} hazırlanamadı: {esc(role)} ve yedekleri yanıt vermedi "
            f"({esc(short)}). Ayrıntı için /durum.")


def alert_raw(reason: str) -> str:
    return (f"Bugün dil modeline ulaşamadım ({esc(cut_sentence(reason, 160))}), bülten özetsiz gitti. "
            "Ayrıntı için /durum.")


def alert_auth(provider: str, env_name: str, *, missing: bool = False) -> str:
    """Anahtarın değeri hiçbir zaman yazılmaz, yalnızca değişkenin adı."""
    if missing:
        return f"{esc(provider)} anahtarı yok. .env dosyasına {esc(env_name)} değerini kendin yaz."
    return f"{esc(provider)} anahtarı kabul edilmedi. .env dosyasındaki {esc(env_name)} değerini denetle."


def alert_budget(paid_tl: float, budget_tl: float) -> str:
    return f"Bu ay model kullanımı {num(paid_tl)} TL'ye ulaştı (bütçe {num(budget_tl)} TL)."


def alert_upgrade(days: int, window: int, models: Sequence[str], monthly_tl: float, budget_tl: float) -> str:
    return (f"Son {window} günün {days}'{_OF_SUFFIX.get(days % 10, 'inde')} ücretsiz kota doldu "
            f"({esc(', '.join(models))}). Ücretli plana geçersen bu kullanım liste fiyatıyla ayda yaklaşık "
            f"{num(monthly_tl)} TL eder (bütçe {num(budget_tl)} TL). Ayrıntı için /maliyet.")


def model_health(rows: Sequence[dict[str, Any]], *, days: int = 7) -> list[str]:
    """/durum ve /maliyet içindeki bölüm. rows: {role, model, calls, fallbacks, transient, quota_days, unanswered}."""
    lines = [f"<b>Model sağlığı (son {days} gün)</b>"]
    active = [r for r in rows if r["calls"] or r["unanswered"] or r["fallbacks"]]
    if not active:
        return [*lines, "Bu sürede gerçek model çağrısı yok."]
    for r in active:
        parts = [f"{num(r['calls'])} çağrı", f"{r['fallbacks']} iş yedek modele düştü", f"{r['transient']} geçici hata",
                 f"kota {r['quota_days']} gün doldu", f"{r['unanswered']} görev yanıtsız kaldı"]
        lines.append(f"• {esc(r['role'])} ({esc(r['model'])}): " + ", ".join(parts))
    return lines


def upgrade_estimate_line(monthly_tl: float, budget_tl: float) -> str:
    return (f"Ücretli plana geçersen bu ayın kullanımı liste fiyatıyla ayda yaklaşık {num(monthly_tl)} TL eder "
            f"(bütçe {num(budget_tl)} TL).")


# --- Komut satırı: eşleştirme ---

def cli_pairing_started(minutes: int) -> str:
    return f"Telegram'da botuna /start yaz. {minutes} dakika bekliyorum (vazgeçmek için Ctrl-C)."


def cli_paired(name: str) -> str:
    return f"Eşleşti: {name}"


def cli_offline() -> str:
    return "Telegram'a ulaşılamadı. İnternet bağlantını denetleyip yeniden dene."


def cli_pairing_timeout() -> str:
    return "Süre doldu, kimse /start yazmadı. Yeniden denemek için: uv run haberajansi eslestir"


def cli_already_running() -> str:
    return "haberajansi zaten çalışıyor. İkinci bir örnek başlatılmadı."


def cli_running_use_telegram() -> str:
    return "Bot şu an çalışıyor. Bülteni Telegram'dan /bulten yazarak iste; önizleme için --kuru kullan."


def cli_running_use_telegram_weekly() -> str:
    return "Bot şu an çalışıyor. Raporu Telegram'dan /hafta yazarak iste; önizleme için --kuru kullan."


def cli_dry_hint_weekly() -> str:
    return "Telegram'a göndermeden önizleme için: uv run haberajansi haftalik --kuru"


def cli_serving(*, fake_telegram: bool, fake_model: bool, bulletin_time: str, paired: bool) -> str:
    modes = [text for flag, text in ((fake_telegram, "sahte Telegram: bülten out/ altına önizleme olarak yazılır"),
                                     (fake_model, "sahte model")) if flag]
    lines = ["haberajansi çalışıyor" + (f" ({'; '.join(modes)})" if modes else "") + ". Durdurmak için Ctrl-C.",
             f"Bülten saati: {bulletin_time}."]
    if not paired and not fake_telegram:
        lines.append("Sahip eşleştirilmemiş: başka bir pencerede uv run haberajansi eslestir çalıştır.")
    return "\n".join(lines)


def cli_stopped() -> str:
    return "haberajansi kapandı."


def cli_not_paired() -> str:
    return "Sahip eşleştirilmemiş. Önce: uv run haberajansi eslestir"


def cli_dry_hint() -> str:
    return "Telegram'a göndermeden önizleme için: uv run haberajansi bulten --kuru"


def cli_already_paired(name: str) -> str:
    return f"Zaten eşleşmiş: {name}. Sahibi değiştirmek için: uv run haberajansi eslestir --sifirla"


# --- Günlük bülten şablonları (docs/05 bölüm 3) ---

MAX_MESSAGE_CHARS = 3800
CATEGORY_LABELS = {"yapay_zeka": "Yapay zekâ", "yazilim": "Yazılım", "guvenlik": "Güvenlik", "donanim": "Donanım",
                   "is_dunyasi": "Şirketler ve piyasa", "urun": "Ürünler", "duzenleme": "Hukuk ve düzenleme",
                   "bilim": "Bilim", "gorus": "Görüş", "diger": "Diğer"}
# Her kategorinin simgesi: bülten bir bakışta taranabilsin diye başlıkların önünde durur.
CATEGORY_ICONS = {"yapay_zeka": "🤖", "yazilim": "💻", "guvenlik": "🔐", "donanim": "🖥️", "is_dunyasi": "💰",
                  "urun": "📱", "duzenleme": "⚖️", "bilim": "🔭", "gorus": "💬", "diger": "📰"}
UNREAD_NOTE = "Tam metni okuyamadım, özet başlık ve akış özetine dayanıyor."
_SENTENCE_END = (". ", "! ", "? ")
_HTML_TAG = re.compile(r"<[^>]+>")


def category_label(category: str | None) -> str:
    return CATEGORY_LABELS[normalize_category(category)]


def category_icon(category: str | None) -> str:
    return CATEGORY_ICONS[normalize_category(category)]


@dataclass
class StoryView:
    """Bir haberin şablonlara verilen görünümü. Veritabanını compose doldurur, render yalnızca biçimlendirir."""
    id: int
    title: str
    url: str
    source: str
    kind: str = "article"
    category: str = "diger"
    tags: list[str] = field(default_factory=list)
    source_count: int = 1
    discussion_url: str | None = None
    one_liner: str | None = None
    minutes: int | None = None
    brief: dict[str, Any] | None = None
    brief_failed: bool = False
    rerisen: bool = False
    community: dict[str, Any] | None = None


def visible_len(text: str) -> int:
    """Telegram'ın saydığı uzunluk: etiketler ve bağlantı adresleri sayılmaz."""
    return len(html.unescape(_HTML_TAG.sub("", text)))


def attr(text: object) -> str:
    """HTML öznitelik değeri olarak kaçırır (adresler için)."""
    return html.escape(str(text), quote=True)


def link(url: str, text: str) -> str:
    return f'<a href="{attr(url)}">{esc(text)}</a>'


def cut_sentence(text: str, limit: int) -> str:
    """Metni sınırın içinde kalan son cümle sonundan keser."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(mark) for mark in _SENTENCE_END)
    if cut[-1] in ".!?" and text[limit] == " ":
        end = limit - 1                           # sınır tam cümle sonuna denk geldi
    if end > 0:
        return cut[:end + 1]
    space = cut.rfind(" ")
    return (cut[:space] if space > 0 else cut[:limit - 1]).rstrip(" ,;:") + "…"


def join_tr(parts: Sequence[str]) -> str:
    """"a, b ve c" biçiminde sıralar."""
    if len(parts) <= 1:
        return "".join(parts)
    return f"{', '.join(parts[:-1])} ve {parts[-1]}"


# 1-10 arası sıra numaraları emoji tuşlarıyla yazılır: bülten bir bakışta taranır.
KEYCAPS = {1: "1️⃣", 2: "2️⃣", 3: "3️⃣", 4: "4️⃣", 5: "5️⃣", 6: "6️⃣", 7: "7️⃣", 8: "8️⃣", 9: "9️⃣", 10: "🔟"}


def keycap(number: int) -> str:
    return KEYCAPS.get(number, f"{number}.")


def greeting(hour: int) -> str:
    return "Günaydın" if hour < 12 else "İyi günler" if hour < 18 else "İyi akşamlar"


def greeting_line(now: datetime) -> str:
    """"☀️ Günaydın!" now yerel saattir; tarih ayrı satırda yazılır."""
    icon = "☀️" if now.hour < 12 else "🌤️" if now.hour < 18 else "🌙"
    return f"{icon} <b>{greeting(now.hour)}!</b>"


def _notice_lines(notices: Sequence[str]) -> list[str]:
    return [f"ℹ️ <i>Not: {esc(notice)}</i>" for notice in notices]


def window_note(start: datetime, end: datetime) -> str:
    """Uzun aradan sonraki bültende kapsanan aralık. İki tarih de yerel saatle verilir."""
    days = max(1, round((end - start).total_seconds() / 86400))
    first = start.day if start.month == end.month else timeutil.format_date_tr(start, weekday=False)
    return (f"Son bülten {days} gün önceydi, bu bülten {first}-{timeutil.format_date_tr(end, weekday=False)} "
            "arasını kapsıyor.")


def header(now: datetime, *, minutes: int, items: int, stories: int, top: Sequence[StoryView] = (),
           extras: Sequence[str] = (), focus: Sequence[str] = (), notices: Sequence[str] = (), calm: bool = False,
           span_note: str | None = None) -> str:
    """Başlık mesajı: selam, günün öne çıkanları, bültende başka neler olduğu ve notlar.

    now yerel saattir; focus etiket adlarıdır; extras "⚡ 7 kısa haber" gibi hazır satırlardır.
    """
    lines = [greeting_line(now),
             f"<i>{timeutil.format_date_tr(now)} · okuma süresi yaklaşık {minutes} dk</i>",
             f"<i>{items} madde tarandı, {stories} haber</i>"]
    if span_note:
        lines.append(f"<i>{esc(span_note)}</i>")
    if top:
        lines += ["", "📌 <b>BUGÜNÜN ÖNE ÇIKANLARI</b>", ""]
        lines += [f"{keycap(number)} {category_icon(view.category)} {esc(view.title)}"
                  for number, view in enumerate(top, start=1)]
    if calm:
        lines += ["", "😌 Bugün sakin. Mutlaka okunması gereken bir şey yok."]
    if extras:
        lines += ["", "📬 <b>Bültende ayrıca</b>", *extras]
    if focus:
        lines += ["", "🎯 Odak: " + esc(", ".join(focus))]
    if notices:
        lines += ["", *_notice_lines(notices)]
    return "\n".join(lines)


def _meta(view: StoryView, *, minutes: bool) -> str:
    """"Güvenlik · 4 kaynak · 5 dk okuma"."""
    parts = [category_label(view.category)]
    if view.source_count > 1:
        parts.append(f"{view.source_count} kaynak")
    if minutes and view.minutes:
        parts.append(f"{view.minutes} dk okuma")
    return " · ".join(parts)


def must_message(number: int, view: StoryView) -> str:
    """"Mutlaka oku" mesajı: başlıklı "Ne oldu?" ve "Neden önemli?" paragrafları; ayrıntılar açılır kutuda.

    Sığmazsa önce terimler, sonra topluluk bölümü atılır, sonra alanlar kısalır.
    """
    head = [f"{keycap(number)} <b>{esc(view.title)}</b>",
            f"{category_icon(view.category)} <i>{_meta(view, minutes=True)}</i>"]
    if view.rerisen:
        head.append("📈 <i>Dün geri kalanlar arasındaydı, bugün öne çıktı.</i>")
    foot = f"🔗 <i>Kaynak: {esc(view.source)}</i>"
    brief = view.brief

    def build(*, terms: bool, community: bool, field_limit: int | None) -> str:
        def clip(text: str) -> str:
            return esc(cut_sentence(text, field_limit) if field_limit else text)

        body: list[str] = []
        if brief is None:
            if view.one_liner:
                body.append(clip(view.one_liner))
            if view.brief_failed:
                body.append("<i>Ayrıntılı özet yazılamadı.</i>")
        else:
            body.append(f"📝 <b>Ne oldu?</b>\n{clip(brief['ne_cikti'])}")
            body.append(f"💡 <b>Neden önemli?</b>\n{clip(brief['neden_onemli'])}")
            details: list[str] = []
            unread = brief.get("guven") == "baslik"
            if brief.get("dikkat"):
                caution = f"⚠️ <b>Dikkat</b>\n{clip(brief['dikkat'])}"
                details.append(caution + (f"\n<i>{UNREAD_NOTE}</i>" if unread else ""))
            elif unread:
                details.append(f"⚠️ <b>Dikkat</b>\n{UNREAD_NOTE}")
            if community and view.community and view.community.get("text"):
                where = f"{esc(view.community.get('platform', ''))}, {num(view.community.get('count', 0))} yorum"
                details.append(f"💬 <b>Topluluk</b> · <i>{where}</i>\n{clip(view.community['text'])}")
            if terms and brief.get("terimler"):
                details.append("📖 <b>Terimler</b>\n" + "\n".join(
                    f"• <b>{esc(t['terim'])}</b>: {esc(t['aciklama'])}" for t in brief["terimler"]))
            if details:
                # Telegram açılır alıntı: ilk satırlar görünür, gerisi dokununca açılır.
                body.append("<blockquote expandable>" + "\n\n".join(details) + "</blockquote>")
        text = "\n".join(head) + "\n\n" + "\n\n".join(body)
        if not body:
            return text + foot
        return text + ("\n" if body[-1].startswith("<blockquote") else "\n\n") + foot

    for options in ({"terms": True, "community": True, "field_limit": None},
                    {"terms": False, "community": True, "field_limit": None},
                    {"terms": False, "community": False, "field_limit": None},
                    {"terms": False, "community": False, "field_limit": 600},
                    {"terms": False, "community": False, "field_limit": 200}):
        text = build(**options)
        if visible_len(text) <= MAX_MESSAGE_CHARS:
            return text
    return text


def skim_message(views: Sequence[StoryView], start: int) -> str:
    """"Göz at" mesajı. Numaralar "mutlaka oku"dan devam eder. Sığmazsa sondan başlayarak özetler atılır."""
    def build(with_liner: int) -> str:
        blocks = []
        for offset, view in enumerate(views):
            line = f"{keycap(start + offset)} {category_icon(view.category)} <b>{link(view.url, view.title)}</b>"
            if offset < with_liner and view.one_liner:
                line += f"\n{esc(view.one_liner)}"
            blocks.append(line)
        intro = (f"<i>Kısa kısa {len(views)} haber. Okuduklarını alttaki numaralarla işaretleyebilirsin.</i>")
        return "⚡ <b>GÖZ AT</b>\n" + intro + "\n\n" + "\n\n".join(blocks)

    for with_liner in range(len(views), -1, -1):
        text = build(with_liner)
        if visible_len(text) <= MAX_MESSAGE_CHARS:
            return text
    return text


def focus_message(focus: Sequence[str], views: Sequence[StoryView]) -> str:
    """Odak etiketlerine uyan haberler. focus etiket adlarıdır."""
    lines = [f"🔹 {link(v.url, v.title)} · <i>{esc(v.source)}</i>" for v in views]
    return f"🎯 <b>ODAĞIN</b> · <i>{esc(', '.join(focus))}</i>\n\n" + "\n\n".join(lines)


def tools_message(views: Sequence[StoryView]) -> str:
    blocks = [f"🔹 <b>{link(v.url, v.title)}</b>" + (f"\n{esc(v.one_liner)}" if v.one_liner else "") for v in views]
    return "🛠️ <b>ARAÇLAR</b>\n\n" + "\n\n".join(blocks)


def closing(*, stories: int, videos: int, digests: int, offtopic: int) -> str | None:
    """Kapanış mesajı. Sayılar yalnızca listede kalanları sayar. Gösterilecek bir şey yoksa None."""
    parts = [text for count, text in ((stories, f"{stories} haber"), (videos, f"{videos} video"),
                                      (digests, f"{digests} bülten sayısı")) if count]
    if parts:
        return f"📚 <b>Dahası var</b>\nGeri kalan {join_tr(parts)} aşağıda."
    if offtopic:
        return f"📚 <b>Dahası var</b>\nKonu dışı sayılan {offtopic} haber aşağıda."
    return None


def raw_bulletin(now: datetime, reason: str, views: Sequence[StoryView], notices: Sequence[str] = ()) -> str:
    """Model yokken gönderilen özetsiz bülten (docs/05 bölüm 3.9)."""
    lines = [greeting_line(now), f"<i>{timeutil.format_date_tr(now)}</i>",
             f"⚠️ <i>Dil modeli şu an kullanılamıyor ({esc(reason)}). Bugünkü bülten özetsiz, "
             "başlıklar popülerliğe göre sıralı.</i>"]
    lines += _notice_lines(notices)
    lines.append("")
    rows = []
    for number, view in enumerate(views, start=1):
        detail = esc(view.source) + (f" · {view.source_count} kaynak" if view.source_count > 1 else "")
        rows.append(f"{number}. {link(view.url, view.title)} <i>{detail}</i>")
    while rows and visible_len("\n".join([*lines, *rows])) > MAX_MESSAGE_CHARS:
        rows.pop()
    return "\n".join([*lines, *rows])


# --- Günün videosu ve Bunu dene (docs/05 bölüm 3.5 ve 3.6) ---

LEVEL_LABELS = {"baslangic": "başlangıç", "orta": "orta", "ileri": "ileri"}
NO_TRANSCRIPT_NOTE = "Altyazı alınamadı, özet video açıklamasına dayanıyor."
TRY_WARNING = "Komutları çalıştırmadan önce oku. Bot hiçbir şeyi senin yerine çalıştırmaz."


@dataclass
class VideoView:
    item_id: int
    story_id: int
    title: str
    url: str
    channel: str
    summary: str
    video_id: str | None = None
    minutes: int | None = None
    level: str | None = None
    learn: list[str] = field(default_factory=list)
    best: dict[str, Any] | None = None             # {"saniye": 1100, "neden": "..."}
    chapters: list[dict[str, Any]] = field(default_factory=list)   # {"saniye": 0, "baslik": "Giriş"}
    has_transcript: bool = True
    read_minutes: int | None = None                # uzun videoda altyazının okunan bölümü


@dataclass
class TryView:
    task_id: int
    title: str
    minutes: int
    story_title: str
    requirements: list[str] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)       # {"metin": "...", "kod": "..." | None}
    expected: str = ""
    learned: str = ""


def video_link(view: VideoView, seconds: int) -> str:
    """Videoyu verilen saniyeden açan adres."""
    if view.video_id:
        return f"https://youtu.be/{view.video_id}?t={int(seconds)}"
    return f"{view.url}{'&' if '?' in view.url else '?'}t={int(seconds)}"


def video_message(view: VideoView) -> str:
    """"Günün videosu". Sığmazsa önce bölümler atılır, sonra özet kısalır."""
    meta = [esc(view.channel)]
    if view.minutes:
        meta.append(f"{view.minutes} dk")
    if view.level:
        meta.append(f"Seviye: {LEVEL_LABELS.get(view.level, esc(view.level))}")

    def build(*, chapters: bool, limit: int | None) -> str:
        lines = ["🎬 <b>GÜNÜN VİDEOSU</b>", "", f"<b>{esc(view.title)}</b>", f"📺 <i>{' · '.join(meta)}</i>", "",
                 esc(cut_sentence(view.summary, limit) if limit else view.summary)]
        if view.learn:
            lines += ["", "🎓 <b>Şunları öğrenirsin</b>", *(f"• {esc(point)}" for point in view.learn)]
        lines.append("")
        if not view.has_transcript:
            lines.append(f"<i>{NO_TRANSCRIPT_NOTE}</i>")
        else:
            if view.best:
                stamp = link(video_link(view, view.best["saniye"]), timeutil.format_duration(view.best["saniye"]))
                lines.append(f"▶️ <b>Şuradan izle:</b> {stamp} · {esc(view.best.get('neden', ''))}")
            if chapters and view.chapters:
                # Bölüm listesi uzun olabilir: açılır alıntıda durur.
                lines.append("<blockquote expandable>🗂️ <b>Bölümler</b>\n" + "\n".join(
                    f"{timeutil.format_duration(c['saniye'])} {esc(c['baslik'])}" for c in view.chapters)
                    + "</blockquote>")
            if view.read_minutes:
                lines.append(f"<i>Uzun video, yalnızca ilk {view.read_minutes} dakikasına baktım.</i>")
        return "\n".join(lines).rstrip("\n")

    for options in ({"chapters": True, "limit": None}, {"chapters": False, "limit": None},
                    {"chapters": False, "limit": 400}):
        text = build(**options)
        if visible_len(text) <= MAX_MESSAGE_CHARS:
            return text
    return text


def try_message(view: TryView) -> str:
    """"Bunu dene" görevi. Kod satırları <code> içinde, olduğu gibi gösterilir."""
    lines = [f"🧪 <b>BUNU DENE</b> · <i>{view.minutes} dk</i>", "", f"<b>{esc(view.title)}</b>",
             f"🔗 <i>İlgili haber: {esc(view.story_title)}</i>", ""]
    if view.requirements:
        lines += [f"🧰 <b>Gerekenler:</b> {esc(', '.join(view.requirements))}", ""]
    if view.steps:
        lines.append("👣 <b>Adımlar</b>")
    for number, step in enumerate(view.steps, start=1):
        lines.append(f"{keycap(number)} {esc(step['metin'])}")
        if step.get("kod"):
            lines.append(f"<code>{esc(step['kod'])}</code>")
    lines.append("")
    if view.expected:
        lines.append(f"✅ <b>Beklenen sonuç:</b> {esc(view.expected)}")
    if view.learned:
        lines.append(f"🎓 <b>Ne öğrenirsin:</b> {esc(view.learned)}")
    lines += ["", f"⚠️ <i>{TRY_WARNING}</i>"]
    return "\n".join(lines)


def try_result(done: bool) -> str:
    """Karar düğmesinden sonra görev mesajının altına eklenen satır."""
    return "<i>Yapıldı olarak işaretlendi.</i>" if done else "<i>Geçildi.</i>"


def notice_watched(watched: bool) -> str:
    return "İzlendi" if watched else "Geri alındı"


def notice_try(done: bool) -> str:
    return "Yapıldı olarak işaretlendi" if done else "Geçildi"


# --- "Tümünü göster" ve "Konu dışı" listeleri (docs/05 bölüm 3.8) ---

LIST_TITLES = {"all": "Geri kalanlar", "off": "Konu dışı sayılanlar"}
_LIST_TITLE_LIMITS = (120, 90, 60, 40)

Groups = Sequence[tuple[str, Sequence[StoryView]]]


def list_pages(groups: Groups, page_size: int) -> list[list[tuple[str, list[StoryView]]]]:
    """Gruplu listeyi sayfalara böler: sayfa başına page_size haber, her haber tam bir sayfada.

    Bir grup sayfa sınırında bölünürse grup başlığı sonraki sayfada yinelenir.
    """
    pages: list[list[tuple[str, list[StoryView]]]] = []
    current: list[tuple[str, list[StoryView]]] = []
    count = 0
    for label, views in groups:
        for view in views:
            if count == page_size:
                pages.append(current)
                current, count = [], 0
            if not current or current[-1][0] != label:
                current.append((label, []))
            current[-1][1].append(view)
            count += 1
    if current:
        pages.append(current)
    return pages


def list_message(kind: str, total: int, page_groups: Groups, page: int, pages: int) -> str:
    """Listenin bir sayfası: grup başlığı ve "• başlık kaynak" satırları. Sığmazsa başlıklar kısalır."""
    head = f"<b>{LIST_TITLES[kind]}</b> ({total})" + (f" · sayfa {page}/{pages}" if pages > 1 else "")

    def build(limit: int) -> str:
        blocks = []
        for label, views in page_groups:
            rows = [f"• {link(v.url, v.title if len(v.title) <= limit else v.title[:limit - 1].rstrip() + '…')} "
                    f"<i>{esc(v.source)}</i>" for v in views]
            blocks.append("\n".join([f"<b>{esc(label)}</b>", *rows]))
        return head + "\n\n" + "\n\n".join(blocks)

    for limit in _LIST_TITLE_LIMITS:
        text = build(limit)
        if visible_len(text) <= MAX_MESSAGE_CHARS:
            return text
    return text


def list_empty(kind: str) -> str:
    return "Bu listede gösterilecek haber kalmadı." if kind == "all" else "Konu dışı sayılan haber yok."


# --- Haftalık rapor (docs/05 bölüm 4) ---

def date_range(start: datetime, end: datetime) -> str:
    """"29 Eylül - 5 Ekim". İki tarih de yerel saatle verilir."""
    return f"{timeutil.format_date_tr(start, weekday=False)} - {timeutil.format_date_tr(end, weekday=False)}"


def weekly_health_line(calls: int, fallbacks: int, quota_days: int) -> str:
    if not calls:
        return "Model sağlığı: bu hafta gerçek model çağrısı yok."
    parts = [f"{num(calls)} çağrı"]
    parts.append(f"{fallbacks}'{_possessive(fallbacks)} yedek modelle" if fallbacks else "yedek modele düşen iş yok")
    parts.append(f"kota {quota_days} gün doldu" if quota_days else "kota dolmadı")
    return "Model sağlığı: " + ", ".join(parts) + "."


def weekly_header(start: datetime, end: datetime, *, bulletins: int, stories: int, health_line: str,
                  summary: str | None = None, notices: Sequence[str] = ()) -> str:
    """Haftalık raporun başlığı ve haftanın özeti."""
    counts = f"Bu hafta {bulletins} bülten, {num(stories)} haber." if bulletins else "Bu hafta bülten gönderilmedi."
    lines = [f"<b>Haftalık rapor · {date_range(start, end)}</b>", counts, health_line]
    lines += [f"<i>Not: {esc(notice)}</i>" for notice in notices]
    if summary:
        lines += ["", esc(summary)]
    return "\n".join(lines)


def weekly_section_failed(label: str) -> str:
    return f"{label} bölümü hazırlanamadı."


def weekly_preparing() -> str:
    return "Hazırlıyorum... Haftalık rapor birkaç dakika sürebilir."


def weekly_already_sent(sent_at: datetime | None) -> str:
    when = f" ({timeutil.format_date_tr(sent_at)} {sent_at:%H:%M})" if sent_at else ""
    return f"Bu haftanın raporu gönderildi{when}. Yeniden göndereyim mi?"


def top10_message(rows: Sequence[tuple[int, StoryView, bool]]) -> str:
    """Haftanın 10'u. rows: (numara, haber, okundu mu). ✓ okundu, · okunmadı."""
    lines = []
    for number, view, read in rows:
        lines.append(f"{number}. {'✓' if read else '·'} {category_icon(view.category)} {link(view.url, view.title)} "
                     f"<i>{category_label(view.category)}</i>")
    return "<b>Haftanın 10'u</b>\n\n" + "\n".join(lines)


def top10_empty(bulletins: int = 0) -> str:
    reason = "Bu hafta bültenlerde sıralanacak haber çıkmadı." if bulletins else \
        "Bu hafta bülten gönderilmediği için liste yok."
    return f"<b>Haftanın 10'u</b>\n{reason}"


def karne_message(*, bulletins: int, days: int, must: tuple[int, int], skim: tuple[int, int], videos: int,
                  tasks: int, votes: int, top_tags: Sequence[str], streak: int) -> str:
    """Karne (docs/05 bölüm 4.3). must ve skim: (okunan, toplam)."""
    lines = ["<b>Karnen</b>", f"Bülten: {bulletins} / {days} gün",
             f"Mutlaka oku: {must[0]} / {must[1]} okundu", f"Göz at: {skim[0]} / {skim[1]} okundu",
             f"Video: {videos} izlendi · Görev: {tasks} yapıldı · Oy: {votes}"]
    if top_tags:
        lines.append("En çok okuduğun: " + ", ".join(f"#{esc(tag)}" for tag in top_tags))
    lines.append(f"Seri: {streak} gün")
    return "\n".join(lines)


OPENROUTER_MODEL_URL = "https://openrouter.ai/{id}"
_PER_MILLION = 1_000_000


def usd_per_million(per_token: float | None) -> str:
    """Token başına dolar fiyatını milyon token başına yazar: $0.30. Fiyat yoksa "?"."""
    if per_token is None:
        return "?"
    value = round(per_token * _PER_MILLION, 4)
    # En az iki ondalık; bir sentin altındaki fiyatlarda üçüncü ondalık da yazılır ($0.075).
    text = f"{value:.3f}"
    return f"${text[:-1] if text.endswith('0') else text}"


def context_size(tokens: int | None) -> str | None:
    """1000000 → 1M, 262144 → 262K."""
    if not tokens:
        return None
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    return f"{round(tokens / 1000)}K"


def _model_price(prompt: float | None, completion: float | None) -> str:
    if prompt == 0 and completion == 0:
        return "ücretsiz"
    return f"girdi {usd_per_million(prompt)}, çıktı {usd_per_million(completion)} / 1M"


def models_message(new: Sequence[Any], changes: Sequence[Any], removed: Sequence[str],
                   intelligence: Sequence[dict[str, Any]] = (), taken_at: datetime | None = None) -> str:
    """Model durumu (docs/05 bölüm 4.6). new: ModelLine, changes: PriceChange listeleri."""
    lines = ["<b>Model durumu</b>"]
    if new:
        lines.append("Yeni modeller:")
        for model in new:
            parts = [link(OPENROUTER_MODEL_URL.format(id=model.id), model.id), _model_price(model.prompt, model.completion)]
            if context_size(model.context_length):
                parts.append(f"bağlam {context_size(model.context_length)}")
            if model.variants:
                parts.append("ayrıca " + ", ".join(esc(v) for v in model.variants))
            lines.append("• " + " · ".join(parts))
    if changes:
        lines.append("Fiyatı değişenler:")
        for change in changes:
            parts = [f"{label} {usd_per_million(pair[0])} → {usd_per_million(pair[1])}"
                     for label, pair in (("girdi", change.prompt), ("çıktı", change.completion)) if pair]
            lines.append(f"• {esc(change.id)} · " + ", ".join(parts))
    if removed:
        lines.append("Kaldırılanlar: " + ", ".join(esc(model_id) for model_id in removed))
    if not (new or changes or removed):
        lines.append("Bu hafta büyük sağlayıcılarda yeni model ya da fiyat değişikliği yok.")
    lines.append("<i>Veri: OpenRouter" + (f", {timeutil.format_date_tr(taken_at, weekday=False)}" if taken_at else "")
                 + "</i>")
    if intelligence:
        lines += ["", "<b>Zekâ endeksinde ilk 10</b>"]
        for row in intelligence:
            previous = row.get("previous_rank")
            move = (" <i>(yeni)</i>" if previous is None else
                    f" <i>(geçen hafta {previous}.)</i>" if previous != row["rank"] else "")
            creator = f" · {esc(row['creator'])}" if row.get("creator") else ""
            lines.append(f"{row['rank']}. {esc(row['name'])}{creator} · {num(row['index'], 1)}{move}")
        lines.append("<i>Veri: Artificial Analysis</i>")
    return "\n".join(lines)


def models_unavailable() -> str:
    return "Model listesinin kopyası henüz alınmadı. İlk haftalık raporla birlikte gelir; hemen görmek için /hafta."


def trending_message(rows: Sequence[tuple[str, str, int, str]]) -> str:
    """Yükselen depolar (docs/05 bölüm 4.7). rows: (sahip/depo, adres, haftalık yıldız, tek cümle)."""
    if not rows:
        return "<b>Yükselen depolar</b>\nBu hafta yükselenler arasında yapay zekâ ile ilgili depo çıkmadı."
    lines = ["<b>Yükselen depolar</b>"]
    for name, url, stars_week, note in rows:
        lines.append(f"• {link(url, name)} · bu hafta +{num(stars_week)} yıldız")
        if note:
            lines.append(f"  {esc(note)}")
    return "\n".join(lines)


# --- Kaynak raporu (docs/05 bölüm 4.5) ---

_BACK_VOWELS, _FRONT_VOWELS = "aıou", "eiöü"
_VOICELESS = "fstkçşhp"


def locative(name: str) -> str:
    """Özel ada bulunma eki: "Hacker News'te", "r/LocalLLaMA'da". Son ünlüye ve son sese bakar."""
    text = name.replace("İ", "i").replace("I", "ı").lower()
    letters = [ch for ch in text if ch.isalpha()]
    last_vowel = next((ch for ch in reversed(letters) if ch in _BACK_VOWELS + _FRONT_VOWELS), "e")
    consonant = "t" if letters and letters[-1] in _VOICELESS else "d"
    return f"{name}'{consonant}{'a' if last_vowel in _BACK_VOWELS else 'e'}"


def evidence_text(evidence: dict[str, Any]) -> str:
    """Adayın kanıtı; sayılar hesaplanan kanıtla aynıdır (docs/01 Ö10)."""
    parts = []
    hn = evidence.get("hn") or {}
    if hn.get("count"):
        points = f" (toplam {num(hn['points'])} puan)" if hn.get("points") else ""
        parts.append(f"{locative('Hacker News')} {hn['count']} kez{points}")
    parts += [f"{locative(str(name))} {count} kez" for name, count in evidence.get("reddit") or []]
    if evidence.get("newsletter"):
        parts.append(f"bültenlerde {evidence['newsletter']} kez")
    return (f"son {evidence['weeks']} haftada {evidence['days']} farklı günde anıldı: " + ", ".join(parts) + ".")


def discovery_collecting(days: int, min_days: int) -> str:
    return f"Yeni kaynak önerisi için veri birikiyor ({days} gün oldu, en az {min_days} gün gerekiyor)."


def discovery_none() -> str:
    return "Bu hafta önerilecek yeni kaynak çıkmadı."


def sources_summary(*, active: int, trial: int, contributors: Sequence[tuple[str, int]] = (),
                    notes: Sequence[str] = ()) -> str:
    """Kaynak raporunun özet mesajı. contributors: (kaynak adı, üst kademeye giren haber sayısı)."""
    lines = ["<b>Kaynak raporu</b>", f"Takip edilen: {active} ana, {trial} deneme"]
    if contributors:
        lines.append("Bu hafta en çok katkı verenler: " + ", ".join(f"{esc(name)} ({count})" for name, count in contributors))
    return "\n".join([*lines, *(esc(note) for note in notes)])


def candidate_message(*, label: str, home_url: str | None, note: str | None, evidence: dict[str, Any],
                      can_add: bool) -> str:
    """Yeni kaynak önerisi. Akışı bulunamayan site Ekle düğmesi olmadan, notla gösterilir."""
    lines = ["<b>Yeni kaynak önerisi</b>", f"<b>{link(home_url, label) if home_url else esc(label)}</b>"]
    if note:
        lines.append(esc(note))
    lines.append(f"Kanıt: {esc(evidence_text(evidence))}")
    example = evidence.get("example") or {}
    if example.get("url"):
        lines.append(f"Örnek: {link(example['url'], example.get('title') or example['url'])}")
    if not can_add:
        lines.append("<i>Akışını bulamadım, takip edilemiyor. Göz atmak istersen bağlantısı yukarıda.</i>")
    return "\n".join(lines)


def candidate_added(days: int) -> str:
    return f"Eklendi, {days} gün deneme süresinde."


def candidate_skipped(days: int) -> str:
    return f"Geçildi. {days} gün yeniden önerilmeyecek."


def candidate_never() -> str:
    return "Bir daha sorulmayacak."


def trial_ended_message(name: str, *, days: int, items: int, must: int, skim: int, up: int, down: int) -> str:
    """Deneme süresi biten kaynak (docs/05 bölüm 4.5)."""
    if not items:
        result = f"{days} günde hiç yazı gelmedi."
    else:
        tiers = [f"{count}'{_possessive(count)} {label}" for count, label in ((must, "mutlaka oku"), (skim, "göz at"))
                 if count]
        result = f"{days} günde {items} yazı. " + (f"{', '.join(tiers)} oldu." if tiers else
                                                   "Üst kademeye giren haberi olmadı.")
    return f"<b>Deneme süresi doldu: {esc(name)}</b>\n{result} Oyların: {up} olumlu, {down} olumsuz."


def trial_settled(name: str, *, kept: bool, top: int, weeks: int) -> str:
    """Yanıtsız kalan deneme kendiliğinden sonuçlandı (docs/05 bölüm 8)."""
    if kept:
        return (f"<b>{esc(name)} kalıcı kaynaklara eklendi.</b>\nDeneme sorusu {weeks} hafta yanıtsız kaldı; "
                f"{top} haberi üst kademeye girdiği için kalıcı yaptım.")
    return (f"<b>{esc(name)} duraklatıldı.</b>\nDeneme sorusu {weeks} hafta yanıtsız kaldı; hiçbir haberi üst "
            "kademeye girmediği için duraklattım. /kaynak_ekle ile yeniden açabilirsin.")


def quiet_message(name: str, days: int) -> str:
    return f"<b>Kaynak sessiz: {esc(name)}</b>\n{days} gündür yeni yazı yok."


def broken_message(name: str, days: int, error: str | None) -> str:
    detail = f" ({esc(error)})" if error else ""
    return f"<b>Kaynak yanıt vermiyor: {esc(name)}</b>\n{days} gündür çekilemiyor{detail}."


def source_kept() -> str:
    return "Kalıcı kaynaklara eklendi."


def source_removed() -> str:
    return "Çıkarıldı. Arşivdeki haberleri duruyor."


def source_paused() -> str:
    return "Duraklatıldı. /kaynak_ekle ile yeniden açabilirsin."


def source_left(days: int) -> str:
    return f"Kalsın. {days} gün yeniden sorulmayacak."


def notice_decided() -> str:
    return "Kaydedildi"


# --- /kaynaklar ve /kaynak_ekle (docs/05 bölüm 6) ---

SOURCE_KIND_LABELS = {"rss": "akış", "youtube": "YouTube kanalı", "reddit": "Reddit topluluğu"}


def sources_screen(*, main: Sequence[tuple[str, int]], trials: Sequence[tuple[str, int, int]],
                   pending: Sequence[tuple[str, str | None, bool]], paused: Sequence[str], days: int) -> str:
    """İki katmanlı kaynak listesi. main: (ad, katkı); trials: (ad, kalan gün, katkı); pending: (ad, adres, akışsız mı)."""
    lines = [f"<b>Ana kaynaklar</b> ({len(main)})",
             f"<i>Son {days} günde üst kademeye giren haber sayısına göre.</i>"]
    lines += [f"• {esc(name)} · {count}" for name, count in main if count]
    quiet = [esc(name) for name, count in main if not count]
    if quiet:
        lines.append(("Bu sürede üst kademeye girmeyenler: " if len(quiet) < len(main) else "") + ", ".join(quiet))
    lines += ["", "<b>Yeni çıkan, göz atılabilir</b>"]
    for name, left, count in trials:
        state = f"deneme, {left} gün kaldı" if left else "deneme süresi doldu, kararını bekliyor"
        lines.append(f"• {esc(name)} · {state}" + (f" · {count} haber üst kademede" if count else ""))
    for name, url, no_feed in pending:
        lines.append(f"• {link(url, name) if url else esc(name)} · " +
                     ("önerildi, akışı yok" if no_feed else "önerildi, kararını bekliyor"))
    if not trials and not pending:
        lines.append("Deneme süresinde kaynak ya da bekleyen öneri yok.")
    if paused:
        lines += ["", "<b>Duraklatılanlar</b>", ", ".join(esc(name) for name in paused)]
    lines += ["", "Yeni kaynak eklemek için: /kaynak_ekle &lt;adres&gt;"]
    text = "\n".join(lines)
    return text if visible_len(text) <= MAX_MESSAGE_CHARS else text[:MAX_MESSAGE_CHARS - 1].rsplit("\n", 1)[0] + "\n…"


def source_add_usage() -> str:
    return ("Kullanım: /kaynak_ekle &lt;adres&gt;\nSite, akış, YouTube kanalı ya da videosu, Reddit topluluğu "
            "(reddit.com/r/ad) ya da GitHub deposu (github.com/sahip/depo) adresi verebilirsin.")


def source_add_result(name: str, kind: str, outcome: str, *, trial_days: int, release: bool = False) -> str:
    label = "GitHub sürüm akışı" if release else SOURCE_KIND_LABELS.get(kind, kind)
    if outcome == "exists":
        return f"{esc(name)} zaten takipte."
    if outcome == "resumed":
        return f"{esc(name)} yeniden açıldı; sıradaki bültenden itibaren çekilecek."
    again = "yeniden " if outcome == "retrial" else ""
    return (f"{esc(name)} ({label}) {again}eklendi, {trial_days} gün deneme süresinde. "
            "Haberleri sıradaki bültenden itibaren görünür.")


def source_add_failed(reason: str) -> str:
    return (f"Bu adresi kaynak olarak ekleyemedim: {esc(reason)}. Sitenin akış (RSS ya da Atom) adresini "
            "biliyorsan onu doğrudan verebilirsin.")


def source_add_offline(reason: str) -> str:
    return f"Adrese şu an ulaşamadım ({esc(reason)}). Biraz sonra yeniden dener misin?"


# --- Öğrenme yolu (docs/05 bölüm 4.4) ---

def learning_message(*, theme: str, why: str, steps: Sequence[dict[str, Any]], project: dict[str, Any],
                     done: Any = ()) -> str:
    """Tema ve üç adım: yazı, video (ya da ikinci yazı), küçük proje. steps: verb, title, url, minutes, why."""
    lines = ["<b>Gelecek haftanın öğrenme yolu</b>", f"<b>Tema: {esc(theme)}</b>", esc(why), ""]
    for number, step in enumerate(steps, start=1):
        title = link(step["url"], step["title"]) if step.get("url") else esc(step["title"])
        minutes = f" · {step['minutes']} dk" if step.get("minutes") else ""
        lines += [f"{number}. {step['verb']}: {title}{minutes}", f"   {esc(step['why'])}"]
    number = len(steps) + 1
    lines += [f"{number}. Yap: <b>{esc(project['baslik'])}</b> · {project['sure_dk']} dk", f"   {esc(project['amac'])}"]
    lines += [f"   {chr(ord('a') + index)}. {esc(text)}" for index, text in enumerate(project["adimlar"])]
    lines.append(f"   Ortaya çıkacak: {esc(project['cikti'])}")
    return "\n".join(lines)


def learning_empty() -> str:
    return ("<b>Gelecek haftanın öğrenme yolu</b>\nBu hafta bültenlerde yol kuracak yazı çıkmadı; "
            "yol gelecek raporda hazırlanır.")


def learning_none() -> str:
    return "Henüz öğrenme yolu yok. Haftalık raporla birlikte gelir; hemen hazırlamak için /hafta."


def notice_step(done: bool) -> str:
    return "Tamamlandı" if done else "Geri alındı"


# --- Arşiv araması ve sorular (docs/01 Ö15, docs/05 bölüm 7) ---

def search_usage() -> str:
    return "Kullanım: /ara &lt;kelime&gt;\nArşivdeki haberlerde arar, model kullanmaz. Örnek: /ara yerel model"


def search_empty(query: str) -> str:
    return f"Arşivde \"{esc(query)}\" için sonuç bulamadım."


def _hit_meta(hit: Any) -> str:
    return " · ".join([esc(hit.source), *([timeutil.format_date_tr(hit.date, weekday=False)] if hit.date else [])])


def search_results(query: str, hits: Sequence[Any], *, intro: str | None = None) -> str:
    """Arama sonuçları. hits: qa.search.Hit listesi."""
    lines = [intro or f"<b>Arşivde \"{esc(query)}\"</b> ({len(hits)} sonuç)"]
    for number, hit in enumerate(hits, start=1):
        lines.append(f"{number}. {link(hit.url, hit.title)} <i>{_hit_meta(hit)}</i>")
        if hit.one_liner:
            lines.append(f"   {esc(hit.one_liner)}")
    return "\n".join(lines)


def qa_usage() -> str:
    return ("Kullanım: /sor &lt;soru&gt;\nArşivdeki haberlere dayanarak yanıtlar. Bir haber mesajına yanıt yazarak "
            "o haber hakkında da soru sorabilirsin.")


def qa_limit(limit: int) -> str:
    return f"Bugünlük soru sınırına ulaştım ({limit}). /ara ile arşivde arama yapabilirsin."


def qa_unavailable() -> str:
    return "Şu an yanıtlayamıyorum; dil modeline ulaşamadım. Biraz sonra yeniden dener misin?"


def qa_not_found() -> str:
    return "Arşivde bu konuda bir şey bulamadım. Farklı sözcüklerle /ara deneyebilirsin."


def qa_item_answer(answer: str, title: str, url: str, limit: int) -> str:
    return f"{esc(cut_sentence(answer.strip(), limit))}\n\n<i>Haber: {link(url, title)}</i>"


def qa_archive_answer(answer: str, sources: Sequence[tuple[int, str, str]], limit: int) -> str:
    """Arşiv yanıtı. sources: (numara, başlık, adres); bağlantılar modelden değil arşivden gelir."""
    text = esc(cut_sentence(answer.strip(), limit))
    if not sources:
        return text
    return text + "\n\n<b>Kaynaklar</b>\n" + "\n".join(f"[{number}] {link(url, title)}" for number, title, url in sources)


def qa_fallback_intro() -> str:
    return "Şu an yanıt yazamıyorum (dil modeline ulaşamadım). Arşivde bulduklarım:"
