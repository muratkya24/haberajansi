"""Klavyeler: düğme metinleri ve callback_data biçimleri (docs/05 bölüm 5)."""
from __future__ import annotations

from collections.abc import Sequence

from haberajansi.bot.messenger import Button, Keyboard

SKIM_ROW = 4


def must_keyboard(story_id: int, url: str, discussion_url: str | None = None, *, read: bool = False,
                  vote: int = 0) -> Keyboard:
    """[Aç ↗] [Tartışma ↗] / [Okudum] [👍] [👎]. Seçili durumlar düğme metninde gösterilir."""
    links = [Button("Aç ↗", url=url)]
    if discussion_url and discussion_url != url:
        links.append(Button("Tartışma ↗", url=discussion_url))
    return [links, [
        Button("Okundu ✓" if read else "Okudum", callback_data=f"r:{story_id}"),
        Button("👍 ✓" if vote > 0 else "👍", callback_data=f"v:{story_id}:1"),
        Button("👎 ✓" if vote < 0 else "👎", callback_data=f"v:{story_id}:-1"),
    ]]


def skim_keyboard(entries: Sequence[tuple[int, int, bool]]) -> Keyboard:
    """Numaralı okundu düğmeleri. Her giriş: (numara, haber kimliği, okundu mu)."""
    buttons = [Button(f"{number} ✓" if read else str(number), callback_data=f"r:{story_id}")
               for number, story_id, read in entries]
    return [buttons[i:i + SKIM_ROW] for i in range(0, len(buttons), SKIM_ROW)]


def closing_keyboard(bulletin_id: int, *, rest: int, offtopic: int) -> Keyboard | None:
    """[Tümünü göster] [Konu dışı (N)]. Sayısı sıfır olan düğme çıkmaz."""
    row = []
    if rest:
        row.append(Button("Tümünü göster", callback_data=f"all:{bulletin_id}:1"))
    if offtopic:
        row.append(Button(f"Konu dışı ({offtopic})", callback_data=f"off:{bulletin_id}:1"))
    return [row] if row else None
