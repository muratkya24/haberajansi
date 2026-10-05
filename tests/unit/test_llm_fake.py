import json

import pytest

from haberajansi import config
from haberajansi.llm import schemas
from haberajansi.llm.base import LLMRequest, RateLimited
from haberajansi.llm.providers.fake import FakeLLM

VARIABLES = {
    "triage": {"etiket_sozlugu": "- rag: retrieval\n- ajanlar: agents", "adaylar_json": json.dumps(
        [{"id": i, "title": f"Başlık {i}", "snippet": "özet"} for i in range(1, 21)])},
    "cluster": {"basliklar_json": "[]"},
    "digest_extract": {"en_cok": 12, "baglantilar": "- Bir haber | https://a.com/x\n- İki | https://b.com/y\n"
                                                    "- Üç | https://c.com/z\n- Dört | https://d.com/q"},
    "brief": {"baslik": "Yeni model", "metin_durumu": "tam metin"},
    "skim_refine": {"haberler_json": json.dumps([{"id": 3, "title_tr": "B", "one_liner_tr": "C"}])},
    "community": {},
    "try": {"baslik": "Araç"},
    "video": {"baslik": "Video", "dokum": "[sn=0] giriş\n[sn=30] konu\n[sn=60] devam\n[sn=90] son"},
    "weekly_summary": {},
    "learning_path": {"aday_yazilar_json": '[{"id": 4}, {"id": 5}]', "aday_videolar_json": "[]"},
    "qa_item": {"soru": "Bu nedir?"},
    "qa_archive": {"soru": "Ne oldu?", "parcalar": "[1] Başlık\nmetin\n\n[2] Diğer\nmetin"},
    "candidate_note": {"adaylar_json": '[{"id": 1}]'},
    "trending_pick": {"depolar_json": json.dumps([{"id": i, "name": f"r{i}"} for i in range(8)])},
}


def _req(task, variables):
    return LLMRequest(system="s", user="u" * 40, task=task, variables=variables)


async def test_every_task_output_is_valid_and_deterministic():
    fake = FakeLLM()
    assert set(VARIABLES) == set(config.TASKS)
    for task, variables in VARIABLES.items():
        first = await fake.complete(_req(task, variables))
        second = await fake.complete(_req(task, variables))
        assert first.text == second.text, task
        schemas.SCHEMAS[task].model_validate_json(first.text)
        assert first.output_tokens == len(first.text) // 4 and first.input_tokens == 41 // 4


async def test_triage_details():
    fake = FakeLLM()
    out = schemas.TriageOut.model_validate_json((await fake.complete(_req("triage", VARIABLES["triage"]))).text)
    assert [i.id for i in out.items] == list(range(1, 21))
    assert out.items[0].title_tr == "[sahte] Başlık 1"
    assert len({i.relevance for i in out.items}) > 3
    assert all(set(i.tags) <= {"rag", "ajanlar"} for i in out.items)


async def test_shapes_follow_inputs():
    fake = FakeLLM()
    digest = json.loads((await fake.complete(_req("digest_extract", VARIABLES["digest_extract"]))).text)
    assert [i["url"] for i in digest["items"]] == ["https://a.com/x", "https://b.com/y", "https://c.com/z"]
    video = json.loads((await fake.complete(_req("video", VARIABLES["video"]))).text)
    assert video["en_iyi_bolum"]["saniye"] in (0, 30, 60, 90)
    no_stamp = json.loads((await fake.complete(_req("video", {"baslik": "v", "dokum": "açıklama"}))).text)
    assert no_stamp["en_iyi_bolum"] is None and no_stamp["bolumler"] == []
    path = json.loads((await fake.complete(_req("learning_path", VARIABLES["learning_path"]))).text)
    assert path["yazi"]["id"] == 4 and path["video"] == {**path["video"], "id": 5, "tur": "yazi"}
    brief = json.loads((await fake.complete(_req("brief", {"baslik": "x", "metin_durumu": "yalnızca başlık ve kısa özet"}))).text)
    assert brief["guven"] == "baslik" and brief["dikkat"]
    assert (await fake.complete(_req("cluster", {}))).text == '{"groups": []}'


async def test_script_order_errors_and_call_log():
    fake = FakeLLM()
    fake.script("brief", "bu JSON değil")
    fake.script("brief", RateLimited(retry_after=7))
    fake.script("brief", {"ne_cikti": "özel"})
    assert (await fake.complete(_req("brief", {"baslik": "a"}))).text == "bu JSON değil"
    with pytest.raises(RateLimited) as exc:
        await fake.complete(_req("brief", {"baslik": "b"}))
    assert exc.value.retry_after == 7
    assert json.loads((await fake.complete(_req("brief", {"baslik": "c"}))).text) == {"ne_cikti": "özel"}
    assert "[sahte]" in (await fake.complete(_req("brief", {"baslik": "d", "metin_durumu": "tam metin"}))).text
    await fake.complete(_req("cluster", {}))
    assert [c.variables["baslik"] for c in fake.calls_for("brief")] == ["a", "b", "c", "d"]
    assert len(fake.calls) == 5 and await fake.list_models() == ["sahte"]
