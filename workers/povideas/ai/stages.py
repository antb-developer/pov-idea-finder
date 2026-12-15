"""Shortlist, ideas and refine stages.

The model only ever sees the source text; everything it returns is validated against the Pydantic schemas
and checked against the source by code before it is stored. Media article text lives in memory for one call
and is never written to the database.
"""

import html
import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from .. import config, db
from ..sources.fetch import FetchError
from ..sources.parse import extract_article, same_story
from . import verify
from .backends import AIResult, BackendUnavailable, OutputInvalid
from .schemas import IdeasResult, RefineResult, ShortlistResult

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
SHORTLIST_PROMPT = "shortlist.v2"
IDEAS_PROMPT = "ideas.v2"
REFINE_PROMPT = "refine.v1"
IST = ZoneInfo(config.TIMEZONE)


def load_prompt(version: str) -> str:
    return (PROMPTS / f"{version}.md").read_text(encoding="utf-8")


def today_ist(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(IST).date()


@dataclass
class Stats:
    items_in: int = 0
    items_out: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    notes: list[str] = field(default_factory=list)

    def add_usage(self, result: AIResult) -> None:
        self.input_tokens += result.input_tokens
        self.output_tokens += result.output_tokens


def call_validated(backend, *, system: str, user: str, model_cls, model: str, stats: Stats):
    """Call the backend and validate the answer; one retry on invalid output."""
    last_error = None
    for _ in range(2):
        try:
            result = backend.complete(system=system, user=user, schema=model_cls.model_json_schema(), model=model)
        except OutputInvalid as e:
            last_error = str(e)
            continue
        stats.add_usage(result)
        try:
            return model_cls.model_validate(result.data), result.model
        except ValidationError as e:
            last_error = f"schema: {e.errors()[0]['loc']} {e.errors()[0]['msg']}"
    raise OutputInvalid(last_error or "invalid output")


# ---------------- shortlist ----------------


def drop_duplicates(conn, items: list[dict]) -> list[dict]:
    """Same story from several outlets, or a story already used for a post: mark it 'duplicate'. Code only."""
    seen = [title for _, title in db.recent_shortlisted_titles(conn)] + db.used_titles(conn)
    kept = []
    for item in items:
        if any(same_story(item["title"], t, config.DEDUPE_MIN_OVERLAP) for t in seen):
            db.mark_item(conn, item["id"], "duplicate")
            continue
        seen.append(item["title"])
        kept.append(item)
    return kept


def shortlist_user_message(items: list[dict], today: date) -> str:
    parts = [
        f'<item id="{it["id"]}">\n<title>{html.escape(it["title"])}</title>\n<source>{html.escape(it["source"])}'
        f"</source>\n<teaser>{html.escape(it['summary'] or '')}</teaser>\n</item>"
        for it in items
    ]
    return f"Today is {today.isoformat()}. Rate these {len(items)} items.\n\n" + "\n\n".join(parts)


def shortlist_stage(conn, backend, *, model: str, stats: Stats, limit: int = 400) -> None:
    items = db.new_items(conn, limit)
    stats.items_in += len(items)
    system = load_prompt(SHORTLIST_PROMPT)
    today = today_ist()
    for start in range(0, len(items), config.SHORTLIST_BATCH):
        batch = items[start : start + config.SHORTLIST_BATCH]
        try:
            result, _ = call_validated(
                backend, system=system, user=shortlist_user_message(batch, today),
                model_cls=ShortlistResult, model=model, stats=stats,
            )  # fmt: skip
        except OutputInvalid as e:
            stats.notes.append(f"shortlist batch at {start}: {e}")
            continue
        by_id = {r.id: r for r in result.items}
        picked = []
        for item in batch:
            r = by_id.get(item["id"])
            if r is None:
                continue  # left as 'new'; the next run rates it
            if r.sensitive:
                # The owner's rule: risky stories are dropped before their article is ever read.
                db.mark_item(conn, item["id"], "skipped", potential=r.potential, category=r.category,
                             error=f"sensitive: {r.reason}"[:500])  # fmt: skip
            elif r.potential >= config.MIN_POTENTIAL:
                picked.append((item, r))
            else:
                db.mark_item(conn, item["id"], "skipped", potential=r.potential, category=r.category)
        for item, r in sorted(picked, key=lambda p: -p[1].potential):
            if drop_duplicates(conn, [item]):
                db.mark_item(conn, item["id"], "shortlisted", potential=r.potential, category=r.category)
                stats.items_out += 1


# ---------------- ideas ----------------


def source_text(conn, fetcher, item: dict) -> str | None:
    """The article's text for this run. Official text is stored once; media text is never stored."""
    if item.get("body"):
        return item["body"]
    try:
        page = fetcher.get(item["url"])
    except FetchError:
        return None
    text = extract_article(page.text, page.url)
    if text and item.get("kind") == "official":
        db.store_body(conn, item["id"], text)
    return text


def ideas_user_message(item: dict, text: str, today: date) -> str:
    published = item["published_at"].date().isoformat() if item.get("published_at") else "not given"
    return (
        f"Today is {today.isoformat()}.\n"
        f"<source>{html.escape(item['source'])}</source>\n<published>{published}</published>\n"
        f"<title>{html.escape(item['title'])}</title>\n"
        f"<article>\n{html.escape(text[: config.ARTICLE_CHARS])}\n</article>"
    )


def checked_ideas(result: IdeasResult, text: str) -> tuple[list[dict], list[str]]:
    """Code checks on one answer. Returns the ideas that pass and the reasons for anything dropped."""
    problems: list[str] = []
    if result.sensitive:
        return [], ["sensitive: dropped"]  # second line of defence after the shortlist
    if not result.usable:
        return [], ["model: not usable"]
    if not verify.quote_in_text(result.fact_quote, text):
        return [], ["fact_quote not found in the article"]  # no verified fact, no idea at all
    base = {
        "headline": result.headline, "news_fact": result.news_fact, "fact_quote": result.fact_quote,
        "sensitive": result.sensitive,
    }  # fmt: skip
    out = []
    if result.direct:
        d = result.direct
        if not verify.quote_in_text(d.quote, text):
            problems.append("direct: quote not found word for word")
        elif not verify.short_enough(d.quote):
            problems.append("direct: quote too long")
        elif not verify.name_in_text(d.speaker, text):
            problems.append("direct: speaker not named in the article")
        else:
            out.append({**base, "kind": "direct", **d.model_dump()})
    if result.indirect:
        out.append({**base, "kind": "indirect", "speaker": None, "speaker_role": None, "quote": None,
                    **result.indirect.model_dump()})  # fmt: skip
    return out, problems


def ideas_stage(conn, backend, fetcher, *, model: str, limit: int, stats: Stats) -> None:
    items = db.shortlisted_items(conn, limit)
    stats.items_in += len(items)
    system = load_prompt(IDEAS_PROMPT)
    today = today_ist()
    for item in items:
        text = source_text(conn, fetcher, item)
        if not text:
            # A teaser alone is too thin to quote from; keep the title and link, make no idea.
            db.mark_item(conn, item["id"], "error", error="article text could not be read")
            continue
        try:
            result, used_model = call_validated(
                backend, system=system, user=ideas_user_message(item, text, today),
                model_cls=IdeasResult, model=model, stats=stats,
            )  # fmt: skip
        except OutputInvalid as e:
            if db.count_attempt(conn, item["id"], str(e)) >= config.MAX_AI_ATTEMPTS:
                db.mark_item(conn, item["id"], "error", error=str(e)[:500])
            continue
        ideas, problems = checked_ideas(result, text)
        for idea in ideas:
            idea.update(raw_item_id=item["id"], idea_date=today, prompt_version=IDEAS_PROMPT, model=used_model)
            if db.insert_idea(conn, idea):
                stats.items_out += 1
        db.mark_item(conn, item["id"], "processed", error="; ".join(problems)[:500] or None)


# ---------------- refine ----------------


def refine_user_message(req: dict, text: str | None) -> str:
    idea = {k: req[k] for k in ("kind", "headline", "speaker", "speaker_role", "quote", "news_fact",
                                "hook", "most_people", "shift_line", "caption")}  # fmt: skip
    source = text or "Source text could not be read this time. Use only the idea above."
    return (
        f"<idea>\n{json.dumps(idea, ensure_ascii=False, indent=1)}\n</idea>\n"
        f"<owner_notes>{html.escape(req['owner_notes'] or '')}</owner_notes>\n"
        f"<owner_request>{html.escape(req['request'])}</owner_request>\n"
        f'<source name="{html.escape(req["source"])}">\n'
        f"{html.escape(source[: config.ARTICLE_CHARS])}"
        "\n</source>"
    )


def check_refinement(result: RefineResult, req: dict, text: str | None) -> str | None:
    """None if the draft passes; otherwise why it was refused."""
    if result.quote:
        same_as_idea = req["quote"] and verify.quote_in_text(result.quote, req["quote"])
        in_source = bool(text) and verify.quote_in_text(result.quote, text)
        if not (same_as_idea or in_source):
            return "the draft used a quote that is not in the source"
        if not verify.short_enough(result.quote):
            return "the draft's quote is too long"
    return None


def refine_stage(conn, backend, fetcher, *, model: str, stats: Stats, refinement_id: int | None = None) -> None:
    requests = db.pending_refinements(conn, limit=10, refinement_id=refinement_id)
    stats.items_in += len(requests)
    system = load_prompt(REFINE_PROMPT)
    for req in requests:
        text = req["body"]
        if not text:
            try:
                page = fetcher.get(req["url"])
                text = extract_article(page.text, page.url)
            except FetchError:
                text = None
        try:
            result, used_model = call_validated(
                backend, system=system, user=refine_user_message(req, text),
                model_cls=RefineResult, model=model, stats=stats,
            )  # fmt: skip
        except OutputInvalid as e:
            db.finish_refinement(conn, req["refinement_id"], error=f"Claude's answer was not usable: {e}"[:500])
            continue
        except BackendUnavailable:
            raise  # leave it pending for the next run
        problem = check_refinement(result, req, text)
        if problem:
            db.finish_refinement(conn, req["refinement_id"], error=problem, prompt_version=REFINE_PROMPT,
                                 model=used_model)  # fmt: skip
            continue
        db.finish_refinement(conn, req["refinement_id"], result=result.model_dump(),
                             prompt_version=REFINE_PROMPT, model=used_model)  # fmt: skip
        stats.items_out += 1
