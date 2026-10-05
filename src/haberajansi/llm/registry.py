"""Görevden role, rolden istemciye çözümleme. İstemciler ilk kullanımda kurulur."""
from __future__ import annotations

import os
from dataclasses import dataclass

from haberajansi import config as config_mod
from haberajansi.config import Config, ProviderSpec, RoleSpec
from haberajansi.llm.base import AuthError, LLMClient, LLMError
from haberajansi.llm.providers.fake import FakeLLM

FAKE_ENV = "HABERAJANSI_FAKE_LLM"
FAKE_PROVIDER = "fake"
FAKE_MODEL = "sahte"

_fake_mode: bool | None = None
_fake: FakeLLM | None = None
_clients: dict[tuple[str, str], LLMClient] = {}


@dataclass(frozen=True)
class ResolvedRole:
    name: str
    spec: RoleSpec            # sahte kipte sağlayıcı ve model sahte olanla değiştirilmiş hali
    provider_type: str
    limited: bool             # False: kota ve hız sınırı uygulanmaz (sahte kip)


def set_fake_mode(on: bool | None) -> None:
    """True ya da False bayrağı zorlar, None ortam değişkenine bırakır."""
    global _fake_mode
    _fake_mode = on


def fake_mode() -> bool:
    if _fake_mode is not None:
        return _fake_mode
    return os.environ.get(FAKE_ENV, "") == "1"


def fake_client() -> FakeLLM:
    """Süreçteki tek sahte sağlayıcı; testler yanıtlarını buradan belirler."""
    global _fake
    if _fake is None:
        _fake = FakeLLM(FAKE_MODEL)
    return _fake


def reset() -> None:
    global _fake, _fake_mode
    _fake = None
    _fake_mode = None
    _clients.clear()


def role_chain(cfg: Config, task: str) -> list[str]:
    """Görevin rolü ve ardından yedek roller, yinelenmeden."""
    if task not in cfg.models.tasks:
        raise LLMError(f"Bilinmeyen görev: {task}")
    primary = cfg.models.tasks[task]
    chain = [primary]
    for name in cfg.models.fallback.get(primary, []):
        if name not in chain:
            chain.append(name)
    return chain


def resolve_role(cfg: Config, name: str) -> ResolvedRole:
    spec = cfg.models.roles[name]
    if fake_mode():
        fake_spec = spec.model_copy(update={"provider": FAKE_PROVIDER, "model": FAKE_MODEL,
                                            "price_in": 0.0, "price_out": 0.0, "free_tier": True})
        return ResolvedRole(name, fake_spec, "fake", limited=False)
    return ResolvedRole(name, spec, cfg.models.providers[spec.provider].type, limited=True)


def api_key(provider_name: str, provider: ProviderSpec) -> str | None:
    """Sağlayıcının anahtarı. Anahtar gerekiyor ama yoksa Türkçe açıklamalı AuthError."""
    if not provider.api_key_env:
        return None
    value = config_mod.secret(provider.api_key_env)
    if not value:
        raise AuthError(f"'{provider_name}' sağlayıcısı için anahtar yok: .env dosyasına "
                        f"{provider.api_key_env}= satırını ekle.")
    return value


def _build(provider_name: str, provider: ProviderSpec, model: str) -> LLMClient:
    if provider.type == "gemini":
        from haberajansi.llm.providers.gemini import GeminiClient
        return GeminiClient(provider_name, model, api_key(provider_name, provider) or "")
    if provider.type == "openai_compat":
        from haberajansi.llm.providers.openai_compat import OpenAICompatClient
        return OpenAICompatClient(provider_name, model, api_key(provider_name, provider), provider.base_url)
    if provider.type == "anthropic":
        from haberajansi.llm.providers.anthropic import AnthropicClient
        return AnthropicClient(provider_name, model, api_key(provider_name, provider) or "")
    raise LLMError(f"Bilinmeyen sağlayıcı türü: {provider.type}")


def get_client(cfg: Config, role: ResolvedRole) -> LLMClient:
    if role.provider_type == "fake":
        return fake_client()
    key = (role.spec.provider, role.spec.model)
    if key not in _clients:
        _clients[key] = _build(role.spec.provider, cfg.models.providers[role.spec.provider], role.spec.model)
    return _clients[key]
