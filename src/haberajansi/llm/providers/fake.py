"""Sahte sağlayıcı: anahtarsız geliştirme ve testler için belirlenimli yanıtlar."""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

from haberajansi.llm.base import LLMRequest, LLMResult, estimate_tokens
from haberajansi.llm.schemas import CATEGORIES

PREFIX = "[sahte] "
_URL = re.compile(r"https?://[^\s<>\"')\]]+")
_STAMP = re.compile(r"\[sn=(\d+)\]")
_TAG_KEY = re.compile(r"^- ([a-z0-9-]+)", re.M)


@dataclass
class FakeCall:
    task: str
    variables: dict[str, Any]
    request: LLMRequest


def _hash(text: str) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _json_list(variables: dict[str, Any], name: str) -> list[dict[str, Any]]:
    try:
        value = json.loads(variables.get(name) or "[]")
    except (TypeError, ValueError):
        return []
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


class FakeLLM:
    provider = "fake"

    def __init__(self, model: str = "sahte") -> None:
        self.model = model
        self.calls: list[FakeCall] = []
        self._scripts: dict[str, deque[Any]] = defaultdict(deque)

    # --- test yardımcıları ---

    def script(self, task: str, response: Any) -> None:
        """Görev için sıradaki yanıtı belirler: metin, JSON'a çevrilecek nesne ya da fırlatılacak hata."""
        self._scripts[task].append(response)

    def calls_for(self, task: str) -> list[FakeCall]:
        return [c for c in self.calls if c.task == task]

    def reset(self) -> None:
        self.calls.clear()
        self._scripts.clear()

    # --- LLMClient ---

    async def complete(self, req: LLMRequest) -> LLMResult:
        self.calls.append(FakeCall(req.task, dict(req.variables), req))
        queue = self._scripts.get(req.task)
        if queue:
            scripted = queue.popleft()
            if isinstance(scripted, BaseException):
                raise scripted
            text = scripted if isinstance(scripted, str) else json.dumps(scripted, ensure_ascii=False)
        else:
            text = json.dumps(self.generate(req.task, req.variables), ensure_ascii=False)
        return LLMResult(text=text, input_tokens=estimate_tokens(req.system + req.user),
                         output_tokens=estimate_tokens(text), model=self.model, raw_finish="stop")

    async def list_models(self) -> list[str]:
        return [self.model]

    # --- üretim ---

    def generate(self, task: str, variables: dict[str, Any]) -> dict[str, Any]:
        return getattr(self, f"_gen_{task}")(variables)

    def _gen_triage(self, v: dict[str, Any]) -> dict[str, Any]:
        tag_keys = _TAG_KEY.findall(str(v.get("etiket_sozlugu", "")))
        items = []
        for cand in _json_list(v, "adaylar_json"):
            title = str(cand.get("title", ""))
            h = _hash(title)
            relevance = h % 11
            items.append({
                "id": cand.get("id"),
                "is_tech": relevance >= 2,
                "relevance": relevance,
                "category": CATEGORIES[(h // 11) % len(CATEGORIES)],
                "tags": [tag_keys[(h // 97) % len(tag_keys)]] if tag_keys else [],
                "new_tag": None,
                "title_tr": _clip(PREFIX + title, 90),
                "one_liner_tr": _clip(PREFIX + (str(cand.get("snippet") or "") or title), 160),
                "actionable": h % 4 == 0,
            })
        return {"items": items}

    def _gen_cluster(self, v: dict[str, Any]) -> dict[str, Any]:
        return {"groups": []}

    def _gen_digest_extract(self, v: dict[str, Any]) -> dict[str, Any]:
        try:
            limit = min(3, int(v.get("en_cok", 3)))
        except (TypeError, ValueError):
            limit = 3
        items = []
        for line in str(v.get("baglantilar", "")).splitlines():
            match = _URL.search(line)
            if not match or len(items) >= limit:
                continue
            label = line[:match.start()].strip(" -|:\t") or "haber"
            items.append({"title": _clip(PREFIX + label, 300), "url": match.group(0),
                          "summary": _clip(PREFIX + label, 400)})
        return {"items": items}

    def _gen_brief(self, v: dict[str, Any]) -> dict[str, Any]:
        title = str(v.get("baslik", ""))
        status = str(v.get("metin_durumu", ""))
        if "yalnızca başlık" in status:
            confidence, caution = "baslik", PREFIX + "Yalnızca başlık ve kısa özet okundu."
        elif "kesildi" in status or "ilk bölümü" in status:
            confidence, caution = "kismi", PREFIX + "Metnin yalnızca bir bölümü okundu."
        else:
            confidence, caution = "tam", None
        return {"ne_cikti": _clip(f"{PREFIX}{title} hakkında ne çıktığının özeti.", 280),
                "neden_onemli": PREFIX + "Okur için neden önemli olduğunun açıklaması.",
                "dikkat": caution, "terimler": [], "guven": confidence}

    def _gen_skim_refine(self, v: dict[str, Any]) -> dict[str, Any]:
        return {"items": [{"id": n.get("id"), "title_tr": _clip(str(n.get("title_tr") or "haber"), 90),
                           "one_liner_tr": _clip(str(n.get("one_liner_tr") or "haber"), 160)}
                          for n in _json_list(v, "haberler_json")]}

    def _gen_community(self, v: dict[str, Any]) -> dict[str, Any]:
        return {"ton": "karisik", "topluluk": PREFIX + "Yorumlarda deneyenlerin bulguları ve itirazlar öne çıkıyor."}

    def _gen_try(self, v: dict[str, Any]) -> dict[str, Any]:
        return {"uygun": True, "baslik": _clip(PREFIX + str(v.get("baslik", "")), 70), "sure_dk": 15,
                "gereksinimler": [PREFIX + "Terminal"],
                "adimlar": [{"metin": PREFIX + "Resmî belgedeki kurulum adımını izle.", "kod": None},
                            {"metin": PREFIX + "Küçük bir örnek çalıştır.", "kod": None},
                            {"metin": PREFIX + "Sonucu not et.", "kod": None}],
                "beklenen_sonuc": PREFIX + "Örnek çalışır.", "ogrenilen": PREFIX + "Aracın temel kullanımı."}

    def _gen_video(self, v: dict[str, Any]) -> dict[str, Any]:
        stamps = sorted({int(s) for s in _STAMP.findall(str(v.get("dokum", "")))})
        best = {"saniye": stamps[len(stamps) // 3], "neden": PREFIX + "En değerli bölüm burada başlıyor."} if stamps else None
        step = max(1, len(stamps) // 3)
        chapters = [{"saniye": s, "baslik": f"{PREFIX}Bölüm {i + 1}"} for i, s in enumerate(stamps[::step][:3])]
        return {"izlemeye_deger": "evet", "ozet": _clip(f"{PREFIX}{v.get('baslik', '')} videosunun özeti.", 280),
                "ogreneceklerin": [f"{PREFIX}Birinci konu", f"{PREFIX}İkinci konu", f"{PREFIX}Üçüncü konu"],
                "seviye": "orta", "en_iyi_bolum": best, "bolumler": chapters}

    def _gen_weekly_summary(self, v: dict[str, Any]) -> dict[str, Any]:
        return {"ozet": PREFIX + "Haftanın ana temalarının kısa özeti.", "temalar": []}

    def _gen_learning_path(self, v: dict[str, Any]) -> dict[str, Any]:
        articles = [a.get("id") for a in _json_list(v, "aday_yazilar_json")]
        videos = [a.get("id") for a in _json_list(v, "aday_videolar_json")]
        if videos:
            video = {"id": videos[0], "tur": "video", "neden": PREFIX + "Konuyu uygulamalı gösteriyor."}
        else:
            video = {"id": articles[1] if len(articles) > 1 else 0, "tur": "yazi", "neden": PREFIX + "Uygun video yok."}
        return {"tema": PREFIX + "Haftanın teması", "neden": PREFIX + "Odak ile haftanın malzemesi kesişiyor.",
                "yazi": {"id": articles[0] if articles else 0, "neden": PREFIX + "Temeli anlatıyor."},
                "video": video,
                "proje": {"baslik": PREFIX + "Küçük proje", "amac": PREFIX + "Konuyu uygulamak.", "sure_dk": 45,
                          "adimlar": [PREFIX + "Ortamı hazırla.", PREFIX + "Örneği yaz.", PREFIX + "Sonucu değerlendir."],
                          "cikti": PREFIX + "Çalışan küçük bir örnek."}}

    def _gen_qa_item(self, v: dict[str, Any]) -> dict[str, Any]:
        return {"yanit": _clip(f"{PREFIX}{v.get('soru', '')} sorusunun yanıtı.", 600), "metinde_var": True}

    def _gen_qa_archive(self, v: dict[str, Any]) -> dict[str, Any]:
        numbers = sorted({int(n) for n in re.findall(r"^\[(\d+)\]", str(v.get("parcalar", "")), re.M)})[:2]
        refs = " ".join(f"[{n}]" for n in numbers)
        return {"yanit": _clip(f"{PREFIX}{v.get('soru', '')} sorusunun arşivden yanıtı. {refs}".strip(), 600),
                "kaynaklar": numbers}

    def _gen_candidate_note(self, v: dict[str, Any]) -> dict[str, Any]:
        return {"items": [{"id": c.get("id"), "not_tr": PREFIX + "Yapay zekâ mühendisliği konularında yazıyor."}
                          for c in _json_list(v, "adaylar_json")]}

    def _gen_trending_pick(self, v: dict[str, Any]) -> dict[str, Any]:
        return {"items": [{"id": d.get("id"), "not_tr": _clip(PREFIX + str(d.get("description") or d.get("name") or "depo"), 140)}
                          for d in _json_list(v, "depolar_json")[:5]]}
