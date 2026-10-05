"""Sağlayıcıdan bağımsız arayüz ve hata sınıfları."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class LLMRequest:
    system: str
    user: str
    json_schema: dict[str, Any] | None = None   # varsa yanıt bu şemaya uyan JSON olmalı
    max_output_tokens: int = 2000
    reasoning: str = "off"                      # "off" | "low" | "default"
    temperature: float | None = None            # None: sağlayıcı varsayılanı
    # Yalnızca sahte sağlayıcı ve kayıt için; gerçek adaptörler bakmaz.
    task: str = ""
    variables: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResult:
    text: str
    input_tokens: int | None
    output_tokens: int | None
    model: str
    raw_finish: str | None = None               # sağlayıcının bitiş nedeni


class LLMClient(Protocol):
    provider: str
    model: str

    async def complete(self, req: LLMRequest) -> LLMResult: ...

    async def list_models(self) -> list[str]: ...   # doktor için, desteklenmiyorsa boş liste


class LLMError(Exception):
    """Sağlayıcı ya da model hatası. Çağıran taraf yakalar ve bozulma kuralını uygular."""


class RateLimited(LLMError):
    def __init__(self, message: str = "hız sınırı", retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class AuthError(LLMError):
    """Anahtar yok ya da geçersiz."""


class Refused(LLMError):
    """Model güvenlik nedeniyle reddetti."""


class BudgetExceeded(LLMError):
    """Kendi günlük ya da rol sınırımız doldu."""


class InvalidOutput(LLMError):
    """Şemaya uymayan çıktı."""


def estimate_tokens(text: str) -> int:
    """Sağlayıcı sayı bildirmediğinde: metin uzunluğunun dörtte biri."""
    return max(1, len(text) // 4)
