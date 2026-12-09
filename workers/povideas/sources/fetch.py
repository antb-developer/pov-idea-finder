"""The only place that touches the network: rate limit, robots.txt, retries, honest User-Agent."""

import time
from dataclasses import dataclass
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from .. import config


class FetchError(Exception):
    def __init__(self, url: str, reason: str, status: int | None = None):
        super().__init__(f"{reason}: {url}")
        self.url, self.reason, self.status = url, reason, status


class RobotsDisallowed(FetchError):
    pass


@dataclass
class Page:
    url: str  # final URL after redirects
    status: int
    content_type: str
    text: str


class Fetcher:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        gap: float = config.HOST_GAP_SECONDS,
        retries: int = config.RETRIES,
        sleep=time.sleep,
        clock=time.monotonic,
    ):
        self._client = client or httpx.Client(
            headers={"User-Agent": config.USER_AGENT},
            timeout=config.TIMEOUT_SECONDS,
            follow_redirects=True,
        )
        self._gap, self._retries, self._sleep, self._clock = gap, retries, sleep, clock
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | str] = {}  # a str is why the host is unusable this run

    def get(self, url: str) -> Page:
        """Fetch a page, respecting robots.txt and the per-host gap. Raises FetchError."""
        self._check_robots(url)
        return self._request(url)

    # -- internals --

    def _wait_for_host(self, host: str) -> None:
        last = self._last_hit.get(host)
        if last is not None:
            wait = self._gap - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        self._last_hit[host] = self._clock()

    def _request(self, url: str) -> Page:
        host = urlparse(url).netloc.lower()
        error: FetchError | None = None
        for attempt in range(self._retries + 1):
            if attempt:
                self._sleep(2.0 * attempt)
            self._wait_for_host(host)
            try:
                r = self._client.get(url)
            except httpx.HTTPError as e:
                error = FetchError(url, f"network error ({type(e).__name__})")
                continue
            if r.status_code >= 500:
                error = FetchError(url, f"HTTP {r.status_code}", r.status_code)
                continue
            if r.status_code >= 400:
                raise FetchError(url, f"HTTP {r.status_code}", r.status_code)  # retrying will not help
            return Page(str(r.url), r.status_code, r.headers.get("content-type", ""), r.text)
        raise error

    def _check_robots(self, url: str) -> None:
        p = urlparse(url)
        host = p.netloc.lower()
        if host not in self._robots:
            self._robots[host] = self._load_robots(f"{p.scheme}://{p.netloc}/robots.txt")
        rules = self._robots[host]
        if isinstance(rules, str):
            raise RobotsDisallowed(url, f"robots.txt could not be read ({rules}); host skipped this run")
        if not rules.can_fetch(config.USER_AGENT, url):
            raise RobotsDisallowed(url, "disallowed by robots.txt")

    def _load_robots(self, robots_url: str) -> RobotFileParser | str:
        rules = RobotFileParser()
        try:
            page = self._request(robots_url)
        except FetchError as e:
            if e.status in (401, 403):
                return e.reason  # the site is telling crawlers to stay out
            if e.status is not None and 400 <= e.status < 500:
                rules.parse([])  # no robots.txt: everything allowed
                return rules
            return e.reason  # 5xx or network error: do not guess
        rules.parse(page.text.splitlines())
        return rules
