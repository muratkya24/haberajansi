from types import SimpleNamespace as NS

import httpx2
import openai
import pytest

from haberajansi.llm.base import AuthError, LLMError, LLMRequest, RateLimited, Refused, Transient
from haberajansi.llm.providers import openai_compat
from haberajansi.llm.providers.openai_compat import OpenAICompatClient

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}}
REQUEST = httpx2.Request("POST", "http://localhost/v1/chat/completions")


@pytest.fixture(autouse=True)
def _memory():
    openai_compat.reset_memory()
    yield
    openai_compat.reset_memory()


def _response(text='{"a": "b"}', finish="stop", usage=(50, 9), refusal=None):
    return NS(choices=[NS(message=NS(content=text, refusal=refusal), finish_reason=finish)],
              usage=NS(prompt_tokens=usage[0], completion_tokens=usage[1]) if usage else None)


def _status_error(cls, status, message="hata", headers=None):
    return cls(message, response=httpx2.Response(status, request=REQUEST, headers=headers or {}), body=None)


class FakeCompletions:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _client(*outcomes, provider="deepseek"):
    completions = FakeCompletions(outcomes)

    def list_models():
        async def gen():
            for name in ("m1", "m2"):
                yield NS(id=name)
        return gen()

    sdk = NS(chat=NS(completions=completions), models=NS(list=list_models))
    return OpenAICompatClient(provider, "model-x", None, "http://localhost/v1", client=sdk), completions


async def test_request_and_response_mapping():
    client, completions = _client(_response())
    result = await client.complete(LLMRequest(system="sistem", user="kullanıcı", json_schema=SCHEMA,
                                              max_output_tokens=700, reasoning="low", temperature=0.1))
    call = completions.calls[0]
    assert call["model"] == "model-x" and call["max_completion_tokens"] == 700 and call["temperature"] == 0.1
    assert call["messages"] == [{"role": "system", "content": "sistem"}, {"role": "user", "content": "kullanıcı"}]
    assert call["response_format"] == {"type": "json_schema",
                                       "json_schema": {"name": "cikti", "schema": SCHEMA, "strict": False}}
    assert "reasoning_effort" not in call
    assert (result.text, result.input_tokens, result.output_tokens, result.raw_finish) == ('{"a": "b"}', 50, 9, "stop")


async def test_reasoning_effort_only_for_openai():
    client, completions = _client(_response(), _response(), provider="openai")
    await client.complete(LLMRequest(system="s", user="u", reasoning="low"))
    await client.complete(LLMRequest(system="s", user="u", reasoning="off"))
    assert completions.calls[0]["reasoning_effort"] == "low" and "reasoning_effort" not in completions.calls[1]
    assert "response_format" not in completions.calls[0]


async def test_schema_rejected_falls_back_to_json_mode_and_remembers():
    bad = _status_error(openai.BadRequestError, 400, "response_format json_schema is not supported")
    client, completions = _client(bad, _response(), _response())
    await client.complete(LLMRequest(system="s", user="u", json_schema=SCHEMA))
    await client.complete(LLMRequest(system="s", user="u", json_schema=SCHEMA))
    formats = [c.get("response_format", {}).get("type") for c in completions.calls]
    assert formats == ["json_schema", "json_object", "json_object"]
    other, other_calls = _client(_response(), provider="ollama")       # bellek sağlayıcı başınadır
    await other.complete(LLMRequest(system="s", user="u", json_schema=SCHEMA))
    assert other_calls.calls[0]["response_format"]["type"] == "json_schema"


async def test_falls_back_to_prompt_only_then_gives_up():
    bad = lambda: _status_error(openai.BadRequestError, 400, "unsupported response_format")  # noqa: E731
    client, completions = _client(bad(), bad(), _response(usage=None))
    result = await client.complete(LLMRequest(system="s", user="u", json_schema=SCHEMA))
    assert [("response_format" in c) for c in completions.calls] == [True, True, False]
    assert result.input_tokens is None
    client2, _ = _client(bad())
    with pytest.raises(LLMError):
        await client2.complete(LLMRequest(system="s", user="u", json_schema=SCHEMA))


async def test_max_tokens_fallback():
    bad = _status_error(openai.BadRequestError, 400, "Unknown parameter: max_completion_tokens")
    client, completions = _client(bad, _response())
    await client.complete(LLMRequest(system="s", user="u", json_schema=SCHEMA, max_output_tokens=300))
    assert completions.calls[1]["max_tokens"] == 300 and "max_completion_tokens" not in completions.calls[1]
    assert completions.calls[1]["response_format"]["type"] == "json_schema"


@pytest.mark.parametrize("error, expected", [
    (_status_error(openai.RateLimitError, 429, headers={"retry-after": "17"}), RateLimited),
    (_status_error(openai.AuthenticationError, 401), AuthError),
    (_status_error(openai.PermissionDeniedError, 403), AuthError),
    (_status_error(openai.InternalServerError, 500), Transient),
    (_status_error(openai.InternalServerError, 503), Transient),
    (openai.APITimeoutError(REQUEST), Transient),
    (openai.APIConnectionError(request=REQUEST), LLMError),
])
async def test_error_mapping(error, expected):
    client, _ = _client(error)
    with pytest.raises(expected) as exc:
        await client.complete(LLMRequest(system="s", user="u"))
    assert type(exc.value) is expected
    if expected is RateLimited:
        assert exc.value.retry_after == 17


async def test_content_filter_and_refusal():
    client, _ = _client(_response(text=None, finish="content_filter"), _response(text=None, refusal="Yapamam"))
    for _ in range(2):
        with pytest.raises(Refused):
            await client.complete(LLMRequest(system="s", user="u"))


async def test_list_models():
    client, _ = _client()
    assert await client.list_models() == ["m1", "m2"]
