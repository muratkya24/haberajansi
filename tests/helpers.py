"""Hat testleri için ortak yardımcılar: madde ekleme ve çalışma bağlamı."""
from __future__ import annotations

import itertools
from datetime import timedelta

import httpx

from haberajansi import timeutil
from haberajansi.db import repo_bulletins, repo_items, repo_sources
from haberajansi.pipeline.run import RunContext
from haberajansi.sources.base import RawItem
from haberajansi.sources.http import HttpClient

_counter = itertools.count(1)


def add_item(conn, source_key: str, title: str, url: str | None = None, *, kind: str = "article",
             hours_ago: float = 2, snippet: str | None = None, text: str | None = None,
             discussion_url: str | None = None, backfill: bool = False, **extra) -> int:
    """Kaynağa tek madde ekler, kimliğini döndürür. Fazladan anahtarlar extra alanına gider."""
    n = next(_counter)
    source = repo_sources.get_by_key(conn, source_key)
    raw = RawItem(external_id=f"t{n}", kind=kind, url=url or f"https://ornek{n}.dev/yazi-{n}", title=title,
                  published_at=timeutil.now() - timedelta(hours=hours_ago), snippet=snippet,
                  content_text=text, discussion_url=discussion_url, extra=extra, backfill=backfill)
    report = repo_items.insert_items(conn, source, [raw], partial_chars=1200)
    return report.new_ids[0]


def make_ctx(conn, cfg, clock, *, handler=None, dry_run: bool = False, messenger=None) -> RunContext:
    """Son 48 saati kapsayan bir bülten kaydı ve sahte HTTP ile çalışma bağlamı."""
    bulletin = repo_bulletins.create(conn, kind="daily", period_key=timeutil.local_date().isoformat(),
                                     dry_run=dry_run,
                                     window_start=timeutil.iso(clock.now() - timedelta(hours=48)),
                                     window_end=timeutil.iso(clock.now()))

    def default(request):
        return httpx.Response(404)

    http = HttpClient(cfg.settings.fetch, transport=httpx.MockTransport(handler or default))
    return RunContext(conn=conn, cfg=cfg, bulletin=bulletin, dry_run=dry_run, messenger=messenger, http=http)


def story_of(conn, item_id: int) -> int:
    return conn.execute("SELECT story_id FROM items WHERE id=?", (item_id,)).fetchone()[0]
