import pytest

from haberajansi.db import repo_bulletins
from haberajansi.pipeline import run as run_mod
from haberajansi.pipeline.run import STAGES, run_daily

STEP_NAMES = ["fetched", "digested", "clustered", "triaged", "ranked", "enriched", "composed"]


@pytest.fixture
def steps(monkeypatch):
    """Aşama adımlarını kayıt tutan sahtelerle değiştirir. fail kümesindeki aşama hata verir."""
    calls, fail = [], set()

    def make(stage):
        async def step(ctx):
            calls.append(stage)
            if stage in fail:
                raise RuntimeError(f"{stage} bozuk")
        return step

    monkeypatch.setattr(run_mod, "STEPS", [(s, make(s)) for s in STEP_NAMES])
    monkeypatch.setattr(run_mod, "SEND_STEPS", [(s, make(s)) for s in ("sending", "sent")])
    monkeypatch.setattr(run_mod, "PREVIEW_STEP", make("preview"))
    return calls, fail


async def test_stages_advance_in_order(conn, cfg, clock, steps, messenger):
    calls, _ = steps
    bulletin = await run_daily(conn, cfg, messenger=messenger)
    assert calls == STEP_NAMES + ["sending", "sent"]
    assert bulletin.stage == "sent" and bulletin.period_key == "2026-10-05" and bulletin.finished_at
    assert bulletin.stats["first_run"] is True and bulletin.window_start == "2026-10-03T05:30:00Z"
    assert STAGES.index("ranked") < STAGES.index("enriched")


async def test_failure_resumes_from_same_stage(conn, cfg, clock, steps):
    calls, fail = steps
    fail.add("triaged")
    bulletin = await run_daily(conn, cfg)
    assert calls == ["fetched", "digested", "clustered", "triaged"]
    assert bulletin.stage == "clustered" and "triaged: RuntimeError" in bulletin.error
    assert bulletin.stats["failures"] == 1
    calls.clear()
    fail.clear()
    again = await run_daily(conn, cfg)
    assert again.id == bulletin.id and calls == ["triaged", "ranked", "enriched", "composed", "sending", "sent"]
    assert again.stage == "sent" and again.error is None


async def test_no_second_real_bulletin_same_day(conn, cfg, clock, steps):
    calls, _ = steps
    first = await run_daily(conn, cfg)
    calls.clear()
    second = await run_daily(conn, cfg)
    assert second.id == first.id and calls == []
    assert conn.execute("SELECT COUNT(*) FROM bulletins").fetchone()[0] == 1
    clock.advance(days=1)
    third = await run_daily(conn, cfg)
    assert third.id != first.id and third.period_key == "2026-10-06"
    assert third.window_start == first.window_end and third.stats["first_run"] is False


async def test_dry_run_is_renewed_and_does_not_block_real(conn, cfg, clock, steps):
    calls, _ = steps
    dry = await run_daily(conn, cfg, dry_run=True)
    assert calls == STEP_NAMES + ["preview"] and dry.stage == "composed" and dry.dry_run and dry.finished_at
    repo_bulletins.replace_entries(conn, dry.id, {})
    repo_bulletins.replace_messages(conn, dry.id, [{"section": "header", "body": "x"}])
    calls.clear()
    dry2 = await run_daily(conn, cfg, dry_run=True)
    assert calls == STEP_NAMES + ["preview"] and dry2.dry_run
    assert conn.execute("SELECT COUNT(*) FROM bulletins").fetchone()[0] == 1      # eski kuru kayıt silindi
    assert conn.execute("SELECT COUNT(*) FROM bulletin_messages").fetchone()[0] == 0
    real = await run_daily(conn, cfg)
    assert real.stage == "sent" and not real.dry_run and real.id != dry2.id
    assert real.stats["first_run"] is True          # kuru çalıştırma pencereyi ilerletmez


async def test_three_failures_mark_failed_and_notify_once(conn, cfg, clock, steps, messenger):
    calls, fail = steps
    fail.add("fetched")
    for _ in range(4):
        bulletin = await run_daily(conn, cfg, messenger=messenger)
    assert bulletin.stage == "failed" and calls == ["fetched"] * 3
    assert len(messenger.sent) == 1 and "Bugünkü bülteni hazırlayamadım" in messenger.sent[0].text
    fail.clear()
    retried = await run_daily(conn, cfg, messenger=messenger, retry_failed=True)
    assert retried.stage == "sent" and retried.stats["failures"] == 0


async def test_single_pipeline_lock(conn, cfg, clock, steps, monkeypatch):
    async def nested(ctx):
        assert run_mod.is_running()
        with pytest.raises(run_mod.PipelineBusy):
            await run_daily(conn, cfg)

    monkeypatch.setattr(run_mod, "STEPS", [("fetched", nested)])
    await run_daily(conn, cfg, dry_run=True)
    assert not run_mod.is_running()
