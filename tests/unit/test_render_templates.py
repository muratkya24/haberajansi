"""Kalan şablonlar: her biri tests/fixtures/render/ altındaki beklenen metin dosyasıyla karşılaştırılır."""
import pytest

from haberajansi.bot import keyboards, render
from haberajansi.bot.render import StoryView, TryView, VideoView
from tests.conftest import FIXTURES

RENDER = FIXTURES / "render"


def story(n, **changes):
    base = dict(id=n, title=f"Haber {n}", url=f"https://ornek.dev/{n}", source="Kaynak")
    return StoryView(**{**base, **changes})


VIDEO = VideoView(
    item_id=31, story_id=12, title="Üretimde RAG: neler yanlış gidiyor", url="https://www.youtube.com/watch?v=abc123",
    channel="AI Engineer", video_id="abc123", minutes=38, level="orta",
    summary="Bir destek ekibinin RAG sistemini nasıl ölçtüğünü anlatıyor.",
    learn=["Ölçüm kümesi nasıl kurulur", "Parçalama hataları nasıl bulunur", "Yeniden sıralama ne zaman işe yarar"],
    best={"saniye": 1100, "neden": "Ölçüm bölümü burada başlıyor."},
    chapters=[{"saniye": 0, "baslik": "Giriş"}, {"saniye": 250, "baslik": "Veri hazırlığı"},
              {"saniye": 1100, "baslik": "Ölçüm"}])
TRY = TryView(
    task_id=4, title="Yeni modeli kendi Mac'inde çalıştır", minutes=15, story_title="Yeni açık model X yayınlandı",
    requirements=["Ollama", "8 GB boş bellek"],
    steps=[{"metin": "Modeli indir.", "kod": "ollama pull x && echo <tamam>"},
           {"metin": "Kısa bir soru sor.", "kod": None}],
    expected="Model yanıt verir.", learned="Yerel modelin hızını görürsün.")
GROUPS = [("Model", [story(1, title="A & B <modeli>", source="OpenAI"), story(2)]),
          ("Araç", [story(3, source="Simon Willison")]),
          ("Videolar", [story(4, kind="video"), story(5, kind="video")])]


def cases():
    pages = render.list_pages(GROUPS, 3)
    return {
        "focus": render.focus_message(["docker", "rag"], [story(1, title="Docker <Compose> ile RAG", source="Blog & Co"),
                                                           story(2)]),
        "tools": render.tools_message([story(1, title="Claude Code 2.1.290", one_liner="Yeni kanca türleri geldi."),
                                       story(2, title="Ollama 0.14.2")]),
        "video": render.video_message(VIDEO),
        "video_no_transcript": render.video_message(VideoView(
            item_id=31, story_id=12, title="Kısa <video>", url="https://www.youtube.com/watch?v=abc123",
            channel="Kanal", summary="Açıklamadan özet.", has_transcript=False, best=VIDEO.best)),
        "try": render.try_message(TRY),
        "list_all_page2": render.list_message("all", 5, pages[1], 2, 2),
        "list_off": render.list_message("off", 2, [("Diğer", [story(8), story(9)])], 1, 1),
    }


@pytest.mark.parametrize("name", sorted(cases()))
def test_template_matches_expected_file(name):
    path = RENDER / f"{name}.txt"
    assert cases()[name] + "\n" == path.read_text(encoding="utf-8")


def test_video_variants():
    long = render.video_message(VideoView(**{**VIDEO.__dict__, "read_minutes": 60}))
    assert long.endswith("<i>Uzun video, yalnızca ilk 60 dakikasına baktım.</i>")
    no_id = VideoView(**{**VIDEO.__dict__, "video_id": None})
    assert render.video_link(no_id, 65) == "https://www.youtube.com/watch?v=abc123&t=65"
    hour = render.video_message(VideoView(**{**VIDEO.__dict__, "best": {"saniye": 3725, "neden": "x"}}))
    assert ">1:02:05</a>" in hour
    huge = render.video_message(VideoView(**{**VIDEO.__dict__, "summary": "Uzun bir cümle burada. " * 300}))
    assert render.visible_len(huge) <= render.MAX_MESSAGE_CHARS and "Bölümler" not in huge


def test_list_pages_cover_every_story_once():
    groups = [("Model", [story(n) for n in range(1, 31)]), ("Araç", [story(n) for n in range(31, 61)])]
    pages = render.list_pages(groups, 25)
    assert [sum(len(v) for _, v in page) for page in pages] == [25, 25, 10]
    ids = [v.id for page in pages for _, views in page for v in views]
    assert ids == list(range(1, 61))
    assert [label for label, _ in pages[1]] == ["Model", "Araç"]           # bölünen grubun başlığı yinelenir
    assert render.list_pages([], 25) == []
    long = [("Model", [story(n, title="çok uzun başlık " * 20) for n in range(25)])]
    text = render.list_message("all", 25, long, 1, 1)
    assert render.visible_len(text) <= render.MAX_MESSAGE_CHARS and text.count("•") == 25


def test_keyboards_selected_states_and_callback_size():
    must = keyboards.must_keyboard(10**12, "https://e.dev", "https://hn/1")
    skim = keyboards.skim_keyboard([(4, 10**12, False), (5, 8, False)])
    video = keyboards.video_keyboard(10**12, 10**12, "https://y.t/1", watched=True, vote=-1)
    assert [b.text for b in video[0]] == ["Aç ↗", "İzlendi ✓", "👍", "👎 ✓"]
    done = keyboards.restate(must, read={10**12}, votes={10**12: 1})
    assert [b.text for b in done[1]] == ["Okundu ✓", "👍 ✓", "👎"] and done[0] == must[0]
    assert keyboards.restate(done) == must                                   # durum kalkınca eski haline döner
    marked = keyboards.restate(skim, read={8})
    assert [b.text for b in marked[0]] == ["4", "5 ✓"] and keyboards.restate(marked, read=set()) == skim
    assert [b.text for b in keyboards.restate(video, watched=set(), votes={10**12: 1})[0]][1:] == ["İzledim", "👍 ✓", "👎"]
    pager = keyboards.pager_keyboard("all", 10**12, 2, 3)
    assert [b.text for b in pager[0]] == ["◀ Önceki", "2/3", "Sonraki ▶"]
    assert [b.text for b in keyboards.pager_keyboard("off", 1, 1, 2)[0]] == ["1/2", "Sonraki ▶"]
    assert keyboards.pager_keyboard("all", 1, 1, 1) is None and keyboards.restate(None) is None
    everything = [must, skim, video, pager, keyboards.try_keyboard(10**12), keyboards.resend_keyboard(10**12),
                  keyboards.closing_keyboard(10**12, rest=5, offtopic=3)]
    data = [b.callback_data for kb in everything for row in kb for b in row if b.callback_data]
    assert len(data) == 16 and all(len(d.encode("utf-8")) < 64 for d in data)


def test_try_result_lines():
    assert "Yapıldı" in render.try_result(True) and "Geçildi" in render.try_result(False)
