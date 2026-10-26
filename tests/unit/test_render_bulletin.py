from datetime import datetime
from zoneinfo import ZoneInfo

from haberajansi.bot import keyboards, render
from haberajansi.bot.render import StoryView

IST = ZoneInfo("Europe/Istanbul")
MORNING = datetime(2026, 10, 5, 8, 30, tzinfo=IST)
BRIEF = {"ne_cikti": "Yeni model yayınlandı.", "neden_onemli": "Kendi Mac'inde çalışır.", "dikkat": "Lisansı kısıtlı.",
         "terimler": [{"terim": "quantization", "aciklama": "Modeli küçültme yöntemi."}], "guven": "tam"}


def view(**changes):
    base = dict(id=7, title="Yeni açık model X yayınlandı", url="https://ornek.dev/x?a=1&b=2", source="Simon Willison",
                category="model", tags=["yerel-model", "acik-model", "donanim"], source_count=5, minutes=4,
                discussion_url="https://news.ycombinator.com/item?id=1", one_liner="Tek cümlelik özet.", brief=BRIEF)
    return StoryView(**{**base, **changes})


def test_header_variants():
    top = [view(title="PHP'de kritik açık", category="guvenlik"), view(title="Yeni ekran kartı <X>", category="donanim")]
    text = render.header(MORNING, minutes=4, items=118, stories=96, top=top, extras=["⚡ 7 kısa haber", "🎬 Günün videosu"],
                         focus=["Docker", "RAG"], notices=["2 kaynak 3 gündür yanıt vermiyor (TechCrunch AI, Lobsters)."])
    assert text == ("☀️ <b>Günaydın!</b>\n"
                    "<i>5 Ekim Pazartesi · okuma süresi yaklaşık 4 dk</i>\n"
                    "<i>118 madde tarandı, 96 haber</i>\n\n"
                    "📌 <b>BUGÜNÜN ÖNE ÇIKANLARI</b>\n\n"
                    "1️⃣ 🔐 PHP'de kritik açık\n"
                    "2️⃣ 🖥️ Yeni ekran kartı &lt;X&gt;\n\n"
                    "📬 <b>Bültende ayrıca</b>\n"
                    "⚡ 7 kısa haber\n"
                    "🎬 Günün videosu\n\n"
                    "🎯 Odak: Docker, RAG\n\n"
                    "ℹ️ <i>Not: 2 kaynak 3 gündür yanıt vermiyor (TechCrunch AI, Lobsters).</i>")
    calm = render.header(MORNING.replace(hour=13), minutes=1, items=3, stories=2, calm=True)
    assert calm.startswith("🌤️ <b>İyi günler!</b>") and calm.endswith("😌 Bugün sakin. Mutlaka okunması gereken bir şey yok.")
    assert "Odak" not in calm and "ÖNE ÇIKANLAR" not in calm and "ayrıca" not in calm
    assert render.greeting(19) == "İyi akşamlar" and render.greeting_line(MORNING.replace(hour=21)) == "🌙 <b>İyi akşamlar!</b>"
    assert [render.keycap(n) for n in (1, 10, 11)] == ["1️⃣", "🔟", "11."]
    note = render.window_note(datetime(2026, 10, 2, 8, 0, tzinfo=IST), MORNING)
    assert note == "Son bülten 3 gün önceydi, bu bülten 2-5 Ekim arasını kapsıyor."
    assert "30 Eylül-5 Ekim" in render.window_note(datetime(2026, 9, 30, 8, 0, tzinfo=IST), MORNING)
    assert note in render.header(MORNING, minutes=1, items=1, stories=1, span_note=note)


def test_must_message_full():
    assert render.must_message(1, view()) == (
        "1️⃣ <b>Yeni açık model X yayınlandı</b>\n"
        "🤖 <i>Yapay zekâ · 5 kaynak · 4 dk okuma</i>\n\n"
        "📝 <b>Ne oldu?</b>\nYeni model yayınlandı.\n\n"
        "💡 <b>Neden önemli?</b>\nKendi Mac'inde çalışır.\n\n"
        "<blockquote expandable>⚠️ <b>Dikkat</b>\nLisansı kısıtlı.\n\n"
        "📖 <b>Terimler</b>\n• <b>quantization</b>: Modeli küçültme yöntemi.</blockquote>\n"
        "🔗 <i>Kaynak: Simon Willison</i>")
    # Eski kategoriler yeni karşılıklarıyla, bilinmeyen kategori "Diğer" diye gösterilir.
    assert render.must_message(1, view(category="sektor")).splitlines()[1] == \
        "💰 <i>Şirketler ve piyasa · 5 kaynak · 4 dk okuma</i>"
    assert render.must_message(1, view(category="bilinmeyen")).splitlines()[1].startswith("📰 ")


def test_must_message_optional_lines():
    plain = render.must_message(2, view(brief={**BRIEF, "dikkat": None, "terimler": []}, source_count=1, minutes=None,
                                        tags=[], rerisen=True))
    assert "Dikkat" not in plain and "📖" not in plain and "kaynak ·" not in plain and "blockquote" not in plain
    assert plain.splitlines()[1] == "🤖 <i>Yapay zekâ</i>" and plain.splitlines()[0] == "2️⃣ <b>Yeni açık model X yayınlandı</b>"
    assert "📈 <i>Dün geri kalanlar arasındaydı, bugün öne çıktı.</i>" in plain
    assert plain.endswith("Kendi Mac'inde çalışır.\n\n🔗 <i>Kaynak: Simon Willison</i>")
    unread = render.must_message(1, view(brief={**BRIEF, "dikkat": None, "guven": "baslik"}))
    assert "⚠️ <b>Dikkat</b>\nTam metni okuyamadım, özet başlık ve akış özetine dayanıyor." in unread
    both = render.must_message(1, view(brief={**BRIEF, "guven": "baslik"}))
    assert "⚠️ <b>Dikkat</b>\nLisansı kısıtlı.\n<i>Tam metni okuyamadım" in both
    failed = render.must_message(1, view(brief=None, brief_failed=True))
    assert "Tek cümlelik özet.\n\n<i>Ayrıntılı özet yazılamadı.</i>" in failed and "Neden önemli" not in failed
    community = render.must_message(1, view(community={"text": "Deneyenler hızlı buldu.", "platform": "Hacker News",
                                                       "count": 1212}))
    assert "💬 <b>Topluluk</b> · <i>Hacker News, 1.212 yorum</i>\nDeneyenler hızlı buldu." in community


def test_dynamic_text_is_escaped():
    evil = view(title="<script>alert(1)</script> & co", source="A<b>",
                brief={**BRIEF, "ne_cikti": "x <b>kalın</b> & y", "terimler": [{"terim": "<i>", "aciklama": "a>b"}]})
    text = render.must_message(1, evil)
    assert "<script>" not in text and "&lt;script&gt;alert(1)&lt;/script&gt; &amp; co" in text
    assert "x &lt;b&gt;kalın&lt;/b&gt; &amp; y" in text and "Kaynak: A&lt;b&gt;" in text and "<b>&lt;i&gt;</b>: a&gt;b" in text
    assert "&lt;script&gt;" in render.header(MORNING, minutes=1, items=1, stories=1, top=[evil])
    skim = render.skim_message([view(url='https://ornek.dev/?q="x"&y=<z>', title="A & B", one_liner="1 < 2")], 4)
    assert '<a href="https://ornek.dev/?q=&quot;x&quot;&amp;y=&lt;z&gt;">A &amp; B</a>' in skim and "1 &lt; 2" in skim


def test_long_must_message_is_shortened_by_rule():
    long_field = "Bu oldukça uzun bir cümledir ve bilgi verir. " * 60          # 2.700 karakter
    terms = [{"terim": "t", "aciklama": "a" * 1500}]
    with_terms = render.must_message(1, view(brief={**BRIEF, "ne_cikti": "Kısa.", "terimler": terms * 3}))
    assert render.visible_len(with_terms) <= 3800 and "📖" not in with_terms and "<b>Dikkat</b>" in with_terms   # önce terimler atılır
    text = render.must_message(1, view(brief={**BRIEF, "ne_cikti": long_field, "neden_onemli": long_field,
                                             "dikkat": long_field, "terimler": terms}))
    assert render.visible_len(text) <= 3800 and "📖" not in text
    paragraphs = text.split("\n\n")
    for paragraph in paragraphs[1:4]:                                  # ne oldu, neden önemli, dikkat
        field = paragraph.split("\n")[1].removesuffix("</blockquote>")
        assert field.endswith("bilgi verir.") and len(field) < 640      # alanlar cümle sonundan kesilir
    assert text.endswith("🔗 <i>Kaynak: Simon Willison</i>")
    assert render.cut_sentence("Bir. İki. Üç.", 9) == "Bir. İki." and render.cut_sentence("kısa", 9) == "kısa"
    assert render.cut_sentence("noktasızuzunbirmetin parçası", 12).endswith("…")


def test_skim_message_and_numbers():
    views = [view(id=10, title="Başlık 10", one_liner="Özet 10.", category="is_dunyasi", tags=["rag"], source_count=2),
             view(id=11, title="Başlık 11", one_liner="Özet 11.", category="yazilim", tags=["rag"], source_count=2)]
    assert render.skim_message(views, 4) == (
        "⚡ <b>GÖZ AT</b>\n"
        "<i>Kısa kısa 2 haber. Okuduklarını alttaki numaralarla işaretleyebilirsin.</i>\n\n"
        '4️⃣ 💰 <b><a href="https://ornek.dev/x?a=1&amp;b=2">Başlık 10</a></b>\n'
        "Özet 10.\n\n"
        '5️⃣ 💻 <b><a href="https://ornek.dev/x?a=1&amp;b=2">Başlık 11</a></b>\n'
        "Özet 11.")
    many = [view(id=n, title="B" * 90, one_liner="Ö" * 700, url="https://ornek.dev/" + "u" * 900) for n in range(7)]
    text = render.skim_message(many, 4)
    assert render.visible_len(text) <= 3800 and text.count('<a href') == 7      # haber düşmez, sondaki özetler atılır
    assert 0 < text.count("Ö" * 700) < 7 and text.index("Ö" * 700) < text.index("5️⃣")
    assert render.visible_len('<a href="https://ornek.dev/' + "u" * 900 + '">A &amp; B</a>') == 5


def test_focus_tools_closing_and_raw():
    views = [view(id=1, title="Docker ipuçları", source="Blog")]
    assert render.focus_message(["Docker"], views) == (
        '🎯 <b>ODAĞIN</b> · <i>Docker</i>\n\n🔹 <a href="https://ornek.dev/x?a=1&amp;b=2">Docker ipuçları</a> · <i>Blog</i>')
    tools = render.tools_message([view(title="Claude Code 2.1.290", one_liner="Hata düzeltmeleri."),
                                  view(title="Ollama 0.14.2", one_liner=None)])
    lines = tools.splitlines()
    assert lines[:2] == ["🛠️ <b>ARAÇLAR</b>", ""] and lines[2].endswith("Claude Code 2.1.290</a></b>")
    assert lines[3] == "Hata düzeltmeleri." and lines[5].endswith("Ollama 0.14.2</a></b>") and len(lines) == 6
    more = "📚 <b>Dahası var</b>\n"
    assert render.closing(stories=58, videos=6, digests=4, offtopic=12) == \
        more + "Geri kalan 58 haber, 6 video ve 4 bülten sayısı aşağıda."
    assert render.closing(stories=3, videos=0, digests=0, offtopic=0) == more + "Geri kalan 3 haber aşağıda."
    assert render.closing(stories=0, videos=2, digests=1, offtopic=0) == \
        more + "Geri kalan 2 video ve 1 bülten sayısı aşağıda."
    assert render.closing(stories=0, videos=0, digests=0, offtopic=5) == more + "Konu dışı sayılan 5 haber aşağıda."
    assert render.closing(stories=0, videos=0, digests=0, offtopic=0) is None
    raw = render.raw_bulletin(MORNING, "anahtar yok", [view(title="Özgün başlık", source_count=4), view(source_count=1)],
                              ["Bugün 2 kaynak çekilemedi."])
    lines = raw.splitlines()
    assert lines[:2] == ["☀️ <b>Günaydın!</b>", "<i>5 Ekim Pazartesi</i>"]
    assert lines[2] == ("⚠️ <i>Dil modeli şu an kullanılamıyor (anahtar yok). Bugünkü bülten özetsiz, "
                        "başlıklar popülerliğe göre sıralı.</i>")
    assert lines[3] == "ℹ️ <i>Not: Bugün 2 kaynak çekilemedi.</i>" and lines[4] == ""
    assert lines[5].startswith("1. <a href=") and lines[5].endswith("<i>Simon Willison · 4 kaynak</i>")
    assert lines[6].endswith("<i>Simon Willison</i>")


def test_keyboards():
    must = keyboards.must_keyboard(7, "https://ornek.dev/x", "https://news.ycombinator.com/item?id=1")
    assert [[b.text for b in row] for row in must] == [["Aç ↗", "Tartışma ↗"], ["Okudum", "👍", "👎"]]
    assert must[0][0].url == "https://ornek.dev/x" and must[0][0].callback_data is None
    assert [b.callback_data for b in must[1]] == ["r:7", "v:7:1", "v:7:-1"]
    selected = keyboards.must_keyboard(7, "https://ornek.dev/x", "https://ornek.dev/x", read=True, vote=-1)
    assert [[b.text for b in row] for row in selected] == [["Aç ↗"], ["Okundu ✓", "👍", "👎 ✓"]]
    skim = keyboards.skim_keyboard([(n, 100 + n, n == 5) for n in range(4, 11)])
    assert [[b.text for b in row] for row in skim] == [["4", "5 ✓", "6", "7"], ["8", "9", "10"]]
    assert skim[0][1].callback_data == "r:105"
    closing = keyboards.closing_keyboard(3, rest=62, offtopic=12)
    assert [(b.text, b.callback_data) for b in closing[0]] == [("Tümünü göster", "all:3:1"), ("Konu dışı (12)", "off:3:1")]
    assert [b.text for b in keyboards.closing_keyboard(3, rest=5, offtopic=0)[0]] == ["Tümünü göster"]
    assert keyboards.closing_keyboard(3, rest=0, offtopic=0) is None
    big = keyboards.must_keyboard(10**15, "https://ornek.dev")
    assert all(len((b.callback_data or "").encode()) <= 64 for row in big for b in row)
