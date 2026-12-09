"""Pure parsing helpers: no network, no database. Everything here is tested offline."""

import hashlib
import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import feedparser
import trafilatura

from ..config import MIN_BODY_CHARS, SUMMARY_CHARS

_TRACKING_PREFIXES = ("utm_", "at_")
_TRACKING_KEYS = {"fbclid", "gclid", "ref", "cmpid"}
_PIB_NOISE = {"reg", "lang"}
_TAGS = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalise_url(url: str) -> str:
    """Same article reached through different links -> same string."""
    p = urlparse(url.strip())
    host = p.netloc.lower().removeprefix("www.")
    path = p.path.rstrip("/")
    is_pib = host == "pib.gov.in"
    if is_pib:
        for variant in ("PressReleaseIframePage.aspx", "PressReleaseDetail.aspx"):
            path = path.replace(variant, "PressReleasePage.aspx")
    query = []
    for key, value in parse_qsl(p.query, keep_blank_values=True):
        k = key.lower()
        if k.startswith(_TRACKING_PREFIXES) or k in _TRACKING_KEYS or (is_pib and k in _PIB_NOISE):
            continue
        query.append((key, value))
    return urlunparse((p.scheme.lower(), host, path, "", urlencode(sorted(query)), ""))


def url_hash(url: str) -> str:
    return sha256(normalise_url(url))


def plain_text(html: str | None) -> str:
    return _SPACES.sub(" ", unescape(_TAGS.sub(" ", html or ""))).strip()


def short(text: str, limit: int = SUMMARY_CHARS) -> str:
    """Cut at a word boundary, so a teaser never becomes a copy of the article."""
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + " …"


def looks_like_feed(text: str) -> bool:
    head = text[:600].lower()
    return "<rss" in head or "<feed" in head or "<rdf" in head


def parse_feed(xml: str) -> list[dict]:
    """Entries of an RSS or Atom feed: title, url, summary (short teaser), published_at (UTC or None)."""
    items = []
    for entry in feedparser.parse(xml).entries:
        title = " ".join(plain_text(entry.get("title")).split())
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        summary = plain_text(entry.get("summary"))
        items.append({
            "title": title,
            "url": link,
            "summary": short(summary) if summary else None,
            "published_at": _entry_date(entry),
            "date_text": entry.get("published") or entry.get("updated"),  # for the probe; not stored
        })  # fmt: skip
    return dedupe_urls(items)


_IST_SUFFIX = re.compile(r"\s+IST$")


def _entry_date(entry) -> datetime | None:
    for key in ("published", "updated", "dc_date", "pubdate"):
        value = (entry.get(key) or "").strip()
        if not value:
            continue
        value = _IST_SUFFIX.sub(" +0530", value)  # Indian sites write "IST", which email.utils cannot read
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            parsed = _iso(value)
        if parsed and parsed.tzinfo:  # refuse to guess a timezone
            return parsed.astimezone(UTC)
    return None


def _iso(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def is_recent(published_at: datetime | None, now: datetime, max_age_hours: float) -> bool:
    """Undated entries count as recent: feeds list newest first, and the run keeps only the newest few."""
    if published_at is None:
        return True
    return now - timedelta(hours=max_age_hours) <= published_at <= now + timedelta(hours=1)


def dedupe_urls(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for item in items:
        h = url_hash(item["url"])
        if h not in seen:
            seen.add(h)
            out.append(item)
    return out


def extract_article(html: str, url: str | None = None) -> str | None:
    """Main text of an article page, or None if the page is not an article."""
    text = trafilatura.extract(html, url=url, include_comments=False, include_tables=False, favor_precision=True)
    if not text or len(text) < MIN_BODY_CHARS:
        return None
    return text.strip()


# ---- same story from several outlets ----

_STOP = set(
    "a an the of to in on for and or but with at by from as is are was were be been it its this that these those "
    "after before over under into about says said say new news live updates update today amid vs how why what "
    "who when will has have had not no his her their our your".split()
)
_WORD = re.compile(r"[a-z0-9]+")


def title_words(title: str) -> set[str]:
    return {w for w in _WORD.findall(title.lower()) if len(w) > 2 and w not in _STOP}


def same_story(a: str, b: str, min_overlap: float) -> bool:
    wa, wb = title_words(a), title_words(b)
    if len(wa) < 3 or len(wb) < 3:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= min_overlap
