"""İstem yükleyici: prompts/<görev>.md, ---USER--- ayrımı, {{değişken}} yerleştirme."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from haberajansi import paths

USER_MARKER = "---USER---"
COMMON = "ortak"
_VAR = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
_CONTENT_TAG = re.compile(r"<\s*/?\s*icerik\s*>", re.I)

# Görev başına isteme verilen değişkenler ({{ortak}} hariç).
TASK_VARIABLES: dict[str, tuple[str, ...]] = {
    "triage": ("profil", "etiket_sozlugu", "adaylar_json"),
    "cluster": ("basliklar_json",),
    "digest_extract": ("en_cok", "bulten_adi", "sayi_basligi", "baglantilar", "metin"),
    "brief": ("profil", "metin_durumu", "baslik", "kaynak", "diger_basliklar", "metin"),
    "skim_refine": ("haberler_json",),
    "community": ("baslik", "platform", "yorum_sayisi", "yorumlar"),
    "try": ("profil", "baslik", "metin"),
    "video": ("profil", "dokum_durumu", "baslik", "kanal", "dokum"),
    "weekly_summary": ("etiket_sozlugu", "haberler"),
    "learning_path": ("profil", "odak", "etiket_dagilimi", "bitmemis", "aday_yazilar_json", "aday_videolar_json"),
    "qa_item": ("profil", "en_cok_karakter", "soru", "baslik", "ozet", "metin"),
    "qa_archive": ("en_cok_karakter", "soru", "parcalar"),
    "candidate_note": ("adaylar_json",),
    "trending_pick": ("profil", "depolar_json"),
}


class PromptError(Exception):
    """İstem dosyası eksik ya da değişken verilmemiş."""


@dataclass(frozen=True)
class PromptTemplate:
    task: str
    system: str
    user: str

    @property
    def variables(self) -> set[str]:
        return (set(_VAR.findall(self.system)) | set(_VAR.findall(self.user))) - {COMMON}


def _read(name: str) -> str:
    path = paths.prompts_dir() / name
    if not path.is_file():
        raise PromptError(f"İstem dosyası bulunamadı: {path}")
    return path.read_text(encoding="utf-8")


def load(task: str) -> PromptTemplate:
    raw = _read(f"{task}.md")
    if USER_MARKER not in raw:
        raise PromptError(f"prompts/{task}.md içinde {USER_MARKER} satırı yok.")
    system, user = raw.split(USER_MARKER, 1)
    return PromptTemplate(task=task, system=system.strip(), user=user.strip())


def sanitize(value: Any) -> str:
    """Dış içerik etiketleri kapatıp açamasın diye <icerik> dizgileri silinir."""
    text = value if isinstance(value, str) else str(value)
    while True:
        cleaned = _CONTENT_TAG.sub("", text)
        if cleaned == text:
            return cleaned
        text = cleaned


def render(task: str, variables: dict[str, Any]) -> tuple[str, str]:
    """(sistem iletisi, kullanıcı iletisi). Eksik değişken PromptError verir."""
    template = load(task)
    missing = sorted(template.variables - set(variables))
    if missing:
        raise PromptError(f"'{task}' istemi için eksik değişken: {', '.join(missing)}")
    values = {name: sanitize(value) for name, value in variables.items()}
    values[COMMON] = _read("_ortak.md").strip()

    # Tek geçiş: değişken değerinin içindeki {{...}} yeniden açılmaz.
    def fill(text: str) -> str:
        return _VAR.sub(lambda m: values[m.group(1)], text)

    return fill(template.system), fill(template.user)


def hype_words() -> list[str]:
    """Abartı listesi: prompts/_abarti.txt, satır başına bir ifade."""
    path = paths.prompts_dir() / "_abarti.txt"
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]
