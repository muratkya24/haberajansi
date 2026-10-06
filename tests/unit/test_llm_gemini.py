from types import SimpleNamespace as NS

import pytest
from google.genai import errors, types

from haberajansi.llm.base import AuthError, LLMError, LLMRequest, RateLimited, Refused, Transient
from haberajansi.llm.providers.gemini import GeminiClient

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}}


def _response(text='{"a": "b"}', finish="STOP", block=None, usage=(120, 30, 10)):
    return NS(text=text, candidates=[NS(finish_reason=types.FinishReason[finish])] if finish else [],
              prompt_feedback=NS(block_reason=block) if block else None,
              usage_metadata=NS(prompt_token_count=usage[0], candidates_token_count=usage[1],
                                thoughts_token_count=usage[2]) if usage else None)


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def list(self):
        async def pager():
            for name in ("models/gemini-3.5-flash-lite", "models/gemini-3.8-flash"):
                yield NS(name=name)
        return pager()


def _client(*outcomes):
    models = FakeModels(outcomes)
    return GeminiClient("gemini", "gemini-3.5-flash-lite", "", client=NS(aio=NS(models=models))), models


def _error(code, status, message):
    cls = errors.ClientError if code < 500 else errors.ServerError
    return cls(code, {"error": {"code": code, "status": status, "message": message}})


async def test_request_mapping():
    client, models = _client(_response())
    result = await client.complete(LLMRequest(system="sistem", user="kullanıcı", json_schema=SCHEMA,
                                              max_output_tokens=900, reasoning="off"))
    call = models.calls[0]
    config = call["config"]
    assert call["model"] == "gemini-3.5-flash-lite" and call["contents"] == "kullanıcı"
    assert config.system_instruction == "sistem" and config.max_output_tokens == 900
    assert config.response_mime_type == "application/json" and config.response_json_schema == SCHEMA
    assert config.thinking_config.thinking_level == types.ThinkingLevel.MINIMAL and config.temperature is None
    assert (result.text, result.input_tokens, result.output_tokens, result.raw_finish) == ('{"a": "b"}', 120, 40, "STOP")


async def test_reasoning_levels_and_plain_text():
    client, models = _client(_response(), _response(usage=None))
    await client.complete(LLMRequest(system="s", user="u", reasoning="low", temperature=0.2))
    result = await client.complete(LLMRequest(system="s", user="u", reasoning="default"))
    low, default = (c["config"] for c in models.calls)
    assert low.thinking_config.thinking_level == types.ThinkingLevel.LOW and low.temperature == 0.2
    assert low.response_mime_type is None and default.thinking_config is None
    assert result.input_tokens is None and result.output_tokens is None


async def test_thinking_rejection_falls_back_and_is_remembered():
    rejected = _error(400, "INVALID_ARGUMENT", "Thinking level is not supported for this model.")
    client, models = _client(rejected, _response(), _response())
    await client.complete(LLMRequest(system="s", user="u", reasoning="off"))
    await client.complete(LLMRequest(system="s", user="u", reasoning="off"))
    configs = [c["config"].thinking_config for c in models.calls]
    assert configs[0].thinking_level == types.ThinkingLevel.MINIMAL
    assert configs[1].thinking_budget == 0 and configs[2].thinking_budget == 0 and len(models.calls) == 3


@pytest.mark.parametrize("error, expected", [
    (_error(429, "RESOURCE_EXHAUSTED", "Quota exceeded. Please retry in 32.5s."), RateLimited),
    (_error(401, "UNAUTHENTICATED", "bad key"), AuthError),
    (_error(403, "PERMISSION_DENIED", "no access"), AuthError),
    (_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key."), AuthError),
    (_error(503, "UNAVAILABLE", "overloaded"), Transient),
    (_error(404, "NOT_FOUND", "model is not found"), LLMError),
])
async def test_error_mapping(error, expected):
    client, _ = _client(error)
    with pytest.raises(expected) as exc:
        await client.complete(LLMRequest(system="s", user="u"))
    assert type(exc.value) is expected
    if expected is RateLimited:
        assert exc.value.retry_after == 32.5 and exc.value.daily is False


@pytest.mark.parametrize("message, details", [
    ("You exceeded your current quota.", {"error": {"details": [{"violations": [
        {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}),
    ("Quota exceeded. Please retry in 41000s.", None),
])
async def test_daily_quota_is_marked(message, details):
    error = errors.ClientError(429, details or {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": message}})
    if details:
        error.message = message
    client, _ = _client(error)
    with pytest.raises(RateLimited) as exc:
        await client.complete(LLMRequest(system="s", user="u"))
    assert exc.value.daily is True


async def test_safety_block_is_refused():
    client, _ = _client(_response(text=None, finish="SAFETY"), _response(text=None, finish=None, block="SAFETY"))
    for _ in range(2):
        with pytest.raises(Refused):
            await client.complete(LLMRequest(system="s", user="u"))


async def test_list_models():
    client, _ = _client()
    assert await client.list_models() == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
