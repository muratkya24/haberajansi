import pytest

from haberajansi.text.urls import canonical_url, host_of, is_reddit, is_youtube, site_key, youtube_video_id


@pytest.mark.parametrize("raw, expected", [
    # 1. şema ve ana makine küçük harf, www. ve m. atılır
    ("HTTPS://WWW.Example.COM/Yazi", "https://example.com/Yazi"),
    ("https://m.example.com/a", "https://example.com/a"),
    # 2. parça atılır
    ("https://example.com/a#bolum-2", "https://example.com/a"),
    # 3. izleme parametreleri atılır, diğerleri kalır
    ("https://example.com/a?utm_source=x&utm_medium=y&id=7", "https://example.com/a?id=7"),
    ("https://example.com/a?ref=hn&fbclid=1&gclid=2&mc_cid=3&mc_eid=4&source=rss&via=x&s=09&share=1",
     "https://example.com/a"),
    ("https://example.com/a?page=2&UTM_Campaign=z", "https://example.com/a?page=2"),
    # 4. yol sonundaki / atılır
    ("https://example.com/a/", "https://example.com/a"),
    ("https://example.com/", "https://example.com"),
    # 5. YouTube
    ("https://youtu.be/dQw4w9WgXcQ?t=42", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("https://www.youtube.com/embed/dQw4w9WgXcQ", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("https://youtube.com/live/dQw4w9WgXcQ?feature=share", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("https://m.youtube.com/watch?v=dQw4w9WgXcQ&list=PL1&utm_source=x", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    # 6. arXiv
    ("https://arxiv.org/abs/2610.03710v2", "https://arxiv.org/abs/2610.03710"),
    ("https://arxiv.org/pdf/2610.03710v1.pdf", "https://arxiv.org/abs/2610.03710"),
    ("http://www.arxiv.org/pdf/2610.03710", "https://arxiv.org/abs/2610.03710"),
])
def test_canonical_url(raw, expected):
    assert canonical_url(raw) == expected


def test_canonical_is_idempotent_and_tolerant():
    once = canonical_url("https://WWW.Example.com/a/?utm_source=x&b=1#c")
    assert canonical_url(once) == once
    assert canonical_url("bozuk adres") == "bozuk adres"
    assert canonical_url("  https://example.com/a  ") == "https://example.com/a"


@pytest.mark.parametrize("raw, expected", [
    ("https://www.example.com/blog/a", "example.com"),
    ("https://medium.com/@Yazar/bir-yazi", "medium.com/@yazar"),
    ("https://github.com/Sahip/depo/issues/1", "github.com/sahip"),
    ("https://dev.to/ad/yazi", "dev.to/ad"),
    ("https://importai.substack.com/p/x", "importai.substack.com"),
    ("https://lilianweng.github.io/posts/x/", "lilianweng.github.io"),
    ("https://karpathy.bearblog.dev/a/", "karpathy.bearblog.dev"),
])
def test_site_key(raw, expected):
    assert site_key(raw) == expected


def test_host_helpers():
    assert host_of("https://www.Reddit.com/r/x") == "reddit.com"
    assert is_reddit("https://i.redd.it/a.png") and is_reddit("https://old.reddit.com/r/x")
    assert not is_reddit("https://notreddit.com/")
    assert is_youtube("https://youtu.be/abc123") and not is_youtube("https://example.com")
    assert youtube_video_id("https://www.youtube.com/shorts/abcDEF12345") == "abcDEF12345"
    assert youtube_video_id("https://www.youtube.com/@kanal") is None
