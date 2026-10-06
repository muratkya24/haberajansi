"""Klavyeler: düğme metinleri ve callback_data biçimleri (docs/05 bölüm 5)."""
from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence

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


def video_keyboard(item_id: int, story_id: int, url: str, *, watched: bool = False, vote: int = 0) -> Keyboard:
    """[Aç ↗] [İzledim] [👍] [👎]."""
    return [[Button("Aç ↗", url=url),
             Button("İzlendi ✓" if watched else "İzledim", callback_data=f"w:{item_id}"),
             Button("👍 ✓" if vote > 0 else "👍", callback_data=f"v:{story_id}:1"),
             Button("👎 ✓" if vote < 0 else "👎", callback_data=f"v:{story_id}:-1")]]


def try_keyboard(task_id: int) -> Keyboard:
    """[Yaptım] [Geç]. Karardan sonra klavye kaldırılır."""
    return [[Button("Yaptım", callback_data=f"t:{task_id}:d"), Button("Geç", callback_data=f"t:{task_id}:s")]]


def candidate_keyboard(candidate_id: int, *, can_add: bool = True) -> Keyboard:
    """[Ekle (deneme)] [Geç] [Bir daha sorma]. Akışı bulunamayan adayda Ekle düğmesi yoktur."""
    row = [Button("Ekle (deneme)", callback_data=f"c:{candidate_id}:a")] if can_add else []
    return [[*row, Button("Geç", callback_data=f"c:{candidate_id}:s"),
             Button("Bir daha sorma", callback_data=f"c:{candidate_id}:n")]]


def trial_keyboard(source_id: int) -> Keyboard:
    """[Kalıcı yap] [Çıkar]: deneme süresi biten kaynak."""
    return [[Button("Kalıcı yap", callback_data=f"s:{source_id}:k"), Button("Çıkar", callback_data=f"s:{source_id}:x")]]


def quiet_keyboard(source_id: int) -> Keyboard:
    """[Duraklat] [Kalsın]: susmuş ya da bozulmuş kaynak."""
    return [[Button("Duraklat", callback_data=f"s:{source_id}:p"), Button("Kalsın", callback_data=f"s:{source_id}:o")]]


def learning_keyboard(path_id: int, done: Collection[int] = ()) -> Keyboard:
    """[1 tamam] [2 tamam] [3 tamam]: öğrenme yolunun adımları, aç-kapa."""
    return [[Button(f"{step} tamam ✓" if step in done else f"{step} tamam", callback_data=f"lp:{path_id}:{step}")
             for step in (1, 2, 3)]]


def pager_keyboard(kind: str, bulletin_id: int, page: int, pages: int) -> Keyboard | None:
    """[◀ Önceki] [2/3] [Sonraki ▶]. Tek sayfalık listede klavye yoktur. kind: all ya da off."""
    if pages <= 1:
        return None
    row = []
    if page > 1:
        row.append(Button("◀ Önceki", callback_data=f"{kind}:{bulletin_id}:{page - 1}"))
    row.append(Button(f"{page}/{pages}", callback_data=f"{kind}:{bulletin_id}:{page}"))
    if page < pages:
        row.append(Button("Sonraki ▶", callback_data=f"{kind}:{bulletin_id}:{page + 1}"))
    return [row]


def resend_keyboard(bulletin_id: int) -> Keyboard:
    return [[Button("Yeniden gönder", callback_data=f"resend:{bulletin_id}")]]


TAG_ROW = 2


def tags_keyboard(tags: Sequence[tuple[str, str, bool]], suggestions: Sequence[tuple[str, str]] = ()) -> Keyboard:
    """Etiket sözlüğü: her etiket bir aç-kapa düğmesi (anahtar, ad, açık mı). Öneriler en altta."""
    buttons = [Button(f"{label} ✓" if on else label, callback_data=f"tag:{key}") for key, label, on in tags]
    rows = [buttons[i:i + TAG_ROW] for i in range(0, len(buttons), TAG_ROW)]
    rows += [[Button(f"Ekle: {name}", callback_data=f"tagadd:{key}")] for key, name in suggestions]
    return rows


def _plain(text: str) -> str:
    return text.removesuffix(" ✓")


def restate(keyboard: Keyboard | None, *, read: Collection[int] = (), votes: Mapping[int, int] | None = None,
            watched: Collection[int] = (), steps: Mapping[int, Collection[int]] | None = None) -> Keyboard | None:
    """Kayıtlı klavyeyi güncel durumla yeniden çizer: okundu, oy, izlendi ve adım düğmelerinin metni değişir."""
    if not keyboard:
        return keyboard
    votes = votes or {}
    rows = []
    for row in keyboard:
        buttons = []
        for button in row:
            prefix, *args = (button.callback_data or "").split(":")
            text = button.text
            if prefix == "r" and args:
                on = int(args[0]) in read
                base = _plain(text)
                text = (f"{base} ✓" if on else base) if base.isdigit() else ("Okundu ✓" if on else "Okudum")
            elif prefix == "v" and len(args) == 2:
                on = votes.get(int(args[0]), 0) == int(args[1])
                text = f"{_plain(text)} ✓" if on else _plain(text)
            elif prefix == "w" and args:
                text = "İzlendi ✓" if int(args[0]) in watched else "İzledim"
            elif prefix == "lp" and len(args) == 2:
                on = int(args[1]) in (steps or {}).get(int(args[0]), ())
                text = f"{_plain(text)} ✓" if on else _plain(text)
            buttons.append(Button(text, callback_data=button.callback_data, url=button.url))
        rows.append(buttons)
    return rows
