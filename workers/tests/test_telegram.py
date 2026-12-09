from datetime import date

from povideas.notify import telegram

IDEA = {"id": 7, "kind": "direct", "headline": "A <b>bold</b> headline", "speaker": "Greg Abel", "quote": "Q & A",
        "most_people": "x", "shift_line": "y", "score": 4, "sensitive": True, "url": "https://e.com/a?x=1&y=2",
        "source": "Example"}  # fmt: skip


def test_digest_escapes_html_and_links_to_panel():
    [text] = telegram.digest_text([IDEA], date(2026, 12, 9), 5, "https://panel.example")
    assert "&lt;b&gt;bold&lt;/b&gt;" in text and "Q &amp; A" in text
    assert 'href="https://panel.example/idea/7"' in text
    assert "sensitive" in text and "Nothing has been posted" in text


def test_long_digest_is_split_under_the_limit():
    parts = telegram.digest_text([{**IDEA, "headline": "h" * 900}] * 12, date(2026, 12, 9), 12, None)
    assert len(parts) > 1 and all(len(p) <= telegram.LIMIT for p in parts)


def test_empty_day_says_so():
    [text] = telegram.digest_text([], date(2026, 12, 9), 0, None)
    assert "quiet news day" in text
