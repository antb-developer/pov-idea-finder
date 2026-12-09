"""Source registry. Adding a source means adding one entry here and running the "Probe sources" workflow.

Every source is an RSS or Atom feed published by the site itself for readers. Nothing here logs in,
bypasses a paywall, reads social media, or downloads audio or video.

kind:  official -> government or official body; article text may be stored
       media    -> newspapers, magazines, blogs, podcasts; text is read for the moment and never stored
"""

from dataclasses import dataclass

CATEGORIES = (
    "government", "india", "world", "business", "entertainment", "sports", "thinkers", "podcasts",
)  # fmt: skip


@dataclass(frozen=True)
class Source:
    slug: str
    name: str
    kind: str  # "official" | "media"
    category: str
    url: str
    more_urls: tuple[str, ...] = ()  # further feeds of the same source

    def __post_init__(self):
        if self.kind not in ("official", "media"):
            raise ValueError(f"{self.slug}: bad kind {self.kind}")
        if self.category not in CATEGORIES:
            raise ValueError(f"{self.slug}: bad category {self.category}")

    @property
    def urls(self) -> tuple[str, ...]:
        return (self.url, *self.more_urls)

    @property
    def stores_body(self) -> bool:
        return self.kind == "official"


SOURCES: list[Source] = [
    # ---- Government ----
    Source(
        slug="pib",
        name="Press Information Bureau",
        kind="official",
        category="government",
        url="https://www.pib.gov.in/RssMain.aspx?ModId=6&reg=3&lang=1",  # same feed Pakka GK uses
    ),
    # ---- India ----
    Source(
        slug="thehindu",
        name="The Hindu",
        kind="media",
        category="india",
        url="https://www.thehindu.com/news/national/feeder/default.rss",
        more_urls=(
            "https://www.thehindu.com/business/feeder/default.rss",
            "https://www.thehindu.com/sport/feeder/default.rss",
            "https://www.thehindu.com/entertainment/movies/feeder/default.rss",
        ),
    ),
    Source(
        slug="indianexpress",
        name="The Indian Express",
        kind="media",
        category="india",
        url="https://indianexpress.com/section/india/feed/",
        more_urls=(
            "https://indianexpress.com/section/entertainment/bollywood/feed/",
            "https://indianexpress.com/section/sports/feed/",
        ),
    ),
    # ---- Business ----
    Source(
        slug="livemint",
        name="Mint",
        kind="media",
        category="business",
        url="https://www.livemint.com/rss/news",
        more_urls=("https://www.livemint.com/rss/companies",),
    ),
    Source(
        slug="economictimes",
        name="The Economic Times",
        kind="media",
        category="business",
        url="https://economictimes.indiatimes.com/rssfeedstopstories.cms",
    ),
    # ---- World ----
    Source(
        slug="bbc",
        name="BBC News",
        kind="media",
        category="world",
        url="https://feeds.bbci.co.uk/news/world/rss.xml",
        more_urls=("https://feeds.bbci.co.uk/news/business/rss.xml",),
    ),
    # ---- Sports ----
    Source(
        slug="espncricinfo",
        name="ESPNcricinfo",
        kind="media",
        category="sports",
        url="https://www.espncricinfo.com/rss/content/story/feeds/0.xml",
    ),
    # ---- Thinkers ----
    Source(
        slug="jamesclear",
        name="James Clear",
        kind="media",
        category="thinkers",
        url="https://jamesclear.com/feed",
    ),
    Source(
        slug="sethgodin",
        name="Seth Godin",
        kind="media",
        category="thinkers",
        url="https://seths.blog/feed/",
    ),
    Source(
        slug="dailystoic",
        name="Daily Stoic",
        kind="media",
        category="thinkers",
        url="https://dailystoic.com/feed/",
    ),
    Source(
        slug="fs",
        name="Farnam Street",
        kind="media",
        category="thinkers",
        url="https://fs.blog/feed/",
    ),
    # ---- Podcasts (show notes and published transcripts; no audio) ----
    Source(
        slug="lexfridman",
        name="Lex Fridman Podcast",
        kind="media",
        category="podcasts",
        url="https://lexfridman.com/feed/podcast/",
    ),
    Source(
        slug="timferriss",
        name="The Tim Ferriss Show",
        kind="media",
        category="podcasts",
        url="https://rss.art19.com/tim-ferriss-show",
    ),
]


def by_slug(slug: str) -> Source | None:
    return next((s for s in SOURCES if s.slug == slug), None)
