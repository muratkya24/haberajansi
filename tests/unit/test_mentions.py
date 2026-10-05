import pytest

from haberajansi.db import repo_discovery, repo_items, repo_sources
from haberajansi.sources import mentions
from haberajansi.sources.base import RawItem
from haberajansi.sources.orchestrate import followed_site_keys
from haberajansi.sources.sync import sync_sources


@pytest.fixture
def env(conn, cfg):
    sync_sources(conn, cfg.sources)
    followed = followed_site_keys(repo_sources.list_sources(conn), cfg.settings.discovery.generic_sites)

    def add(source_key, raws):
        source = repo_sources.get_by_key(conn, source_key)
        report = repo_items.insert_items(conn, source, raws, partial_chars=1200)
        ids = [*report.new_ids, *report.updated_ids]
        return mentions.record_for_items(conn, cfg, followed, ids)
    return add


def hn(story_id, url, points, title="A new LLM"):
    return RawItem(external_id=str(story_id), kind="post", url=url, title=title,
                   discussion_url=f"https://news.ycombinator.com/item?id={story_id}",
                   extra={"hn_id": story_id, "hn_points": points, "hn_comments": 5})


def reddit(post_id, url, rank):
    post = f"https://www.reddit.com/r/LocalLLaMA/comments/{post_id}/x/"
    return RawItem(external_id=f"t3_{post_id}", kind="post", url=url or post, title="Bir gönderi",
                   discussion_url=post, extra={"reddit_rank": rank, "reddit_id": post_id})


def rows(conn):
    return conn.execute("SELECT * FROM link_mentions ORDER BY id").fetchall()


def test_hn_strength_by_points(env, conn):
    assert env("hackernews", [hn(1, "https://yeni-blog.example/yazi?utm_source=hn", 100),
                              hn(2, "https://baska-blog.example/a", 99)]) == 2
    first, second = rows(conn)
    assert (first["site_key"], first["signal"], first["strength"]) == ("yeni-blog.example", "hn", 1.0)
    assert first["url"] == "https://yeni-blog.example/yazi" and first["site_kind"] == "web"
    assert first["title"] == "A new LLM" and first["item_id"] is not None
    assert (second["site_key"], second["strength"]) == ("baska-blog.example", 0.5)


def test_reddit_strength_by_rank(env, conn):
    assert env("reddit-localllama", [reddit("a1", "https://yeni-blog.example/x", 10),
                                     reddit("a2", "https://yeni-blog.example/y", 11),
                                     reddit("a3", None, 1)]) == 2            # metin gönderisi anma değil
    assert [(r["signal"], r["strength"]) for r in rows(conn)] == [("reddit", 1.0), ("reddit", 0.5)]


def test_followed_and_generic_sites_are_skipped(env, conn):
    added = env("hackernews", [hn(1, "https://simonwillison.net/2026/Oct/1/x/", 300),        # takip edilen
                               hn(2, "https://github.com/anthropics/claude-code", 300),      # takip edilen depo sahibi
                               hn(3, "https://github.com/baskasi/depo", 300),                # genel site
                               hn(4, "https://en.wikipedia.org/wiki/LLM", 300),              # genel sitenin alt alanı
                               hn(5, "https://arxiv.org/abs/2610.00001", 300),
                               hn(6, "https://medium.com/@biri/yazi", 300)])
    assert added == 0 and rows(conn) == []


def test_same_mention_is_not_added_twice_but_strength_grows(env, conn):
    assert env("hackernews", [hn(1, "https://yeni-blog.example/yazi", 40)]) == 1
    assert env("hackernews", [hn(1, "https://yeni-blog.example/yazi", 250)]) == 0   # puanı arttı, madde güncellendi
    only = rows(conn)
    assert len(only) == 1 and only[0]["strength"] == 1.0
    # Aynı adres başka bir kaynaktan gelirse ayrı anmadır.
    assert env("reddit-localllama", [reddit("b1", "https://yeni-blog.example/yazi", 3)]) == 1
    assert len(repo_discovery.mentions_for_site(conn, "yeni-blog.example")) == 2


def test_youtube_links_are_kept_at_channel_level(env, conn):
    assert env("hackernews", [hn(1, "https://youtu.be/dQw4w9WgXcQ", 150),
                              hn(2, "https://www.youtube.com/@kanal", 150)]) == 1
    row = rows(conn)[0]
    assert (row["site_key"], row["site_kind"]) == ("yt:pending", "youtube")
    assert row["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_newsletter_links(env, conn):
    issue = RawItem(external_id="sayi-1", kind="article", url="https://www.latent.space/p/sayi-1", title="Sayı 1",
                    extra={"links": [["https://yeni-blog.example/a", "Bir yazı"],
                                     ["https://www.latent.space/p/onceki", "önceki sayı"],        # kendi sitesi
                                     ["https://openai.com/index/x", "OpenAI"],                    # takip edilen
                                     ["https://x.com/biri/status/1", "tweet"],                    # genel
                                     ["https://substack.com/app", "uygulama"],                    # genel
                                     ["https://baska.substack.com/p/y", "Başka bülten"],
                                     ["https://substackcdn.com/image/fetch/w_1456/https%3A%2F%2Fx.y%2Fa.png", ""],
                                     ["https://cdn.ornek.example/dosya", "görsel"],
                                     ["https://ornek.example/sema.JPG", "şema"],
                                     ["mailto:a@b.c", "posta"]]})
    assert env("latentspace", [issue]) == 2
    found = {(r["site_key"], r["signal"], r["strength"], r["title"]) for r in rows(conn)}
    assert found == {("yeni-blog.example", "newsletter", 0.5, "Bir yazı"),
                     ("baska.substack.com", "newsletter", 0.5, "Başka bülten")}


def test_non_newsletter_article_links_are_ignored(env, conn):
    post = RawItem(external_id="p1", kind="article", url="https://simonwillison.net/p1", title="Yazı",
                   extra={"links": [["https://yeni-blog.example/a", "x"]]})
    assert env("simonwillison", [post]) == 0


def test_backfill_items_do_not_create_mentions(conn, cfg):
    sync_sources(conn, cfg.sources)
    source = repo_sources.get_by_key(conn, "hackernews")
    report = repo_items.insert_items(conn, source, [hn(1, "https://yeni-blog.example/eski", 500)],
                                     partial_chars=1200, is_backfill=lambda raw: True)
    assert mentions.record_for_items(conn, cfg, frozenset(), report.new_ids) == 0
