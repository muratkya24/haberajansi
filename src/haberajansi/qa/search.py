"""Arşivde tam metin araması (docs/01 Ö15). Model kullanmaz."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime

from haberajansi import timeutil
from haberajansi.db import repo_stories
from haberajansi.pipeline import compose

# Sütun ağırlıkları: başlık eşleşmesi metin eşleşmesinin önüne geçer.
WEIGHTS = (10.0, 10.0, 5.0, 3.0, 1.0)             # title, title_tr, one_liner_tr, brief_text, content_text
PREFIX_MIN_CHARS = 3
MAX_WORDS = 12
SNIPPET_TOKENS = 48
# Tek başına aranmaya değmeyen sözcükler; soru cümlelerinde eşleşmeyi bozmasınlar diye atılır.
STOPWORDS = frozenset("""ve veya ile bir bu şu o ne nasıl neden niye niçin mi mı mu mü için da de ki nedir hangi
kim kaç var yok gibi daha en çok az ya the a an of to in is are what how why and or for on""".split())
_WORD_CHARS = re.compile(r"[^\w]+", re.UNICODE)


@dataclass(frozen=True)
class Hit:
    story_id: int
    title: str
    url: str
    source: str
    date: datetime | None         # gönderildiği an (yerel)
    one_liner: str | None
    snippet: str                  # metinden eşleşen parça


def words(text: str) -> list[str]:
    """Sorgunun aranacak sözcükleri. Kesme işaretinden sonraki ek atılır ("Code'da" → "Code")."""
    result = []
    for raw in text.replace("’", "'").split():
        # Harf ve rakam dışındaki her şey ayraçtır: tırnak, yıldız, tire sorguya geçmez.
        result += [part for part in _WORD_CHARS.sub(" ", raw.split("'")[0]).split() if any(ch.isalnum() for ch in part)]
    kept = [w for w in result if w.lower() not in STOPWORDS] or result
    return list(dict.fromkeys(kept))[:MAX_WORDS]


def _term(word: str) -> str:
    """Tek sözcük, FTS sözdizimine karşı güvenli: tırnak içinde; yeterince uzunsa ek almış halleri de bulur."""
    quoted = f'"{word}"'
    return quoted + "*" if len(word) >= PREFIX_MIN_CHARS else quoted


def match_expression(text: str, *, any_word: bool = False) -> str | None:
    """MATCH ifadesi: bütün sözcükler (varsayılan) ya da herhangi biri. Aranacak sözcük yoksa None."""
    terms = [_term(word) for word in words(text)]
    if not terms:
        return None
    return (" OR " if any_word else " ").join(terms)


def _ids(conn: sqlite3.Connection, expression: str, limit: int) -> list[tuple[int, str]]:
    weights = ", ".join(str(w) for w in WEIGHTS)
    try:
        rows = conn.execute(
            f"SELECT rowid, snippet(stories_fts, 4, '', '', '…', {SNIPPET_TOKENS}) AS snip FROM stories_fts "
            f"WHERE stories_fts MATCH ? ORDER BY bm25(stories_fts, {weights}), rowid DESC LIMIT ?",
            (expression, limit)).fetchall()
    except sqlite3.OperationalError:
        return []                                         # beklenmeyen sözdizimi: sonuç yok, çökme yok
    return [(int(r["rowid"]), r["snip"] or "") for r in rows]


def search(conn: sqlite3.Connection, text: str, limit: int = 10) -> list[Hit]:
    """En ilgili haberler. Önce bütün sözcükleri içerenler, yer kalırsa herhangi birini içerenler."""
    strict = match_expression(text)
    if strict is None:
        return []
    found = dict(_ids(conn, strict, limit))
    if len(found) < limit and len(words(text)) > 1:
        for story_id, snippet in _ids(conn, match_expression(text, any_word=True) or strict, limit * 2):
            if len(found) >= limit:
                break
            found.setdefault(story_id, snippet)
    stories = repo_stories.get_many(conn, list(found))
    hits = []
    for view in compose.story_views(conn, list(found)):
        delivered = timeutil.parse_iso(stories[view.id]["delivered_at"] or stories[view.id]["created_at"])
        hits.append(Hit(story_id=view.id, title=view.title, url=view.url, source=view.source,
                        date=timeutil.to_local(delivered) if delivered else None, one_liner=view.one_liner,
                        snippet=found[view.id]))
    return hits
