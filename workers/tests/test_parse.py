from datetime import UTC, datetime

from povideas.sources.parse import (
    extract_article,
    is_recent,
    normalise_url,
    parse_feed,
    same_story,
    short,
)  # fmt: skip
from tests.conftest import fixture

NOW = datetime(2026, 12, 2, 6, 0, tzinfo=UTC)


def test_parse_feed_reads_entries_and_cleans_them():
    items = parse_feed(fixture("feed.xml"))
    assert [i["title"] for i in items] == [
        "Berkshire Hathaway announces the passing of Warren Buffett", "Old story from last month", "Undated item",
    ]  # fmt: skip
    first = items[0]
    assert first["summary"] == "The investor built Berkshire over six decades."
    assert first["published_at"] == datetime(2026, 12, 1, 22, 0, tzinfo=UTC)
    assert items[2]["published_at"] is None


def test_recent_filter_drops_old_entries_keeps_undated():
    items = [i for i in parse_feed(fixture("feed.xml")) if is_recent(i["published_at"], NOW, 36)]
    assert [i["title"] for i in items] == [
        "Berkshire Hathaway announces the passing of Warren Buffett", "Undated item",
    ]  # fmt: skip


def test_normalise_url_drops_tracking_but_keeps_real_params():
    assert normalise_url("https://www.x.com/a/?utm_source=rss&id=5&ref=home") == "https://x.com/a?id=5"


def test_short_never_copies_a_long_teaser():
    text = "word " * 400
    assert len(short(text, 100)) <= 102
    assert short("brief", 100) == "brief"


def test_extract_article_returns_main_text_only():
    text = extract_article(fixture("article.html"))
    assert "Greg Abel" in text
    assert "Copyright Example News" not in text


def test_extract_article_refuses_non_articles():
    assert extract_article("<html><body><p>Login</p></body></html>") is None


def test_same_story_matches_rewordings_not_different_stories():
    a = "Warren Buffett dies at 96, Berkshire Hathaway says"
    b = "Berkshire Hathaway: Warren Buffett dies aged 96"
    c = "Virat Kohli scores century against Australia in Perth"
    assert same_story(a, b, 0.5)
    assert not same_story(a, c, 0.5)


def test_ist_dates_are_read_not_dropped():
    xml = """<rss><channel><item><title>Cabinet approves a policy</title><link>https://pib.gov.in/x?PRID=1</link>
    <pubDate>Tue, 09 Dec 2026 15:30:00 IST</pubDate></item></channel></rss>"""
    [item] = parse_feed(xml)
    assert item["published_at"] == datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
