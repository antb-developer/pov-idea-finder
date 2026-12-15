"""Database access. SQL is parameterised; nothing is built with string formatting."""

import psycopg
from psycopg.types.json import Jsonb

from . import config
from .sources.registry import Source


def connect(url: str | None = None) -> psycopg.Connection:
    return psycopg.connect(url or config.database_url(), autocommit=True)


# ---- collection ----


def upsert_source(conn, source: Source) -> tuple[int, bool]:
    """Register the source if needed. Returns (id, enabled); `enabled` is owned by the database."""
    row = conn.execute(
        """INSERT INTO sources (slug, name, kind, category) VALUES (%s, %s, %s, %s)
           ON CONFLICT (slug) DO UPDATE
               SET name = EXCLUDED.name, kind = EXCLUDED.kind, category = EXCLUDED.category
           RETURNING id, enabled""",
        (source.slug, source.name, source.kind, source.category),
    ).fetchone()
    return row[0], row[1]


def known_hashes(conn, hashes: list[str]) -> set[str]:
    if not hashes:
        return set()
    rows = conn.execute("SELECT url_hash FROM raw_items WHERE url_hash = ANY(%s)", (hashes,)).fetchall()
    return {r[0] for r in rows}


def insert_item(conn, source_id: int, item: dict) -> bool:
    """Insert one raw item. Returns False if another run stored it first."""
    cur = conn.execute(
        """INSERT INTO raw_items (source_id, url, url_hash, title, summary, published_at, category)
           VALUES (%(source_id)s, %(url)s, %(url_hash)s, %(title)s, %(summary)s, %(published_at)s, %(category)s)
           ON CONFLICT (url_hash) DO NOTHING""",
        {**item, "source_id": source_id},
    )
    return cur.rowcount == 1


def log_scrape_run(conn, source_id: int, found: int, inserted: int, error: str | None) -> None:
    conn.execute(
        "INSERT INTO scrape_runs (source_id, found, inserted, error) VALUES (%s, %s, %s, %s)",
        (source_id, found, inserted, error),
    )


# ---- shortlist ----


def new_items(conn, limit: int) -> list[dict]:
    rows = conn.execute(
        """SELECT i.id, i.title, i.summary, s.name, i.category
           FROM raw_items i JOIN sources s ON s.id = i.source_id
           WHERE i.status = 'new' AND s.enabled
           ORDER BY i.fetched_at DESC LIMIT %s""",
        (limit,),
    ).fetchall()
    return [dict(zip(("id", "title", "summary", "source", "category"), r, strict=True)) for r in rows]


def recent_shortlisted_titles(conn, hours: int = 48) -> list[tuple[int, str]]:
    return conn.execute(
        """SELECT id, title FROM raw_items
           WHERE status IN ('shortlisted', 'processed') AND fetched_at > now() - make_interval(hours => %s)""",
        (hours,),
    ).fetchall()


def used_titles(conn, days: int = 120) -> list[str]:
    """Titles of news items the owner already used for a post: never suggest the same story again."""
    rows = conn.execute(
        """SELECT DISTINCT i.title FROM raw_items i JOIN ideas d ON d.raw_item_id = i.id
           WHERE d.status = 'posted' AND d.updated_at > now() - make_interval(days => %s)""",
        (days,),
    ).fetchall()
    return [r[0] for r in rows]


def mark_item(conn, item_id: int, status: str, *, potential=None, category=None, error=None) -> None:
    conn.execute(
        """UPDATE raw_items SET status = %s, potential = COALESCE(%s, potential),
                  category = COALESCE(%s, category), error = %s
           WHERE id = %s""",
        (status, potential, category, error, item_id),
    )


def count_attempt(conn, item_id: int, error: str) -> int:
    row = conn.execute(
        "UPDATE raw_items SET attempts = attempts + 1, error = %s WHERE id = %s RETURNING attempts",
        (error[:500], item_id),
    ).fetchone()
    return row[0]


# ---- ideas ----


def shortlisted_items(conn, limit: int) -> list[dict]:
    rows = conn.execute(
        """SELECT i.id, i.url, i.title, i.summary, i.published_at, i.body, i.category, s.name, s.kind
           FROM raw_items i JOIN sources s ON s.id = i.source_id
           WHERE i.status = 'shortlisted'
           ORDER BY i.potential DESC NULLS LAST, i.fetched_at DESC LIMIT %s""",
        (limit,),
    ).fetchall()
    keys = ("id", "url", "title", "summary", "published_at", "body", "category", "source", "kind")
    return [dict(zip(keys, r, strict=True)) for r in rows]


def store_body(conn, item_id: int, body: str) -> None:
    """Official sources only; the database trigger refuses media text."""
    conn.execute("UPDATE raw_items SET body = %s WHERE id = %s", (body, item_id))


IDEA_COLUMNS = (
    "raw_item_id", "kind", "idea_date", "headline", "speaker", "speaker_role", "quote", "news_fact",
    "fact_quote", "hook", "most_people", "shift_line", "caption", "hashtags", "score", "sensitive",
    "prompt_version", "model",
)  # fmt: skip


def insert_idea(conn, idea: dict) -> int | None:
    cols = ", ".join(IDEA_COLUMNS)
    vals = ", ".join(f"%({c})s" for c in IDEA_COLUMNS)  # column names are constants, values are parameters
    row = conn.execute(
        f"INSERT INTO ideas ({cols}) VALUES ({vals}) ON CONFLICT (raw_item_id, kind) DO NOTHING RETURNING id",
        idea,
    ).fetchone()
    return row[0] if row else None


# ---- refine ----


def pending_refinements(conn, limit: int, refinement_id: int | None = None) -> list[dict]:
    rows = conn.execute(
        """SELECT r.id, r.request, d.id, d.kind, d.headline, d.speaker, d.speaker_role, d.quote, d.news_fact,
                  d.fact_quote, d.hook, d.most_people, d.shift_line, d.caption, d.owner_notes,
                  i.url, i.title, i.body, s.name
           FROM refinements r
           JOIN ideas d ON d.id = r.idea_id
           JOIN raw_items i ON i.id = d.raw_item_id
           JOIN sources s ON s.id = i.source_id
           WHERE r.status = 'pending' AND (%s::bigint IS NULL OR r.id = %s::bigint)
           ORDER BY r.created_at LIMIT %s""",
        (refinement_id, refinement_id, limit),
    ).fetchall()
    keys = (
        "refinement_id", "request", "idea_id", "kind", "headline", "speaker", "speaker_role", "quote",
        "news_fact", "fact_quote", "hook", "most_people", "shift_line", "caption", "owner_notes",
        "url", "title", "body", "source",
    )  # fmt: skip
    return [dict(zip(keys, r, strict=True)) for r in rows]


def finish_refinement(conn, refinement_id: int, *, result=None, error=None, prompt_version=None, model=None):
    conn.execute(
        """UPDATE refinements SET status = %s, result = %s, error = %s, prompt_version = %s, model = %s,
                  done_at = now()
           WHERE id = %s""",
        ("error" if error else "done", Jsonb(result) if result is not None else None, error, prompt_version,
         model, refinement_id),
    )  # fmt: skip


# ---- runs and digest ----


def start_run(conn, stage: str) -> int:
    return conn.execute("INSERT INTO pipeline_runs (stage) VALUES (%s) RETURNING id", (stage,)).fetchone()[0]


def finish_run(conn, run_id: int, *, items_in=0, items_out=0, input_tokens=0, output_tokens=0, error=None):
    conn.execute(
        """UPDATE pipeline_runs SET finished_at = now(), items_in = %s, items_out = %s,
                  input_tokens = %s, output_tokens = %s, error = %s
           WHERE id = %s""",
        (items_in, items_out, input_tokens, output_tokens, error, run_id),
    )


def top_ideas(conn, idea_date, limit: int) -> list[dict]:
    rows = conn.execute(
        """SELECT d.id, d.kind, d.headline, d.speaker, d.quote, d.most_people, d.shift_line, d.score,
                  d.sensitive, i.url, s.name
           FROM ideas d JOIN raw_items i ON i.id = d.raw_item_id JOIN sources s ON s.id = i.source_id
           WHERE d.idea_date = %s AND d.status = 'new' AND NOT d.sensitive
           ORDER BY d.score DESC, d.kind, d.id LIMIT %s""",
        (idea_date, limit),
    ).fetchall()
    keys = ("id", "kind", "headline", "speaker", "quote", "most_people", "shift_line", "score", "sensitive",
            "url", "source")  # fmt: skip
    return [dict(zip(keys, r, strict=True)) for r in rows]


def count_ideas(conn, idea_date) -> int:
    return conn.execute("SELECT count(*) FROM ideas WHERE idea_date = %s", (idea_date,)).fetchone()[0]


def digest_sent(conn, idea_date) -> bool:
    return conn.execute("SELECT 1 FROM digests WHERE idea_date = %s", (idea_date,)).fetchone() is not None


def record_digest(conn, idea_date, idea_ids: list[int]) -> None:
    conn.execute(
        "INSERT INTO digests (idea_date, idea_ids) VALUES (%s, %s) ON CONFLICT (idea_date) DO NOTHING",
        (idea_date, idea_ids),
    )
