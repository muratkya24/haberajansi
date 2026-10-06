"""Gemini adaptörü (google-genai). SDK yalnızca bu sağlayıcı seçildiğinde içe aktarılır."""
from __future__ import annotations

import re
from typing import Any

from haberajansi.llm.base import (
    TRANSIENT_CODES, AuthError, LLMError, LLMRequest, LLMResult, RateLimited, Refused, Transient, looks_daily,
)

TIMEOUT_MS = 120_000
# Güvenlik nedeniyle engellenen yanıtların bitiş nedenleri.
REFUSAL_FINISH = {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}
_RETRY_IN = re.compile(r"retry in ([0-9.]+)\s*s", re.I)
# Düşünme ayarının gönderilme biçimleri; model birini reddederse sıradaki denenir ve hatırlanır.
_THINKING_MODES = ("level", "budget", "none")


def _enum_name(value: Any) -> str | None:
    if value is None:
        return None
    return str(getattr(value, "name", value))


class GeminiClient:
    def __init__(self, provider: str, model: str, api_key: str, *, client: Any = None) -> None:
        self.provider = provider
        self.model = model
        self._thinking_mode = _THINKING_MODES[0]
        try:
            from google import genai
            from google.genai import errors, types
        except ImportError as exc:
            raise LLMError("google-genai paketi kurulu değil: uv sync çalıştır.") from exc
        self._types = types
        self._errors = errors
        self._client = client or genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))

    def _thinking(self, reasoning: str) -> Any:
        types = self._types
        if reasoning == "default" or self._thinking_mode == "none":
            return None
        if reasoning == "low":
            return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
        if self._thinking_mode == "budget":
            return types.ThinkingConfig(thinking_budget=0)
        return types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL)

    def build_config(self, req: LLMRequest) -> Any:
        fields: dict[str, Any] = {"system_instruction": req.system, "max_output_tokens": req.max_output_tokens}
        if req.json_schema is not None:
            fields["response_mime_type"] = "application/json"
            fields["response_json_schema"] = req.json_schema
        if req.temperature is not None:
            fields["temperature"] = req.temperature
        thinking = self._thinking(req.reasoning)
        if thinking is not None:
            fields["thinking_config"] = thinking
        return self._types.GenerateContentConfig(**fields)

    def _map_error(self, exc: Any) -> LLMError:
        code = getattr(exc, "code", None)
        message = str(getattr(exc, "message", None) or exc)
        if code == 429:
            match = _RETRY_IN.search(message)
            retry_after = float(match.group(1)) if match else None
            # Kota adı (örnek: GenerateRequestsPerDayPerProjectPerModel-FreeTier) hata ayrıntısında gelir.
            daily = looks_daily(f"{message} {getattr(exc, 'details', '')}", retry_after)
            label = "günlük kotası doldu" if daily else "hız sınırı"
            return RateLimited(f"Gemini {label}: {message[:200]}", retry_after, daily=daily)
        if code in (401, 403) or "API_KEY_INVALID" in message or "API key not valid" in message:
            return AuthError("Gemini anahtarı geçersiz ya da yetkisiz: .env içindeki GEMINI_API_KEY değerini denetle.")
        if code in TRANSIENT_CODES:
            return Transient(f"Gemini geçici hata ({code}): {message[:200]}")
        return LLMError(f"Gemini hatası ({code}): {message[:300]}")

    async def complete(self, req: LLMRequest) -> LLMResult:
        while True:
            try:
                resp = await self._client.aio.models.generate_content(
                    model=self.model, contents=req.user, config=self.build_config(req))
                break
            except self._errors.APIError as exc:
                rejected = exc.code == 400 and "thinking" in str(exc.message or "").lower()
                position = _THINKING_MODES.index(self._thinking_mode)
                if rejected and req.reasoning != "default" and position < len(_THINKING_MODES) - 1:
                    self._thinking_mode = _THINKING_MODES[position + 1]
                    continue
                raise self._map_error(exc) from exc
        block = _enum_name(getattr(getattr(resp, "prompt_feedback", None), "block_reason", None))
        if block:
            raise Refused(f"Gemini istemi engelledi: {block}")
        candidates = getattr(resp, "candidates", None) or []
        finish = _enum_name(getattr(candidates[0], "finish_reason", None)) if candidates else None
        if finish in REFUSAL_FINISH:
            raise Refused(f"Gemini yanıtı güvenlik nedeniyle engelledi: {finish}")
        usage = getattr(resp, "usage_metadata", None)
        tokens_in = getattr(usage, "prompt_token_count", None)
        tokens_out = getattr(usage, "candidates_token_count", None)
        thoughts = getattr(usage, "thoughts_token_count", None)
        if tokens_out is not None and thoughts:
            tokens_out += thoughts          # düşünme token'ları çıktı olarak faturalanır
        return LLMResult(text=resp.text or "", input_tokens=tokens_in, output_tokens=tokens_out,
                         model=self.model, raw_finish=finish)

    async def list_models(self) -> list[str]:
        try:
            pager = await self._client.aio.models.list()
            return [str(m.name).removeprefix("models/") async for m in pager]
        except self._errors.APIError as exc:
            raise self._map_error(exc) from exc
