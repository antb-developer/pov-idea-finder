from psycopg.types.json import Jsonb

from povideas import posts, run
from povideas.render import WD, H

QUOTE = "Integrity is the one asset you can never buy back once you sell it."


def make_idea(conn, quote=QUOTE):
    sid = conn.execute("INSERT INTO sources (slug, name, kind, category) VALUES ('x','X','media','business') "
                       "RETURNING id").fetchone()[0]  # fmt: skip
    iid = conn.execute("INSERT INTO raw_items (source_id, url, url_hash, title) VALUES (%s,'https://x/1',%s,'t') "
                       "RETURNING id", (sid, "a" * 64)).fetchone()[0]  # fmt: skip
    return conn.execute(
        """INSERT INTO ideas (raw_item_id, kind, idea_date, headline, speaker, speaker_role, quote, news_fact,
                              fact_quote, hook, most_people, shift_line, caption, score, prompt_version, model)
           VALUES (%s, %s, current_date, 'H', 'Greg Abel', 'CEO', %s, 'f', 'fact quote', 'Hook?', 'x', 'y', 'c',
                   4, 'v', 'm') RETURNING id""",
        (iid, "direct" if quote else "indirect", quote),
    ).fetchone()[0]


def add_post(conn, idea_id, fmt, texts):
    return conn.execute("INSERT INTO posts (idea_id, format, texts, caption) VALUES (%s,%s,%s,'cap') RETURNING id",
                        (idea_id, fmt, Jsonb(texts))).fetchone()[0]  # fmt: skip


def test_slides_render_three_brand_images(conn):
    pid = add_post(conn, make_idea(conn), "slides",
                   {"hook": "What can you {never} buy back?", "shift_line": "Integrity outlasts every fortune",
                    "quote": QUOTE})  # fmt: skip
    sent = []
    run.render_posts(conn, pid, send=sent.append)
    rows = conn.execute("SELECT n, length(png) FROM post_images WHERE post_id = %s ORDER BY n", (pid,)).fetchall()
    assert [n for n, _ in rows] == [1, 2, 3]
    png = conn.execute("SELECT png FROM post_images WHERE post_id = %s AND n = 1", (pid,)).fetchone()[0]
    assert bytes(png[:8]) == b"\x89PNG\r\n\x1a\n"
    assert int.from_bytes(bytes(png[16:20]), "big") == WD and int.from_bytes(bytes(png[20:24]), "big") == H
    assert conn.execute("SELECT status FROM posts WHERE id = %s", (pid,)).fetchone()[0] == "done"
    assert "ready" in sent[0]


def test_single_post_renders_one_image(conn):
    pid = add_post(conn, make_idea(conn, quote=None), "single",
                   {"most_people": "boredom is wasted time", "shift_line": "Boredom is where ideas start"})  # fmt: skip
    run.render_posts(conn, pid, send=lambda _: None)
    assert conn.execute("SELECT count(*) FROM post_images WHERE post_id = %s", (pid,)).fetchone()[0] == 1


def test_a_changed_quote_is_never_drawn(conn):
    pid = add_post(conn, make_idea(conn), "slides",
                   {"hook": "Why?", "shift_line": "Because", "quote": "Integrity is everything."})  # fmt: skip
    run.render_posts(conn, pid, send=lambda _: None)
    status, error = conn.execute("SELECT status, error FROM posts WHERE id = %s", (pid,)).fetchone()
    assert status == "error" and "word for word" in error
    assert conn.execute("SELECT count(*) FROM post_images").fetchone()[0] == 0


def test_slides_need_a_quote_and_lines_stay_short():
    base = {"format": "slides", "idea_quote": None, "texts": {"hook": "a?", "shift_line": "b", "quote": ""}}
    assert "single post" in posts.check(base)
    long = {"format": "single", "idea_quote": None,
            "texts": {"most_people": "x", "shift_line": " ".join(["word"] * 13)}}  # fmt: skip
    assert "more than 12 words" in posts.check(long)
    braces = {"format": "single", "idea_quote": None,
              "texts": {"most_people": "x", "shift_line": "{" + " ".join(["w"] * 12) + "}"}}  # fmt: skip
    assert posts.check(braces) is None
