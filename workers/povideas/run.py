"""Entry point: python -m povideas.run <collect|process|digest|refine|probe|daily>.

daily = collect -> process -> digest. One failing source or item never stops the run.
"""

import argparse
import sys
from datetime import UTC, datetime

from . import config, db, posts
from .ai import stages
from .ai.backends import BackendUnavailable, get_backend
from .notify import telegram
from .sources.fetch import Fetcher, FetchError
from .sources.parse import is_recent, looks_like_feed, parse_feed, url_hash
from .sources.registry import SOURCES, Source


def feed_items(fetcher: Fetcher, source: Source, now: datetime) -> list[dict]:
    """Recent entries of every feed of a source. Raises FetchError if no feed could be read."""
    items, errors = [], []
    for url in source.urls:
        try:
            page = fetcher.get(url)
        except FetchError as e:
            errors.append(str(e))
            continue
        if not looks_like_feed(page.text):
            errors.append(f"not a feed: {url}")
            continue
        entries = [e for e in parse_feed(page.text) if is_recent(e["published_at"], now, source.max_age_hours)]
        items.extend(entries[: config.MAX_PER_FEED])
    if errors and not items:
        raise FetchError(source.url, "; ".join(errors)[:500])
    return items


def collect(conn, fetcher: Fetcher, sources=SOURCES, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    total = 0
    for source in sources:
        source_id, enabled = db.upsert_source(conn, source)
        if not enabled:
            continue
        found = inserted = 0
        error = None
        try:
            items = feed_items(fetcher, source, now)
            found = len(items)
            for item in items:
                item["url_hash"] = url_hash(item["url"])
            known = db.known_hashes(conn, [i["url_hash"] for i in items])
            for item in items:
                if item["url_hash"] in known:
                    continue
                known.add(item["url_hash"])
                if db.insert_item(conn, source_id, {**item, "category": source.category}):
                    inserted += 1
        except FetchError as e:
            error = str(e)[:500]
        except Exception as e:  # one broken source must not stop the others
            error = f"{type(e).__name__}: {e}"[:500]
        db.log_scrape_run(conn, source_id, found, inserted, error)
        print(f"{source.slug:15} found {found:3}  new {inserted:3}  {error or ''}")
        total += inserted
    return total


def run_stage(conn, name: str, fn) -> stages.Stats:
    stats = stages.Stats()
    run_id = db.start_run(conn, name)
    error = None
    try:
        fn(stats)
    except BackendUnavailable as e:
        error = f"AI unavailable: {e}"
    finally:
        db.finish_run(conn, run_id, items_in=stats.items_in, items_out=stats.items_out,
                      input_tokens=stats.input_tokens, output_tokens=stats.output_tokens,
                      error=error or ("; ".join(stats.notes)[:1000] or None))  # fmt: skip
    print(f"{name}: in {stats.items_in}, out {stats.items_out}, tokens {stats.input_tokens}/{stats.output_tokens}"
          f"{'  ERROR ' + error if error else ''}")  # fmt: skip
    if error:
        raise SystemExit(error)
    return stats


def process(conn, backend, fetcher: Fetcher, limit: int) -> None:
    run_stage(conn, "shortlist", lambda s: stages.shortlist_stage(
        conn, backend, model=config.ai_model("shortlist"), stats=s))  # fmt: skip
    run_stage(conn, "ideas", lambda s: stages.ideas_stage(
        conn, backend, fetcher, model=config.ai_model("ideas"), limit=limit, stats=s))  # fmt: skip


def digest(conn, *, force: bool = False, send=telegram.send) -> None:
    day = stages.today_ist()
    if db.digest_sent(conn, day) and not force:
        print(f"digest for {day} already sent")
        return
    ideas = db.top_ideas(conn, day, config.DIGEST_TOP)
    for part in telegram.digest_text(ideas, day, db.count_ideas(conn, day), config.panel_url()):
        send(part)
    db.record_digest(conn, day, [d["id"] for d in ideas])
    print(f"digest for {day}: {len(ideas)} ideas sent")


def refine(conn, backend, fetcher: Fetcher, refinement_id: int | None, send=telegram.send) -> None:
    before = {r["refinement_id"]: r for r in db.pending_refinements(conn, 10, refinement_id)}
    run_stage(conn, "refine", lambda s: stages.refine_stage(
        conn, backend, fetcher, model=config.ai_model("refine"), stats=s, refinement_id=refinement_id))  # fmt: skip
    for rid, req in before.items():
        status = conn.execute("SELECT status FROM refinements WHERE id = %s", (rid,)).fetchone()[0]
        if status != "pending":
            try:
                send(telegram.refined_text(req["idea_id"], req["headline"], status == "done", config.panel_url()))
            except telegram.TelegramError as e:
                print(f"telegram: {e}")


def render_posts(conn, post_id: int | None, send=telegram.send) -> None:
    for post, problem in posts.render_pending(conn, post_id):
        print(f"post {post['id']}: {problem or 'rendered'}")
        try:
            send(telegram.post_ready_text(post["idea_id"], post["headline"], problem, config.panel_url()))
        except telegram.TelegramError as e:
            print(f"telegram: {e}")


def probe(fetcher: Fetcher, slug: str | None) -> None:
    """Read each feed and print what would be collected. Needs no database."""
    now = datetime.now(UTC)
    for source in SOURCES:
        if slug and source.slug != slug:
            continue
        try:
            items = feed_items(fetcher, source, now)
        except FetchError as e:
            print(f"{source.slug:15} FAILED  {e}")
            continue
        print(f"{source.slug:15} {len(items):3} recent")
        for item in items[:3]:
            when = item["published_at"] or f"(no date: {item.get('date_text') or 'none in feed'})"
            print(f"    {when}  {item['title'][:90]}")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="povideas")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect")
    pr = sub.add_parser("process")
    pr.add_argument("--limit", type=int, default=config.DEFAULT_IDEAS_LIMIT)
    dg = sub.add_parser("digest")
    dg.add_argument("--force", action="store_true", help="send again even if today's digest went out")
    rf = sub.add_parser("refine")
    rf.add_argument("--id", type=int, default=None, help="one refinement; default all pending")
    rp = sub.add_parser("render")
    rp.add_argument("--id", type=int, default=None, help="one post; default all waiting")
    pb = sub.add_parser("probe")
    pb.add_argument("--source", default=None)
    dl = sub.add_parser("daily")
    dl.add_argument("--limit", type=int, default=config.DEFAULT_IDEAS_LIMIT)
    args = p.parse_args(argv)

    fetcher = Fetcher()
    if args.cmd == "probe":
        probe(fetcher, args.source)
        return
    conn = db.connect()
    if args.cmd in ("collect", "daily"):
        collect(conn, fetcher)
    if args.cmd in ("process", "daily"):
        process(conn, get_backend(), fetcher, args.limit)
    if args.cmd in ("digest", "daily"):
        digest(conn, force=getattr(args, "force", False))
    if args.cmd == "render":
        render_posts(conn, args.id)
    if args.cmd == "refine":
        refine(conn, get_backend(), fetcher, args.id)


if __name__ == "__main__":
    sys.exit(main())
