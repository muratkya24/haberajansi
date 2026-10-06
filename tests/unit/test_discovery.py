"""Kaynak keşfi: üretilmiş anmalarla aday hesaplama (adım 11.1)."""
import pytest

from haberajansi import timeutil
from haberajansi.bot import render
from haberajansi.db import repo_discovery, repo_sources
from haberajansi.sources.sync import sync_sources
from haberajansi.weekly import discovery
from tests.helpers import add_item
from tests.unit.test_scheduler import at


@pytest.fixture
def env(conn, cfg, clock):
    sync_sources(conn, cfg.sources)
    at(clock, 1, 9)
    return conn


def mention(conn, clock, day, site, *, via="hackernews", signal="hn", strength=1.0, points=None, n=[0]):
    """Ekim'in verilen gününde bir anma yazar. points verilirse Hacker News maddesi de açılır."""
    n[0] += 1
    at(clock, day, 9)
    url = f"https://{site}/yazi-{n[0]}"
    item_id = add_item(conn, via, f"Başlık {n[0]}", url, hn_points=points) if points is not None else None
    kind = "youtube" if site.startswith("yt:") else "web"
    assert repo_discovery.add_mention(conn, site_key=site, site_kind=kind, url=url, title=f"Yazı {n[0]}",
                                      via_source_id=repo_sources.get_by_key(conn, via).id, signal=signal,
                                      strength=strength, item_id=item_id)


def keys(conn, cfg):
    return [f.site_key for f in discovery.compute(conn, cfg).candidates]


def test_three_distinct_days_make_a_candidate(env, cfg, clock):
    for day in (1, 8, 15):
        mention(env, clock, day, "uc-gun.example")
    for day in (2, 2, 9):                                   # üç anma ama iki gün
        mention(env, clock, day, "iki-gun.example")
    at(clock, 25, 10)
    result = discovery.compute(env, cfg)
    assert not result.collecting and result.data_days == 24
    assert [f.site_key for f in result.candidates] == ["uc-gun.example"]
    assert result.candidates[0].score == 3.0 and result.candidates[0].site_kind == "web"
    # Pencere 28 gün: ilk anma dışarıda kalınca iki gün kalır.
    at(clock, 30, 10)
    assert keys(env, cfg) == []


def test_followed_generic_rejected_and_snoozed_sites_are_excluded(env, cfg, clock):
    sites = ["simonwillison.net", "til.simonwillison.net", "github.com", "en.wikipedia.org", "sorma.example", "ertelendi.example",
             "eklendi.example", "yt:UCLKPca3kwwd-B59HNr-_lvA", "yt:pending", "yt:unknown", "kalan.example",
             "yt:UCyeni"]
    for site in sites:
        for day in (1, 8, 15):
            mention(env, clock, day, site)
    at(clock, 24, 10)
    repo_discovery.upsert_candidate(env, "sorma.example", "web", status="never")
    repo_discovery.upsert_candidate(env, "eklendi.example", "web", status="accepted")
    repo_discovery.upsert_candidate(env, "ertelendi.example", "web", status="skipped",
                                    snooze_until=timeutil.iso(clock.now().replace(day=27)))
    assert keys(env, cfg) == ["kalan.example", "yt:UCyeni"]
    # Erteleme süresi dolunca yeniden aday olur; "bir daha sorma" kalıcıdır.
    at(clock, 28, 10)
    assert keys(env, cfg) == ["ertelendi.example", "kalan.example", "yt:UCyeni"]
    # Kaynak duraklatılsa da çıkarılsa da sitesi yeniden önerilmez.
    repo_sources.set_status(env, repo_sources.get_by_key(env, "simonwillison").id, "removed")
    assert "simonwillison.net" not in keys(env, cfg)


def test_at_most_three_candidates_strongest_first(env, cfg, clock):
    for site, strength in (("a.example", 0.5), ("b.example", 1.0), ("c.example", 0.5), ("d.example", 1.0)):
        for day in (1, 8, 15):
            mention(env, clock, day, site, strength=strength)
    mention(env, clock, 16, "c.example", strength=0.5)
    at(clock, 24, 10)
    found = discovery.compute(env, cfg).candidates
    assert [(f.site_key, f.score) for f in found] == [("b.example", 3.0), ("d.example", 3.0), ("c.example", 2.0)]


def test_evidence_matches_counts(env, cfg, clock):
    mention(env, clock, 3, "kanit.example", points=640)
    mention(env, clock, 3, "kanit.example", points=120)
    mention(env, clock, 10, "kanit.example", points=480)
    mention(env, clock, 12, "kanit.example", via="reddit-localllama", signal="reddit")
    mention(env, clock, 12, "kanit.example", via="reddit-localllama", signal="reddit", strength=0.5)
    mention(env, clock, 17, "kanit.example", via="reddit-ai-agents", signal="reddit", strength=0.5)
    mention(env, clock, 20, "kanit.example", via="therundown", signal="newsletter", strength=0.5)
    at(clock, 24, 10)
    [found] = discovery.compute(env, cfg).candidates
    evidence = found.evidence
    assert found.score == 5.5 and evidence["mentions"] == 7 and evidence["days"] == 5 and evidence["weeks"] == 4
    assert evidence["hn"] == {"count": 3, "points": 1240} and evidence["newsletter"] == 1
    assert evidence["reddit"] == [["r/LocalLLaMA", 2], ["r/AI_Agents", 1]]
    assert evidence["example"]["url"].startswith("https://kanit.example/yazi-")
    assert render.evidence_text(evidence) == (
        "son 4 haftada 5 farklı günde anıldı: Hacker News'te 3 kez (toplam 1.240 puan), r/LocalLLaMA'da 2 kez, "
        "r/AI_Agents'te 1 kez, bültenlerde 1 kez.")
    assert render.locative("r/MachineLearning") == "r/MachineLearning'de"


def test_collecting_until_three_weeks_of_data(env, cfg, clock):
    assert discovery.compute(env, cfg) == discovery.Result(collecting=True, data_days=0)
    for day in (1, 5, 9):
        mention(env, clock, day, "erken.example")
    at(clock, 10, 10)
    result = discovery.compute(env, cfg)
    assert result.collecting and result.data_days == 9 and result.candidates == []
    assert render.discovery_collecting(result.data_days, cfg.settings.discovery.min_data_days) == (
        "Yeni kaynak önerisi için veri birikiyor (9 gün oldu, en az 21 gün gerekiyor).")
    at(clock, 21, 23)
    assert discovery.compute(env, cfg).collecting
    at(clock, 22, 0, 5)
    assert not discovery.compute(env, cfg).collecting and keys(env, cfg) == ["erken.example"]
