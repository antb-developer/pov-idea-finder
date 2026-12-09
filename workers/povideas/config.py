"""Settings for the workers. Secrets come from the environment, never from this file."""

import os

USER_AGENT = "POVIdeaFinder/0.1 (private news reader for one editor; RSS only, polite)"
HOST_GAP_SECONDS = 2.0  # minimum time between two requests to the same host
TIMEOUT_SECONDS = 30.0
RETRIES = 2  # extra attempts on network errors and 5xx
MIN_BODY_CHARS = 200  # shorter extractions are menus or error pages, not articles
SUMMARY_CHARS = 500  # the feed's teaser is cut to this before it is stored
MAX_ITEM_AGE_HOURS = 36  # older feed entries are ignored: this is a "today" tool
MAX_PER_FEED = 30  # newest entries kept per feed per run
TIMEZONE = "Asia/Kolkata"

# ---- AI ----
AI_BACKEND_DEFAULT = "claude-cli"  # or "api"; override with AI_BACKEND
# With claude-cli these are aliases resolved by Claude Code; with api set full model IDs in the env vars.
AI_MODEL_SHORTLIST_DEFAULT = "haiku"
AI_MODEL_IDEAS_DEFAULT = "sonnet"
SHORTLIST_BATCH = 40  # headlines per shortlist call
MIN_POTENTIAL = 3  # shortlist: items rated below this are skipped
DEFAULT_IDEAS_LIMIT = 25  # articles turned into ideas per run (one strong-model call each)
ARTICLE_CHARS = 10000  # article text shown to the model
MAX_AI_ATTEMPTS = 3  # after this many failed attempts an item becomes "error"
AI_CALL_TIMEOUT_SECONDS = 300
DEDUPE_MIN_OVERLAP = 0.5  # same story: shared meaningful title words / words of the shorter title

# ---- Digest ----
DIGEST_TOP = 12  # ideas in the morning Telegram message


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set")
    return url


def ai_backend() -> str:
    return os.environ.get("AI_BACKEND", AI_BACKEND_DEFAULT)


def ai_model(stage: str) -> str:
    """Model for a stage: shortlist, ideas or refine. The api backend needs explicit IDs."""
    value = os.environ.get(f"AI_MODEL_{stage.upper()}")
    if value:
        return value
    if ai_backend() == "api":
        raise SystemExit(f"AI_MODEL_{stage.upper()} must be set to a full model ID when AI_BACKEND=api")
    return {
        "shortlist": AI_MODEL_SHORTLIST_DEFAULT,
        "ideas": AI_MODEL_IDEAS_DEFAULT,
        "refine": AI_MODEL_IDEAS_DEFAULT,
    }[stage]


def panel_url() -> str | None:
    """Base address of the admin panel, for links in Telegram. Optional until the panel is live."""
    value = os.environ.get("PANEL_URL", "").strip().rstrip("/")
    return value or None
