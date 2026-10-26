"""Görev çıktılarının pydantic modelleri. Alan sınırları istemlerdeki kurallarla aynıdır."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CATEGORIES = ("yapay_zeka", "yazilim", "guvenlik", "donanim", "is_dunyasi", "urun", "duzenleme", "bilim", "gorus",
              "diger")
Category = Literal["yapay_zeka", "yazilim", "guvenlik", "donanim", "is_dunyasi", "urun", "duzenleme", "bilim", "gorus",
                   "diger"]
# 27 Ekim 2026 öncesinin yapay zekâ odaklı kategorileri; eski haberler yeni karşılıklarıyla gösterilir.
LEGACY_CATEGORIES = {"model": "yapay_zeka", "arac": "yapay_zeka", "uygulama": "yapay_zeka",
                     "arastirma": "yapay_zeka", "sektor": "is_dunyasi", "topluluk": "diger"}


def normalize_category(value: object) -> str:
    """Eski, tireli ya da bilinmeyen kategori anahtarını geçerli bir anahtara çevirir."""
    key = str(value or "").strip().lower().replace("-", "_")
    key = LEGACY_CATEGORIES.get(key, key)
    return key if key in CATEGORIES else "diger"


class _Out(BaseModel):
    # Model fazladan alan eklerse yok sayılır; yalnızca tanımlı alanlar kullanılır.
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


def _clip_list(limit: int):
    def clip(value: Any) -> Any:
        return value[:limit] if isinstance(value, list) else value
    return clip


# --- triage ---

class TriageItem(_Out):
    id: int
    is_tech: bool
    relevance: int = Field(ge=0, le=10)
    category: Category
    tags: list[str] = Field(default_factory=list)
    new_tag: str | None = Field(default=None, max_length=40)
    title_tr: str = Field(min_length=1, max_length=90)
    one_liner_tr: str = Field(min_length=1, max_length=160)
    actionable: bool = False

    _clip_tags = field_validator("tags", mode="before")(_clip_list(3))
    _category = field_validator("category", mode="before")(normalize_category)


class TriageOut(_Out):
    items: list[TriageItem]


# --- cluster ---

class ClusterOut(_Out):
    groups: list[list[int]]


# --- digest_extract ---

class DigestItem(_Out):
    title: str = Field(min_length=1, max_length=300)
    url: str = Field(min_length=1)
    summary: str = Field(default="", max_length=400)


class DigestExtractOut(_Out):
    items: list[DigestItem]


# --- brief ---

class Term(_Out):
    terim: str = Field(min_length=1, max_length=60)
    aciklama: str = Field(min_length=1, max_length=160)


class BriefOut(_Out):
    ne_cikti: str = Field(min_length=1, max_length=280)
    neden_onemli: str = Field(min_length=1, max_length=280)
    dikkat: str | None = Field(default=None, max_length=200)
    terimler: list[Term] = Field(default_factory=list)
    guven: Literal["tam", "kismi", "baslik"]

    _clip_terms = field_validator("terimler", mode="before")(_clip_list(2))


# --- skim_refine ---

class SkimItem(_Out):
    id: int
    title_tr: str = Field(min_length=1, max_length=90)
    one_liner_tr: str = Field(min_length=1, max_length=160)


class SkimRefineOut(_Out):
    items: list[SkimItem]


# --- community ---

class CommunityOut(_Out):
    ton: Literal["olumlu", "karisik", "olumsuz", "yetersiz"]
    topluluk: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _text_required(self) -> CommunityOut:
        if self.ton != "yetersiz" and not self.topluluk:
            raise ValueError("ton 'yetersiz' değilken topluluk alanı dolu olmalı")
        return self


# --- try ---

class TryStep(_Out):
    metin: str = Field(min_length=1, max_length=400)
    kod: str | None = Field(default=None, max_length=600)


class TryOut(_Out):
    uygun: bool
    baslik: str | None = Field(default=None, max_length=70)
    sure_dk: int | None = Field(default=None, ge=5, le=20)
    gereksinimler: list[str] | None = None
    # İstem 3-6 adım ister; istemdeki örnek tek adımlı olduğu için alt sınır 1.
    adimlar: list[TryStep] | None = Field(default=None, min_length=1, max_length=6)
    beklenen_sonuc: str | None = Field(default=None, max_length=300)
    ogrenilen: str | None = Field(default=None, max_length=300)

    _clip_reqs = field_validator("gereksinimler", mode="before")(_clip_list(4))

    @model_validator(mode="after")
    def _complete(self) -> TryOut:
        if self.uygun and not (self.baslik and self.sure_dk and self.adimlar
                               and self.beklenen_sonuc and self.ogrenilen):
            raise ValueError("uygun true iken baslik, sure_dk, adimlar, beklenen_sonuc ve ogrenilen dolu olmalı")
        return self


# --- video ---

class BestPart(_Out):
    saniye: int = Field(ge=0)
    neden: str = Field(min_length=1, max_length=200)


class Chapter(_Out):
    saniye: int = Field(ge=0)
    baslik: str = Field(min_length=1, max_length=80)


class VideoOut(_Out):
    izlemeye_deger: Literal["evet", "kismen", "hayir"]
    ozet: str = Field(min_length=1, max_length=280)
    ogreneceklerin: list[str] = Field(min_length=3, max_length=3)
    seviye: Literal["baslangic", "orta", "ileri"]
    en_iyi_bolum: BestPart | None = None
    bolumler: list[Chapter] = Field(default_factory=list)

    _clip_chapters = field_validator("bolumler", mode="before")(_clip_list(5))


# --- weekly_summary ---

class WeeklySummaryOut(_Out):
    ozet: str = Field(min_length=1, max_length=400)
    temalar: list[str] = Field(default_factory=list)

    _clip_themes = field_validator("temalar", mode="before")(_clip_list(3))


# --- learning_path ---

class PathArticle(_Out):
    id: int
    neden: str = Field(min_length=1, max_length=200)


class PathVideo(_Out):
    id: int
    tur: Literal["video", "yazi"] = "video"
    neden: str = Field(min_length=1, max_length=200)


class PathProject(_Out):
    baslik: str = Field(min_length=1, max_length=80)
    amac: str = Field(min_length=1, max_length=300)
    sure_dk: int = Field(ge=30, le=60)
    adimlar: list[str] = Field(min_length=2, max_length=6)
    cikti: str = Field(min_length=1, max_length=300)


class LearningPathOut(_Out):
    tema: str = Field(min_length=1, max_length=60)
    neden: str = Field(min_length=1, max_length=300)
    yazi: PathArticle
    video: PathVideo
    proje: PathProject


# --- qa ---

class QAItemOut(_Out):
    yanit: str = Field(min_length=1)
    metinde_var: bool = True


class QAArchiveOut(_Out):
    yanit: str = Field(min_length=1)
    kaynaklar: list[int] = Field(default_factory=list)


# --- candidate_note, trending_pick ---

class CandidateNote(_Out):
    id: int
    not_tr: str | None = Field(default=None, max_length=120)


class CandidateNoteOut(_Out):
    items: list[CandidateNote]


class TrendingPick(_Out):
    id: int
    not_tr: str = Field(min_length=1, max_length=140)


class TrendingPickOut(_Out):
    items: list[TrendingPick]

    _clip_items = field_validator("items", mode="before")(_clip_list(5))


SCHEMAS: dict[str, type[BaseModel]] = {
    "triage": TriageOut,
    "cluster": ClusterOut,
    "digest_extract": DigestExtractOut,
    "brief": BriefOut,
    "skim_refine": SkimRefineOut,
    "community": CommunityOut,
    "try": TryOut,
    "video": VideoOut,
    "weekly_summary": WeeklySummaryOut,
    "learning_path": LearningPathOut,
    "qa_item": QAItemOut,
    "qa_archive": QAArchiveOut,
    "candidate_note": CandidateNoteOut,
    "trending_pick": TrendingPickOut,
}

# Çıktı token sınırı: görev başına, en uzun geçerli yanıtın rahatça sığacağı kadar.
MAX_OUTPUT_TOKENS: dict[str, int] = {
    "triage": 6000, "cluster": 1500, "digest_extract": 3000, "brief": 1200, "skim_refine": 1500,
    "community": 600, "try": 1500, "video": 1200, "weekly_summary": 600, "learning_path": 1500,
    "qa_item": 1200, "qa_archive": 1200, "candidate_note": 600, "trending_pick": 800,
}

_STRIP_KEYS = ("maxLength", "minLength", "maximum", "minimum", "maxItems", "minItems", "title", "default")


def strictify(schema: dict[str, Any]) -> dict[str, Any]:
    """Şemadan yalnızca yapıyı bırakır: uzunluk ve aralık kısıtları atılır, her nesne
    additionalProperties=false ve bütün alanları zorunlu olur. Kısıtları yine pydantic denetler."""

    def walk(node: Any, *, names: bool = False) -> Any:
        # names: düğüm bir "properties" ya da "$defs" eşlemesi, anahtarları alan adıdır.
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        if names:
            return {k: walk(v) for k, v in node.items()}
        out = {k: walk(v, names=k in ("properties", "$defs")) for k, v in node.items() if k not in _STRIP_KEYS}
        if out.get("type") == "object" and "properties" in out:
            out["additionalProperties"] = False
            out["required"] = list(out["properties"])
        return out

    return walk(schema)


def json_schema(task: str, *, strict: bool = False) -> dict[str, Any]:
    """Sağlayıcıya verilecek JSON şeması."""
    schema = SCHEMAS[task].model_json_schema()
    return strictify(schema) if strict else schema


def truncate_sentence(text: str, limit: int) -> str:
    """Metni sınırın içinde kalan son cümle sonundan keser; cümle sonu yoksa sözcük sınırından."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if cut[-1] in ".!?":
        end = max(end, len(cut) - 1)
    if end >= limit // 3:
        return cut[:end + 1]
    space = cut[:limit - 1].rfind(" ")
    return (cut[:space] if space > 0 else cut[:limit - 1]).rstrip(" ,;:") + "…"
