"""Anthropic adaptörü: resmî SDK ile, OpenAI uyumlu köprü kullanılmaz."""
from __future__ import annotations

from typing import Any

from haberajansi.llm.base import (
    TRANSIENT_CODES, AuthError, LLMError, LLMRequest, LLMResult, RateLimited, Refused, Transient, looks_daily,
)
from haberajansi.llm.schemas import strictify

TIMEOUT_S = 120.0
# Düşünmesi kapatılamayan modellerde düşünme token'ları max_tokens içinden harcanır.
THINKING_HEADROOM = 4000


def _no_thinking(model: str) -> bool:
    """Claude Haiku 4.5 düşünmesiz çalışır; thinking ve effort gönderilmez."""
    return "haiku" in model


class AnthropicClient:
    def __init__(self, provider: str, model: str, api_key: str, *, client: Any = None) -> None:
        self.provider = provider
        self.model = model
        try:
            import anthropic
        except ImportError as exc:
            raise LLMError("anthropic paketi kurulu değil: uv sync çalıştır.") from exc
        self._anthropic = anthropic
        # Yeniden denemeyi kendi çalıştırıcımız yapar, kayıtlar doğru tutulsun.
        self._client = client or anthropic.AsyncAnthropic(api_key=api_key, timeout=TIMEOUT_S, max_retries=0)

    def build_params(self, req: LLMRequest) -> dict[str, Any]:
        # temperature gönderilmez: güncel modeller örnekleme değişkenlerini reddediyor.
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": req.max_output_tokens,
            "system": req.system,
            "messages": [{"role": "user", "content": req.user}],
        }
        output_config: dict[str, Any] = {}
        if req.json_schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": strictify(req.json_schema)}
        if not _no_thinking(self.model):
            params["max_tokens"] += THINKING_HEADROOM
            # Düşünme kapatılamaz; derinlik effort ile ayarlanır. "default": modelin varsayılanı.
            if req.reasoning in ("off", "low"):
                output_config["effort"] = "low"
        if output_config:
            params["output_config"] = output_config
        return params

    def _map_error(self, exc: Exception) -> LLMError:
        anthropic = self._anthropic
        if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
            return AuthError("Anthropic anahtarı geçersiz ya da yetkisiz: .env içindeki ANTHROPIC_API_KEY değerini denetle.")
        if isinstance(exc, anthropic.RateLimitError):
            retry_after = None
            try:
                retry_after = float(exc.response.headers.get("retry-after"))
            except (TypeError, ValueError):
                pass
            daily = looks_daily(str(exc), retry_after)
            return RateLimited(f"Anthropic {'günlük kotası doldu' if daily else 'hız sınırı'}", retry_after, daily=daily)
        if isinstance(exc, anthropic.APITimeoutError):
            return Transient("Anthropic zaman aşımına uğradı")
        if isinstance(exc, anthropic.APIConnectionError):
            return LLMError("Anthropic sunucusuna bağlanılamadı")
        status = getattr(exc, "status_code", None)
        if status in TRANSIENT_CODES:
            return Transient(f"Anthropic geçici hata ({status})")
        return LLMError(f"Anthropic hatası ({status}): {str(exc)[:300]}")

    async def complete(self, req: LLMRequest) -> LLMResult:
        try:
            resp = await self._client.messages.create(**self.build_params(req))
        except self._anthropic.APIError as exc:
            raise self._map_error(exc) from exc
        # İçerik okunmadan önce bitiş nedenine bakılır.
        if resp.stop_reason == "refusal":
            category = getattr(getattr(resp, "stop_details", None), "category", None)
            raise Refused(f"Claude güvenlik nedeniyle reddetti{f' ({category})' if category else ''}")
        text = next((block.text for block in resp.content if block.type == "text"), "")
        usage = getattr(resp, "usage", None)
        return LLMResult(text=text, input_tokens=getattr(usage, "input_tokens", None),
                         output_tokens=getattr(usage, "output_tokens", None),
                         model=self.model, raw_finish=resp.stop_reason)

    async def list_models(self) -> list[str]:
        try:
            return [m.id async for m in self._client.models.list()]
        except self._anthropic.APIError as exc:
            raise self._map_error(exc) from exc
