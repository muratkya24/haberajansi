from types import SimpleNamespace as NS

import anthropic
import httpx2
import pytest

from haberajansi.llm import schemas
from haberajansi.llm.base import AuthError, LLMError, LLMRequest, RateLimited, Refused, Transient
from haberajansi.llm.providers.anthropic import THINKING_HEADROOM, AnthropicClient

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def _response(text='{"a": 1}', stop="end_turn", usage=(80, 12), thinking=False, category=None):
    content = ([NS(type="thinking", thinking="")] if thinking else []) + [NS(type="text", text=text)]
    return NS(content=content, stop_reason=stop, usage=NS(input_tokens=usage[0], output_tokens=usage[1]),
              stop_details=NS(category=category, explanation="x") if category else None)


def _status_error(cls, status, headers=None):
    return cls("hata", response=httpx2.Response(status, request=REQUEST, headers=headers or {}), body=None)


class FakeMessages:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _client(*outcomes, model="claude-haiku-4-5"):
    messages = FakeMessages(outcomes)

    def list_models():
        async def gen():
            yield NS(id="claude-haiku-4-5")
        return gen()

    return AnthropicClient("anthropic", model, "", client=NS(messages=messages, models=NS(list=list_models))), messages


async def test_haiku_request_and_response_mapping():
    client, messages = _client(_response())
    req = LLMRequest(system="sistem", user="kullanıcı", json_schema=schemas.json_schema("brief"),
                     max_output_tokens=1200, reasoning="off", temperature=0.3)
    result = await client.complete(req)
    call = messages.calls[0]
    assert set(call) == {"model", "max_tokens", "system", "messages", "output_config"}
    assert call["model"] == "claude-haiku-4-5" and call["max_tokens"] == 1200 and call["system"] == "sistem"
    assert call["messages"] == [{"role": "user", "content": "kullanıcı"}]
    fmt = call["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"]["additionalProperties"] is False
    assert fmt["schema"]["required"] == ["ne_cikti", "neden_onemli", "dikkat", "terimler", "guven"]
    assert "maxLength" not in str(fmt) and "effort" not in call["output_config"]
    assert (result.text, result.input_tokens, result.output_tokens, result.raw_finish) == ('{"a": 1}', 80, 12, "end_turn")


@pytest.mark.parametrize("reasoning, effort", [("off", "low"), ("low", "low"), ("default", None)])
async def test_thinking_models_use_effort(reasoning, effort):
    client, messages = _client(_response(thinking=True), model="claude-sonnet-5-5")
    result = await client.complete(LLMRequest(system="s", user="u", max_output_tokens=600, reasoning=reasoning))
    call = messages.calls[0]
    assert "thinking" not in call and "temperature" not in call
    assert call["max_tokens"] == 600 + THINKING_HEADROOM
    assert call.get("output_config", {}).get("effort") == effort
    assert result.text == '{"a": 1}'            # düşünme bloğu atlanır, metin bloğu okunur


async def test_refusal_is_refused():
    client, _ = _client(_response(text="", stop="refusal", category="cyber"))
    with pytest.raises(Refused) as exc:
        await client.complete(LLMRequest(system="s", user="u"))
    assert "cyber" in str(exc.value)


@pytest.mark.parametrize("error, expected", [
    (_status_error(anthropic.RateLimitError, 429, {"retry-after": "9"}), RateLimited),
    (_status_error(anthropic.AuthenticationError, 401), AuthError),
    (_status_error(anthropic.PermissionDeniedError, 403), AuthError),
    (_status_error(anthropic.BadRequestError, 400), LLMError),
    (_status_error(anthropic.InternalServerError, 529), Transient),
    (_status_error(anthropic.InternalServerError, 503), Transient),
    (anthropic.APITimeoutError(REQUEST), Transient),
    (anthropic.APIConnectionError(request=REQUEST), LLMError),
])
async def test_error_mapping(error, expected):
    client, _ = _client(error)
    with pytest.raises(expected) as exc:
        await client.complete(LLMRequest(system="s", user="u"))
    assert type(exc.value) is expected
    if expected is RateLimited:
        assert exc.value.retry_after == 9


async def test_list_models():
    client, _ = _client()
    assert await client.list_models() == ["claude-haiku-4-5"]
