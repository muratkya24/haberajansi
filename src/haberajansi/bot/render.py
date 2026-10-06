"""Kullanıcıya görünen bütün metin şablonları. Başka modül Telegram metni üretmez."""
from __future__ import annotations

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from haberajansi import timeutil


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


def free_text_hint() -> str:
    return "Şimdilik yalnızca komutları anlıyorum. Komutların listesi: /yardim"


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


# --- Komut satırı: eşleştirme ---

def cli_pairing_started(minutes: int) -> str:
    return f"Telegram'da botuna /start yaz. {minutes} dakika bekliyorum (vazgeçmek için Ctrl-C)."


def cli_paired(name: str) -> str:
    return f"Eşleşti: {name}"


def cli_pairing_timeout() -> str:
    return "Süre doldu, kimse /start yazmadı. Yeniden denemek için: uv run haberajansi eslestir"


def cli_not_paired() -> str:
    return "Sahip eşleştirilmemiş. Önce: uv run haberajansi eslestir"


def cli_dry_hint() -> str:
    return "Telegram'a göndermeden önizleme için: uv run haberajansi bulten --kuru"


def cli_already_paired(name: str) -> str:
    return f"Zaten eşleşmiş: {name}. Sahibi değiştirmek için: uv run haberajansi eslestir --sifirla"


# --- Günlük bülten şablonları (docs/05 bölüm 3) ---

MAX_MESSAGE_CHARS = 3800
CATEGORY_LABELS = {"model": "Model", "arac": "Araç", "uygulama": "Uygulama", "arastirma": "Araştırma",
                   "sektor": "Sektör", "gorus": "Görüş", "topluluk": "Topluluk", "diger": "Diğer"}
UNREAD_NOTE = "Tam metni okuyamadım, özet başlık ve akış özetine dayanıyor."
_SENTENCE_END = (". ", "! ", "? ")
_HTML_TAG = re.compile(r"<[^>]+>")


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


def greeting(hour: int) -> str:
    return "Günaydın" if hour < 12 else "İyi günler" if hour < 18 else "İyi akşamlar"


def window_note(start: datetime, end: datetime) -> str:
    """Uzun aradan sonraki bültende kapsanan aralık. İki tarih de yerel saatle verilir."""
    days = max(1, round((end - start).total_seconds() / 86400))
    first = start.day if start.month == end.month else timeutil.format_date_tr(start, weekday=False)
    return (f"Son bülten {days} gün önceydi, bu bülten {first}-{timeutil.format_date_tr(end, weekday=False)} "
            "arasını kapsıyor.")


def header(now: datetime, *, minutes: int, items: int, stories: int, focus: Sequence[str] = (),
           notices: Sequence[str] = (), calm: bool = False, span_note: str | None = None) -> str:
    """Başlık mesajı. now yerel saattir."""
    lines = [f"<b>{greeting(now.hour)} · {timeutil.format_date_tr(now)}</b>",
             f"Okuma süresi yaklaşık {minutes} dk · {items} madde tarandı, {stories} haber"]
    if span_note:
        lines.append(esc(span_note))
    if focus:
        lines.append("Odak: " + " ".join(f"#{esc(tag)}" for tag in focus))
    if calm:
        lines.append("Bugün sakin. Mutlaka okunması gereken bir şey yok.")
    lines += [f"<i>Not: {esc(notice)}</i>" for notice in notices]
    return "\n".join(lines)


def _meta(view: StoryView, *, minutes: bool) -> str:
    parts = [f"#{esc(tag)}" for tag in view.tags[:2]]
    parts.append(CATEGORY_LABELS.get(view.category, CATEGORY_LABELS["diger"]))
    if view.source_count > 1:
        parts.append(f"{view.source_count} kaynak")
    if minutes and view.minutes:
        parts.append(f"{view.minutes} dk")
    return " · ".join(parts)


def must_message(number: int, view: StoryView) -> str:
    """"Mutlaka oku" mesajı. Sığmazsa önce terimler, sonra topluluk satırı atılır, sonra alanlar kısalır."""
    head = [f"<b>{number} · {esc(view.title)}</b>", _meta(view, minutes=True)]
    if view.rerisen:
        head.append("<i>Dün geri kalanlar arasındaydı, bugün öne çıktı.</i>")
    foot = f"Kaynak: {esc(view.source)}"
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
            body.append(f"<b>Ne çıktı:</b> {clip(brief['ne_cikti'])}")
            body.append(f"<b>Neden önemli:</b> {clip(brief['neden_onemli'])}")
            unread = brief.get("guven") == "baslik"
            if brief.get("dikkat"):
                body.append(f"<b>Dikkat:</b> {clip(brief['dikkat'])}")
                if unread:
                    body.append(f"<i>{UNREAD_NOTE}</i>")
            elif unread:
                body.append(f"<b>Dikkat:</b> {UNREAD_NOTE}")
            if community and view.community and view.community.get("text"):
                where = f"{esc(view.community.get('platform', ''))}, {view.community.get('count', 0)} yorum"
                body.append(f"<b>Topluluk:</b> {clip(view.community['text'])} <i>({where})</i>")
            if terms:
                body += [f"<i>Terim</i> · <b>{esc(t['terim'])}</b>: {esc(t['aciklama'])}"
                         for t in brief.get("terimler") or []]
        return "\n".join(head) + "\n\n" + "\n".join(body) + ("\n\n" if body else "") + foot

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
            line = f"{start + offset}. {link(view.url, view.title)}"
            detail = f"<i>{_meta(view, minutes=False)}</i>"
            if offset < with_liner and view.one_liner:
                detail = f"{esc(view.one_liner)} {detail}"
            blocks.append(f"{line}\n   {detail}")
        return "<b>Göz at</b>\n\n" + "\n\n".join(blocks)

    for with_liner in range(len(views), -1, -1):
        text = build(with_liner)
        if visible_len(text) <= MAX_MESSAGE_CHARS:
            return text
    return text


def focus_message(focus: Sequence[str], views: Sequence[StoryView]) -> str:
    lines = [f"• {link(v.url, v.title)} <i>{esc(v.source)}</i>" for v in views]
    return f"<b>Odağın: {' '.join('#' + esc(t) for t in focus)}</b>\n\n" + "\n".join(lines)


def tools_message(views: Sequence[StoryView]) -> str:
    lines = [f"• {link(v.url, v.title)}" + (f": {esc(v.one_liner)}" if v.one_liner else "") for v in views]
    return "<b>Araçlar</b>\n" + "\n".join(lines)


def closing(*, stories: int, videos: int, digests: int, offtopic: int) -> str | None:
    """Kapanış satırı. Sayılar yalnızca listede kalanları sayar. Gösterilecek bir şey yoksa None."""
    parts = [text for count, text in ((stories, f"{stories} haber"), (videos, f"{videos} video"),
                                      (digests, f"{digests} bülten sayısı")) if count]
    if parts:
        return f"Geri kalan {join_tr(parts)} aşağıda."
    if offtopic:
        return f"Konu dışı sayılan {offtopic} haber aşağıda."
    return None


def raw_bulletin(now: datetime, reason: str, views: Sequence[StoryView], notices: Sequence[str] = ()) -> str:
    """Model yokken gönderilen özetsiz bülten (docs/05 bölüm 3.9)."""
    lines = [f"<b>{greeting(now.hour)} · {timeutil.format_date_tr(now)}</b>",
             f"<i>Dil modeli şu an kullanılamıyor ({esc(reason)}). Bugünkü bülten özetsiz, "
             "başlıklar popülerliğe göre sıralı.</i>"]
    lines += [f"<i>Not: {esc(notice)}</i>" for notice in notices]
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
    """"Günün videosu". Sığmazsa önce bölümler satırı atılır, sonra özet kısalır."""
    meta = [esc(view.channel)]
    if view.minutes:
        meta.append(f"{view.minutes} dk")
    if view.level:
        meta.append(f"Seviye: {LEVEL_LABELS.get(view.level, esc(view.level))}")

    def build(*, chapters: bool, limit: int | None) -> str:
        lines = ["<b>Günün videosu</b>", f"<b>{esc(view.title)}</b>", " · ".join(meta), "",
                 esc(cut_sentence(view.summary, limit) if limit else view.summary)]
        if view.learn:
            lines += ["", "Şunları öğrenirsin:", *(f"• {esc(point)}" for point in view.learn)]
        lines.append("")
        if not view.has_transcript:
            lines.append(f"<i>{NO_TRANSCRIPT_NOTE}</i>")
        else:
            if view.best:
                stamp = link(video_link(view, view.best["saniye"]), timeutil.format_duration(view.best["saniye"]))
                lines.append(f"<b>Şuradan izle:</b> {stamp} · {esc(view.best.get('neden', ''))}")
            if chapters and view.chapters:
                lines.append("Bölümler: " + " · ".join(
                    f"{timeutil.format_duration(c['saniye'])} {esc(c['baslik'])}" for c in view.chapters))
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
    lines = [f"<b>Bunu dene · {view.minutes} dk</b>", f"<b>{esc(view.title)}</b>",
             f"İlgili haber: {esc(view.story_title)}", ""]
    if view.requirements:
        lines += [f"Gerekenler: {esc(', '.join(view.requirements))}", ""]
    for number, step in enumerate(view.steps, start=1):
        lines.append(f"{number}. {esc(step['metin'])}")
        if step.get("kod"):
            lines.append(f"   <code>{esc(step['kod'])}</code>")
    lines.append("")
    if view.expected:
        lines.append(f"Beklenen sonuç: {esc(view.expected)}")
    if view.learned:
        lines.append(f"Ne öğrenirsin: {esc(view.learned)}")
    lines.append(f"<i>{TRY_WARNING}</i>")
    return "\n".join(lines)


def try_result(done: bool) -> str:
    """Karar düğmesinden sonra görev mesajının altına eklenen satır."""
    return "<i>Yapıldı olarak işaretlendi.</i>" if done else "<i>Geçildi.</i>"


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
