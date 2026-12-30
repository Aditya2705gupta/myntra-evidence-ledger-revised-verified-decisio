"""Recent App Store India reviews for Myntra and two fashion rivals (AJIO, Nykaa Fashion) into data/live/reviews.csv.

Source: Apple's public customer-review RSS feed (JSON), listed in workflow/data/live_sources.md.
Reviewer names are dropped; only app, rating, title, text, version and date are kept.
Run: .venv/bin/python scraper/scrape.py
"""
import csv
from datetime import datetime, timezone
from pathlib import Path

try:
    from scraper import polite
except ImportError:  # run as a script
    import polite

OUT = Path(__file__).resolve().parent.parent / "data" / "live"
APPS = {"Myntra": 907394059, "AJIO": 1113425372, "Nykaa Fashion": 1439872423}  # ids from itunes.apple.com/search
FEED = "https://itunes.apple.com/in/rss/customerreviews/page={page}/id={id}/sortby=mostrecent/json"
PAGES = 10  # Apple serves at most 10 pages of 50


def save(name: str, rows: list[dict]) -> Path:
    """Write rows to data/live/<name>.csv with a fetched_at column."""
    if not rows:
        raise SystemExit(f"{name}: no rows scraped; the page may have changed")
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = OUT / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[*rows[0].keys(), "fetched_at"])
        w.writeheader()
        w.writerows({**r, "fetched_at": stamp} for r in rows)
    return path


def parse(app: str, feed: dict) -> list[dict]:
    """Feed JSON → review rows, without the author. Entries lacking a rating (the app header) are skipped."""
    entries = feed.get("feed", {}).get("entry", [])
    if isinstance(entries, dict):  # a single-entry page comes back as an object
        entries = [entries]
    return [
        {
            "app": app,
            "review_id": e["id"]["label"],
            "rating": int(e["im:rating"]["label"]),
            "title": e["title"]["label"].strip(),
            "text": " ".join(e["content"]["label"].split()),
            "app_version": e["im:version"]["label"],
            "reviewed_at": e["updated"]["label"][:10],
        }
        for e in entries
        if "im:rating" in e
    ]


def main() -> None:
    rows, seen = [], set()
    for app, app_id in APPS.items():
        for page in range(1, PAGES + 1):
            got = parse(app, polite.get(FEED.format(page=page, id=app_id)).json())
            if not got:
                break
            rows += [r for r in got if r["review_id"] not in seen]
            seen.update(r["review_id"] for r in got)
        print(app, sum(r["app"] == app for r in rows))
    print(save("reviews", rows))


if __name__ == "__main__":
    main()
