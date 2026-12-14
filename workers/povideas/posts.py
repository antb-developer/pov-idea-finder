"""Render approved posts. The panel stores the owner's approved text; this checks it again and draws it.

The checks repeat the panel's on purpose: the quote must still be the idea's verified quote word for word,
and slide lines stay short. Anything that fails is marked 'error' with a reason the owner can read.
"""

import re

from . import render
from .ai import verify

MAX_LINE_WORDS = 12
_BRACES = re.compile(r"[{}]")


def plain(text: str) -> str:
    return _BRACES.sub("", text or "").strip()


def check(post: dict) -> str | None:
    """None if the post may be drawn; otherwise why not."""
    t = post["texts"]
    lines = ("hook", "shift_line") if post["format"] == "slides" else ("most_people", "shift_line")
    for key in lines:
        value = plain(t.get(key, ""))
        if not value:
            return f"{key.replace('_', ' ')} is empty"
        if len(value.split()) > MAX_LINE_WORDS:
            return f"{key.replace('_', ' ')} has more than {MAX_LINE_WORDS} words"
    if post["format"] == "slides":
        if not post["idea_quote"]:
            return "slides need a verified quote; this idea has none, so make a single post"
        q = plain(t.get("quote", ""))
        if not (verify.quote_in_text(q, post["idea_quote"]) and verify.quote_in_text(post["idea_quote"], q)):
            return "the quote was changed; slides must use the verified quote word for word"
    return None


def draw(post: dict) -> list[bytes]:
    t = post["texts"]
    if post["format"] == "slides":
        return render.render_slides(t["hook"], t["shift_line"], post["idea_quote"], post["idea_speaker"],
                                    post["idea_speaker_role"])  # fmt: skip
    return render.render_single(t["most_people"], t["shift_line"])


def pending_posts(conn, post_id: int | None) -> list[dict]:
    rows = conn.execute(
        """SELECT p.id, p.idea_id, p.format, p.texts, d.quote, d.speaker, d.speaker_role, d.headline
           FROM posts p JOIN ideas d ON d.id = p.idea_id
           WHERE p.status = 'pending' AND (%s::bigint IS NULL OR p.id = %s::bigint)
           ORDER BY p.id LIMIT 10""",
        (post_id, post_id),
    ).fetchall()
    keys = ("id", "idea_id", "format", "texts", "idea_quote", "idea_speaker", "idea_speaker_role", "headline")
    return [dict(zip(keys, r, strict=True)) for r in rows]


def render_pending(conn, post_id: int | None = None) -> list[tuple[dict, str | None]]:
    """Draw every waiting post. Returns (post, error) for each, error None when it worked."""
    done = []
    for post in pending_posts(conn, post_id):
        problem = check(post)
        if problem is None:
            try:
                images = draw(post)
            except Exception as e:  # a broken post must not stop the others
                problem = f"drawing failed: {type(e).__name__}: {e}"[:300]
        if problem:
            conn.execute("UPDATE posts SET status = 'error', error = %s, done_at = now() WHERE id = %s",
                         (problem, post["id"]))  # fmt: skip
        else:
            with conn.transaction():
                conn.execute("DELETE FROM post_images WHERE post_id = %s", (post["id"],))
                for n, png in enumerate(images, 1):
                    conn.execute("INSERT INTO post_images (post_id, n, png) VALUES (%s, %s, %s)",
                                 (post["id"], n, png))  # fmt: skip
                conn.execute("UPDATE posts SET status = 'done', error = NULL, done_at = now() WHERE id = %s",
                             (post["id"],))  # fmt: skip
        done.append((post, problem))
    return done
