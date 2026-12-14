"""Telegram messages to the owner only (TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID). Never posts anywhere public."""

import html
import os

import httpx

LIMIT = 4000  # Telegram allows 4096 characters per message


class TelegramError(Exception):
    pass


def _e(text: str | None) -> str:
    return html.escape(text or "", quote=False)


def digest_text(ideas: list[dict], idea_date, total: int, panel_url: str | None) -> list[str]:
    """The morning message, split into Telegram-sized parts."""
    head = f"<b>☀️ POV ideas for {idea_date:%d %b %Y}</b>\n{total} ideas today. Top {len(ideas)}:\n"
    blocks = []
    for n, d in enumerate(ideas, 1):
        tag = "💬 Quote" if d["kind"] == "direct" else "🔄 Shift"
        lines = [f"<b>{n}. {tag} · {'★' * d['score']}</b>{' ⚠️ sensitive' if d['sensitive'] else ''}"]
        lines.append(_e(d["headline"]))
        if d["kind"] == "direct":
            lines.append(f"<i>“{_e(d['quote'])}”</i> — {_e(d['speaker'])}")
        lines.append(f"Most people think {_e(d['most_people'])}")
        lines.append(f"➜ <b>{_e(d['shift_line'])}</b>")
        links = [f'<a href="{html.escape(d["url"])}">{_e(d["source"])}</a>']
        if panel_url:
            links.append(f'<a href="{html.escape(panel_url)}/idea/{d["id"]}">open in panel</a>')
        lines.append(" · ".join(links))
        blocks.append("\n".join(lines))
    if not ideas:
        blocks.append("No ideas passed the checks today. Nothing is wrong; it was a quiet news day.")
    foot = "\nCheck every fact at the source before posting. Nothing has been posted anywhere."
    if panel_url:
        foot = f'\n<a href="{html.escape(panel_url)}">Review all in the panel</a>.' + foot

    parts, current = [], head
    for block in blocks:
        if len(current) + len(block) + 2 > LIMIT:
            parts.append(current)
            current = ""
        current += "\n" + block + "\n"
    if len(current) + len(foot) > LIMIT:
        parts.append(current)
        current = ""
    parts.append(current + foot)
    return parts


def refined_text(idea_id: int, headline: str, ok: bool, panel_url: str | None) -> str:
    status = "✅ Claude refined your idea" if ok else "⚠️ Claude could not refine your idea"
    link = f'\n<a href="{html.escape(panel_url)}/idea/{idea_id}">Open it</a>' if panel_url else ""
    return f"<b>{status}</b>\n{_e(headline)}{link}"


def post_ready_text(idea_id: int, headline: str, problem: str | None, panel_url: str | None) -> str:
    status = "🎨 Your post images are ready" if not problem else f"⚠️ Post not made: {_e(problem)}"
    link = f'\n<a href="{html.escape(panel_url)}/idea/{idea_id}/make">Open to download</a>' if panel_url else ""
    return f"<b>{status}</b>\n{_e(headline)}{link}"


def send(text: str, *, client: httpx.Client | None = None) -> None:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        raise TelegramError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")
    client = client or httpx.Client(timeout=30)
    r = client.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
    )
    if r.status_code != 200:
        # Never include the URL: it holds the bot token.
        raise TelegramError(f"Telegram HTTP {r.status_code}: {r.text[:200]}")
