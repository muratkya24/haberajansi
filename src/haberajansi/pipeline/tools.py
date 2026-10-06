"""Araçlar köşesi: takip edilen araçların yeni sürümleri (docs/01 Ö14)."""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence

from haberajansi.bot.render import StoryView
from haberajansi.db import repo_stories

TOOL_CATEGORY = "arac"


def release_story_ids(stories: Mapping[int, sqlite3.Row], items: Mapping[int, Sequence[sqlite3.Row]]) -> set[int]:
    """Araç kategorisindeki bir kaynaktan gelen sürüm notu haberleri."""
    return {story_id for story_id, story in stories.items()
            if story["kind"] == "release" and any(i["source_category"] == TOOL_CATEGORY for i in items[story_id])}


def with_release_names(conn: sqlite3.Connection, views: Sequence[StoryView]) -> list[StoryView]:
    """Bölümde sürümün kendi adı görünür ("Ollama 0.14.2"); modelin Türkçeleştirdiği başlık değil."""
    stories = repo_stories.get_many(conn, [v.id for v in views])
    for view in views:
        if stories[view.id]["kind"] == "release":
            view.title = stories[view.id]["title"]
    return list(views)
