import json

import pytest

from haberajansi.sources.base import FetchError
from haberajansi.sources.hf_papers import parse_daily_papers
from tests.conftest import fixture_text


def test_min_upvotes_filter():
    payload = json.loads(fixture_text("hf_daily_papers.json"))
    expected = [p["paper"]["id"] for p in payload if p["paper"]["upvotes"] >= 20]
    items = parse_daily_papers(payload, 20)
    assert [i.external_id for i in items] == expected and 0 < len(items) < len(payload)
    assert all(i.extra["hf_upvotes"] >= 20 for i in items)
    assert len(parse_daily_papers(payload, 0)) == len(payload)


def test_fields():
    payload = [{"publishedAt": "2026-10-01T20:00:00.000Z", "title": "yedek",
                "paper": {"id": "2610.03710", "title": "A  Paper\nTitle", "summary": "Özet " * 300, "upvotes": 57,
                          "submittedOnDailyAt": "2026-10-05T06:00:00.000Z",
                          "authors": [{"name": "A"}, {"name": "B"}, {"name": "C"}, {"name": "D"}]}},
               {"paper": {"id": "2610.00001", "title": "Az oylu", "upvotes": 19}},
               {"bozuk": True}]
    items = parse_daily_papers(payload, 20)
    assert len(items) == 1
    item = items[0]
    assert item.kind == "paper" and item.url == "https://huggingface.co/papers/2610.03710"
    assert item.title == "A Paper Title" and item.extra["hf_upvotes"] == 57
    assert len(item.snippet) <= 600 and item.author == "A, B, C ve diğerleri"
    assert item.published_at.day == 5


def test_invalid_payload():
    with pytest.raises(FetchError):
        parse_daily_papers({"error": "x"}, 20)
