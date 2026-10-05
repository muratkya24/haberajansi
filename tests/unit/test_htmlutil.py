from haberajansi.text.htmlutil import clean_title, extract_links, html_title, strip_html, truncate


def test_strip_html():
    html = "<p>Bir &amp; iki</p><script>alert(1)</script><style>p{}</style><ul><li>üç</li><li>dört</li></ul>"
    assert strip_html(html) == "Bir & iki\nüç\ndört"
    assert strip_html(None) == "" and strip_html("düz metin") == "düz metin"


def test_extract_links():
    html = ('<p><a href="https://a.com/x">A  yazısı</a> <a href="/yerel">yerel</a> '
            '<a href="mailto:x@y.z">posta</a> <a href="https://a.com/x">yine</a></p>')
    assert extract_links(html, "https://b.com/sayi/1") == [("https://a.com/x", "A yazısı"),
                                                           ("https://b.com/yerel", "yerel")]
    assert extract_links(html) == [("https://a.com/x", "A yazısı")]


def test_clean_title():
    assert clean_title("  A &amp; B\n  &#8217;C&#8217;  ") == "A & B ’C’"
    assert clean_title("<b>Kalın</b> başlık") == "Kalın başlık"
    assert clean_title("x < y ise") == "x < y ise"


def test_truncate():
    text = "kelime " * 200
    short = truncate(text, 600)
    assert len(short) <= 600 and short.endswith("…") and not short.endswith(" …")
    assert truncate("kısa", 600) == "kısa"


def test_html_title():
    assert html_title("<html><head><title>Başlık \\ Site</title></head></html>") == "Başlık \\ Site"
    assert html_title("<p>yok</p>") == ""
