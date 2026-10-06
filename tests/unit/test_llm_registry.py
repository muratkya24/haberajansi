import pytest

from haberajansi import cli
from haberajansi.config import ProviderSpec
from haberajansi.llm import registry
from haberajansi.llm.base import AuthError, LLMError
from haberajansi.llm.providers.anthropic import AnthropicClient
from haberajansi.llm.providers.fake import FakeLLM
from haberajansi.llm.providers.gemini import GeminiClient
from haberajansi.llm.providers.openai_compat import OpenAICompatClient
from haberajansi.tools import doctor


def test_task_mapping_and_fallback_order(cfg):
    assert registry.role_chain(cfg, "brief") == ["kaliteli", "yedek", "hizli"]
    assert registry.role_chain(cfg, "triage") == ["hizli", "yedek-ucuz", "yedek"]
    cfg.models.fallback["hizli"] = ["hizli", "yedek-ucuz", "yedek-ucuz"]
    assert len({r.model for r in cfg.models.roles.values()}) == len(cfg.models.roles)   # her rol ayrı model
    assert registry.role_chain(cfg, "triage") == ["hizli", "yedek-ucuz"]
    with pytest.raises(LLMError):
        registry.role_chain(cfg, "olmayan")


def test_resolve_role_real_and_fake(cfg, monkeypatch):
    real = registry.resolve_role(cfg, "kaliteli")
    assert (real.spec.provider, real.spec.model, real.provider_type, real.limited) == \
        ("gemini", "gemini-3.8-flash", "gemini", True)
    monkeypatch.setenv("HABERAJANSI_FAKE_LLM", "1")
    fake = registry.resolve_role(cfg, "kaliteli")
    assert (fake.spec.provider, fake.spec.model, fake.provider_type, fake.limited) == ("fake", "sahte", "fake", False)
    assert fake.spec.reasoning == "low" and isinstance(registry.get_client(cfg, fake), FakeLLM)
    registry.set_fake_mode(False)          # bayrak ortam değişkeninin önüne geçer
    assert registry.resolve_role(cfg, "kaliteli").provider_type == "gemini"


def test_missing_key_is_turkish_auth_error(cfg):
    with pytest.raises(AuthError) as exc:
        registry.get_client(cfg, registry.resolve_role(cfg, "kaliteli"))
    assert "GEMINI_API_KEY" in str(exc.value) and ".env" in str(exc.value)


def test_clients_are_built_lazily_and_cached(cfg, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-degeri")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-degeri")
    role = registry.resolve_role(cfg, "kaliteli")
    client = registry.get_client(cfg, role)
    assert isinstance(client, GeminiClient) and registry.get_client(cfg, role) is client
    cfg.models.roles["yerel"] = cfg.models.roles["hizli"].model_copy(update={"provider": "ollama", "model": "m"})
    cfg.models.roles["claude"] = cfg.models.roles["hizli"].model_copy(update={"provider": "anthropic", "model": "claude-haiku-4-5"})
    ollama = registry.get_client(cfg, registry.resolve_role(cfg, "yerel"))      # anahtar gerektirmez
    assert isinstance(ollama, OpenAICompatClient) and ollama.base_url == "http://localhost:11434/v1"
    assert isinstance(registry.get_client(cfg, registry.resolve_role(cfg, "claude")), AnthropicClient)


async def test_doctor_reports_missing_keys(cfg):
    checks = await doctor.check_models(cfg)
    assert [c.role for c in checks] == list(cfg.models.roles) and not any(c.ok for c in checks)
    text = doctor.format_models(checks, fake=False)
    assert "anahtar yok: .env dosyasına GEMINI_API_KEY= satırını ekle" in text
    assert "Eksik anahtar: GEMINI_API_KEY." in text and "--sahte-model" in text


async def test_doctor_trial_call_and_model_list(cfg):
    cfg.models.providers["deneme"] = ProviderSpec(type="fake")
    cfg.models.roles["hizli"].provider = "deneme"
    check = await doctor.check_role(cfg, "hizli")
    assert check.ok and "anahtar gerekmez" in check.detail


async def test_doctor_with_key_calls_model(cfg, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-degeri")

    class Stub:
        async def complete(self, req):
            return None

        async def list_models(self):
            return ["baska-model"]

    monkeypatch.setattr(registry, "get_client", lambda cfg, role: Stub())
    check = await doctor.check_role(cfg, "hizli")
    assert check.ok and "model listesinde görünmüyor" in check.detail

    class Failing(Stub):
        async def complete(self, req):
            raise AuthError("anahtar geçersiz")

    monkeypatch.setattr(registry, "get_client", lambda cfg, role: Failing())
    failed = await doctor.check_role(cfg, "hizli")
    assert not failed.ok and "deneme çağrısı başarısız: anahtar geçersiz" in failed.detail


def test_doctor_command_exits_zero_without_keys(project, capsys):
    assert cli.main(["doktor"]) == 0
    out = capsys.readouterr().out
    assert "GEMINI_API_KEY" in out and "EKSİK" in out
    assert cli.main(["doktor", "--sahte-model"]) == 0
    assert "sahte kip açık" in capsys.readouterr().out
