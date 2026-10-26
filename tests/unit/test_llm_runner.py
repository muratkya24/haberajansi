import pytest

from haberajansi.config import ProviderSpec
from haberajansi.llm import hype, registry, runner, usage
from haberajansi.llm.base import AuthError, BudgetExceeded, InvalidOutput, LLMError, RateLimited, Transient
from haberajansi.llm.runner import run_task

COMMUNITY = {"baslik": "Yeni model", "platform": "Hacker News", "yorum_sayisi": 12, "yorumlar": "iyi"}
BRIEF = {"profil": "p", "metin_durumu": "tam metin", "baslik": "Yeni model", "kaynak": "Blog",
         "diger_basliklar": "-", "metin": "metin"}
GOOD_BRIEF = {"ne_cikti": "Model çıktı.", "neden_onemli": "İşine yarar.", "dikkat": None, "terimler": [], "guven": "tam"}


@pytest.fixture
def limited(cfg, conn, clock):
    """Sahte kip kapalı: roller 'deneme' adlı sahte türde sağlayıcıyı kullanır, sınırlar uygulanır."""
    cfg.models.providers["deneme"] = ProviderSpec(type="fake")
    for role in cfg.models.roles.values():
        role.provider = "deneme"
    return registry.fake_client()


def _rows(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM llm_calls ORDER BY id")]


async def test_success_is_recorded(limited, cfg, conn):
    out = await run_task(conn, "community", COMMUNITY, bulletin_id=7, cfg=cfg)
    assert out.ton == "karisik"
    (row,) = _rows(conn)
    assert (row["task"], row["role"], row["provider"], row["model"], row["status"]) == \
        ("community", "kaliteli", "deneme", "gemini-3.8-flash", "ok")
    assert row["bulletin_id"] == 7 and row["input_tokens"] > 100 and row["output_tokens"] > 5 and row["estimated"] == 0
    request = limited.calls[0].request
    assert request.reasoning == "low" and request.json_schema["title"] == "CommunityOut"
    assert "<icerik>\niyi\n</icerik>" in request.user


async def test_invalid_then_valid_makes_two_records(limited, cfg, conn):
    limited.script("community", "Üzgünüm, işte: {ton: bozuk")
    out = await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert out.ton == "karisik"
    assert [(r["status"], r["attempt"]) for r in _rows(conn)] == [("invalid_output", 1), ("ok", 2)]
    second = limited.calls[1].request.user
    assert "Önceki yanıtın şu nedenle geçersizdi:" in second and second.endswith("Yalnızca geçerli JSON döndür.")


async def test_twice_invalid_raises(limited, cfg, conn):
    limited.script("community", {"ton": "harika", "topluluk": "x"})
    limited.script("community", "yine bozuk")
    with pytest.raises(InvalidOutput):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [r["status"] for r in _rows(conn)] == ["invalid_output", "invalid_output", "failed"]
    assert len(limited.calls) == 2 and usage.today_usage(conn).requests == 2      # 'failed' satırı çağrı sayılmaz


async def test_too_long_field_is_cut_on_second_attempt(limited, cfg, conn):
    long_text = "Birinci cümle yeterince uzun bir cümledir ve bilgi verir. " * 8
    limited.script("community", {"ton": "olumlu", "topluluk": long_text})
    limited.script("community", {"ton": "olumlu", "topluluk": long_text})
    out = await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert len(out.topluluk) <= 300 and out.topluluk.endswith("bilgi verir.")
    assert [r["status"] for r in _rows(conn)] == ["invalid_output", "ok"]


async def test_rate_limited_waits_and_retries(limited, cfg, conn, clock):
    limited.script("community", RateLimited(retry_after=12))
    limited.script("community", RateLimited())
    out = await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert out.ton == "karisik"
    assert clock.sleeps == [12, 30]
    assert [r["status"] for r in _rows(conn)] == ["rate_limited", "rate_limited", "ok"]


async def test_rate_limit_exhausted_falls_back(limited, cfg, conn, clock):
    for _ in range(3):
        limited.script("community", RateLimited(retry_after=1))
    out = await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert out.ton == "karisik"
    assert [(r["role"], r["status"]) for r in _rows(conn)] == [
        ("kaliteli", "rate_limited"), ("kaliteli", "rate_limited"), ("kaliteli", "rate_limited"), ("yedek", "ok")]


async def test_provider_error_falls_back_and_all_failing_raises(limited, cfg, conn):
    limited.script("community", LLMError("sunucu hatası"))
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [(r["role"], r["status"]) for r in _rows(conn)] == [("kaliteli", "error"), ("yedek", "ok")]
    for _ in range(3):
        limited.script("community", LLMError("sunucu hatası"))
    with pytest.raises(LLMError):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [(r["role"], r["status"]) for r in _rows(conn)][2:] == [
        ("kaliteli", "error"), ("yedek", "error"), ("hizli", "error"), ("kaliteli", "failed")]
    last = _rows(conn)[-1]
    assert (last["task"], last["provider"], last["model"], last["error"]) == \
        ("community", "deneme", "-", "LLMError: sunucu hatası")


async def test_transient_then_ok_waits_once_without_fallback(limited, cfg, conn, clock):
    cfg.models.roles["kaliteli"].rpm = 60        # hız sınırı beklemesi 5 saniyelik beklemenin içinde kalır
    limited.script("community", Transient("503"))
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert clock.sleeps == [5]
    assert [(r["role"], r["status"], r["primary_role"]) for r in _rows(conn)] == [
        ("kaliteli", "transient", None), ("kaliteli", "ok", None)]


async def test_transient_twice_falls_back_and_keeps_primary_role(limited, cfg, conn, clock):
    cfg.models.roles["kaliteli"].rpm = 60
    for _ in range(2):
        limited.script("community", Transient("503"))
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert clock.sleeps == [5]
    assert [(r["role"], r["status"], r["primary_role"]) for r in _rows(conn)] == [
        ("kaliteli", "transient", None), ("kaliteli", "transient", None), ("yedek", "ok", "kaliteli")]


async def test_timeout_is_transient(limited, cfg, conn, clock, monkeypatch):
    calls = []

    async def slow(request):
        calls.append(request)
        if len(calls) == 1:
            raise TimeoutError
        return await original(request)

    original = limited.complete
    monkeypatch.setattr(limited, "complete", slow)
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [r["status"] for r in _rows(conn)] == ["transient", "ok"]


async def test_connection_drop_is_transient(limited, cfg, conn, clock, monkeypatch):
    """Gemini SDK'sı bağlantı kopmasını httpx.ReadError olarak bırakıyor; aşama düşmez (24-25 Ekim bültenleri)."""
    import httpx

    calls = []

    async def flaky(request):
        calls.append(request)
        if len(calls) <= 2:
            raise httpx.ReadError("") if len(calls) == 1 else ConnectionResetError()
        return await original(request)

    original = limited.complete
    monkeypatch.setattr(limited, "complete", flaky)
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [(r["role"], r["status"], r["error"]) for r in _rows(conn)] == [
        ("kaliteli", "transient", "bağlantı hatası: ReadError"),
        ("kaliteli", "transient", "bağlantı hatası: ConnectionResetError"), ("yedek", "ok", None)]


async def test_daily_quota_skips_wait_and_blocks_role_for_the_day(limited, cfg, conn, clock):
    limited.script("community", RateLimited("kota", retry_after=40000, daily=True))
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert clock.sleeps == []
    assert [(r["role"], r["status"], r["primary_role"]) for r in _rows(conn)] == [
        ("kaliteli", "quota_day", None), ("yedek", "ok", "kaliteli")]
    await run_task(conn, "brief", BRIEF, cfg=cfg)               # aynı gün: kaliteli hiç denenmez
    assert [r["role"] for r in _rows(conn)][2:] == ["yedek"]
    assert usage.quota_hit_today(conn, cfg.models.roles["kaliteli"])
    clock.advance(days=1)                                       # ertesi gün yeniden denenir
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [r["role"] for r in _rows(conn)][3:] == ["kaliteli"]


async def test_auth_error_does_not_fall_back(limited, cfg, conn):
    limited.script("community", AuthError("anahtar geçersiz"))
    with pytest.raises(AuthError):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert len(limited.calls) == 1


async def test_role_daily_limit_switches_to_fallback(limited, cfg, conn):
    cfg.models.roles["kaliteli"].rpd = 2
    for _ in range(3):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [r["role"] for r in _rows(conn)] == ["kaliteli", "kaliteli", "yedek"]


async def test_global_daily_limit_stops_before_calling(limited, cfg, conn, clock):
    cfg.models.limits.daily_requests = 2
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    with pytest.raises(BudgetExceeded):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert len(limited.calls) == 2
    assert [r["status"] for r in _rows(conn)] == ["ok", "ok", "budget"]
    clock.advance(days=1)          # ertesi gün sayaç sıfırlanır
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert len(limited.calls) == 3


async def test_token_limit(limited, cfg, conn):
    cfg.models.limits.daily_input_tokens = 50
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    with pytest.raises(BudgetExceeded) as exc:
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert "girdi token" in str(exc.value)


async def test_rpm_throttle(limited, cfg, conn, clock):
    await run_task(conn, "community", COMMUNITY, cfg=cfg)     # kaliteli: rpm 5 → 12 sn
    clock.advance(seconds=4)
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert clock.sleeps == [8.0]


async def test_all_roles_exhausted_is_budget_error(limited, cfg, conn):
    for role in cfg.models.roles.values():
        role.rpd = 1
    for _ in range(3):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    with pytest.raises(BudgetExceeded):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert len(limited.calls) == 3


async def test_paid_role_blocked_by_monthly_budget(limited, cfg, conn):
    role = cfg.models.roles["kaliteli"]
    role.free_tier, role.price_in = False, 1_000_000.0
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert usage.month_summary(conn, cfg).paid_tl > cfg.models.limits.monthly_budget_tl
    assert usage.budget_warning_due(conn, cfg)
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert [r["role"] for r in _rows(conn)] == ["kaliteli", "yedek"]


async def test_cost_summary(limited, cfg, conn):
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    summary = usage.month_summary(conn, cfg)
    (role,) = summary.roles
    expected = (role.input_tokens * 0.75 + role.output_tokens * 3.75) / 1_000_000
    assert role.role == "kaliteli" and role.requests == 1 and role.list_usd == pytest.approx(expected)
    assert summary.paid_usd == 0 and summary.list_tl == pytest.approx(expected * 49.1)


async def test_hype_triggers_single_rewrite(limited, cfg, conn):
    limited.script("brief", {**GOOD_BRIEF, "ne_cikti": "Bu DEVRİMSEL model her şeyi değiştiriyor."})
    limited.script("brief", GOOD_BRIEF)
    out = await run_task(conn, "brief", BRIEF, cfg=cfg)
    assert out.ne_cikti == "Model çıktı." and len(limited.calls) == 2
    assert "şu abartılı ifadeler vardı: devrim." in limited.calls[1].request.user


async def test_hype_twice_is_accepted(limited, cfg, conn):
    limited.script("brief", {**GOOD_BRIEF, "neden_onemli": "İnanılmaz bir hız."})
    limited.script("brief", {**GOOD_BRIEF, "neden_onemli": "Yine inanılmaz."})
    out = await run_task(conn, "brief", BRIEF, cfg=cfg)
    assert out.neden_onemli == "Yine inanılmaz." and len(limited.calls) == 2


async def test_quoted_hype_and_other_tasks_do_not_trigger(limited, cfg, conn):
    limited.script("brief", {**GOOD_BRIEF, "ne_cikti": 'Şirket modeli "devrim niteliğinde" diye tanıttı.'})
    await run_task(conn, "brief", BRIEF, cfg=cfg)
    limited.script("community", {"ton": "olumlu", "topluluk": "Kullanıcılar inanılmaz buldu."})
    await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert len(limited.calls) == 2


async def test_fake_mode_skips_limits_and_cost(fake_llm, cfg, conn, clock):
    cfg.models.limits.daily_requests = 1
    for _ in range(3):
        await run_task(conn, "community", COMMUNITY, cfg=cfg)
    assert clock.sleeps == []
    assert {(r["provider"], r["model"]) for r in _rows(conn)} == {("fake", "sahte")}
    assert usage.today_usage(conn).requests == 0 and usage.month_summary(conn, cfg).roles == []


async def test_missing_prompt_variable_is_llm_error(fake_llm, cfg, conn):
    with pytest.raises(LLMError):
        await run_task(conn, "community", {"baslik": "x"}, cfg=cfg)


def test_find_hype(project):
    assert hype.find_hype("Çığır açan bir ŞOK gelişme, tarihî değil ama tarihi bir an.") == ["çığır aç", "şok", "tarihi bir"]
    assert hype.find_hype({"a": ["Sıradan bir güncelleme.", {"b": "Paşok değil."}]}) == []
    assert hype.find_hype("Yazar “mucize” diyor, «efsane» de diyor.") == []
    assert runner.parse_output("cluster", '```json\n{"groups": [[1, 2]]}\n```').groups == [[1, 2]]


def test_ascii_turkish_is_rejected_once():
    plain = ('{"ne_cikti": "Strata adli acik kaynak arac modeli tuketici donanimlarinda yerel olarak calistirmayi '
             'sagliyor.", "neden_onemli": "Kısa.", "dikkat": null, "terimler": [], "guven": "tam"}')
    with pytest.raises(ValueError, match="Türkçe harfler"):
        runner.parse_output("brief", plain)
    assert runner.parse_output("brief", plain, lenient=True).ne_cikti.startswith("Strata")   # ikinci denemede kabul
    proper = plain.replace("adli acik kaynak arac", "adlı açık kaynak araç")
    assert runner.parse_output("brief", proper).guven == "tam"
    assert runner.missing_turkish_letters({"a": ["pip install mlx-lm", "OpenAI launches GPT-6"]}) is None
