"""Kuru çalıştırma önizlemesi: bültenin mesajları out/bulten-YYYY-AA-GG.html dosyasına yazılır."""
from __future__ import annotations

import html
import sqlite3
from pathlib import Path

from haberajansi import config as config_mod
from haberajansi import paths
from haberajansi.bot import alerts
from haberajansi.bot.messenger import keyboard_from_json
from haberajansi.bot.render import StoryView, link
from haberajansi.db import repo_bulletins
from haberajansi.db.repo_bulletins import Bulletin
from haberajansi.pipeline import compose

_STYLE = """
body { font: 15px/1.45 -apple-system, "Helvetica Neue", sans-serif; background: #e8edf2; color: #111; margin: 0; padding: 24px; }
main { max-width: 640px; margin: 0 auto; }
h1 { font-size: 18px; } h2 { font-size: 16px; margin-top: 32px; } h3 { font-size: 14px; margin: 16px 0 4px; }
.meta { color: #556; font-size: 13px; }
.msg { background: #fff; border-radius: 12px; padding: 12px 14px; margin: 12px 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.msg .label { display: block; color: #889; font-size: 11px; text-transform: uppercase; letter-spacing: .04em; white-space: normal; }
.keys { white-space: normal; margin-top: 10px; }
.row { display: flex; gap: 6px; margin-top: 6px; }
.key { flex: 1; text-align: center; background: #eef2f6; border-radius: 8px; padding: 6px 4px; font-size: 13px; color: #245; }
ul { background: #fff; border-radius: 12px; padding: 10px 14px 10px 30px; margin: 4px 0; }
li { margin: 3px 0; } a { color: #1a5fb4; text-decoration: none; }
blockquote { margin: 0; padding: 6px 10px; border-left: 3px solid #5b9bd5; background: #f1f6fb; border-radius: 0 8px 8px 0; }
.lp { display: block; white-space: normal; background: #dfe8f1; color: #456; border-radius: 8px; padding: 26px 10px;
      margin-bottom: 8px; text-align: center; font-size: 12px; }
"""
SECTION_LABELS = {"header": "Başlık", "must": "Mutlaka oku", "skim": "Göz at", "focus": "Odağın", "tools": "Araçlar",
                  "closing": "Kapanış", "raw": "Ham bülten", "video": "Günün videosu", "try": "Bunu dene",
                  "top10": "Haftanın 10'u", "karne": "Karne", "models": "Model durumu", "trending": "Yükselen depolar",
                  "discovery": "Kaynak raporu", "candidate": "Kaynak önerisi", "trial": "Deneme süresi",
                  "quiet": "Sessiz kaynak", "learning": "Öğrenme yolu"}
KIND_LABELS = {"daily": ("bulten", "Bülten önizlemesi"), "weekly": ("haftalik", "Haftalık rapor önizlemesi")}


def _keyboard_html(keyboard_json: str | None) -> str:
    keyboard = keyboard_from_json(keyboard_json)
    if not keyboard:
        return ""
    rows = []
    for row in keyboard:
        # Düğmeler etiket olarak görünür; geri çağrı verisi ipucu olarak durur.
        cells = "".join(f'<span class="key" title="{html.escape(b.url or b.callback_data or "", quote=True)}">'
                        f'{html.escape(b.text)}</span>' for b in row)
        rows.append(f'<div class="row">{cells}</div>')
    return f'<div class="keys">{"".join(rows)}</div>'


def _list_html(title: str, views: list[StoryView]) -> str:
    if not views:
        return ""
    parts = [f"<h2>{html.escape(title)} ({len(views)})</h2>"]
    for label, group in compose.grouped(views):
        parts.append(f"<h3>{html.escape(label)}</h3><ul>")
        parts += [f"<li>{link(v.url, v.title)} <i>{html.escape(v.source)}</i></li>" for v in group]
        parts.append("</ul>")
    return "\n".join(parts)


def render_preview(conn: sqlite3.Connection, bulletin: Bulletin) -> str:
    """Her mesaj bir kutu; altında düğmelerin açacağı listeler."""
    sections = repo_bulletins.entries(conn, bulletin.id)
    boxes = []
    for message in repo_bulletins.messages(conn, bulletin.id):
        label = SECTION_LABELS.get(message["section"], message["section"])
        # Telegram bu adresin görselini mesajın üstünde gösterir; önizlemede yeri işaretlenir.
        preview = (f'<span class="lp">Bağlantı önizlemesi (görsel): {html.escape(message["preview_url"])}</span>'
                   if message["preview_url"] else "")
        boxes.append(f'<div class="msg"><span class="label">{html.escape(label)}</span>{preview}{message["body"]}'
                     f'{_keyboard_html(message["keyboard"])}</div>')
    stats = bulletin.stats
    meta = (f"Kuru çalıştırma, Telegram'a gönderilmedi · pencere {bulletin.window_start} – {bulletin.window_end} · "
            f"{stats.get('items_scanned', 0)} madde, {stats.get('stories', 0)} haber, {len(boxes)} mesaj")
    # Kuru çalıştırmada uyarılar gönderilmez; gerçek çalıştırmada gidecek olanlar sonda listelenir.
    pending = alerts.due(conn, config_mod.get(), bulletin)
    alert_html = ""
    if pending:
        rows = "".join(f"<li>{a.text}</li>" for a in pending)
        alert_html = f"<h2>Gönderilecek model uyarıları ({len(pending)})</h2><ul>{rows}</ul>"
    daily = bulletin.kind == "daily"
    remaining = compose.story_views(conn, compose.remaining_ids(sections)) if daily else []
    offtopic = compose.story_views(conn, sections.get("offtopic", [])) if daily else []
    title = KIND_LABELS[bulletin.kind][1]
    return "\n".join([
        "<!doctype html>", '<html lang="tr"><head><meta charset="utf-8">',
        f"<title>{title} {html.escape(bulletin.period_key)}</title><style>{_STYLE}</style></head>",
        f"<body><main><h1>{title} · {html.escape(bulletin.period_key)}</h1>",
        f'<p class="meta">{html.escape(meta)}</p>', *boxes,
        _list_html("Tümünü göster", remaining), _list_html("Konu dışı", offtopic), alert_html,
        "</main></body></html>"])


def write_preview(conn: sqlite3.Connection, bulletin: Bulletin) -> Path:
    path = paths.out_dir() / f"{KIND_LABELS[bulletin.kind][0]}-{bulletin.period_key}.html"
    path.write_text(render_preview(conn, bulletin), encoding="utf-8")
    return path
