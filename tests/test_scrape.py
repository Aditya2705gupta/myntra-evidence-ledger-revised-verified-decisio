"""The review parser keeps the review, drops the reviewer and skips the app header entry."""
from scraper.scrape import parse

ENTRY = {
    "author": {"name": {"label": "someone"}},
    "updated": {"label": "2026-12-28T09:40:32-07:00"},
    "im:rating": {"label": "2"},
    "im:version": {"label": "4.2612.21"},
    "id": {"label": "123"},
    "title": {"label": " Refund stuck "},
    "content": {"label": "Pickup done\n\n but no refund"},
}


def test_parse_drops_author_and_header():
    rows = parse("Myntra", {"feed": {"entry": [{"im:name": {"label": "Myntra"}}, ENTRY]}})
    assert rows == [{"app": "Myntra", "review_id": "123", "rating": 2, "title": "Refund stuck",
                     "text": "Pickup done but no refund", "app_version": "4.2612.21", "reviewed_at": "2026-12-28"}]


def test_parse_single_entry_and_empty():
    assert len(parse("AJIO", {"feed": {"entry": ENTRY}})) == 1
    assert parse("AJIO", {"feed": {}}) == []
