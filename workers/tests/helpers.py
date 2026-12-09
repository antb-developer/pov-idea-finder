from povideas.ai.backends import AIResult
from povideas.sources.fetch import FetchError, Page


class FakeFetcher:
    def __init__(self, pages: dict[str, str]):
        self.pages, self.calls = pages, []

    def get(self, url: str) -> Page:
        self.calls.append(url)
        if url not in self.pages:
            raise FetchError(url, "HTTP 404", 404)
        return Page(url, 200, "text/html", self.pages[url])


class FakeBackend:
    """Answers with whatever `answer(system, user)` returns."""

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def complete(self, *, system, user, schema, model):
        self.calls.append(user)
        return AIResult(data=self.answer(system, user), model="test-model", input_tokens=10, output_tokens=5)
