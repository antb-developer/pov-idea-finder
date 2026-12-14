"""Shapes of the AI outputs. The JSON schemas sent to the model are generated from these models,
and every answer is validated against them before anything is stored."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Category = Literal[
    "government", "india", "world", "business", "entertainment", "sports", "thinkers", "podcasts",
]  # fmt: skip

# The locked post format: one idea per slide, under about 10 words each.
MAX_SLIDE_WORDS = 12


def _short_line(value: str) -> str:
    if len(value.split()) > MAX_SLIDE_WORDS:
        raise ValueError(f"keep slide lines to {MAX_SLIDE_WORDS} words or fewer")
    return value


class ShortlistItem(BaseModel):
    id: int = Field(description="The id attribute of the <item>.")
    sensitive: bool = Field(description="True for anything risky for the page (see the rules). When in doubt, true.")
    potential: int = Field(ge=1, le=5, description="1 = nothing for the page, 5 = a strong post today.")
    category: Category
    reason: str = Field(max_length=160, description="One short phrase.")


class ShortlistResult(BaseModel):
    items: list[ShortlistItem]


class PostDraft(BaseModel):
    hook: str = Field(max_length=90, description="Slide 1: a short hook question.")
    most_people: str = Field(max_length=110, description="Finishes 'Most people think ...'. No 'Most people'.")
    shift_line: str = Field(max_length=110, description="Slide 2: the shifted perspective, one line.")
    caption: str = Field(max_length=1200, description="The explanation for the caption, 60-120 words.")
    hashtags: list[str] = Field(max_length=8, description="Without the # sign.")
    score: int = Field(ge=1, le=5, description="How strong this post would be for the page.")

    @field_validator("hook", "shift_line", "most_people")
    @classmethod
    def _slide_lines(cls, value: str) -> str:
        return _short_line(value)


class DirectIdea(PostDraft):
    speaker: str = Field(max_length=80, description="Full name of the person who said the quote.")
    speaker_role: str = Field(max_length=100, description="Who they are, from the article, e.g. 'CEO, Infosys'.")
    quote: str = Field(
        min_length=8,
        max_length=300,
        description="Their words copied exactly from the article, 40 words at most.",
    )


class IdeasResult(BaseModel):
    usable: bool = Field(description="False if the article gives nothing for the page.")
    headline: str = Field(max_length=160, description="What happened, neutral, in our own words.")
    news_fact: str = Field(max_length=300, description="The one fact the ideas rest on, in plain words.")
    fact_quote: str = Field(
        min_length=8,
        max_length=300,
        description="A sentence copied word for word from the article that states it.",
    )
    sensitive: bool = Field(description="True for anything risky for the page (see the rules). When in doubt, true.")
    direct: DirectIdea | None = Field(description="Only if a named person is quoted in the article.")
    indirect: PostDraft | None = Field(description="A POV-shift angle on the news itself.")


class RefineResult(PostDraft):
    quote: str | None = Field(
        max_length=300,
        description="The exact quote used, copied from the source text or the idea; else null.",
    )
    speaker: str | None = Field(max_length=80)
    note_to_owner: str = Field(max_length=500, description="One or two lines: what changed and why.")
