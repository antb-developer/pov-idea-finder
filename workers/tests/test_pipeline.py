"""Collect -> shortlist -> ideas -> digest -> refine, against a real test database with fake network and AI."""

from datetime import UTC, datetime

import psycopg
import pytest

from povideas import run
from povideas.ai import stages
from povideas.sources.registry import Source
from tests.conftest import fixture
from tests.helpers import FakeBackend, FakeFetcher

FEED = "https://news.example.com/feed"
ARTICLE = "https://news.example.com/business/buffett-passing?utm_source=rss"
NOW = datetime(2026, 12, 2, 6, 0, tzinfo=UTC)
SRC = Source(slug="example", name="Example News", kind="media", category="business", url=FEED)
DRAFT = {
    "hook": "What do you keep when money is gone?",
    "most_people": "wealth is the greatest thing you can leave",
    "shift_line": "Integrity is the only asset you can't buy back",
    "caption": "Greg Abel, Buffett's successor, said this in his tribute (Example News).",
    "hashtags": ["mindset", "integrity"],
    "score": 4,
}
GOOD_ANSWER = {
    "usable": True,
    "headline": "Berkshire Hathaway says Warren Buffett has died at 96",
    "news_fact": "Warren Buffett died at the age of 96.",
    "fact_quote": "Warren Buffett, its former chairman and chief executive, had died at the age of 96",
    "sensitive": False,  # the checks below are about quotes; sensitivity has its own tests
    "direct": {
        **DRAFT,
        "speaker": "Greg Abel",
        "speaker_role": "CEO, Berkshire Hathaway",
        "quote": "Warren taught us that integrity is the one asset you can never buy back once you sell it.",
    },
    "indirect": {**DRAFT, "shift_line": "A fortune is what you give away"},
}


def shortlist_all(system, user):
    import re

    return {"items": [{"id": int(i), "potential": 5, "sensitive": False, "category": "business", "reason": "quote"}
                      for i in re.findall(r'<item id="(\d+)">', user)]}  # fmt: skip


@pytest.fixture
def collected(conn):
    fetcher = FakeFetcher({FEED: fixture("feed.xml"), ARTICLE: fixture("article.html")})
    assert run.collect(conn, fetcher, sources=[SRC], now=NOW) == 2  # recent + undated
    return fetcher


def test_collect_is_idempotent_and_stores_no_media_text(conn, collected):
    assert run.collect(conn, collected, sources=[SRC], now=NOW) == 0
    assert conn.execute("SELECT count(*) FROM raw_items WHERE body IS NOT NULL").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM scrape_runs WHERE error IS NULL").fetchone()[0] == 2


def test_media_text_is_refused_by_the_database(conn, collected):
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE raw_items SET body = 'copied article'")


def test_one_broken_source_does_not_stop_the_run(conn):
    broken = Source(slug="broken", name="Broken", kind="media", category="india", url="https://down.example/feed")
    run.collect(conn, FakeFetcher({FEED: fixture("feed.xml")}), sources=[broken, SRC], now=NOW)
    rows = conn.execute("SELECT s.slug, r.error IS NULL FROM scrape_runs r JOIN sources s ON s.id = r.source_id "
                        "ORDER BY r.id").fetchall()  # fmt: skip
    assert rows == [("broken", False), ("example", True)]


def make_ideas(conn, fetcher, answer):
    backend = FakeBackend(lambda system, user: shortlist_all(system, user) if "Rate these" in user else answer)
    stages.shortlist_stage(conn, backend, model="m", stats=stages.Stats())
    stats = stages.Stats()
    stages.ideas_stage(conn, backend, fetcher, model="m", limit=10, stats=stats)
    return stats


def test_verified_quote_becomes_direct_and_indirect_ideas(conn, collected):
    make_ideas(conn, collected, GOOD_ANSWER)
    rows = conn.execute("SELECT kind, speaker, quote IS NOT NULL, sensitive FROM ideas ORDER BY kind").fetchall()
    assert rows == [("direct", "Greg Abel", True, False), ("indirect", None, False, False)]


def test_invented_quote_is_dropped_but_honest_angle_kept(conn, collected):
    answer = {
        **GOOD_ANSWER,
        "direct": {**GOOD_ANSWER["direct"], "quote": "Be fearful when others are greedy."},
    }
    make_ideas(conn, collected, answer)
    assert [r[0] for r in conn.execute("SELECT kind FROM ideas").fetchall()] == ["indirect"]
    err = conn.execute("SELECT error FROM raw_items WHERE status = 'processed'").fetchone()[0]
    assert "quote not found" in err


def test_fact_not_in_article_means_no_idea_at_all(conn, collected):
    answer = {**GOOD_ANSWER, "fact_quote": "Warren Buffett retired and is alive and well in Omaha"}
    make_ideas(conn, collected, answer)
    assert conn.execute("SELECT count(*) FROM ideas").fetchone()[0] == 0


def test_long_slide_lines_are_rejected_by_the_schema(conn, collected):
    answer = {**GOOD_ANSWER, "indirect": {**DRAFT, "hook": "word " * 20}, "direct": None}
    make_ideas(conn, collected, answer)
    assert conn.execute("SELECT count(*) FROM ideas").fetchone()[0] == 0


def test_digest_sends_once_per_day(conn, collected):
    make_ideas(conn, collected, GOOD_ANSWER)
    conn.execute("UPDATE ideas SET idea_date = %s", (stages.today_ist(),))
    sent = []
    run.digest(conn, send=sent.append)
    run.digest(conn, send=sent.append)
    assert len(sent) == 1
    assert "Greg Abel" in sent[0] and "Most people think" in sent[0]


def test_refine_keeps_real_quotes_and_refuses_invented_ones(conn, collected):
    make_ideas(conn, collected, GOOD_ANSWER)
    idea_id = conn.execute("SELECT id FROM ideas WHERE kind = 'direct'").fetchone()[0]
    for request in ("make it about discipline", "add a quote"):
        conn.execute("INSERT INTO refinements (idea_id, request) VALUES (%s, %s)", (idea_id, request))

    def answer(system, user):
        invented = "add a quote" in user
        return {**DRAFT, "note_to_owner": "changed the hook", "speaker": "Greg Abel",
                "quote": "Discipline beats talent." if invented else GOOD_ANSWER["direct"]["quote"]}  # fmt: skip

    sent = []
    for rid in (1, 2):
        run.refine(conn, FakeBackend(answer), collected, rid, send=sent.append)
    rows = conn.execute("SELECT status, error FROM refinements ORDER BY id").fetchall()
    assert rows[0] == ("done", None)
    assert rows[1][0] == "error" and "not in the source" in rows[1][1]
    assert len(sent) == 2


def test_weekly_sources_look_back_further(conn):
    weekly = Source(slug="weekly", name="Weekly", kind="media", category="thinkers", url=FEED, max_age_hours=8 * 24)
    later = datetime(2026, 12, 8, 6, 0, tzinfo=UTC)  # 6 days after the Buffett entry
    assert run.collect(conn, FakeFetcher({FEED: fixture("feed.xml")}), sources=[SRC], now=later) == 1  # undated only
    conn.execute("TRUNCATE raw_items, scrape_runs RESTART IDENTITY CASCADE")
    assert run.collect(conn, FakeFetcher({FEED: fixture("feed.xml")}), sources=[weekly], now=later) == 2


def test_sensitive_story_is_dropped_even_after_shortlist(conn, collected):
    make_ideas(conn, collected, {**GOOD_ANSWER, "sensitive": True})
    assert conn.execute("SELECT count(*) FROM ideas").fetchone()[0] == 0
    assert "sensitive" in conn.execute("SELECT error FROM raw_items WHERE status = 'processed'").fetchone()[0]


def test_sensitive_headline_is_never_read(conn, collected):
    import re

    def answer(system, user):
        if "Rate these" in user:
            return {"items": [{"id": int(i), "potential": 5, "sensitive": True, "category": "business",
                               "reason": "a death"} for i in re.findall(r'<item id="(\d+)">', user)]}  # fmt: skip
        raise AssertionError("a sensitive article must not reach the ideas stage")

    backend = FakeBackend(answer)
    stages.shortlist_stage(conn, backend, model="m", stats=stages.Stats())
    stages.ideas_stage(conn, backend, collected, model="m", limit=10, stats=stages.Stats())
    assert conn.execute("SELECT DISTINCT status FROM raw_items").fetchall() == [("skipped",)]
    assert ARTICLE not in collected.calls  # the article page was never fetched


def test_used_story_is_never_suggested_again(conn, collected):
    make_ideas(conn, collected, GOOD_ANSWER)
    conn.execute("UPDATE ideas SET status = 'posted' WHERE kind = 'direct'")
    (source_id, title) = conn.execute("SELECT source_id, title FROM raw_items WHERE status = 'processed'").fetchone()
    # Weeks later another outlet runs the same story: the 48-hour duplicate window is long gone.
    conn.execute("UPDATE raw_items SET fetched_at = now() - interval '30 days'")
    item_id = conn.execute(
        "INSERT INTO raw_items (source_id, url, url_hash, title, status) VALUES (%s, %s, %s, %s, 'new') RETURNING id",
        (source_id, "https://other.example/story", "f" * 64, title),
    ).fetchone()[0]
    assert stages.drop_duplicates(conn, [{"id": item_id, "title": title}]) == []
    assert conn.execute("SELECT status FROM raw_items WHERE id = %s", (item_id,)).fetchone()[0] == "duplicate"
