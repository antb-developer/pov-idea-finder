"""Checks that need no AI. The model can misquote or "remember" instead of read; code catches both."""

import re
import unicodedata

_TRANSLATE = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
    " ": " ", " ": " ", " ": " ", "​": "",
})  # fmt: skip
_SPACES = re.compile(r"\s+")
_EDGE_PUNCT = " \"'.,;:-()[]…"
MIN_QUOTE_CHARS = 8
MAX_QUOTE_WORDS = 40


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_TRANSLATE)
    return _SPACES.sub(" ", text).strip().lower()


def _core(text: str) -> str:
    return normalise(text).strip(_EDGE_PUNCT)


def quote_in_text(quote: str, text: str) -> bool:
    """True if the quote appears in the text, ignoring case, spacing, quote styles and edge punctuation.
    " ... " may join pieces copied from the text; every piece must then be present."""
    core = _core(quote)
    if len(core) < MIN_QUOTE_CHARS:
        return False
    haystack = normalise(text)
    if core in haystack:
        return True
    pieces = [p.strip(_EDGE_PUNCT) for p in re.split(r"\.\.\.|…", core)]
    pieces = [p for p in pieces if p]
    return len(pieces) > 1 and all(len(p) >= MIN_QUOTE_CHARS and p in haystack for p in pieces)


def short_enough(quote: str) -> bool:
    """Only short quotes are kept: enough to credit, never a copy of the article."""
    return len(quote.split()) <= MAX_QUOTE_WORDS


def name_in_text(name: str, text: str) -> bool:
    """The speaker must be named in the article; the surname alone is enough ("Modi", "Kohli")."""
    words = [w for w in re.findall(r"[\w'-]+", normalise(name)) if len(w) > 1]
    if not words:
        return False
    haystack = normalise(text)
    return words[-1] in haystack or " ".join(words) in haystack
