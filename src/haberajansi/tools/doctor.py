"""doktor: kurulum denetimi. Şimdilik model bölümü; kalan bölümler adım 14.3'te eklenir."""
from __future__ import annotations

from dataclasses import dataclass

from haberajansi import config as config_mod
from haberajansi.config import Config
from haberajansi.llm import registry
from haberajansi.llm.base import LLMError, LLMRequest, RateLimited, Transient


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


async def run(cfg: Config) -> str:
    return format_models(await check_models(cfg), fake=registry.fake_mode())
