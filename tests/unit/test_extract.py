from haberajansi.text.extract import extract_article, extract_with_links, markdown_links, reading_minutes
from tests.conftest import fixture_text


def _page(paragraphs: int) -> str:
    body = "".join(f"<p>Bu {i}. paragraf ve içinde <a href='https://kaynak.example/{i}'>bağlantı {i}</a> var; "
                   "metnin yeterince uzun olması için cümleyi biraz daha uzatıyoruz ki ayıklama çalışsın.</p>"
                   for i in range(paragraphs))
    return f"<html><head><title>Deneme Yazısı | Site Adı</title></head><body><article><h1>Deneme Yazısı</h1>{body}</article></body></html>"


def test_full_article_from_recording():
    result = extract_article(fixture_text("anthropic_page_news2.html"), "https://www.anthropic.com/news/barclays-scales-claude")
    assert result.status == "ok" and len(result.text) > 3000
    assert result.title.startswith("Barclays scales Claude") and "Anthropic" not in result.title[-12:]
    assert "<p>" not in result.text


def test_short_page_is_partial():
    result = extract_article(_page(3), "https://e.example/a")
    assert result.status == "partial" and 0 < len(result.text) < 1200
    assert result.title == "Deneme Yazısı"


def test_empty_page_fails():
    result = extract_article("<html><head><title>Boş \\ Site</title></head><body></body></html>")
    assert result.status == "failed" and result.text == "" and result.title == "Boş"


def test_truncation():
    result = extract_article(_page(400), "https://e.example/a", max_chars=5000)
    assert result.truncated and len(result.text) <= 5000 and result.status == "ok"


def test_extract_with_links():
    text, links = extract_with_links(_page(12), "https://e.example/a")
    assert "[bağlantı 3](https://kaynak.example/3)" in text
    assert [u for u, _ in links] == [f"https://kaynak.example/{i}" for i in range(12)]
    assert links[0][1] == "bağlantı 0"


def test_links_survive_text_cut():
    text, links = extract_with_links(_page(60), "https://e.example/a", max_chars=2000)
    assert len(text) <= 2000 and len(links) == 60


def test_markdown_links_dedup():
    assert markdown_links("[a](https://x.y/1) ve [b](https://x.y/1) ve [c](https://x.y/2)") == \
        [("https://x.y/1", "a"), ("https://x.y/2", "c")]


def test_reading_minutes():
    assert reading_minutes("") == 1 and reading_minutes("kelime " * 1000) == 5
