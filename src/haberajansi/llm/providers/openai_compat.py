"""OpenAI uyumlu adaptör: OpenAI, DeepSeek, OpenRouter ve Ollama için ortak (sohbet tamamlama)."""
from __future__ import annotations

from typing import Any

from haberajansi.llm.base import (
    TRANSIENT_CODES, AuthError, LLMError, LLMRequest, LLMResult, RateLimited, Refused, Transient, looks_daily,
)

TIMEOUT_S = 120
# Yanıt biçimi basamakları: JSON şeması, düz JSON kipi, yalnızca istemdeki yönerge.
FORMAT_MODES = ("json_schema", "json_object", "none")
# Sağlayıcı başına çalışan biçim ve çıktı sınırı parametresi; süreç boyunca hatırlanır.
_format_mode: dict[str, str] = {}
_token_param: dict[str, str] = {}


def reset_memory() -> None:
    _format_mode.clear()
    _token_param.clear()


class OpenAICompatClient:
    def __init__(self, provider: str, model: str, api_key: str | None, base_url: str | None, *,
                 client: Any = None) -> None:
        self.provider = provider
        self.model = model
        self.base_url = base_url
        try:
            import openai
        except ImportError as exc:
            raise LLMError("openai paketi kurulu değil: uv sync çalıştır.") from exc
        self._openai = openai
        # Anahtarsız sunucular (Ollama) için SDK yine de boş olmayan bir değer ister.
        self._client = client or openai.AsyncOpenAI(api_key=api_key or "yok", base_url=base_url,
                                                    timeout=TIMEOUT_S, max_retries=0)

    def build_params(self, req: LLMRequest) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}],
            _token_param.get(self.provider, "max_completion_tokens"): req.max_output_tokens,
        }
        if req.json_schema is not None:
            mode = _format_mode.get(self.provider, FORMAT_MODES[0])
            if mode == "json_schema":
                params["response_format"] = {"type": "json_schema", "json_schema": {
                    "name": "cikti", "schema": req.json_schema, "strict": False}}
            elif mode == "json_object":
                params["response_format"] = {"type": "json_object"}
        if req.temperature is not None:
            params["temperature"] = req.temperature
        # Uyumlu sunucuların çoğu reasoning_effort tanımaz; yalnızca OpenAI'ın kendisine gönderilir.
        if req.reasoning == "low" and self.provider == "openai":
            params["reasoning_effort"] = "low"
        return params

    def _map_error(self, exc: Exception) -> LLMError:
        openai = self._openai
        if isinstance(exc, openai.RateLimitError):
            retry_after = None
            try:
                retry_after = float(exc.response.headers.get("retry-after"))
            except (TypeError, ValueError):
                pass
            daily = looks_daily(str(exc), retry_after)
            return RateLimited(f"{self.provider} {'günlük kotası doldu' if daily else 'hız sınırı'}",
                               retry_after, daily=daily)
        if isinstance(exc, (openai.AuthenticationError, openai.PermissionDeniedError)):
            return AuthError(f"'{self.provider}' anahtarı geçersiz ya da yetkisiz: .env dosyasını denetle.")
        if isinstance(exc, openai.APITimeoutError):
            return Transient(f"{self.provider} zaman aşımına uğradı")
        if isinstance(exc, openai.APIConnectionError):
            return LLMError(f"{self.provider} sunucusuna bağlanılamadı ({self.base_url})")
        status = getattr(exc, "status_code", None)
        if status in TRANSIENT_CODES:
            return Transient(f"{self.provider} geçici hata ({status})")
        return LLMError(f"{self.provider} hatası ({status}): {str(exc)[:300]}")

    def _downgrade(self, req: LLMRequest, exc: Exception) -> bool:
        """400 yanıtına göre parametreleri bir basamak düşürür. Düşürülecek şey kalmadıysa False."""
        message = str(exc).lower()
        if "max_completion_tokens" in message and _token_param.get(self.provider) != "max_tokens":
            _token_param[self.provider] = "max_tokens"
            return True
        mode = _format_mode.get(self.provider, FORMAT_MODES[0])
        if req.json_schema is not None and mode != FORMAT_MODES[-1]:
            _format_mode[self.provider] = FORMAT_MODES[FORMAT_MODES.index(mode) + 1]
            return True
        return False

    async def complete(self, req: LLMRequest) -> LLMResult:
        openai = self._openai
        while True:
            try:
                resp = await self._client.chat.completions.create(**self.build_params(req))
                break
            except openai.BadRequestError as exc:
                if not self._downgrade(req, exc):
                    raise self._map_error(exc) from exc
            except openai.APIError as exc:
                raise self._map_error(exc) from exc
        if not resp.choices:
            raise LLMError(f"{self.provider} boş yanıt döndürdü")
        choice = resp.choices[0]
        if choice.finish_reason == "content_filter" or getattr(choice.message, "refusal", None):
            raise Refused(f"{self.provider} yanıtı güvenlik nedeniyle engelledi")
        usage = getattr(resp, "usage", None)
        return LLMResult(text=choice.message.content or "",
                         input_tokens=getattr(usage, "prompt_tokens", None),
                         output_tokens=getattr(usage, "completion_tokens", None),
                         model=self.model, raw_finish=choice.finish_reason)

    async def list_models(self) -> list[str]:
        try:
            return [m.id async for m in self._client.models.list()]
        except self._openai.APIError as exc:
            raise self._map_error(exc) from exc
